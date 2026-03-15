"""
Главный файл запуска Telegram-бота расписания СибГИУ.
"""
import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand
from sqlalchemy.ext.asyncio import AsyncSession

from config import TELEGRAM_BOT_TOKEN, setup_logging
from database.connection import async_session_factory, init_db
from handlers import admin, nlp, notifications, schedule, start
from services.notification_service import NotificationService

logger = logging.getLogger(__name__)


async def set_bot_commands(bot: Bot) -> None:
    """Устанавливает список команд бота в Telegram."""
    commands = [
        BotCommand(command="start", description="Начало работы / смена группы"),
        BotCommand(command="today", description="Расписание на сегодня"),
        BotCommand(command="tomorrow", description="Расписание на завтра"),
        BotCommand(command="week", description="Расписание на неделю"),
        BotCommand(command="teacher", description="Поиск по преподавателю"),
        BotCommand(command="notifications", description="Управление уведомлениями"),
        BotCommand(command="groups", description="Список всех групп"),
        BotCommand(command="help", description="Справка"),
        BotCommand(command="admin", description="Режим администратора"),
    ]
    await bot.set_my_commands(commands)


async def session_middleware(handler, event, data):
    """Middleware для внедрения сессии БД в обработчики."""
    async with async_session_factory() as session:
        data["session"] = session
        try:
            result = await handler(event, data)
            await session.commit()
            return result
        except Exception:
            await session.rollback()
            raise


async def main() -> None:
    setup_logging()
    logger.info("Запуск бота расписания СибГИУ...")

    # Инициализируем БД
    await init_db()

    bot = Bot(
        token=TELEGRAM_BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    storage = MemoryStorage()
    dp = Dispatcher(storage=storage)

    # Регистрируем middleware
    dp.update.outer_middleware(session_middleware)

    # Подключаем роутеры (порядок важен: NLP должен идти последним)
    dp.include_router(start.router)
    dp.include_router(schedule.router)
    dp.include_router(notifications.router)
    dp.include_router(admin.router)
    dp.include_router(nlp.router)   # обязательно последним

    # Запускаем сервис уведомлений
    notification_service = NotificationService(bot)
    notification_service.start()

    # Устанавливаем команды
    await set_bot_commands(bot)

    logger.info("Бот успешно запущен и готов к работе")

    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        notification_service.stop()
        await bot.session.close()
        logger.info("Бот остановлен")


if __name__ == "__main__":
    asyncio.run(main())
