"""
Клиент GraphQL API расписания СибГИУ.
Источник: https://api.sibsiu-calendar.ru/schedule

Структура schedule: list[day][pair][week]
  day:  0=пн … 5=сб
  pair: 0-5  (lesson_number = pair + 1)
  week: 0=чётная, 1=нечётная

Каждый слот: {"title": str, "audience": list[str], "teachers": list[str]}
"""
import logging
from typing import Any

import aiohttp

logger = logging.getLogger(__name__)

API_URL = "https://api.sibsiu-calendar.ru/schedule"

_GROUPS_QUERY = """
query {
  groups {
    slug
    title
  }
}
"""

_GROUP_QUERY = """
query Group($slug: String!) {
  group(slug: $slug) {
    slug
    title
    schedule
    evening
  }
}
"""


async def fetch_all_groups() -> list[dict[str, str]]:
    """
    Возвращает список всех групп СибГИУ.
    Каждый элемент: {"slug": "is-243", "title": "ИС-243"}
    """
    payload = {"query": _GROUPS_QUERY, "variables": {}}
    async with aiohttp.ClientSession() as session:
        async with session.post(API_URL, json=payload) as resp:
            resp.raise_for_status()
            data = await resp.json()

    groups = data.get("data", {}).get("groups", [])
    logger.info("Получено %d групп из API", len(groups))
    return [{"slug": g["slug"], "title": g["title"].strip()} for g in groups]


async def fetch_group_schedule(slug: str) -> dict[str, Any] | None:
    """
    Возвращает данные группы со всем расписанием.
    None — если группа не найдена или произошла ошибка.
    """
    payload = {
        "operationName": "Group",
        "query": _GROUP_QUERY,
        "variables": {"slug": slug},
    }
    async with aiohttp.ClientSession() as session:
        async with session.post(API_URL, json=payload) as resp:
            resp.raise_for_status()
            data = await resp.json()

    return data.get("data", {}).get("group")
