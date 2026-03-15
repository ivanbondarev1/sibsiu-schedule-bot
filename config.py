import os
import logging
from dotenv import load_dotenv

load_dotenv()

# ── Telegram ──────────────────────────────────────────────
TELEGRAM_BOT_TOKEN: str = os.environ["TELEGRAM_BOT_TOKEN"]

# ── Claude AI (не используется — NLP работает по ключевым словам) ─
ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL: str = "claude-haiku-4-5-20251001"

# ── База данных ───────────────────────────────────────────
DATABASE_URL: str = os.environ["DATABASE_URL"]

# ── Администратор ─────────────────────────────────────────
ADMIN_PASSWORD: str = os.getenv("ADMIN_PASSWORD", "admin123")

# ── Время ─────────────────────────────────────────────────
TIMEZONE: str = os.getenv("TIMEZONE", "Asia/Novokuznetsk")

# ── Логирование ───────────────────────────────────────────
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

# ── Расписание звонков ────────────────────────────────────
# (номер пары -> (начало, конец))
LESSON_TIMES: dict[int, tuple[str, str]] = {
    1: ("08:30", "09:50"),
    2: ("10:00", "11:30"),
    3: ("12:00", "13:30"),
    4: ("13:50", "15:20"),
    5: ("15:30", "17:00"),
    6: ("17:10", "18:40"),
    7: ("18:00", "19:30"),
    8: ("19:35", "21:05"),
}

# ── Дни недели ────────────────────────────────────────────
WEEKDAYS_RU: dict[int, str] = {
    0: "Понедельник",
    1: "Вторник",
    2: "Среда",
    3: "Четверг",
    4: "Пятница",
    5: "Суббота",
    6: "Воскресенье",
}

WEEKDAYS_SHORT: dict[int, str] = {
    0: "Пн", 1: "Вт", 2: "Ср", 3: "Чт", 4: "Пт", 5: "Сб", 6: "Вс",
}

# Дата начала первого семестра 2025-2026 (нечётная неделя)
SEMESTER_START = "2025-09-01"


def setup_logging() -> None:
    """Настраивает логирование на русском языке."""
    level = getattr(logging, LOG_LEVEL.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    # Убираем лишние логи от библиотек
    logging.getLogger("aiogram").setLevel(logging.WARNING)
    logging.getLogger("aiohttp").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
