"""
Импорт реального расписания СибГИУ из API sibsiu-calendar.ru.
Заменяет seed_data.py — использует живые данные вместо синтетических.

Запуск:
    python -m seed.import_from_api
"""
import asyncio
import logging
import re
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from config import setup_logging
from database.connection import async_session_factory, init_db
from database.models import Group, LessonType, ScheduleEntry, User, WeekType
from services.schedule_service import (
    create_schedule_entry,
    get_or_create_classroom,
    get_or_create_subject,
    get_or_create_teacher,
)
from services.sibsiu_api import fetch_all_groups, fetch_group_schedule

logger = logging.getLogger(__name__)

# ── Корпуса СибГИУ (длинные варианты первыми!) ────────────
_BUILDINGS = ["ГТ", "БТЛ", "Г", "М", "П"]

# ── Маппинг префикса группы → (институт, код) ─────────────
_INSTITUTE_MAP: dict[str, tuple[str, str]] = {
    # ИГДиГ — Институт горного дела и геосистем
    "ГД":   ("Институт горного дела и геосистем", "ИГДиГ"),
    "ГГ":   ("Институт горного дела и геосистем", "ИГДиГ"),
    "ГОР":  ("Институт горного дела и геосистем", "ИГДиГ"),
    "ГП":   ("Институт горного дела и геосистем", "ИГДиГ"),
    "ГЭ":   ("Институт горного дела и геосистем", "ИГДиГ"),
    "ЗАТП": ("Институт горного дела и геосистем", "ИГДиГ"),
    "ЗГД":  ("Институт горного дела и геосистем", "ИГДиГ"),
    "ЗГОР": ("Институт горного дела и геосистем", "ИГДиГ"),
    "ЗГП":  ("Институт горного дела и геосистем", "ИГДиГ"),
    "ЗГЭ":  ("Институт горного дела и геосистем", "ИГДиГ"),
    # АСИ — Архитектурно-строительный институт
    "С":    ("Архитектурно-строительный институт", "АСИ"),
    "СА":   ("Архитектурно-строительный институт", "АСИ"),
    "СУ":   ("Архитектурно-строительный институт", "АСИ"),
    "СТВ":  ("Архитектурно-строительный институт", "АСИ"),
    "АГ":   ("Архитектурно-строительный институт", "АСИ"),
    # ИМиИТ — Институт машиностроения и информационных технологий
    "ИС":   ("Институт машиностроения и информационных технологий", "ИМиИТ"),
    "ПМЦ":  ("Институт машиностроения и информационных технологий", "ИМиИТ"),
    "ПМФ":  ("Институт машиностроения и информационных технологий", "ИМиИТ"),
    "ИТЦ":  ("Институт машиностроения и информационных технологий", "ИМиИТ"),
    "ТМС":  ("Институт машиностроения и информационных технологий", "ИМиИТ"),
    "ТМ":   ("Институт машиностроения и информационных технологий", "ИМиИТ"),
    "ЦТ":   ("Институт машиностроения и информационных технологий", "ИМиИТ"),
    "ЗИС":  ("Институт машиностроения и информационных технологий", "ИМиИТ"),
    # ИЭиА — Институт энергетики и автоматики
    "ЭНМ":  ("Институт энергетики и автоматики", "ИЭиА"),
    "ЭНМС": ("Институт энергетики и автоматики", "ИЭиА"),
    "АТП":  ("Институт энергетики и автоматики", "ИЭиА"),
    "ЭМ":   ("Институт энергетики и автоматики", "ИЭиА"),
    "ЭЭ":   ("Институт энергетики и автоматики", "ИЭиА"),
    # ИМТиН — Институт металлургических технологий и науки
    "МЛ":   ("Институт металлургических технологий и науки", "ИМТиН"),
    "ХТ":   ("Институт металлургических технологий и науки", "ИМТиН"),
    "ФЖС":  ("Институт металлургических технологий и науки", "ИМТиН"),
    "МС":   ("Институт металлургических технологий и науки", "ИМТиН"),
    "МТ":   ("Институт металлургических технологий и науки", "ИМТиН"),
}

_YEAR_RE = re.compile(r"-(\d{2})\d*")
_CURRENT_YEAR = 2026


def _parse_group_meta(title: str) -> dict:
    """Извлекает курс из названия группы (напр. 'ИС-243')."""
    # Курс: текущий_год - (2000 + год_набора)
    m = _YEAR_RE.search(title)
    course = 1
    if m:
        enrollment_year = int(m.group(1))
        course = max(1, _CURRENT_YEAR - (2000 + enrollment_year))

    return {"institute": "СибГИУ", "institute_code": "СибГИУ", "course": course}


def _parse_classroom(audience: str) -> tuple[str, str] | None:
    """
    Парсит аудиторию: '542М' → ('542', 'М'), '343ГТ' → ('343', 'ГТ').
    Возвращает None если не удалось распознать.
    """
    audience = audience.strip()
    for building in _BUILDINGS:
        if audience.upper().endswith(building):
            number = audience[: -len(building)]
            if number:
                return number, building
    return None


def _parse_teacher(teacher_str: str) -> tuple[str, str, str | None] | None:
    """
    Парсит ФИО: 'Прохоров И.М.' → ('Прохоров', 'И', 'М').
    Возвращает None если строка пустая.
    """
    parts = teacher_str.strip().split()
    if not parts:
        return None
    last_name = parts[0]
    initials_str = parts[1] if len(parts) > 1 else ""
    init_parts = [p.rstrip(".") for p in initials_str.split(".") if p.rstrip(".")]
    first_name = init_parts[0] if init_parts else "?"
    middle_name = init_parts[1] if len(init_parts) > 1 else None
    return last_name, first_name, middle_name


def _slots_equal(a: dict, b: dict) -> bool:
    """Сравнивает два слота расписания (игнорирует лишние пробелы)."""
    def norm(slot: dict) -> tuple:
        return (
            slot.get("title", "").strip(),
            tuple(sorted(x.strip() for x in slot.get("audience", []))),
            tuple(sorted(x.strip() for x in slot.get("teachers", []))),
        )
    return norm(a) == norm(b)


async def _import_group(session: AsyncSession, slug: str, title: str) -> int:
    """
    Импортирует одну группу с расписанием.
    Возвращает количество созданных записей расписания.
    """
    data = await fetch_group_schedule(slug)
    if data is None or not data.get("schedule"):
        logger.debug("Нет расписания для %s", title)
        return 0

    meta = _parse_group_meta(title)

    # Создаём или обновляем группу
    result = await session.execute(select(Group).where(Group.name == title))
    group = result.scalar_one_or_none()
    if group is None:
        group = Group(
            name=title,
            slug=slug,
            institute=meta["institute"],
            institute_code=meta["institute_code"],
            course=meta["course"],
        )
        session.add(group)
        await session.flush()
    else:
        group.slug = slug
        group.institute = meta["institute"]
        group.institute_code = meta["institute_code"]
        group.course = meta["course"]
        await session.flush()

    schedule = data["schedule"]  # [day_idx][pair_idx][week_idx]
    count = 0

    for day_idx, day_slots in enumerate(schedule):
        for pair_idx, weeks in enumerate(day_slots):
            if len(weeks) < 2:
                continue

            even_slot = weeks[0]  # week_idx=0 → чётная неделя
            odd_slot = weeks[1]   # week_idx=1 → нечётная неделя

            even_title = even_slot.get("title", "").strip()
            odd_title = odd_slot.get("title", "").strip()

            # Полностью пустой слот — пропускаем
            if not even_title and not odd_title:
                continue

            # Одинаковые обе недели → WeekType.BOTH
            if _slots_equal(even_slot, odd_slot):
                slots_to_create = [(WeekType.BOTH, even_slot)]
            else:
                slots_to_create = []
                if even_title:
                    slots_to_create.append((WeekType.EVEN, even_slot))
                if odd_title:
                    slots_to_create.append((WeekType.ODD, odd_slot))

            for week_type, slot in slots_to_create:
                subject = await get_or_create_subject(
                    session, slot["title"].strip()
                )

                teacher = None
                if slot.get("teachers"):
                    parsed = _parse_teacher(slot["teachers"][0])
                    if parsed:
                        teacher = await get_or_create_teacher(session, *parsed)

                classroom = None
                if slot.get("audience"):
                    parsed_room = _parse_classroom(slot["audience"][0])
                    if parsed_room:
                        classroom = await get_or_create_classroom(
                            session, *parsed_room
                        )

                await create_schedule_entry(
                    session=session,
                    group_id=group.id,
                    subject_id=subject.id,
                    teacher_id=teacher.id if teacher else None,
                    classroom_id=classroom.id if classroom else None,
                    day_of_week=day_idx,
                    lesson_number=pair_idx + 1,
                    week_type=week_type,
                    lesson_type=LessonType.LECTURE,
                )
                count += 1

    return count


async def main() -> None:
    setup_logging()
    logger.info("=== Импорт расписания из api.sibsiu-calendar.ru ===")
    await init_db()

    groups = await fetch_all_groups()
    logger.info("Всего групп: %d", len(groups))

    # Очищаем старые данные одной транзакцией
    async with async_session_factory() as session:
        async with session.begin():
            await session.execute(delete(ScheduleEntry))
            # Обнуляем group_id у пользователей перед удалением групп
            await session.execute(update(User).values(group_id=None))
            await session.execute(delete(Group))
            logger.info("Старые данные очищены")

    total_entries = 0
    errors = 0

    for i, g in enumerate(groups):
        slug, title = g["slug"], g["title"]
        try:
            async with async_session_factory() as session:
                async with session.begin():
                    count = await _import_group(session, slug, title)
            total_entries += count
            if (i + 1) % 50 == 0:
                logger.info("Обработано %d/%d групп...", i + 1, len(groups))
        except Exception as exc:
            logger.error("Ошибка при импорте группы '%s': %s", title, exc)
            errors += 1

        # Небольшая пауза чтобы не перегружать API
        await asyncio.sleep(0.05)

    logger.info(
        "=== Импорт завершён: %d групп, %d записей расписания, %d ошибок ===",
        len(groups) - errors,
        total_entries,
        errors,
    )


if __name__ == "__main__":
    asyncio.run(main())
