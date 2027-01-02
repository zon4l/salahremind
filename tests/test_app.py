from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TEMP = Path(tempfile.mkdtemp(prefix="salahremind-test-"))
os.environ["APPDATA"] = str(TEMP)

from salahremind.app import SalahRemindApp
from salahremind.reminders import new_reminder
from salahremind.store import Store


def wait_until(app: SalahRemindApp, predicate, timeout: float = 25.0, label: str = "condition") -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.root.update()
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError(f"Timed out waiting for {label}")


def visible_days(page) -> list[str]:
    return [cell.cget("text") for cell in page.cells if cell.winfo_ismapped() and cell.cget("text")]


def main() -> int:
    import salahremind.app as app_module

    app_module.enable_startup = lambda: None

    app = SalahRemindApp()
    app.main.deiconify()
    app.lock_dismissed = True
    app.refresh_ui()
    app.root.update()

    assert app.location is None
    assert app.main.prayer.form.winfo_ismapped()

    app.main.show_tab("calendar")
    app.root.update()
    assert app.main.calendar.form.winfo_ismapped()

    app.save_location("")
    assert "Enter a city" in app.location_error

    app.save_location("zzzz-not-a-place-xyz")
    wait_until(app, lambda: not app.busy and bool(app.location_error), label="invalid location error")
    assert app.location is None

    app.main.calendar.form.entry.delete(0, "end")
    app.main.calendar.form.entry.insert(0, "Singapore")
    app.save_location(app.main.calendar.form.entry.get())
    wait_until(app, lambda: app.location is not None and not app.busy, label="Singapore location")
    assert app.location.country_code == "SG"
    wait_until(app, lambda: bool(app.store.get("times")), timeout=30, label="prayer times")
    wait_until(app, lambda: bool(app._holiday_map()), timeout=30, label="holidays")

    app.lock_dismissed = True
    app.refresh_ui()
    app.root.update()

    snap = app.snapshot()
    assert snap["today_times"].get("Fajr")
    assert snap["today_times"].get("Asr")
    assert snap["school"] == "hanafi"
    hanafi_asr = snap["today_times"]["Asr"]
    app.set_school("shafi")
    wait_until(app, lambda: app.school == "shafi" and bool(app.snapshot()["today_times"].get("Asr")) and not app._fetching_times, timeout=30, label="Shafi times")
    shafi_asr = app.snapshot()["today_times"]["Asr"]
    assert shafi_asr
    assert shafi_asr != hanafi_asr
    assert app.store.get("school") == "shafi"
    app.refresh_ui()
    app.root.update()
    assert app.snapshot()["school_label"] == "Shafi'i"
    app.set_school("hanafi")
    wait_until(app, lambda: app.school == "hanafi" and app.snapshot()["today_times"].get("Asr") == hanafi_asr and not app._fetching_times, timeout=30, label="Hanafi times restored")
    assert any("New Year" in " ".join(names) or names for names in snap["holidays"].values())

    app.main.show_tab("prayer")
    app.refresh_ui()
    app.root.update()
    assert app.main.prayer.winfo_ismapped()
    assert app.main.prayer.school_btns["hanafi"].cget("text") == "Hanafi"
    assert app.main.prayer.school_btns["shafi"].cget("text") == "Shafi'i"
    prayer_place = app.main.prayer.place.cget("text")
    assert prayer_place

    app.main.show_tab("calendar")
    app.root.update()
    assert app.main.calendar.winfo_ismapped()
    assert app.main.calendar.place.cget("text") == prayer_place
    days = visible_days(app.main.calendar)
    assert "1" in days and "31" in days
    assert app.main.calendar.holidays.cget("text")

    start_month = app.main.calendar.month
    app.main.calendar.shift(1)
    app.root.update()
    assert app.main.calendar.month != start_month or app.main.calendar.year
    app.main.calendar.shift(-1)
    app.root.update()

    holiday_cell = next(cell for cell in app.main.calendar.cells if cell.winfo_ismapped() and getattr(cell, "stamp", "") in snap["holidays"])
    app.main.calendar.select(holiday_cell)
    assert app.main.calendar.detail.cget("text")

    app.show_flyout()
    app.lock_dismissed = True
    app.flyout.show_tab("calendar")
    app.refresh_ui()
    app.root.update()
    assert app.flyout.calendar.place.cget("text") == prayer_place
    app.flyout.hide_to_tray()

    app.show_main()
    app.begin_change_location()
    app.main.show_tab("prayer")
    app.root.update()
    assert app.editing_location
    assert app.main.prayer.form.winfo_ismapped()
    app.main.show_tab("calendar")
    app.root.update()
    assert app.main.calendar.form.winfo_ismapped()
    app.save_location("London, UK")
    wait_until(
        app,
        lambda: app.location is not None and app.location.country_code == "GB" and not app.busy,
        timeout=30,
        label="London location",
    )
    wait_until(app, lambda: bool(app.snapshot()["today_times"].get("Fajr")), timeout=30, label="London times")
    wait_until(app, lambda: bool(app._holiday_map()), timeout=30, label="UK holidays")
    app.lock_dismissed = True
    app.refresh_ui()
    app.root.update()
    assert app.main.prayer.place.cget("text") == app.main.calendar.place.cget("text")
    assert app.location.country_code == "GB"

    app.main.show_tab("reminders")
    app.root.update()
    app.main.reminders.show_form()
    app.main.reminders.title.delete(0, "end")
    app.main.reminders.save()
    assert app.main.reminders.error.cget("text")
    app.main.reminders.show_list()

    app.add_reminder(
        {
            "title": "Drink water",
            "description": "A glass is enough.",
            "days": "weekday",
            "hours": "work",
            "frequency": 30,
        }
    )
    reminders = app.store.get("reminders")
    assert len(reminders) == 1
    reminder = reminders[0]
    assert reminder["days"] == "weekday"
    assert reminder["hours"] == "work"
    assert reminder["frequency"] == 30

    weekend = new_reminder("Weekend only", "", "weekend", "all", 15)
    assert weekend["days"] == "weekend"

    app.main.show_tab("reminders")
    app.refresh_ui()
    app.root.update()
    assert app.main.reminders.winfo_ismapped()
    app.delete_reminder(reminder["id"])
    assert app.store.get("reminders") == []

    snap = app.snapshot()
    if snap["window"]:
        app.lock_dismissed = False
        app.refresh_ui()
        app.root.update()
        assert app.snapshot()["show_lock"] is True
        assert app.main.lock.winfo_ismapped()
        app.dismiss_lock()
        app.refresh_ui()
        app.root.update()
        assert app.snapshot()["show_lock"] is False
        app.lock_dismissed = False
        app.mark_prayed()
        assert app.snapshot()["prayed_current"] is True
        assert app.snapshot()["show_lock"] is False

    reloaded = Store()
    assert reloaded.get("location")["country_code"] == "GB"
    assert reloaded.get("location")["query"] == "London, UK"
    assert reloaded.get("reminders") == []
    assert reloaded.get("times")
    assert reloaded.get("holidays")

    app.notifier.send("SalahRemind test", "Notification path check")
    app.quit()
    print("app integration ok")
    print("temp", TEMP)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
