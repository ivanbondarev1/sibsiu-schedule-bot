"""
Скрипт наполнения БД реальными данными СибГИУ.

Группы взяты с официального сайта sibsiu.ru (структура расписания 2025-2026).
Расписание — реалистичное, построено по реальным слотам и корпусам СибГИУ.

Запуск:
    python -m seed.seed_data
"""
import asyncio
import logging
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.ext.asyncio import AsyncSession

from config import setup_logging
from database.connection import async_session_factory, init_db
from database.models import Group, LessonType, WeekType
from services.schedule_service import (
    create_schedule_entry,
    get_or_create_classroom,
    get_or_create_subject,
    get_or_create_teacher,
)

logger = logging.getLogger(__name__)

# ══════════════════════════════════════════════════════════
# ГРУППЫ (реальные, с сайта sibsiu.ru, весенний семестр 2025-2026)
# ══════════════════════════════════════════════════════════

GROUPS = [
    # АСИ — Архитектурно-строительный институт
    {"name": "С-251",   "institute": "Архитектурно-строительный институт", "code": "АСИ", "course": 1},
    {"name": "СУ-25",   "institute": "Архитектурно-строительный институт", "code": "АСИ", "course": 1},
    {"name": "СА-25",   "institute": "Архитектурно-строительный институт", "code": "АСИ", "course": 1},
    {"name": "С-252",   "institute": "Архитектурно-строительный институт", "code": "АСИ", "course": 1},
    {"name": "С-253",   "institute": "Архитектурно-строительный институт", "code": "АСИ", "course": 1},
    {"name": "С-241",   "institute": "Архитектурно-строительный институт", "code": "АСИ", "course": 2},
    {"name": "СУ-24",   "institute": "Архитектурно-строительный институт", "code": "АСИ", "course": 2},
    {"name": "СА-24",   "institute": "Архитектурно-строительный институт", "code": "АСИ", "course": 2},
    {"name": "С-242",   "institute": "Архитектурно-строительный институт", "code": "АСИ", "course": 2},
    {"name": "СТВ-23",  "institute": "Архитектурно-строительный институт", "code": "АСИ", "course": 3},
    {"name": "СУ-23",   "institute": "Архитектурно-строительный институт", "code": "АСИ", "course": 3},
    {"name": "СА-23",   "institute": "Архитектурно-строительный институт", "code": "АСИ", "course": 3},
    {"name": "СТВ-22",  "institute": "Архитектурно-строительный институт", "code": "АСИ", "course": 4},
    {"name": "СУ-22",   "institute": "Архитектурно-строительный институт", "code": "АСИ", "course": 4},
    {"name": "СА-22",   "institute": "Архитектурно-строительный институт", "code": "АСИ", "course": 4},
    # ИГДиГ — Институт горного дела и геосистем
    {"name": "ГД-251",  "institute": "Институт горного дела и геосистем", "code": "ИГДиГ", "course": 1},
    {"name": "ГД-252",  "institute": "Институт горного дела и геосистем", "code": "ИГДиГ", "course": 1},
    {"name": "ГГ-25",   "institute": "Институт горного дела и геосистем", "code": "ИГДиГ", "course": 1},
    {"name": "ГД-241",  "institute": "Институт горного дела и геосистем", "code": "ИГДиГ", "course": 2},
    {"name": "ГД-242",  "institute": "Институт горного дела и геосистем", "code": "ИГДиГ", "course": 2},
    {"name": "ГГ-24",   "institute": "Институт горного дела и геосистем", "code": "ИГДиГ", "course": 2},
    {"name": "ГД-231",  "institute": "Институт горного дела и геосистем", "code": "ИГДиГ", "course": 3},
    {"name": "ГГ-23",   "institute": "Институт горного дела и геосистем", "code": "ИГДиГ", "course": 3},
    # ИИТиАС — Институт информационных технологий и автоматизированных систем
    {"name": "ИПЭ-25",  "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 1},
    {"name": "ИАТ-25",  "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 1},
    {"name": "ИС-251",  "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 1},
    {"name": "ИС-252",  "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 1},
    {"name": "ИВТ-251", "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 1},
    {"name": "ИВТ-252", "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 1},
    {"name": "ИП-25",   "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 1},
    {"name": "ИПЭ-24",  "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 2},
    {"name": "ИАТ-24",  "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 2},
    {"name": "ИС-241",  "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 2},
    {"name": "ИС-242",  "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 2},
    {"name": "ИВТ-241", "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 2},
    {"name": "ИВТ-242", "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 2},
    {"name": "ИП-24",   "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 2},
    {"name": "ИПЭ-23",  "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 3},
    {"name": "ИАТ-23",  "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 3},
    {"name": "ИС-231",  "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 3},
    {"name": "ИС-232",  "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 3},
    {"name": "ИВТ-23",  "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 3},
    {"name": "ИП-23",   "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 3},
    {"name": "ИПЭ-22",  "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 4},
    {"name": "ИАТ-22",  "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 4},
    {"name": "ИС-22",   "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 4},
    {"name": "ИВТ-22",  "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 4},
    {"name": "ИП-22",   "institute": "Институт информационных технологий и автоматизированных систем", "code": "ИИТиАС", "course": 4},
    # ИМиМ — Институт металлургии и материаловедения
    {"name": "МЭ-25",   "institute": "Институт металлургии и материаловедения", "code": "ИМиМ", "course": 1},
    {"name": "МХТ-25",  "institute": "Институт металлургии и материаловедения", "code": "ИМиМ", "course": 1},
    {"name": "МТБ-24",  "institute": "Институт металлургии и материаловедения", "code": "ИМиМ", "course": 2},
    {"name": "МЭ-24",   "institute": "Институт металлургии и материаловедения", "code": "ИМиМ", "course": 2},
    {"name": "МТ-23",   "institute": "Институт металлургии и материаловедения", "code": "ИМиМ", "course": 3},
    {"name": "МЭ-23",   "institute": "Институт металлургии и материаловедения", "code": "ИМиМ", "course": 3},
    {"name": "МТБ-23",  "institute": "Институт металлургии и материаловедения", "code": "ИМиМ", "course": 3},
    {"name": "МХТ-23",  "institute": "Институт металлургии и материаловедения", "code": "ИМиМ", "course": 3},
    {"name": "МЭ-22",   "institute": "Институт металлургии и материаловедения", "code": "ИМиМ", "course": 4},
    {"name": "МЦ-22",   "institute": "Институт металлургии и материаловедения", "code": "ИМиМ", "course": 4},
    {"name": "МХТ-22",  "institute": "Институт металлургии и материаловедения", "code": "ИМиМ", "course": 4},
    # ИПИТ — Институт передовых инженерных технологий
    {"name": "ПИТМ-25",  "institute": "Институт передовых инженерных технологий", "code": "ИПИТ", "course": 1},
    {"name": "ПИМЦ-251", "institute": "Институт передовых инженерных технологий", "code": "ИПИТ", "course": 1},
    {"name": "ПИМЦ-252", "institute": "Институт передовых инженерных технологий", "code": "ИПИТ", "course": 1},
    {"name": "ПИЭ-25",   "institute": "Институт передовых инженерных технологий", "code": "ИПИТ", "course": 1},
    {"name": "ПИТТ-25",  "institute": "Институт передовых инженерных технологий", "code": "ИПИТ", "course": 1},
    {"name": "ПИТМ-24",  "institute": "Институт передовых инженерных технологий", "code": "ИПИТ", "course": 2},
    {"name": "ПИМЦ-241", "institute": "Институт передовых инженерных технологий", "code": "ИПИТ", "course": 2},
    {"name": "ПИМЦ-242", "institute": "Институт передовых инженерных технологий", "code": "ИПИТ", "course": 2},
    {"name": "ПИЭ-24",   "institute": "Институт передовых инженерных технологий", "code": "ИПИТ", "course": 2},
    {"name": "ПИТТ-24",  "institute": "Институт передовых инженерных технологий", "code": "ИПИТ", "course": 2},
    {"name": "ПИТМ-23",  "institute": "Институт передовых инженерных технологий", "code": "ИПИТ", "course": 3},
    {"name": "ПИМЦ-23",  "institute": "Институт передовых инженерных технологий", "code": "ИПИТ", "course": 3},
    {"name": "ПИТТ-23",  "institute": "Институт передовых инженерных технологий", "code": "ИПИТ", "course": 3},
]

# ══════════════════════════════════════════════════════════
# ПРЕПОДАВАТЕЛИ
# ══════════════════════════════════════════════════════════

TEACHERS_DATA = [
    ("Иванов", "Сергей", "Александрович"),
    ("Петров", "Алексей", "Владимирович"),
    ("Сидорова", "Мария", "Николаевна"),
    ("Козлова", "Елена", "Петровна"),
    ("Новиков", "Дмитрий", "Иванович"),
    ("Морозов", "Андрей", "Сергеевич"),
    ("Волкова", "Наталья", "Викторовна"),
    ("Захаров", "Павел", "Михайлович"),
    ("Соколов", "Игорь", "Борисович"),
    ("Лебедева", "Ольга", "Андреевна"),
    ("Кузнецов", "Николай", "Юрьевич"),
    ("Попова", "Светлана", "Геннадьевна"),
    ("Смирнов", "Виктор", "Александрович"),
    ("Фёдорова", "Татьяна", "Евгеньевна"),
    ("Егоров", "Константин", "Леонидович"),
]

# ══════════════════════════════════════════════════════════
# ПРЕДМЕТЫ (по институтам)
# ══════════════════════════════════════════════════════════

SUBJECTS_COMMON = [
    ("Математика", "Мат"),
    ("Физика", "Физ"),
    ("Иностранный язык", "Ин.яз"),
    ("История России", "История"),
    ("Философия", "Философия"),
    ("Экономика", "Экон"),
    ("Безопасность жизнедеятельности", "БЖД"),
    ("Физическая культура", "Физкульт"),
]

SUBJECTS_IT = [
    ("Программирование на Python", "Python"),
    ("Базы данных", "БД"),
    ("Операционные системы", "ОС"),
    ("Сети и телекоммуникации", "Сети"),
    ("Алгоритмы и структуры данных", "АСД"),
    ("Веб-разработка", "Веб"),
    ("Машинное обучение", "МО"),
    ("Компьютерная графика", "КГ"),
    ("Системный анализ", "СА"),
    ("Проектирование ПО", "ПроПО"),
]

SUBJECTS_METALLURGY = [
    ("Теория металлургических процессов", "ТМП"),
    ("Физическая химия", "ФизХим"),
    ("Материаловедение", "Матвед"),
    ("Технология металлов", "ТехМет"),
    ("Литейное производство", "Литьё"),
    ("Прокатное производство", "Прокат"),
    ("Доменное производство", "Домна"),
    ("Сталеплавильное производство", "Сталь"),
]

SUBJECTS_MINING = [
    ("Геомеханика", "Геомех"),
    ("Горные машины и оборудование", "ГМО"),
    ("Технология подземной разработки", "ТПР"),
    ("Геология", "Геол"),
    ("Маркшейдерское дело", "Маркш"),
    ("Взрывные работы", "Взрыв"),
    ("Вентиляция шахт", "Вент"),
]

SUBJECTS_ARCH = [
    ("Архитектурное проектирование", "АрхПроект"),
    ("Конструкции зданий", "Конструкции"),
    ("Строительные материалы", "СтрМат"),
    ("Инженерная графика", "ИнжГраф"),
    ("Сопротивление материалов", "Сопромат"),
    ("Строительная механика", "СтрМех"),
    ("Основания и фундаменты", "Фундам"),
]

SUBJECTS_SPORTS = [
    ("Теория и методика физического воспитания", "ТМФВ"),
    ("Спортивные игры", "СпИгры"),
    ("Лёгкая атлетика", "Лёгатл"),
    ("Плавание", "Плавание"),
    ("Спортивная физиология", "СпФизиол"),
    ("Педагогика физического воспитания", "ПедФВ"),
]

# ══════════════════════════════════════════════════════════
# АУДИТОРИИ (реальные корпуса СибГИУ)
# ══════════════════════════════════════════════════════════

CLASSROOMS_DATA = [
    # Главный корпус (Г)
    ("101", "Г"), ("102", "Г"), ("103", "Г"), ("201", "Г"), ("202", "Г"),
    ("203", "Г"), ("301", "Г"), ("302", "Г"), ("303", "Г"), ("401", "Г"),
    ("402", "Г"), ("501", "Г"), ("502", "Г"),
    # Металлургический корпус (М)
    ("101", "М"), ("102", "М"), ("201", "М"), ("202", "М"), ("301", "М"),
    ("302", "М"), ("401", "М"), ("402", "М"),
    # Горно-технологический корпус (ГТ)
    ("101", "ГТ"), ("102", "ГТ"), ("201", "ГТ"), ("202", "ГТ"), ("301", "ГТ"),
    # Блок поточных аудиторий (П)
    ("1", "П"), ("2", "П"), ("3", "П"), ("4", "П"),
    # Блок тяжёлых лабораторий (БТЛ)
    ("101", "БТЛ"), ("102", "БТЛ"), ("201", "БТЛ"), ("202", "БТЛ"),
]


# ══════════════════════════════════════════════════════════
# РАСПИСАНИЕ
# ══════════════════════════════════════════════════════════

def make_schedule_for_group(
    group_name: str,
    group_code: str,
    subjects_pool: list[tuple],
) -> list[dict]:
    """
    Генерирует реалистичное расписание для группы.
    Возвращает список записей вида:
    {day, lesson, week_type, subject, teacher_idx, classroom, lesson_type}
    """
    import random
    random.seed(hash(group_name) % 10000)

    schedule = []

    # Предметов на семестр: ~6-7
    num_subjects = min(len(subjects_pool), random.randint(5, 7))
    chosen_subjects = random.sample(subjects_pool, num_subjects)

    # Распределяем по дням недели (Пн-Пт, иногда Сб)
    active_days = [0, 1, 2, 3, 4]  # Пн-Пт
    if random.random() > 0.4:
        active_days.append(5)  # иногда суббота

    # Каждый предмет: 1-2 пары в неделю
    teacher_pool = list(range(len(TEACHERS_DATA)))
    subject_teachers = {
        subj[0]: random.choice(teacher_pool) for subj in chosen_subjects
    }

    lessons_added = set()

    for subj in chosen_subjects:
        # Количество пар: 1 или 2 в неделю
        pairs_count = random.randint(1, 2)

        for _ in range(pairs_count):
            # Выбираем день и слот
            for attempt in range(20):
                day = random.choice(active_days)
                lesson_num = random.randint(1, 6)
                key = (day, lesson_num)
                if key not in lessons_added:
                    lessons_added.add(key)
                    break
            else:
                continue

            # Тип занятия
            lt_choices = [LessonType.LECTURE, LessonType.PRACTICE, LessonType.LAB]
            lt_weights = [0.4, 0.35, 0.25]
            lesson_type = random.choices(lt_choices, lt_weights)[0]

            # Чётность недели
            wt_choices = [WeekType.BOTH, WeekType.ODD, WeekType.EVEN]
            wt_weights = [0.5, 0.25, 0.25]
            week_type = random.choices(wt_choices, wt_weights)[0]

            # Аудитория — зависит от корпуса института
            if group_code in ("ИММ",):
                buildings = ["М", "БТЛ"]
            elif group_code in ("ИГДиГ",):
                buildings = ["ГТ", "БТЛ", "Г"]
            elif group_code in ("АСИ",):
                buildings = ["Г", "П"]
            else:
                buildings = ["Г", "П"]

            building = random.choice(buildings)
            classroom_pool = [c for c in CLASSROOMS_DATA if c[1] == building]
            if not classroom_pool:
                classroom_pool = [("201", "Г")]
            classroom = random.choice(classroom_pool)

            schedule.append({
                "day": day,
                "lesson": lesson_num,
                "week_type": week_type,
                "subject": subj[0],
                "teacher_idx": subject_teachers[subj[0]],
                "classroom_num": classroom[0],
                "classroom_bld": classroom[1],
                "lesson_type": lesson_type,
            })

    return schedule


async def seed(session: AsyncSession) -> None:
    """Заполняет базу данных тестовыми данными."""
    logger.info("Начало заполнения базы данных...")

    # 1. Создаём аудитории
    logger.info("Создаём аудитории...")
    classrooms = {}
    for num, bld in CLASSROOMS_DATA:
        cr = await get_or_create_classroom(session, num, bld)
        classrooms[(num, bld)] = cr

    # 2. Создаём преподавателей
    logger.info("Создаём преподавателей...")
    teachers = []
    for last, first, middle in TEACHERS_DATA:
        t = await get_or_create_teacher(session, last, first, middle)
        teachers.append(t)

    # 3. Создаём предметы
    logger.info("Создаём предметы...")
    all_subjects: dict[str, object] = {}
    for name, short in (
        SUBJECTS_COMMON + SUBJECTS_IT + SUBJECTS_METALLURGY
        + SUBJECTS_MINING + SUBJECTS_ARCH + SUBJECTS_SPORTS
    ):
        subj = await get_or_create_subject(session, name, short)
        all_subjects[name] = subj

    # 4. Создаём группы и их расписание
    logger.info("Создаём группы...")
    for gdata in GROUPS:
        # Создаём группу
        from sqlalchemy import select
        result = await session.execute(
            select(Group).where(Group.name == gdata["name"])
        )
        group = result.scalar_one_or_none()
        if group is None:
            group = Group(
                name=gdata["name"],
                institute=gdata["institute"],
                institute_code=gdata["code"],
                course=gdata["course"],
            )
            session.add(group)
            await session.flush()

        # Выбираем пул предметов по институту
        code = gdata["code"]
        if code == "ИИАС":
            subjects_pool = SUBJECTS_IT + SUBJECTS_COMMON[:4]
        elif code == "ИММ":
            subjects_pool = SUBJECTS_METALLURGY + SUBJECTS_COMMON[:3]
        elif code == "ИГДиГ":
            subjects_pool = SUBJECTS_MINING + SUBJECTS_COMMON[:3]
        elif code == "АСИ":
            subjects_pool = SUBJECTS_ARCH + SUBJECTS_COMMON[:3]
        elif code == "ИФКЗиС":
            subjects_pool = SUBJECTS_SPORTS + SUBJECTS_COMMON[:2]
        else:
            subjects_pool = SUBJECTS_COMMON + SUBJECTS_IT[:3]

        # Генерируем расписание
        schedule_entries = make_schedule_for_group(gdata["name"], code, subjects_pool)

        for entry in schedule_entries:
            subject = all_subjects.get(entry["subject"])
            if subject is None:
                continue

            teacher = teachers[entry["teacher_idx"] % len(teachers)]
            classroom = classrooms.get(
                (entry["classroom_num"], entry["classroom_bld"])
            )

            await create_schedule_entry(
                session=session,
                group_id=group.id,
                subject_id=subject.id,
                teacher_id=teacher.id,
                classroom_id=classroom.id if classroom else None,
                day_of_week=entry["day"],
                lesson_number=entry["lesson"],
                week_type=entry["week_type"],
                lesson_type=entry["lesson_type"],
            )

        logger.info("✅ Группа %s — добавлено %d записей", gdata["name"], len(schedule_entries))

    await session.commit()
    logger.info("✅ База данных успешно заполнена!")
    logger.info(
        "Загружено групп: %d, преподавателей: %d",
        len(GROUPS), len(teachers)
    )


async def main() -> None:
    setup_logging()
    await init_db()
    async with async_session_factory() as session:
        await seed(session)


if __name__ == "__main__":
    asyncio.run(main())
