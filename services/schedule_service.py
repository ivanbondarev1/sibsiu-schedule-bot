"""
Сервис работы с расписанием занятий.
"""
import logging
from datetime import date, timedelta

from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from config import LESSON_TIMES, SEMESTER_START
from database.models import (
    Classroom, Group, ScheduleEntry, Subject, Teacher, WeekType,
)

logger = logging.getLogger(__name__)


def get_week_type(target_date: date) -> WeekType:
    """Определяет тип недели (чётная/нечётная) по дате."""
    from datetime import datetime
    semester_start = datetime.strptime(SEMESTER_START, "%Y-%m-%d").date()
    # Если до начала семестра — считаем как нечётную
    if target_date < semester_start:
        return WeekType.ODD
    delta_weeks = (target_date - semester_start).days // 7
    return WeekType.ODD if delta_weeks % 2 == 0 else WeekType.EVEN


def week_type_display(week_type: WeekType) -> str:
    return {"odd": "нечётная", "even": "чётная", "both": "каждую неделю"}[week_type.value]


async def get_group_by_name(session: AsyncSession, name: str) -> Group | None:
    """Ищет группу по точному названию."""
    result = await session.execute(
        select(Group).where(Group.name == name.upper())
    )
    return result.scalar_one_or_none()


async def get_all_groups(session: AsyncSession) -> list[Group]:
    """Возвращает все группы, отсортированные по названию."""
    result = await session.execute(select(Group).order_by(Group.name))
    return list(result.scalars().all())


async def get_schedule_for_day(
    session: AsyncSession,
    group_id: int,
    target_date: date,
) -> list[ScheduleEntry]:
    """
    Возвращает расписание группы на конкретную дату с учётом
    чётности недели, отсортированное по номеру пары.
    """
    day_of_week = target_date.weekday()  # 0=Пн, 6=Вс
    if day_of_week == 6:  # воскресенье — выходной
        return []

    week_type = get_week_type(target_date)

    result = await session.execute(
        select(ScheduleEntry)
        .options(
            selectinload(ScheduleEntry.subject),
            selectinload(ScheduleEntry.teacher),
            selectinload(ScheduleEntry.classroom),
        )
        .where(
            ScheduleEntry.group_id == group_id,
            ScheduleEntry.day_of_week == day_of_week,
            or_(
                ScheduleEntry.week_type == WeekType.BOTH,
                ScheduleEntry.week_type == week_type,
            ),
        )
        .order_by(ScheduleEntry.lesson_number)
    )
    return list(result.scalars().all())


async def get_schedule_for_week(
    session: AsyncSession,
    group_id: int,
    start_date: date,
) -> dict[date, list[ScheduleEntry]]:
    """
    Возвращает расписание группы на неделю (Пн–Сб).
    Ключ — конкретная дата.
    """
    result: dict[date, list[ScheduleEntry]] = {}
    for i in range(6):  # Пн=0 … Сб=5
        day = start_date + timedelta(days=i)
        entries = await get_schedule_for_day(session, group_id, day)
        result[day] = entries
    return result


async def get_current_week_monday(target_date: date) -> date:
    """Возвращает понедельник текущей недели."""
    return target_date - timedelta(days=target_date.weekday())


async def search_teacher(
    session: AsyncSession, last_name: str
) -> list[Teacher]:
    """Ищет преподавателей по фамилии (без учёта регистра)."""
    result = await session.execute(
        select(Teacher).where(
            Teacher.last_name.ilike(f"%{last_name}%")
        )
    )
    return list(result.scalars().all())


async def get_teacher_schedule(
    session: AsyncSession,
    teacher_id: int,
    target_date: date | None = None,
) -> list[ScheduleEntry]:
    """
    Возвращает все занятия преподавателя.
    Если указана дата — фильтрует по дню и чётности недели.
    """
    query = (
        select(ScheduleEntry)
        .options(
            selectinload(ScheduleEntry.subject),
            selectinload(ScheduleEntry.group),
            selectinload(ScheduleEntry.classroom),
        )
        .where(ScheduleEntry.teacher_id == teacher_id)
    )

    if target_date is not None:
        day_of_week = target_date.weekday()
        week_type = get_week_type(target_date)
        query = query.where(
            ScheduleEntry.day_of_week == day_of_week,
            or_(
                ScheduleEntry.week_type == WeekType.BOTH,
                ScheduleEntry.week_type == week_type,
            ),
        )

    query = query.order_by(
        ScheduleEntry.day_of_week, ScheduleEntry.lesson_number
    )
    result = await session.execute(query)
    return list(result.scalars().all())


async def get_teacher_full_schedule(
    session: AsyncSession,
    teacher_id: int,
) -> dict[int, list[ScheduleEntry]]:
    """
    Полное расписание преподавателя, сгруппированное по дням недели.
    """
    entries = await get_teacher_schedule(session, teacher_id)
    grouped: dict[int, list[ScheduleEntry]] = {}
    for entry in entries:
        grouped.setdefault(entry.day_of_week, []).append(entry)
    return grouped


# ── CRUD для администратора ───────────────────────────────

async def update_schedule_entry(
    session: AsyncSession,
    entry_id: int,
    **kwargs,
) -> ScheduleEntry | None:
    """Обновляет запись расписания по id."""
    result = await session.execute(
        select(ScheduleEntry).where(ScheduleEntry.id == entry_id)
    )
    entry = result.scalar_one_or_none()
    if entry is None:
        logger.warning("Запись расписания #%s не найдена", entry_id)
        return None

    for field, value in kwargs.items():
        if hasattr(entry, field):
            setattr(entry, field, value)
        else:
            logger.warning("Поле '%s' не существует в ScheduleEntry", field)

    await session.flush()
    logger.info("Запись расписания #%s обновлена: %s", entry_id, kwargs)
    return entry


async def delete_schedule_entry(
    session: AsyncSession, entry_id: int
) -> bool:
    """Удаляет запись расписания. Возвращает True при успехе."""
    result = await session.execute(
        select(ScheduleEntry).where(ScheduleEntry.id == entry_id)
    )
    entry = result.scalar_one_or_none()
    if entry is None:
        return False
    await session.delete(entry)
    await session.flush()
    logger.info("Запись расписания #%s удалена", entry_id)
    return True


async def create_schedule_entry(
    session: AsyncSession,
    group_id: int,
    subject_id: int,
    teacher_id: int | None,
    classroom_id: int | None,
    day_of_week: int,
    lesson_number: int,
    week_type: WeekType,
    lesson_type,
    notes: str | None = None,
) -> ScheduleEntry:
    """Создаёт новую запись расписания."""
    entry = ScheduleEntry(
        group_id=group_id,
        subject_id=subject_id,
        teacher_id=teacher_id,
        classroom_id=classroom_id,
        day_of_week=day_of_week,
        lesson_number=lesson_number,
        week_type=week_type,
        lesson_type=lesson_type,
        notes=notes,
    )
    session.add(entry)
    await session.flush()
    logger.info(
        "Создана запись расписания: группа #%s, день %s, пара %s",
        group_id, day_of_week, lesson_number,
    )
    return entry


async def get_or_create_subject(
    session: AsyncSession, name: str, short_name: str | None = None
) -> Subject:
    result = await session.execute(select(Subject).where(Subject.name == name))
    subject = result.scalar_one_or_none()
    if subject is None:
        subject = Subject(name=name, short_name=short_name)
        session.add(subject)
        await session.flush()
    return subject


async def get_or_create_teacher(
    session: AsyncSession,
    last_name: str,
    first_name: str,
    middle_name: str | None = None,
) -> Teacher:
    result = await session.execute(
        select(Teacher).where(
            Teacher.last_name == last_name,
            Teacher.first_name == first_name,
        )
    )
    teacher = result.scalar_one_or_none()
    if teacher is None:
        teacher = Teacher(
            last_name=last_name,
            first_name=first_name,
            middle_name=middle_name,
        )
        session.add(teacher)
        await session.flush()
    return teacher


async def get_or_create_classroom(
    session: AsyncSession, number: str, building: str
) -> Classroom:
    result = await session.execute(
        select(Classroom).where(
            Classroom.number == number,
            Classroom.building == building,
        )
    )
    classroom = result.scalar_one_or_none()
    if classroom is None:
        classroom = Classroom(number=number, building=building)
        session.add(classroom)
        await session.flush()
    return classroom
