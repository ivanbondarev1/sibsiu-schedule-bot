"""
Анализ текста по ключевым словам — без внешних API.
"""
import re
from datetime import date

DAYS_KEYWORDS = {
    0: ["понедельник", "пн", "monday"],
    1: ["вторник", "вт", "tuesday"],
    2: ["среда", "среду", "ср", "wednesday"],
    3: ["четверг", "чт", "thursday"],
    4: ["пятница", "пятницу", "пт", "friday"],
    5: ["суббота", "субботу", "сб", "saturday"],
}


def parse_user_intent_local(text: str, today: date) -> dict:
    t = text.lower().strip()

    # Уведомления
    if any(w in t for w in ["уведомлен", "оповещен", "напоминан"]):
        if any(w in t for w in ["выкл", "отключ", "стоп", "не надо", "убери"]):
            return {"intent": "notifications_off"}
        if any(w in t for w in ["вкл", "включ", "хочу", "давай", "поставь"]):
            return {"intent": "notifications_on"}
        return {"intent": "toggle_notifications"}

    # Смена группы
    if any(w in t for w in ["группу", "сменить группу", "моя группа", "поменять группу"]):
        return {"intent": "set_group"}

    # Помощь
    if any(w in t for w in ["помог", "помощь", "help", "как пользоваться", "что умеешь"]):
        return {"intent": "help"}

    # Поиск преподавателя
    teacher_match = re.search(
        r"(?:преподаватель|расписание|занятия|пары)\s+([А-ЯЁа-яё]{3,})", t
    )
    if not teacher_match:
        teacher_match = re.search(r"(?:у\s+)?([А-ЯЁ][а-яё]{2,})\s*(?:ведёт|ведет|преподаёт|преподает)", text)
    if teacher_match:
        return {"intent": "teacher_search", "teacher_name": teacher_match.group(1).capitalize()}

    # Неделя
    if any(w in t for w in ["неделя", "неделю", "всю неделю", "на неделе", "week"]):
        return {"intent": "schedule_week"}

    # Завтра
    if any(w in t for w in ["завтра", "tomorrow"]):
        return {"intent": "schedule_tomorrow"}

    # Сегодня
    if any(w in t for w in ["сегодня", "сейчас", "today", "сегодняшн"]):
        return {"intent": "schedule_today"}

    # Конкретный день
    for day_num, keywords in DAYS_KEYWORDS.items():
        if any(kw in t for kw in keywords):
            return {"intent": "schedule_day", "day": day_num}

    # Общие слова про расписание без уточнения дня → сегодня
    if any(w in t for w in ["расписание", "пары", "занятия", "пара", "что у нас"]):
        return {"intent": "schedule_today"}

    return {"intent": "unknown"}
