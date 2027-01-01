from __future__ import annotations

from typing import Any

import requests

USER_AGENT = "SalahRemind/1.0 (personal prayer reminder)"


def fetch_holidays(country_code: str, year: int) -> list[dict[str, Any]]:
    code = (country_code or "").strip().upper()
    if len(code) != 2:
        raise ValueError("A country is needed to load public holidays.")
    response = requests.get(
        f"https://date.nager.at/api/v3/PublicHolidays/{year}/{code}",
        headers={"User-Agent": USER_AGENT},
        timeout=20,
    )
    if response.status_code == 404:
        return []
    response.raise_for_status()
    holidays = []
    for item in response.json() or []:
        day = item.get("date")
        name = item.get("localName") or item.get("name")
        if day and name:
            holidays.append({"date": day, "name": name})
    holidays.sort(key=lambda item: item["date"])
    return holidays


def holidays_by_date(items: list[dict[str, Any]]) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = {}
    for item in items:
        grouped.setdefault(item["date"], []).append(item["name"])
    return grouped
