"""
Обработчик команды /start и выбора группы.
"""
import logging

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardButton, InlineKeyboardMarkup,
    KeyboardButton, Message, ReplyKeyboardMarkup, ReplyKeyboardRemove,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import Group, User
from services.schedule_service import get_all_groups, get_group_by_name

logger = logging.getLogger(__name__)
router = Router()


class GroupSelectionState(StatesGroup):
    waiting_for_group = State()


def main_keyboard(has_group: bool = True) -> ReplyKeyboardMarkup:
    """Основная клавиатура пользователя."""
    buttons = [
        [KeyboardButton(text="📅 Сегодня"), KeyboardButton(text="📅 Завтра")],
        [KeyboardButton(text="📆 Неделя")],
        [KeyboardButton(text="👨‍🏫 Поиск по преподавателю")],
        [KeyboardButton(text="🔔 Уведомления"), KeyboardButton(text="🎓 Моя группа")],
    ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


@router.message(CommandStart())
async def cmd_start(message: Message, session: AsyncSession, state: FSMContext) -> None:
    """Обрабатывает /start — создаёт/находит пользователя."""
    result = await session.execute(
        select(User).where(User.telegram_id == message.from_user.id)
    )
    user = result.scalar_one_or_none()

    if user is None:
        user = User(
            telegram_id=message.from_user.id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
        )
        session.add(user)
        await session.flush()
        logger.info("Новый пользователь: %s", message.from_user.id)

    if user.group_id is None:
        await message.answer(
            "👋 Привет! Я — бот расписания <b>СибГИУ</b>.\n\n"
            "Чтобы начать, укажи свою учебную группу.\n"
            "Напиши название группы (например: <code>ИС-243</code>):",
            parse_mode="HTML",
            reply_markup=ReplyKeyboardRemove(),
        )
        await state.set_state(GroupSelectionState.waiting_for_group)
    else:
        await message.answer(
            f"👋 С возвращением! Твоя группа: <b>{user.group.name}</b>",
            parse_mode="HTML",
            reply_markup=main_keyboard(),
        )


@router.message(GroupSelectionState.waiting_for_group)
async def process_group_input(
    message: Message, session: AsyncSession, state: FSMContext
) -> None:
    """Обрабатывает ввод группы пользователем."""
    # Если пользователь ввёл команду — выходим из состояния
    if message.text and message.text.startswith("/"):
        await state.clear()
        if message.text.startswith("/groups"):
            await cmd_groups(message, session)
        elif message.text.startswith("/help"):
            await cmd_help(message)
        else:
            await message.answer("Выбор группы отменён. Напиши /start чтобы начать заново.")
        return

    group_name = message.text.strip()
    group = await get_group_by_name(session, group_name)

    if group is None:
        # Показываем похожие группы
        all_groups = await get_all_groups(session)
        similar = [
            g for g in all_groups
            if group_name.lower() in g.name.lower()
        ][:8]

        if similar:
            buttons = [
                [InlineKeyboardButton(
                    text=g.name,
                    callback_data=f"select_group:{g.id}"
                )]
                for g in similar
            ]
            kb = InlineKeyboardMarkup(inline_keyboard=buttons)
            await message.answer(
                f"❓ Группа <b>{group_name}</b> не найдена.\n\n"
                f"Возможно, ты имел в виду одну из этих групп?",
                parse_mode="HTML",
                reply_markup=kb,
            )
        else:
            await message.answer(
                f"❌ Группа <b>{group_name}</b> не найдена.\n\n"
                "Проверь правильность написания и попробуй снова.\n"
                "Используй /groups чтобы посмотреть список всех групп.",
                parse_mode="HTML",
            )
        return

    await _set_user_group(message, session, state, group)


from aiogram.types import CallbackQuery


@router.callback_query(F.data.startswith("select_group:"))
async def callback_select_group(
    callback: CallbackQuery, session: AsyncSession, state: FSMContext
) -> None:
    """Обрабатывает выбор группы из инлайн-кнопок."""
    group_id = int(callback.data.split(":")[1])
    result = await session.execute(select(Group).where(Group.id == group_id))
    group = result.scalar_one_or_none()

    if group is None:
        await callback.answer("Группа не найдена", show_alert=True)
        return

    await callback.message.delete()
    await _set_user_group(callback.message, session, state, group, callback.from_user.id)
    await callback.answer()


async def _set_user_group(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    group: Group,
    override_tg_id: int | None = None,
) -> None:
    """Устанавливает группу пользователю и завершает выбор."""
    tg_id = override_tg_id or message.from_user.id
    result = await session.execute(
        select(User).where(User.telegram_id == tg_id)
    )
    user = result.scalar_one_or_none()
    if user is None:
        user = User(telegram_id=tg_id)
        session.add(user)

    user.group_id = group.id
    await session.flush()
    await state.clear()

    logger.info("Пользователь %s выбрал группу %s", tg_id, group.name)
    await message.answer(
        f"✅ Отлично! Твоя группа: <b>{group.name}</b>\n\n"
        "Теперь ты можешь узнать расписание!",
        parse_mode="HTML",
        reply_markup=main_keyboard(),
    )


@router.message(Command("groups"))
async def cmd_groups(message: Message, session: AsyncSession) -> None:
    """Показывает список всех групп с фильтрацией по институту."""
    all_groups = await get_all_groups(session)

    if not all_groups:
        await message.answer("❌ Список групп пуст. Запустите seed-скрипт.")
        return

    # Группируем по институту
    by_institute: dict[str, list[Group]] = {}
    for g in all_groups:
        by_institute.setdefault(g.institute_code, []).append(g)

    lines = ["📋 <b>Список учебных групп СибГИУ:</b>\n"]
    for code, groups in sorted(by_institute.items()):
        lines.append(f"\n<b>{code}</b>:")
        for g in sorted(groups, key=lambda x: x.name):
            lines.append(f"  • {g.name} ({g.course} курс)")

    # Разбиваем на части если слишком длинно
    text = "\n".join(lines)
    if len(text) > 4096:
        for i in range(0, len(text), 4096):
            await message.answer(text[i:i+4096], parse_mode="HTML")
    else:
        await message.answer(text, parse_mode="HTML")


@router.message(F.text == "🎓 Моя группа")
async def cmd_my_group(message: Message, session: AsyncSession, state: FSMContext) -> None:
    """Показывает текущую группу и позволяет сменить."""
    result = await session.execute(
        select(User).where(User.telegram_id == message.from_user.id)
    )
    user = result.scalar_one_or_none()

    if user and user.group_id:
        from sqlalchemy.orm import selectinload
        result2 = await session.execute(
            select(User)
            .options(selectinload(User.group))
            .where(User.telegram_id == message.from_user.id)
        )
        user = result2.scalar_one_or_none()
        await message.answer(
            f"🎓 Твоя группа: <b>{user.group.name}</b>\n"
            f"🎒 Курс: {user.group.course}\n\n"
            "Хочешь сменить группу? Напиши /start",
            parse_mode="HTML",
        )
    else:
        await message.answer(
            "❓ Группа не выбрана. Напиши /start чтобы выбрать группу."
        )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "📖 <b>Как пользоваться ботом:</b>\n\n"
        "🗣️ <b>Просто напиши</b> что хочешь:\n"
        "  • «Что сегодня?»\n"
        "  • «Расписание на среду»\n"
        "  • «Расписание Иванова»\n"
        "  • «Пары на эту неделю»\n\n"
        "📌 <b>Команды:</b>\n"
        "  /start — выбор группы\n"
        "  /today — расписание на сегодня\n"
        "  /tomorrow — расписание на завтра\n"
        "  /week — расписание на неделю\n"
        "  /groups — список всех групп\n"
        "  /notifications — управление уведомлениями\n"
        "  /admin — вход в режим администратора\n\n"
        "🔔 Уведомления приходят за 15 минут до начала пары.",
        parse_mode="HTML",
    )
