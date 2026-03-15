"""
Модели базы данных СибГИУ-бот.
"""
from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import (
    BigInteger, Boolean, DateTime, Enum, ForeignKey,
    Integer, String, Text, UniqueConstraint, func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


# ── Перечисления ──────────────────────────────────────────

class WeekType(str, enum.Enum):
    ODD = "odd"        # нечётная
    EVEN = "even"      # чётная
    BOTH = "both"      # каждую неделю


class LessonType(str, enum.Enum):
    LECTURE = "lecture"    # лекция
    PRACTICE = "practice"  # практика
    LAB = "lab"            # лабораторная
    SEMINAR = "seminar"    # семинар


class DayOfWeek(int, enum.Enum):
    MONDAY = 0
    TUESDAY = 1
    WEDNESDAY = 2
    THURSDAY = 3
    FRIDAY = 4
    SATURDAY = 5


# ── Таблицы ───────────────────────────────────────────────

class Group(Base):
    """Учебная группа."""
    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    slug: Mapped[str | None] = mapped_column(String(50), nullable=True, unique=True)
    institute: Mapped[str] = mapped_column(String(100), nullable=False)
    institute_code: Mapped[str] = mapped_column(String(20), nullable=False)
    course: Mapped[int] = mapped_column(Integer, nullable=False)

    schedule_entries: Mapped[list[ScheduleEntry]] = relationship(
        back_populates="group", cascade="all, delete-orphan"
    )
    users: Mapped[list[User]] = relationship(back_populates="group")

    def __repr__(self) -> str:
        return f"<Group {self.name}>"


class Teacher(Base):
    """Преподаватель."""
    __tablename__ = "teachers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_name: Mapped[str] = mapped_column(String(50), nullable=False)
    first_name: Mapped[str] = mapped_column(String(50), nullable=False)
    middle_name: Mapped[str | None] = mapped_column(String(50), nullable=True)

    schedule_entries: Mapped[list[ScheduleEntry]] = relationship(
        back_populates="teacher"
    )

    @property
    def full_name(self) -> str:
        parts = [self.last_name, self.first_name]
        if self.middle_name:
            parts.append(self.middle_name)
        return " ".join(parts)

    @property
    def short_name(self) -> str:
        """Иванов И.И."""
        result = self.last_name
        if self.first_name:
            result += f" {self.first_name[0]}."
        if self.middle_name:
            result += f"{self.middle_name[0]}."
        return result

    def __repr__(self) -> str:
        return f"<Teacher {self.short_name}>"


class Subject(Base):
    """Учебная дисциплина."""
    __tablename__ = "subjects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    short_name: Mapped[str | None] = mapped_column(String(50), nullable=True)

    schedule_entries: Mapped[list[ScheduleEntry]] = relationship(
        back_populates="subject"
    )

    def __repr__(self) -> str:
        return f"<Subject {self.name}>"


class Classroom(Base):
    """Аудитория."""
    __tablename__ = "classrooms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    number: Mapped[str] = mapped_column(String(20), nullable=False)
    building: Mapped[str] = mapped_column(String(10), nullable=False)  # Г, М, ГТ, П, БТЛ

    schedule_entries: Mapped[list[ScheduleEntry]] = relationship(
        back_populates="classroom"
    )

    @property
    def display(self) -> str:
        return f"{self.number}{self.building}"

    def __repr__(self) -> str:
        return f"<Classroom {self.display}>"


class ScheduleEntry(Base):
    """Запись расписания занятий."""
    __tablename__ = "schedule_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id"), nullable=False)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"), nullable=False)
    teacher_id: Mapped[int | None] = mapped_column(
        ForeignKey("teachers.id"), nullable=True
    )
    classroom_id: Mapped[int | None] = mapped_column(
        ForeignKey("classrooms.id"), nullable=True
    )

    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)  # 0=Пн, 5=Сб
    lesson_number: Mapped[int] = mapped_column(Integer, nullable=False)  # 1-8
    week_type: Mapped[WeekType] = mapped_column(
        Enum(WeekType), nullable=False, default=WeekType.BOTH
    )
    lesson_type: Mapped[LessonType] = mapped_column(
        Enum(LessonType), nullable=False, default=LessonType.LECTURE
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    group: Mapped[Group] = relationship(back_populates="schedule_entries")
    subject: Mapped[Subject] = relationship(back_populates="schedule_entries")
    teacher: Mapped[Teacher | None] = relationship(back_populates="schedule_entries")
    classroom: Mapped[Classroom | None] = relationship(
        back_populates="schedule_entries"
    )

    def __repr__(self) -> str:
        return (
            f"<ScheduleEntry group={self.group_id} "
            f"day={self.day_of_week} lesson={self.lesson_number}>"
        )


class User(Base):
    """Пользователь Telegram-бота."""
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, nullable=False, unique=True)
    username: Mapped[str | None] = mapped_column(String(100), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(100), nullable=True)

    group_id: Mapped[int | None] = mapped_column(
        ForeignKey("groups.id"), nullable=True
    )
    notifications_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    group: Mapped[Group | None] = relationship(back_populates="users")

    def __repr__(self) -> str:
        return f"<User tg_id={self.telegram_id}>"
