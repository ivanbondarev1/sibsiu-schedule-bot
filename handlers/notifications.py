"""
Обработчик управления уведомлениями.
"""
import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import (
    InlineKeyboardButton, InlineKeyboardMarkup, Message, CallbackQuery,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import User

logger = logging.getLogger(__name__)
router = Router()


def notifications_keyboard(enabled: bool) -> InlineKeyboardMarkup:
    status = "✅ включены" if enabled else "❌ выключены"
    toggle_text = "🔕 Выключить" if enabled else "🔔 Включить"
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text=toggle_text,
            callback_data="notifications:toggle"
        )
    ]])


@router.message(Command("notifications"))
@router.message(F.text == "🔔 Уведомления")
async def cmd_notifications(message: Message, session: AsyncSession) -> None:
    result = await session.execute(
        select(User).where(User.telegram_id == message.from_user.id)
    )
    user = result.scalar_one_or_none()

    if user is None:
        await message.answer("❓ Сначала выберите группу: /start")
        return

    status = "✅ включены" if user.notifications_enabled else "❌ выключены"
    await message.answer(
        f"🔔 <b>Уведомления о парах</b>\n\n"
        f"Статус: <b>{status}</b>\n\n"
        "Бот напоминает о начале каждой пары за <b>15 минут</b>.",
        parse_mode="HTML",
        reply_markup=notifications_keyboard(user.notifications_enabled),
    )


@router.callback_query(F.data == "notifications:toggle")
async def callback_toggle_notifications(
    callback: CallbackQuery, session: AsyncSession
) -> None:
    result = await session.execute(
        select(User).where(User.telegram_id == callback.from_user.id)
    )
    user = result.scalar_one_or_none()

    if user is None:
        await callback.answer("Пользователь не найден", show_alert=True)
        return

    user.notifications_enabled = not user.notifications_enabled
    await session.flush()

    status = "✅ включены" if user.notifications_enabled else "❌ выключены"
    action = "включены" if user.notifications_enabled else "выключены"
    logger.info(
        "Пользователь %s %s уведомления",
        callback.from_user.id, action
    )

    await callback.message.edit_text(
        f"🔔 <b>Уведомления о парах</b>\n\n"
        f"Статус: <b>{status}</b>\n\n"
        "Бот напоминает о начале каждой пары за <b>15 минут</b>.",
        parse_mode="HTML",
        reply_markup=notifications_keyboard(user.notifications_enabled),
    )
    await callback.answer(f"Уведомления {action}")
