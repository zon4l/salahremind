from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from salahremind.holidays import holidays_by_date
from salahremind.prayers import Location, current_window, format_elapsed, next_prayer, normalize_school
from salahremind.reminders import is_due, new_reminder, next_due_at
from salahremind.scheduler import FALLBACK_SECONDS, next_check_at
from salahremind.tray import ClickGate


TZ = ZoneInfo("Europe/London")
LOCATION = Location("London", "London", 51.5, -0.12, "Europe/London")


def _times():
    return {
        "2027-01-01": {
            "timings": {
                "Fajr": "06:00",
                "Sunrise": "08:00",
                "Dhuhr": "12:00",
                "Asr": "14:30",
                "Maghrib": "16:00",
                "Isha": "17:30",
            }
        },
        "2027-01-02": {
            "timings": {
                "Fajr": "06:01",
                "Sunrise": "08:01",
                "Dhuhr": "12:01",
                "Asr": "14:31",
                "Maghrib": "16:01",
                "Isha": "17:31",
            }
        },
        "2027-01-03": {
            "timings": {
                "Fajr": "06:02",
                "Sunrise": "08:02",
                "Dhuhr": "12:02",
                "Asr": "14:32",
                "Maghrib": "16:02",
                "Isha": "17:32",
            }
        },
    }


def test_window_and_next():
    times = _times()
    during_asr = datetime(2027, 1, 2, 14, 50, tzinfo=TZ)
    window = current_window(times, LOCATION, during_asr)
    assert window is not None
    assert window.name == "Asr"
    assert window.elapsed_minutes(during_asr) == 19

    before_fajr = datetime(2027, 1, 2, 5, 0, tzinfo=TZ)
    overnight = current_window(times, LOCATION, before_fajr)
    assert overnight is not None
    assert overnight.name == "Isha"

    nxt = next_prayer(times, LOCATION, during_asr)
    assert nxt is not None
    assert nxt.name == "Maghrib"


def test_elapsed_copy():
    assert "19 minutes" in format_elapsed(19)
    assert "1 hour" in format_elapsed(60)
    assert "since prayer started" in format_elapsed(19)


def test_reminder_window_and_frequency():
    now = datetime(2027, 1, 4, 10, 0).astimezone()  # Monday
    reminder = new_reminder("Water", "", "weekday", "work", 30, now - timedelta(minutes=31))
    reminder["last_fired"] = (now - timedelta(minutes=31)).isoformat()
    assert is_due(reminder, now)

    evening = datetime(2027, 1, 4, 18, 0).astimezone()
    assert not is_due(reminder, evening)

    weekend = datetime(2027, 1, 3, 10, 0).astimezone()  # Sunday
    reminder["last_fired"] = (weekend - timedelta(hours=2)).isoformat()
    assert not is_due(reminder, weekend)


def test_next_due_and_scheduler():
    now = datetime(2027, 1, 4, 10, 0).astimezone()
    reminder = new_reminder("Water", "", "all", "all", 30, now)
    reminder["last_fired"] = now.isoformat()
    due = next_due_at(reminder, now)
    assert due == now + timedelta(minutes=30)

    times = _times()
    during_asr = datetime(2027, 1, 2, 14, 50, tzinfo=TZ)
    wake = next_check_at(LOCATION, times, {}, [], now=during_asr)
    assert wake <= datetime.now().astimezone() + timedelta(seconds=FALLBACK_SECONDS + 1)
    assert wake > datetime.now().astimezone()


def test_tray_click_gate():
    gate = ClickGate(500)
    assert gate.on_up(0) == "arm"
    assert gate.on_double() == "double"
    assert gate.on_up(80) is None
    gate = ClickGate(500)
    assert gate.on_up(0) == "arm"
    assert gate.on_up(180) == "double"
    gate = ClickGate(500)
    assert gate.on_up(0) == "arm"
    gate.clear_arm()
    assert gate.on_up(700) == "arm"


def test_school_normalization():
    assert normalize_school(None) == "hanafi"
    assert normalize_school("HANAFI") == "hanafi"
    assert normalize_school("Shafi'i") == "shafi"
    assert normalize_school("shafi") == "shafi"


def test_holiday_grouping():
    grouped = holidays_by_date(
        [
            {"date": "2027-01-01", "name": "New Year's Day"},
            {"date": "2027-01-01", "name": "New Year Holiday"},
        ]
    )
    assert grouped["2027-01-01"] == ["New Year's Day", "New Year Holiday"]


if __name__ == "__main__":
    test_window_and_next()
    test_elapsed_copy()
    test_reminder_window_and_frequency()
    test_next_due_and_scheduler()
    test_tray_click_gate()
    test_school_normalization()
    test_holiday_grouping()
    print("ok")
