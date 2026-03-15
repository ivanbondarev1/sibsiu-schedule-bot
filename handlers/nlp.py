"""
Обработчик свободного текста по ключевым словам.
Перехватывает сообщения, которые не попали ни в один другой обработчик.
"""
import logging
from datetime import date, timedelta

from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from database.models import User
from services.ai_service import parse_user_intent_local as parse_user_intent
from services.schedule_service import (
    get_current_week_monday,
    get_schedule_for_day,
    get_schedule_for_week,
    get_teacher_full_schedule,
    search_teacher,
)
from utils.formatters import (
    format_single_day, format_teacher_schedule, format_week,
)

logger = logging.getLogger(__name__)
router = Router()


async def _get_user_with_group(
    session: AsyncSession, telegram_id: int
) -> User | None:
    result = await session.execute(
        select(User)
        .options(selectinload(User.group))
        .where(User.telegram_id == telegram_id)
    )
    user = result.scalar_one_or_none()
    if user is None or user.group_id is None:
        return None
    return user


@router.message()
async def handle_free_text(
    message: Message, session: AsyncSession, state: FSMContext
) -> None:
    """Обрабатывает любой текст через Claude AI."""
    if not message.text:
        return

    # Не обрабатываем если активно какое-то состояние FSM
    current_state = await state.get_state()
    if current_state is not None:
        return

    logger.info(
        "Свободный текст от %s: %s", message.from_user.id, message.text[:50]
    )

    today = date.today()
    intent_data = parse_user_intent(message.text, today)
    intent = intent_data.get("intent", "unknown")

    logger.debug("Распознанный intent: %s", intent_data)

    if intent == "schedule_today":
        user = await _get_user_with_group(session, message.from_user.id)
        if not user:
            await message.answer("❓ Сначала выбери группу: /start")
            return
        entries = await get_schedule_for_day(session, user.group_id, today)
        text = format_single_day(entries, today, user.group.name)
        await message.answer(text, parse_mode="HTML")

    elif intent == "schedule_tomorrow":
        user = await _get_user_with_group(session, message.from_user.id)
        if not user:
            await message.answer("❓ Сначала выбери группу: /start")
            return
        tomorrow = today + timedelta(days=1)
        entries = await get_schedule_for_day(session, user.group_id, tomorrow)
        text = format_single_day(entries, tomorrow, user.group.name)
        await message.answer(text, parse_mode="HTML")

    elif intent == "schedule_day":
        user = await _get_user_with_group(session, message.from_user.id)
        if not user:
            await message.answer("❓ Сначала выбери группу: /start")
            return
        day_of_week = intent_data.get("day", today.weekday())
        days_ahead = (day_of_week - today.weekday()) % 7
        target_date = today + timedelta(days=days_ahead)
        entries = await get_schedule_for_day(session, user.group_id, target_date)
        text = format_single_day(entries, target_date, user.group.name)
        await message.answer(text, parse_mode="HTML")

    elif intent == "schedule_week":
        user = await _get_user_with_group(session, message.from_user.id)
        if not user:
            await message.answer("❓ Сначала выбери группу: /start")
            return
        monday = await get_current_week_monday(today)
        week_sched = await get_schedule_for_week(session, user.group_id, monday)
        text = format_week(week_sched, user.group.name)
        if len(text) > 4096:
            for i in range(0, len(text), 4096):
                await message.answer(text[i:i+4096], parse_mode="HTML")
        else:
            await message.answer(text, parse_mode="HTML")

    elif intent == "teacher_search":
        teacher_name = intent_data.get("teacher_name", "").strip()
        if not teacher_name:
            await message.answer(
                "❓ Укажи фамилию преподавателя.\n"
                "Например: «Расписание Иванова»"
            )
            return

        teachers = await search_teacher(session, teacher_name)
        if not teachers:
            await message.answer(
                f"❌ Преподаватель «<b>{teacher_name}</b>» не найден в расписании.",
                parse_mode="HTML",
            )
            return

        if len(teachers) == 1:
            teacher = teachers[0]
            week_schedule = await get_teacher_full_schedule(session, teacher.id)
            text = format_teacher_schedule(week_schedule, teacher.full_name)
        else:
            # Показываем первого найденного
            teacher = teachers[0]
            week_schedule = await get_teacher_full_schedule(session, teacher.id)
            text = (
                f"ℹ️ Найдено {len(teachers)} преподавателей с фамилией «{teacher_name}».\n"
                f"Показываю расписание: <b>{teacher.full_name}</b>\n\n"
            )
            text += format_teacher_schedule(week_schedule, teacher.full_name)

        await message.answer(text, parse_mode="HTML")

    elif intent == "set_group":
        group_name = intent_data.get("group_name")
        if group_name:
            await message.answer(
                f"Хочешь изменить группу на «{group_name}»?\n"
                "Используй /start для смены группы."
            )
        else:
            await message.answer("Используй /start чтобы выбрать или сменить группу.")

    elif intent in ("toggle_notifications", "notifications_on", "notifications_off"):
        result = await session.execute(
            select(User).where(User.telegram_id == message.from_user.id)
        )
        user = result.scalar_one_or_none()

        if user is None:
            await message.answer("❓ Сначала выбери группу: /start")
            return

        if intent == "notifications_on":
            user.notifications_enabled = True
        elif intent == "notifications_off":
            user.notifications_enabled = False
        else:
            user.notifications_enabled = not user.notifications_enabled

        await session.flush()
        status = "включены ✅" if user.notifications_enabled else "выключены ❌"
        await message.answer(f"🔔 Уведомления {status}")

    elif intent == "help":
        await message.answer(
            "📖 <b>Как пользоваться ботом:</b>\n\n"
            "Просто напиши что хочешь:\n"
            "  • «Что сегодня?»\n"
            "  • «Расписание на среду»\n"
            "  • «Занятия Иванова»\n"
            "  • «Пары на неделю»\n\n"
            "Или используй кнопки внизу экрана.\n\n"
            "Нужна помощь? /help",
            parse_mode="HTML",
        )

    else:
        await message.answer(
            "🤔 Не понял запрос. Попробуй написать иначе, "
            "например: «расписание на завтра» или «пары на неделю».\n\n"
            "Нажми /help для справки.",
        )
