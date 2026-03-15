"""
Сервис уведомлений — напоминает студентам о парах за 15 минут.
"""
import logging
from datetime import date, datetime, timedelta

import pytz
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from config import LESSON_TIMES, TIMEZONE, WEEKDAYS_RU
from database.connection import async_session_factory
from database.models import ScheduleEntry, User, WeekType
from services.schedule_service import get_week_type
from utils.formatters import format_lesson_short

logger = logging.getLogger(__name__)

tz = pytz.timezone(TIMEZONE)


class NotificationService:
    def __init__(self, bot):
        self.bot = bot
        self.scheduler = AsyncIOScheduler(timezone=tz)

    def start(self) -> None:
        """Запускает планировщик уведомлений."""
        # Проверяем уведомления каждую минуту
        self.scheduler.add_job(
            self._check_and_send_notifications,
            CronTrigger(minute="*", timezone=tz),
            id="check_notifications",
            replace_existing=True,
        )
        self.scheduler.start()
        logger.info("Планировщик уведомлений запущен")

    def stop(self) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown()
            logger.info("Планировщик уведомлений остановлен")

    async def _check_and_send_notifications(self) -> None:
        """
        Каждую минуту проверяет: нет ли пар, начинающихся через 15 минут.
        Если есть — отправляет уведомление студентам с включёнными нотификациями.
        """
        now = datetime.now(tz)
        target_time = (now + timedelta(minutes=15)).strftime("%H:%M")
        today = now.date()
        day_of_week = today.weekday()

        if day_of_week == 6:  # воскресенье
            return

        week_type = get_week_type(today)

        async with async_session_factory() as session:
            try:
                # Ищем пары, которые начинаются через ~15 минут
                matching_lesson_numbers = [
                    num for num, (start, _) in LESSON_TIMES.items()
                    if start == target_time
                ]
                if not matching_lesson_numbers:
                    return

                for lesson_number in matching_lesson_numbers:
                    await self._send_for_lesson(
                        session, day_of_week, lesson_number, week_type, today
                    )
            except Exception as e:
                logger.error("Ошибка при проверке уведомлений: %s", e)

    async def _send_for_lesson(
        self,
        session,
        day_of_week: int,
        lesson_number: int,
        week_type: WeekType,
        today: date,
    ) -> None:
        # Находим пользователей с уведомлениями и их группы
        users_result = await session.execute(
            select(User)
            .options(selectinload(User.group))
            .where(
                User.notifications_enabled == True,
                User.group_id.is_not(None),
            )
        )
        users = list(users_result.scalars().all())
        if not users:
            return

        # Для каждого пользователя ищем его пары
        for user in users:
            entries_result = await session.execute(
                select(ScheduleEntry)
                .options(
                    selectinload(ScheduleEntry.subject),
                    selectinload(ScheduleEntry.teacher),
                    selectinload(ScheduleEntry.classroom),
                )
                .where(
                    ScheduleEntry.group_id == user.group_id,
                    ScheduleEntry.day_of_week == day_of_week,
                    ScheduleEntry.lesson_number == lesson_number,
                    ScheduleEntry.week_type.in_([WeekType.BOTH, week_type]),
                )
            )
            entries = list(entries_result.scalars().all())
            if not entries:
                continue

            start_time, _ = LESSON_TIMES[lesson_number]
            for entry in entries:
                text = (
                    f"🔔 <b>Через 15 минут пара!</b>\n\n"
                    f"⏰ {start_time} — пара №{lesson_number}\n"
                    f"{format_lesson_short(entry)}"
                )
                try:
                    await self.bot.send_message(
                        chat_id=user.telegram_id,
                        text=text,
                        parse_mode="HTML",
                    )
                    logger.info(
                        "Уведомление отправлено пользователю %s о паре %s",
                        user.telegram_id, lesson_number,
                    )
                except Exception as e:
                    logger.warning(
                        "Не удалось отправить уведомление пользователю %s: %s",
                        user.telegram_id, e,
                    )
