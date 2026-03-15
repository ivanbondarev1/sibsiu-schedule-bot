"""
Форматирование расписания для вывода в Telegram.
"""
from datetime import date

from config import LESSON_TIMES, WEEKDAYS_RU
from database.models import LessonType, ScheduleEntry, WeekType
from services.schedule_service import get_week_type, week_type_display

LESSON_TYPE_ICON = {
    LessonType.LECTURE: "📖",
    LessonType.PRACTICE: "✏️",
    LessonType.LAB: "🔬",
    LessonType.SEMINAR: "💬",
}

LESSON_TYPE_RU = {
    LessonType.LECTURE: "лекция",
    LessonType.PRACTICE: "практика",
    LessonType.LAB: "лаборат.",
    LessonType.SEMINAR: "семинар",
}


def format_lesson_short(entry: ScheduleEntry) -> str:
    """Краткое описание одной пары (для уведомления)."""
    icon = LESSON_TYPE_ICON.get(entry.lesson_type, "📚")
    subject = entry.subject.name if entry.subject else "—"
    teacher = entry.teacher.short_name if entry.teacher else ""
    classroom = entry.classroom.display if entry.classroom else ""

    parts = [f"{icon} <b>{subject}</b>"]
    if teacher:
        parts.append(f"👨‍🏫 {teacher}")
    if classroom:
        parts.append(f"🏫 Ауд. {classroom}")
    return "\n".join(parts)


def format_single_day(
    entries: list[ScheduleEntry],
    target_date: date,
    group_name: str,
) -> str:
    """Форматирует расписание на один день."""
    day_name = WEEKDAYS_RU[target_date.weekday()]
    date_str = target_date.strftime("%d.%m.%Y")
    week_t = week_type_display(get_week_type(target_date))
    header = f"📅 <b>{group_name} | {day_name}, {date_str}</b>\n<i>Неделя: {week_t}</i>\n"

    if not entries:
        return header + "\n😴 Занятий нет — выходной или свободный день!"

    lines = [header]
    for entry in entries:
        start, end = LESSON_TIMES[entry.lesson_number]
        icon = LESSON_TYPE_ICON.get(entry.lesson_type, "📚")
        lesson_ru = LESSON_TYPE_RU.get(entry.lesson_type, "")
        subject = entry.subject.name if entry.subject else "—"
        teacher = entry.teacher.short_name if entry.teacher else "—"
        classroom = entry.classroom.display if entry.classroom else "—"

        week_mark = ""
        if entry.week_type == WeekType.ODD:
            week_mark = " <i>(нечётная)</i>"
        elif entry.week_type == WeekType.EVEN:
            week_mark = " <i>(чётная)</i>"

        lines.append(
            f"\n{icon} <b>Пара {entry.lesson_number}</b> | {start}–{end}{week_mark}\n"
            f"   📚 {subject} <i>({lesson_ru})</i>\n"
            f"   👨‍🏫 {teacher}\n"
            f"   🏫 Ауд. {classroom}"
        )
        if entry.notes:
            lines.append(f"   📝 {entry.notes}")

    return "\n".join(lines)


def format_week(
    week_schedule: dict[date, list[ScheduleEntry]],
    group_name: str,
) -> str:
    """Форматирует расписание на неделю."""
    if not week_schedule:
        return "❌ Расписание не найдено."

    first_day = min(week_schedule.keys())
    last_day = max(week_schedule.keys())
    header = (
        f"📆 <b>Расписание {group_name}</b>\n"
        f"<i>{first_day.strftime('%d.%m')} — {last_day.strftime('%d.%m.%Y')}</i>\n"
    )

    blocks = [header]
    for day_date, entries in sorted(week_schedule.items()):
        day_name = WEEKDAYS_RU[day_date.weekday()]
        date_str = day_date.strftime("%d.%m")

        if not entries:
            blocks.append(f"\n📅 <b>{day_name} {date_str}</b> — выходной")
            continue

        blocks.append(f"\n📅 <b>{day_name} {date_str}</b>")
        for entry in entries:
            start, _ = LESSON_TIMES[entry.lesson_number]
            icon = LESSON_TYPE_ICON.get(entry.lesson_type, "📚")
            subject = entry.subject.name if entry.subject else "—"
            teacher = entry.teacher.short_name if entry.teacher else "—"
            classroom = entry.classroom.display if entry.classroom else "—"

            week_mark = ""
            if entry.week_type == WeekType.ODD:
                week_mark = "н "
            elif entry.week_type == WeekType.EVEN:
                week_mark = "ч "

            blocks.append(
                f"  {icon} {week_mark}{entry.lesson_number}. {start} | "
                f"{subject} | {teacher} | {classroom}"
            )

    return "\n".join(blocks)


def format_teacher_schedule(
    week_schedule: dict[int, list[ScheduleEntry]],
    teacher_name: str,
) -> str:
    """Форматирует полное расписание преподавателя по дням недели."""
    if not week_schedule:
        return f"❌ Занятия преподавателя <b>{teacher_name}</b> не найдены в расписании."

    header = f"👨‍🏫 <b>Расписание преподавателя</b>\n{teacher_name}\n"
    blocks = [header]

    for day_of_week in sorted(week_schedule.keys()):
        entries = week_schedule[day_of_week]
        day_name = WEEKDAYS_RU[day_of_week]
        blocks.append(f"\n📅 <b>{day_name}</b>")

        for entry in entries:
            start, _ = LESSON_TIMES[entry.lesson_number]
            icon = LESSON_TYPE_ICON.get(entry.lesson_type, "📚")
            subject = entry.subject.name if entry.subject else "—"
            group = entry.group.name if entry.group else "—"
            classroom = entry.classroom.display if entry.classroom else "—"

            week_mark = ""
            if entry.week_type == WeekType.ODD:
                week_mark = "[нечёт] "
            elif entry.week_type == WeekType.EVEN:
                week_mark = "[чёт] "

            blocks.append(
                f"  {icon} {week_mark}{entry.lesson_number}. {start} | "
                f"{subject} | гр. {group} | {classroom}"
            )

    return "\n".join(blocks)
