"""
Режим администратора: вход по паролю, редактирование расписания,
ручное обновление данных.
"""
import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardButton, InlineKeyboardMarkup,
    Message, CallbackQuery, ReplyKeyboardMarkup, KeyboardButton,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from config import ADMIN_PASSWORD, LESSON_TIMES, WEEKDAYS_RU
from database.models import (
    Classroom, Group, LessonType, ScheduleEntry,
    Subject, Teacher, User, WeekType,
)
from services.schedule_service import (
    create_schedule_entry, delete_schedule_entry,
    get_or_create_classroom, get_or_create_subject, get_or_create_teacher,
    update_schedule_entry,
)

logger = logging.getLogger(__name__)
router = Router()


class AdminStates(StatesGroup):
    waiting_password = State()
    main_menu = State()

    # Добавление записи
    add_group = State()
    add_subject = State()
    add_teacher = State()
    add_classroom = State()
    add_day = State()
    add_lesson_number = State()
    add_week_type = State()
    add_lesson_type = State()
    add_notes = State()

    # Редактирование/удаление
    edit_entry_id = State()
    edit_field = State()
    edit_value = State()

    delete_entry_id = State()


def admin_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="➕ Добавить пару"), KeyboardButton(text="✏️ Изменить пару")],
            [KeyboardButton(text="🗑 Удалить пару"), KeyboardButton(text="📋 Список записей")],
            [KeyboardButton(text="🚪 Выйти из админ-режима")],
        ],
        resize_keyboard=True,
    )


def is_admin(user: User) -> bool:
    return user.is_admin


async def require_admin(
    message: Message, session: AsyncSession
) -> User | None:
    """Проверяет, является ли пользователь администратором."""
    result = await session.execute(
        select(User).where(User.telegram_id == message.from_user.id)
    )
    user = result.scalar_one_or_none()
    if user is None or not user.is_admin:
        await message.answer("⛔ У вас нет доступа к этой команде.")
        return None
    return user


# ── Вход в режим администратора ───────────────────────────

@router.message(Command("admin"))
async def cmd_admin(message: Message, session: AsyncSession, state: FSMContext) -> None:
    result = await session.execute(
        select(User).where(User.telegram_id == message.from_user.id)
    )
    user = result.scalar_one_or_none()

    if user and user.is_admin:
        await message.answer(
            "👑 Вы уже в режиме администратора.",
            reply_markup=admin_keyboard(),
        )
        await state.set_state(AdminStates.main_menu)
        return

    await message.answer("🔐 Введите пароль администратора:")
    await state.set_state(AdminStates.waiting_password)


@router.message(AdminStates.waiting_password)
async def process_admin_password(
    message: Message, session: AsyncSession, state: FSMContext
) -> None:
    if message.text.strip() != ADMIN_PASSWORD:
        logger.warning(
            "Неверная попытка входа в админ-режим от %s", message.from_user.id
        )
        await message.answer("❌ Неверный пароль.")
        await state.clear()
        return

    result = await session.execute(
        select(User).where(User.telegram_id == message.from_user.id)
    )
    user = result.scalar_one_or_none()
    if user is None:
        user = User(telegram_id=message.from_user.id)
        session.add(user)

    user.is_admin = True
    await session.flush()

    logger.info("Пользователь %s вошёл в режим администратора", message.from_user.id)
    await message.answer(
        "✅ Добро пожаловать в режим администратора!\n\n"
        "Доступные действия:",
        reply_markup=admin_keyboard(),
    )
    await state.set_state(AdminStates.main_menu)


# ── Выход из режима администратора ───────────────────────

@router.message(AdminStates.main_menu, F.text == "🚪 Выйти из админ-режима")
async def cmd_admin_exit(
    message: Message, session: AsyncSession, state: FSMContext
) -> None:
    result = await session.execute(
        select(User).where(User.telegram_id == message.from_user.id)
    )
    user = result.scalar_one_or_none()
    if user:
        user.is_admin = False
        await session.flush()

    await state.clear()
    from handlers.start import main_keyboard
    await message.answer(
        "👋 Вы вышли из режима администратора.",
        reply_markup=main_keyboard(),
    )
    logger.info("Пользователь %s вышел из режима администратора", message.from_user.id)


# ── Список записей расписания ─────────────────────────────

@router.message(AdminStates.main_menu, F.text == "📋 Список записей")
async def admin_list_entries(message: Message, session: AsyncSession) -> None:
    # Запрашиваем название группы
    await message.answer("Введите название группы для просмотра расписания:")
    # (упрощённо — можно расширить до FSM)


# ── Удаление записи ───────────────────────────────────────

@router.message(AdminStates.main_menu, F.text == "🗑 Удалить пару")
async def admin_delete_start(message: Message, state: FSMContext) -> None:
    await message.answer(
        "Введите ID записи для удаления.\n"
        "(ID можно узнать через «📋 Список записей»)"
    )
    await state.set_state(AdminStates.delete_entry_id)


@router.message(AdminStates.delete_entry_id)
async def admin_delete_entry(
    message: Message, session: AsyncSession, state: FSMContext
) -> None:
    try:
        entry_id = int(message.text.strip())
    except ValueError:
        await message.answer("❌ Введите числовой ID записи.")
        return

    # Показываем запись перед удалением
    result = await session.execute(
        select(ScheduleEntry)
        .options(
            selectinload(ScheduleEntry.subject),
            selectinload(ScheduleEntry.teacher),
            selectinload(ScheduleEntry.group),
        )
        .where(ScheduleEntry.id == entry_id)
    )
    entry = result.scalar_one_or_none()

    if entry is None:
        await message.answer(f"❌ Запись #{entry_id} не найдена.")
        await state.set_state(AdminStates.main_menu)
        return

    day = WEEKDAYS_RU.get(entry.day_of_week, "?")
    subject = entry.subject.name if entry.subject else "—"
    teacher = entry.teacher.short_name if entry.teacher else "—"
    group = entry.group.name if entry.group else "—"

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"admin_del_confirm:{entry_id}"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="admin_del_cancel"),
    ]])

    await message.answer(
        f"❓ Удалить эту запись?\n\n"
        f"ID: #{entry_id}\n"
        f"Группа: {group}\n"
        f"День: {day}, пара {entry.lesson_number}\n"
        f"Предмет: {subject}\n"
        f"Преподаватель: {teacher}",
        reply_markup=kb,
    )
    await state.set_state(AdminStates.main_menu)


@router.callback_query(F.data.startswith("admin_del_confirm:"))
async def admin_delete_confirm(
    callback: CallbackQuery, session: AsyncSession
) -> None:
    entry_id = int(callback.data.split(":")[1])
    success = await delete_schedule_entry(session, entry_id)

    if success:
        await callback.message.edit_text(f"✅ Запись #{entry_id} удалена.")
    else:
        await callback.message.edit_text(f"❌ Запись #{entry_id} не найдена.")
    await callback.answer()


@router.callback_query(F.data == "admin_del_cancel")
async def admin_delete_cancel(callback: CallbackQuery) -> None:
    await callback.message.edit_text("❌ Удаление отменено.")
    await callback.answer()


# ── Добавление записи ─────────────────────────────────────

@router.message(AdminStates.main_menu, F.text == "➕ Добавить пару")
async def admin_add_start(message: Message, state: FSMContext) -> None:
    await message.answer("Введите название группы (например: АСбд-21-1):")
    await state.set_state(AdminStates.add_group)


@router.message(AdminStates.add_group)
async def admin_add_group(
    message: Message, session: AsyncSession, state: FSMContext
) -> None:
    result = await session.execute(
        select(Group).where(Group.name == message.text.strip().upper())
    )
    group = result.scalar_one_or_none()

    if group is None:
        await message.answer("❌ Группа не найдена. Попробуйте снова.")
        return

    await state.update_data(group_id=group.id)
    await message.answer("Введите название предмета:")
    await state.set_state(AdminStates.add_subject)


@router.message(AdminStates.add_subject)
async def admin_add_subject(message: Message, state: FSMContext) -> None:
    await state.update_data(subject_name=message.text.strip())
    await message.answer(
        "Введите фамилию преподавателя (или «-» если не нужно):"
    )
    await state.set_state(AdminStates.add_teacher)


@router.message(AdminStates.add_teacher)
async def admin_add_teacher(message: Message, state: FSMContext) -> None:
    await state.update_data(teacher_input=message.text.strip())
    await message.answer(
        "Введите аудиторию в формате «номер корпус» (например: 201 Г или 315 М)\n"
        "или «-» если неизвестна:"
    )
    await state.set_state(AdminStates.add_classroom)


@router.message(AdminStates.add_classroom)
async def admin_add_classroom(message: Message, state: FSMContext) -> None:
    await state.update_data(classroom_input=message.text.strip())
    days_list = "\n".join(
        f"{i} — {name}" for i, name in WEEKDAYS_RU.items() if i < 6
    )
    await message.answer(f"Введите день недели (число 0-5):\n{days_list}")
    await state.set_state(AdminStates.add_day)


@router.message(AdminStates.add_day)
async def admin_add_day(message: Message, state: FSMContext) -> None:
    try:
        day = int(message.text.strip())
        if not 0 <= day <= 5:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введите число от 0 до 5.")
        return

    await state.update_data(day_of_week=day)
    times_list = "\n".join(
        f"{num} — {start}–{end}"
        for num, (start, end) in LESSON_TIMES.items()
    )
    await message.answer(f"Введите номер пары (1-8):\n{times_list}")
    await state.set_state(AdminStates.add_lesson_number)


@router.message(AdminStates.add_lesson_number)
async def admin_add_lesson_number(message: Message, state: FSMContext) -> None:
    try:
        num = int(message.text.strip())
        if not 1 <= num <= 8:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введите число от 1 до 8.")
        return

    await state.update_data(lesson_number=num)
    await message.answer(
        "Тип недели:\n"
        "both — каждую неделю\n"
        "odd — нечётная\n"
        "even — чётная"
    )
    await state.set_state(AdminStates.add_week_type)


@router.message(AdminStates.add_week_type)
async def admin_add_week_type(message: Message, state: FSMContext) -> None:
    wt = message.text.strip().lower()
    if wt not in ("both", "odd", "even"):
        await message.answer("❌ Введите: both, odd или even")
        return

    await state.update_data(week_type=wt)
    await message.answer(
        "Тип занятия:\n"
        "lecture — лекция\n"
        "practice — практика\n"
        "lab — лаборат.\n"
        "seminar — семинар"
    )
    await state.set_state(AdminStates.add_lesson_type)


@router.message(AdminStates.add_lesson_type)
async def admin_add_lesson_type(message: Message, state: FSMContext) -> None:
    lt = message.text.strip().lower()
    if lt not in ("lecture", "practice", "lab", "seminar"):
        await message.answer("❌ Введите: lecture, practice, lab или seminar")
        return

    await state.update_data(lesson_type=lt)
    await message.answer("Заметки (или «-» чтобы пропустить):")
    await state.set_state(AdminStates.add_notes)


@router.message(AdminStates.add_notes)
async def admin_add_finalize(
    message: Message, session: AsyncSession, state: FSMContext
) -> None:
    data = await state.get_data()
    notes = message.text.strip()
    if notes == "-":
        notes = None

    try:
        subject = await get_or_create_subject(session, data["subject_name"])

        teacher = None
        teacher_input = data.get("teacher_input", "-")
        if teacher_input != "-":
            parts = teacher_input.split()
            last = parts[0]
            first = parts[1] if len(parts) > 1 else ""
            middle = parts[2] if len(parts) > 2 else None
            teacher = await get_or_create_teacher(session, last, first, middle)

        classroom = None
        classroom_input = data.get("classroom_input", "-")
        if classroom_input != "-":
            parts = classroom_input.split()
            if len(parts) >= 2:
                classroom = await get_or_create_classroom(
                    session, parts[0], parts[1]
                )

        entry = await create_schedule_entry(
            session=session,
            group_id=data["group_id"],
            subject_id=subject.id,
            teacher_id=teacher.id if teacher else None,
            classroom_id=classroom.id if classroom else None,
            day_of_week=data["day_of_week"],
            lesson_number=data["lesson_number"],
            week_type=WeekType(data["week_type"]),
            lesson_type=LessonType(data["lesson_type"]),
            notes=notes,
        )

        day_name = WEEKDAYS_RU.get(data["day_of_week"], "?")
        await message.answer(
            f"✅ Запись добавлена! ID: #{entry.id}\n"
            f"День: {day_name}, пара {data['lesson_number']}\n"
            f"Предмет: {subject.name}",
            reply_markup=admin_keyboard(),
        )
    except Exception as e:
        logger.error("Ошибка при добавлении записи: %s", e)
        await message.answer(f"❌ Ошибка: {e}")

    await state.set_state(AdminStates.main_menu)


# ── Редактирование записи ─────────────────────────────────

@router.message(AdminStates.main_menu, F.text == "✏️ Изменить пару")
async def admin_edit_start(message: Message, state: FSMContext) -> None:
    await message.answer("Введите ID записи для изменения:")
    await state.set_state(AdminStates.edit_entry_id)


@router.message(AdminStates.edit_entry_id)
async def admin_edit_get_entry(
    message: Message, session: AsyncSession, state: FSMContext
) -> None:
    try:
        entry_id = int(message.text.strip())
    except ValueError:
        await message.answer("❌ Введите числовой ID.")
        return

    result = await session.execute(
        select(ScheduleEntry)
        .options(
            selectinload(ScheduleEntry.subject),
            selectinload(ScheduleEntry.teacher),
            selectinload(ScheduleEntry.classroom),
            selectinload(ScheduleEntry.group),
        )
        .where(ScheduleEntry.id == entry_id)
    )
    entry = result.scalar_one_or_none()

    if entry is None:
        await message.answer(f"❌ Запись #{entry_id} не найдена.")
        await state.set_state(AdminStates.main_menu)
        return

    await state.update_data(edit_entry_id=entry_id)

    day = WEEKDAYS_RU.get(entry.day_of_week, "?")
    subject = entry.subject.name if entry.subject else "—"
    teacher = entry.teacher.short_name if entry.teacher else "—"
    classroom = entry.classroom.display if entry.classroom else "—"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📅 День недели", callback_data="edit_field:day_of_week")],
        [InlineKeyboardButton(text="🔢 Номер пары", callback_data="edit_field:lesson_number")],
        [InlineKeyboardButton(text="📚 Предмет", callback_data="edit_field:subject")],
        [InlineKeyboardButton(text="📝 Тип занятия", callback_data="edit_field:lesson_type")],
        [InlineKeyboardButton(text="📅 Тип недели", callback_data="edit_field:week_type")],
        [InlineKeyboardButton(text="📝 Заметки", callback_data="edit_field:notes")],
    ])

    await message.answer(
        f"📝 Запись #{entry_id}:\n"
        f"Группа: {entry.group.name if entry.group else '—'}\n"
        f"День: {day}, пара {entry.lesson_number}\n"
        f"Предмет: {subject}\n"
        f"Преподаватель: {teacher}\n"
        f"Аудитория: {classroom}\n"
        f"Тип: {entry.lesson_type.value}, неделя: {entry.week_type.value}\n\n"
        "Что изменить?",
        reply_markup=kb,
    )
    await state.set_state(AdminStates.edit_field)


@router.callback_query(F.data.startswith("edit_field:"))
async def admin_edit_choose_field(
    callback: CallbackQuery, state: FSMContext
) -> None:
    field = callback.data.split(":")[1]
    await state.update_data(edit_field=field)

    hints = {
        "day_of_week": "Введите новый день недели (0=Пн, 1=Вт, 2=Ср, 3=Чт, 4=Пт, 5=Сб):",
        "lesson_number": "Введите новый номер пары (1-8):",
        "lesson_type": "Введите тип занятия (lecture/practice/lab/seminar):",
        "week_type": "Введите тип недели (both/odd/even):",
        "notes": "Введите заметки (или «-» чтобы очистить):",
        "subject": "Введите новое название предмета:",
    }

    await callback.message.edit_text(hints.get(field, "Введите новое значение:"))
    await state.set_state(AdminStates.edit_value)
    await callback.answer()


@router.message(AdminStates.edit_value)
async def admin_edit_apply(
    message: Message, session: AsyncSession, state: FSMContext
) -> None:
    data = await state.get_data()
    entry_id = data["edit_entry_id"]
    field = data["edit_field"]
    raw_value = message.text.strip()

    try:
        if field == "day_of_week":
            value = int(raw_value)
            if not 0 <= value <= 5:
                raise ValueError("День должен быть 0-5")
            await update_schedule_entry(session, entry_id, day_of_week=value)

        elif field == "lesson_number":
            value = int(raw_value)
            if not 1 <= value <= 8:
                raise ValueError("Номер пары должен быть 1-8")
            await update_schedule_entry(session, entry_id, lesson_number=value)

        elif field == "lesson_type":
            if raw_value not in ("lecture", "practice", "lab", "seminar"):
                raise ValueError("Неверный тип занятия")
            await update_schedule_entry(
                session, entry_id, lesson_type=LessonType(raw_value)
            )

        elif field == "week_type":
            if raw_value not in ("both", "odd", "even"):
                raise ValueError("Неверный тип недели")
            await update_schedule_entry(
                session, entry_id, week_type=WeekType(raw_value)
            )

        elif field == "notes":
            notes = None if raw_value == "-" else raw_value
            await update_schedule_entry(session, entry_id, notes=notes)

        elif field == "subject":
            subject = await get_or_create_subject(session, raw_value)
            await update_schedule_entry(session, entry_id, subject_id=subject.id)

        await message.answer(
            f"✅ Запись #{entry_id} обновлена!",
            reply_markup=admin_keyboard(),
        )
    except Exception as e:
        logger.error("Ошибка при редактировании записи: %s", e)
        await message.answer(f"❌ Ошибка: {e}")

    await state.set_state(AdminStates.main_menu)
