from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from uuid import uuid4

FREQUENCIES = (
    (15, "15 min"),
    (30, "30 min"),
    (60, "1 hour"),
    (120, "2 hours"),
    (180, "3 hours"),
)

DAY_CHOICES = (
    ("all", "All days"),
    ("weekday", "Weekdays"),
    ("weekend", "Weekends"),
)

HOUR_CHOICES = (
    ("all", "All day"),
    ("work", "9–5"),
)


def new_reminder(
    title: str,
    description: str,
    days: str,
    hours: str,
    frequency: int,
    now: datetime | None = None,
) -> dict[str, Any]:
    now = now or datetime.now().astimezone()
    return {
        "id": uuid4().hex,
        "title": title.strip(),
        "description": description.strip(),
        "days": days,
        "hours": hours,
        "frequency": int(frequency),
        "created": now.isoformat(),
        "last_fired": now.isoformat(),
    }


def day_allowed(days: str, now: datetime) -> bool:
    weekday = now.weekday()
    if days == "weekday":
        return weekday < 5
    if days == "weekend":
        return weekday >= 5
    return True


def hour_allowed(hours: str, now: datetime) -> bool:
    if hours == "work":
        return 9 <= now.hour < 17
    return True


def in_window(reminder: dict[str, Any], now: datetime) -> bool:
    return day_allowed(reminder.get("days", "all"), now) and hour_allowed(reminder.get("hours", "all"), now)


def parse_stamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError:
        return None
    if stamp.tzinfo is None:
        return stamp.astimezone()
    return stamp


def is_due(reminder: dict[str, Any], now: datetime | None = None) -> bool:
    now = now or datetime.now().astimezone()
    if not in_window(reminder, now):
        return False
    last = parse_stamp(reminder.get("last_fired")) or parse_stamp(reminder.get("created"))
    if last is None:
        return True
    frequency = int(reminder.get("frequency") or 60)
    return now - last >= timedelta(minutes=frequency)


def next_due_at(reminder: dict[str, Any], now: datetime | None = None) -> datetime:
    now = now or datetime.now().astimezone()
    last = parse_stamp(reminder.get("last_fired")) or parse_stamp(reminder.get("created")) or now
    frequency = int(reminder.get("frequency") or 60)
    candidate = last + timedelta(minutes=frequency)
    if candidate < now:
        candidate = now
    for _ in range(16 * 24 * 4):
        if in_window(reminder, candidate):
            return candidate
        candidate += timedelta(minutes=15)
    return now + timedelta(hours=1)


def schedule_label(reminder: dict[str, Any]) -> str:
    days = dict(DAY_CHOICES).get(reminder.get("days", "all"), "All days")
    hours = dict(HOUR_CHOICES).get(reminder.get("hours", "all"), "All day")
    freq = dict(FREQUENCIES).get(int(reminder.get("frequency") or 60), "1 hour")
    return f"{days} · {hours} · every {freq}"
