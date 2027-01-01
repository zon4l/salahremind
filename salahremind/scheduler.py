from __future__ import annotations

from datetime import datetime, timedelta

from salahremind.prayers import Location, current_window, next_prayer, now_in, prayer_timeline
from salahremind.reminders import next_due_at

FALLBACK_SECONDS = 60


def next_check_at(
    location: Location | None,
    times: dict,
    prayed: dict,
    reminders: list[dict],
    now: datetime | None = None,
) -> datetime:
    local_now = datetime.now().astimezone()
    candidates = [local_now + timedelta(seconds=FALLBACK_SECONDS)]

    if location:
        prayer_now = now or now_in(location)
        nxt = next_prayer(times, location, prayer_now)
        if nxt:
            candidates.append(nxt.when - timedelta(minutes=15))
            candidates.append(nxt.when)
        window = current_window(times, location, prayer_now)
        if window:
            marked = bool((prayed.get(window.started.date().isoformat()) or {}).get(window.name))
            if not marked:
                elapsed = window.elapsed_minutes(prayer_now)
                next_slot = (elapsed // 15 + 1) * 15
                candidates.append(window.started + timedelta(minutes=next_slot))
            candidates.append(window.ends)
        for moment in prayer_timeline(times, location, prayer_now):
            if moment.when > prayer_now:
                candidates.append(moment.when - timedelta(minutes=15))
                break

    for reminder in reminders:
        candidates.append(next_due_at(reminder, local_now))

    future = [stamp for stamp in candidates if stamp > local_now]
    if not future:
        return local_now + timedelta(seconds=FALLBACK_SECONDS)
    wake = min(future)
    latest = local_now + timedelta(seconds=FALLBACK_SECONDS)
    return wake if wake < latest else latest
