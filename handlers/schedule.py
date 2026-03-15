"""
Обработчики команд расписания: сегодня, завтра, неделя, поиск преподавателя.
"""
import logging
from datetime import date, timedelta

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardButton, InlineKeyboardMarkup,
    KeyboardButton, Message, ReplyKeyboardMarkup,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from config import WEEKDAYS_RU
from database.models import Teacher, User
from services.schedule_service import (
    get_current_week_monday,
    get_schedule_for_day,
    get_schedule_for_week,
    get_teacher_full_schedule,
    search_teacher,
)
from utils.formatters import format_single_day, format_teacher_schedule, format_week

logger = logging.getLogger(__name__)
router = Router()


class TeacherSearchState(StatesGroup):
    waiting_for_name = State()


async def _get_user_with_group(
    session: AsyncSession, telegram_id: int
) -> User | None:
    """Возвращает пользователя с загруженной группой или None если группа не выбрана."""
    result = await session.execute(
        select(User)
        .options(selectinload(User.group))
        .where(User.telegram_id == telegram_id)
    )
    user = result.scalar_one_or_none()
    if user is None or user.group_id is None:
        return None
    return user


async def _no_group_message(message: Message) -> None:
    await message.answer(
        "❓ Ты не выбрал группу.\nНапиши /start чтобы выбрать группу."
    )


# ── Расписание на сегодня ─────────────────────────────────

@router.message(Command("today"))
@router.message(F.text == "📅 Сегодня")
async def cmd_today(message: Message, session: AsyncSession) -> None:
    user = await _get_user_with_group(session, message.from_user.id)
    if not user:
        await _no_group_message(message)
        return

    today = date.today()
    entries = await get_schedule_for_day(session, user.group_id, today)
    text = format_single_day(entries, today, user.group.name)
    await message.answer(text, parse_mode="HTML")


# ── Расписание на завтра ──────────────────────────────────

@router.message(Command("tomorrow"))
@router.message(F.text == "📅 Завтра")
async def cmd_tomorrow(message: Message, session: AsyncSession) -> None:
    user = await _get_user_with_group(session, message.from_user.id)
    if not user:
        await _no_group_message(message)
        return

    tomorrow = date.today() + timedelta(days=1)
    entries = await get_schedule_for_day(session, user.group_id, tomorrow)
    text = format_single_day(entries, tomorrow, user.group.name)
    await message.answer(text, parse_mode="HTML")


# ── Расписание на неделю ──────────────────────────────────

@router.message(Command("week"))
@router.message(F.text == "📆 Неделя")
async def cmd_week(message: Message, session: AsyncSession) -> None:
    user = await _get_user_with_group(session, message.from_user.id)
    if not user:
        await _no_group_message(message)
        return

    monday = await get_current_week_monday(date.today())
    week_sched = await get_schedule_for_week(session, user.group_id, monday)
    text = format_week(week_sched, user.group.name)

    # Длинное расписание разбиваем на части
    if len(text) > 4096:
        for i in range(0, len(text), 4096):
            await message.answer(text[i:i+4096], parse_mode="HTML")
    else:
        await message.answer(text, parse_mode="HTML")


# ── Расписание на конкретный день недели ──────────────────

@router.message(Command("monday", "tuesday", "wednesday", "thursday", "friday", "saturday"))
async def cmd_specific_day(message: Message, session: AsyncSession) -> None:
    day_map = {
        "monday": 0, "tuesday": 1, "wednesday": 2,
        "thursday": 3, "friday": 4, "saturday": 5,
    }
    command = message.text.lstrip("/").split()[0].lower()
    day_of_week = day_map.get(command, 0)
    await _send_day_schedule(message, session, day_of_week)


async def _send_day_schedule(
    message: Message, session: AsyncSession, day_of_week: int
) -> None:
    user = await _get_user_with_group(session, message.from_user.id)
    if not user:
        await _no_group_message(message)
        return

    # Находим ближайшую дату с нужным днём недели
    today = date.today()
    days_ahead = (day_of_week - today.weekday()) % 7
    target_date = today + timedelta(days=days_ahead)

    entries = await get_schedule_for_day(session, user.group_id, target_date)
    text = format_single_day(entries, target_date, user.group.name)
    await message.answer(text, parse_mode="HTML")


# ── Поиск по преподавателю ────────────────────────────────

@router.message(Command("teacher"))
@router.message(F.text == "👨‍🏫 Поиск по преподавателю")
async def cmd_teacher_search_start(
    message: Message, state: FSMContext
) -> None:
    await message.answer(
        "👨‍🏫 Введите фамилию преподавателя:",
    )
    await state.set_state(TeacherSearchState.waiting_for_name)


@router.message(TeacherSearchState.waiting_for_name)
async def process_teacher_name(
    message: Message, session: AsyncSession, state: FSMContext
) -> None:
    last_name = message.text.strip()
    await state.clear()
    await _show_teacher_results(message, session, last_name)


async def _show_teacher_results(
    message: Message, session: AsyncSession, last_name: str
) -> None:
    teachers = await search_teacher(session, last_name)

    if not teachers:
        await message.answer(
            f"❌ Преподаватель с фамилией «<b>{last_name}</b>» не найден.",
            parse_mode="HTML",
        )
        return

    if len(teachers) == 1:
        teacher = teachers[0]
        week_schedule = await get_teacher_full_schedule(session, teacher.id)
        text = format_teacher_schedule(week_schedule, teacher.full_name)
        await message.answer(text, parse_mode="HTML")
        return

    # Несколько преподавателей — показываем выбор
    buttons = [
        [InlineKeyboardButton(
            text=t.full_name,
            callback_data=f"teacher_detail:{t.id}"
        )]
        for t in teachers
    ]
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    await message.answer(
        f"Найдено несколько преподавателей по запросу «{last_name}».\nВыберите:",
        reply_markup=kb,
    )


from aiogram.types import CallbackQuery


@router.callback_query(F.data.startswith("teacher_detail:"))
async def callback_teacher_detail(
    callback: CallbackQuery, session: AsyncSession
) -> None:
    teacher_id = int(callback.data.split(":")[1])
    result = await session.execute(
        select(Teacher).where(Teacher.id == teacher_id)
    )
    teacher = result.scalar_one_or_none()

    if teacher is None:
        await callback.answer("Преподаватель не найден", show_alert=True)
        return

    week_schedule = await get_teacher_full_schedule(session, teacher_id)
    text = format_teacher_schedule(week_schedule, teacher.full_name)
    await callback.message.edit_text(text, parse_mode="HTML")
    await callback.answer()


# ── Выбор дня через инлайн-кнопки ────────────────────────

def days_keyboard() -> InlineKeyboardMarkup:
    days = [
        ("Пн", "day:0"), ("Вт", "day:1"), ("Ср", "day:2"),
        ("Чт", "day:3"), ("Пт", "day:4"), ("Сб", "day:5"),
    ]
    buttons = [[InlineKeyboardButton(text=name, callback_data=cd) for name, cd in days]]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.callback_query(F.data.startswith("day:"))
async def callback_day_schedule(
    callback: CallbackQuery, session: AsyncSession
) -> None:
    day_of_week = int(callback.data.split(":")[1])
    user = await _get_user_with_group(session, callback.from_user.id)

    if not user:
        await callback.answer("Сначала выберите группу /start", show_alert=True)
        return

    today = date.today()
    days_ahead = (day_of_week - today.weekday()) % 7
    target_date = today + timedelta(days=days_ahead)

    entries = await get_schedule_for_day(session, user.group_id, target_date)
    text = format_single_day(entries, target_date, user.group.name)

    try:
        await callback.message.edit_text(text, parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, parse_mode="HTML")
    await callback.answer()
