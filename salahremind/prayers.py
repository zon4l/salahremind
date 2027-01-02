from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests

PRAYERS = ("Fajr", "Dhuhr", "Asr", "Maghrib", "Isha")
METHOD_UMM_AL_QURA = 4
SCHOOL_SHAFI = 0
SCHOOL_HANAFI = 1
SCHOOLS = {
    "hanafi": SCHOOL_HANAFI,
    "shafi": SCHOOL_SHAFI,
}
SCHOOL_LABELS = {
    "hanafi": "Hanafi",
    "shafi": "Shafi'i",
}
USER_AGENT = "SalahRemind/1.0 (personal prayer reminder)"


def normalize_school(value: str | None) -> str:
    text = str(value or "hanafi").strip().lower().replace("'", "").replace("’", "")
    if "shafi" in text:
        return "shafi"
    return "hanafi"


@dataclass(frozen=True)
class Location:
    query: str
    label: str
    latitude: float
    longitude: float
    timezone: str
    country_code: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "label": self.label,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "timezone": self.timezone,
            "country_code": self.country_code,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> Location | None:
        if not data:
            return None
        try:
            return cls(
                query=str(data["query"]),
                label=str(data["label"]),
                latitude=float(data["latitude"]),
                longitude=float(data["longitude"]),
                timezone=str(data.get("timezone") or "UTC"),
                country_code=str(data.get("country_code") or "").upper(),
            )
        except (KeyError, TypeError, ValueError):
            return None


@dataclass(frozen=True)
class PrayerMoment:
    name: str
    when: datetime


@dataclass(frozen=True)
class PrayerWindow:
    name: str
    started: datetime
    ends: datetime

    def elapsed_minutes(self, now: datetime) -> int:
        return max(0, int((now - self.started).total_seconds() // 60))

    def contains(self, now: datetime) -> bool:
        return self.started <= now < self.ends


def zone_for(name: str):
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:
        return datetime.now().astimezone().tzinfo


def now_in(location: Location | None) -> datetime:
    if location is None:
        return datetime.now().astimezone()
    return datetime.now(zone_for(location.timezone))


def parse_clock(day: date, value: str, tz) -> datetime:
    clock = value.strip().split()[0]
    hour, minute = clock.split(":")[:2]
    return datetime(day.year, day.month, day.day, int(hour), int(minute), tzinfo=tz)


def clean_timings(raw: dict[str, Any]) -> dict[str, str]:
    cleaned: dict[str, str] = {}
    for key, value in raw.items():
        if isinstance(value, str):
            cleaned[key] = value.strip().split()[0]
    return cleaned


def _parse_coords(query: str) -> tuple[float, float] | None:
    parts = [p.strip() for p in query.replace(";", ",").split(",")]
    if len(parts) != 2:
        return None
    try:
        lat, lon = float(parts[0]), float(parts[1])
    except ValueError:
        return None
    if -90 <= lat <= 90 and -180 <= lon <= 180:
        return lat, lon
    return None


def _country_from_hit(hit: dict[str, Any]) -> str:
    address = hit.get("address") or {}
    return str(address.get("country_code") or "").upper()


def reverse_geocode(lat: float, lon: float) -> tuple[str, str]:
    response = requests.get(
        "https://nominatim.openstreetmap.org/reverse",
        params={"lat": lat, "lon": lon, "format": "json", "addressdetails": 1},
        headers={"User-Agent": USER_AGENT},
        timeout=20,
    )
    response.raise_for_status()
    hit = response.json() or {}
    label = hit.get("display_name") or f"{lat:.4f}, {lon:.4f}"
    return label, _country_from_hit(hit)


def geocode(query: str) -> tuple[float, float, str, str]:
    text = query.strip()
    if not text:
        raise ValueError("Enter a city, postcode, or address.")

    coords = _parse_coords(text)
    if coords:
        lat, lon = coords
        label, country = reverse_geocode(lat, lon)
        return lat, lon, label, country

    response = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": text, "format": "json", "limit": 1, "addressdetails": 1},
        headers={"User-Agent": USER_AGENT},
        timeout=20,
    )
    response.raise_for_status()
    results = response.json()
    if not results:
        raise ValueError("That place could not be found. Try a city and country.")
    hit = results[0]
    label = hit.get("display_name") or text
    return float(hit["lat"]), float(hit["lon"]), label, _country_from_hit(hit)


def suggest_location() -> str | None:
    try:
        response = requests.get("http://ip-api.com/json", timeout=8)
        response.raise_for_status()
        data = response.json()
        if data.get("status") != "success":
            return None
        city = data.get("city")
        country = data.get("country")
        if city and country:
            return f"{city}, {country}"
        return city or country
    except requests.RequestException:
        return None


def fetch_day(location: Location, day: date, school: str = "hanafi") -> dict[str, Any]:
    school = normalize_school(school)
    stamp = day.strftime("%d-%m-%Y")
    response = requests.get(
        f"https://api.aladhan.com/v1/timings/{stamp}",
        params={
            "latitude": location.latitude,
            "longitude": location.longitude,
            "method": METHOD_UMM_AL_QURA,
            "school": SCHOOLS[school],
        },
        timeout=20,
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("code") != 200:
        raise ValueError(payload.get("status") or "Prayer times could not be loaded.")
    data = payload["data"]
    meta = data.get("meta") or {}
    return {
        "date": day.isoformat(),
        "timings": clean_timings(data.get("timings") or {}),
        "timezone": meta.get("timezone") or location.timezone,
        "method": (meta.get("method") or {}).get("name") or "Umm Al-Qura University, Makkah",
        "school": school,
    }


def resolve_location(query: str) -> Location:
    lat, lon, label, country = geocode(query)
    probe = Location(
        query=query.strip(),
        label=label,
        latitude=lat,
        longitude=lon,
        timezone="UTC",
        country_code=country,
    )
    today = fetch_day(probe, date.today())
    return Location(
        query=query.strip(),
        label=label,
        latitude=lat,
        longitude=lon,
        timezone=today["timezone"],
        country_code=country,
    )


def enrich_location(location: Location) -> Location:
    if location.country_code:
        return location
    label, country = reverse_geocode(location.latitude, location.longitude)
    return Location(
        query=location.query,
        label=location.label or label,
        latitude=location.latitude,
        longitude=location.longitude,
        timezone=location.timezone,
        country_code=country,
    )


def times_for(day_payload: dict[str, Any] | None, day: date, tz) -> dict[str, datetime]:
    if not day_payload:
        return {}
    timings = day_payload.get("timings") or {}
    result: dict[str, datetime] = {}
    for name in (*PRAYERS, "Sunrise"):
        value = timings.get(name)
        if value:
            result[name] = parse_clock(day, value, tz)
    return result


def prayer_timeline(
    times: dict[str, dict[str, Any]],
    location: Location,
    around: datetime,
) -> list[PrayerMoment]:
    tz = zone_for(location.timezone)
    local = around.astimezone(tz)
    moments: list[PrayerMoment] = []
    for offset in (-1, 0, 1):
        day = (local + timedelta(days=offset)).date()
        day_times = times_for(times.get(day.isoformat()), day, tz)
        for name in PRAYERS:
            when = day_times.get(name)
            if when:
                moments.append(PrayerMoment(name, when))
    moments.sort(key=lambda item: item.when)
    return moments


def current_window(
    times: dict[str, dict[str, Any]],
    location: Location,
    now: datetime | None = None,
) -> PrayerWindow | None:
    now = now or now_in(location)
    timeline = prayer_timeline(times, location, now)
    if len(timeline) < 2:
        return None
    current = None
    nxt = None
    for index, moment in enumerate(timeline):
        if moment.when <= now:
            current = moment
            nxt = timeline[index + 1] if index + 1 < len(timeline) else None
        else:
            break
    if current is None or nxt is None:
        return None
    return PrayerWindow(current.name, current.when, nxt.when)


def next_prayer(
    times: dict[str, dict[str, Any]],
    location: Location,
    now: datetime | None = None,
) -> PrayerMoment | None:
    now = now or now_in(location)
    for moment in prayer_timeline(times, location, now):
        if moment.when > now:
            return moment
    return None


def format_remaining(delta: timedelta) -> str:
    total = max(0, int(delta.total_seconds()))
    hours, rem = divmod(total, 3600)
    minutes = rem // 60
    if hours and minutes:
        return f"{hours}h {minutes}m"
    if hours:
        return f"{hours}h"
    if minutes:
        return f"{minutes}m"
    return "less than a minute"


def format_elapsed(minutes: int) -> str:
    if minutes < 1:
        return "It has been less than a minute\nsince prayer started"
    if minutes == 1:
        return "It has been 1 minute\nsince prayer started"
    if minutes < 60:
        return f"It has been {minutes} minutes\nsince prayer started"
    hours, rem = divmod(minutes, 60)
    hour_word = "hour" if hours == 1 else "hours"
    if rem == 0:
        return f"It has been {hours} {hour_word}\nsince prayer started"
    minute_word = "minute" if rem == 1 else "minutes"
    return f"It has been {hours} {hour_word} and {rem} {minute_word}\nsince prayer started"


def format_clock(when: datetime) -> str:
    return when.strftime("%I:%M %p").lstrip("0")
