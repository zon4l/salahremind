from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

from PIL import ImageGrab

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TEMP = Path(tempfile.mkdtemp(prefix="salahremind-live-"))
os.environ["APPDATA"] = str(TEMP)
OUT = ROOT / "assets"

state_dir = TEMP / "SalahRemind"
state_dir.mkdir(parents=True)
payload = {
    "location": {
        "query": "Singapore, Singapore",
        "label": "Singapore",
        "latitude": 1.2899175,
        "longitude": 103.8519072,
        "timezone": "Asia/Singapore",
        "country_code": "SG",
    },
    "times": {},
    "prayed": {},
    "notify_log": {},
    "reminders": [],
    "holidays": {},
}
(state_dir / "state.json").write_text(json.dumps(payload), encoding="utf-8")

from salahremind.app import SalahRemindApp


def wait_until(app, predicate, timeout=30.0, label="condition"):
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.root.update()
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError(f"Timed out waiting for {label}")


def shot(window, name: str) -> None:
    window.lift()
    window.attributes("-topmost", True)
    window.update_idletasks()
    window.update()
    time.sleep(0.25)
    window.update()
    x = window.winfo_rootx()
    y = window.winfo_rooty()
    image = ImageGrab.grab((x, y, x + window.winfo_width(), y + window.winfo_height()))
    image.save(OUT / name)
    if not window.compact:
        window.attributes("-topmost", False)


def main() -> int:
    import salahremind.app as app_module

    app_module.enable_startup = lambda: None
    app = SalahRemindApp()
    wait_until(app, lambda: bool(app.snapshot()["today_times"].get("Fajr")), label="prayer times")
    wait_until(app, lambda: bool(app._holiday_map()), label="holidays")

    snap = app.snapshot()
    app.show_main()
    app.root.update()
    if snap["window"] and not snap["prayed_current"]:
        assert app.snapshot()["show_lock"] is True
        assert app.main.lock.winfo_ismapped()
        shot(app.main, "_preview_lock.png")
        app.dismiss_lock()
        app.refresh_ui()
        app.root.update()
        assert app.snapshot()["show_lock"] is False

    app.main.show_tab("prayer")
    app.refresh_ui()
    app.root.update()
    assert "Singapore" in app.main.prayer.place.cget("text")
    assert app.main.prayer.rows["Fajr"][2].cget("text")
    assert app.main.prayer.school_btns["hanafi"].cget("text") == "Hanafi"
    shot(app.main, "_preview_prayer.png")
    hanafi_asr = app.main.prayer.rows["Asr"][2].cget("text")
    app.main.prayer.school_btns["shafi"].event_generate("<Button-1>")
    wait_until(
        app,
        lambda: app.school == "shafi" and app.snapshot()["today_times"].get("Asr") and app.snapshot()["today_times"]["Asr"] != hanafi_asr and not app._fetching_times,
        label="Shafi Asr",
    )
    app.refresh_ui()
    app.root.update()
    assert app.snapshot()["school_label"] == "Shafi'i"
    shot(app.main, "_preview_prayer_shafi.png")
    app.set_school("hanafi")
    wait_until(app, lambda: app.school == "hanafi" and app.snapshot()["today_times"].get("Asr") == hanafi_asr and not app._fetching_times, label="Hanafi Asr restored")

    app.main.show_tab("calendar")
    app.refresh_ui()
    app.root.update()
    assert app.main.calendar.place.cget("text") == app.main.prayer.place.cget("text")
    assert "New Year" in app.main.calendar.holidays.cget("text") or app.main.calendar.holidays.cget("text")
    shot(app.main, "_preview_calendar.png")

    app.main.show_tab("reminders")
    app.main.reminders.show_form()
    app.root.update()
    shot(app.main, "_preview_reminder_form.png")
    app.main.reminders.title.insert(0, "Drink water")
    app.main.reminders.desc.insert("1.0", "A glass is enough.")
    app.main.reminders.days.set("weekday")
    app.main.reminders.hours.set("work")
    app.main.reminders.freq.set("30")
    app.main.reminders.save()
    app.refresh_ui()
    app.root.update()
    assert app.store.get("reminders")[0]["title"] == "Drink water"
    shot(app.main, "_preview_reminders.png")

    app.show_flyout()
    app.lock_dismissed = True
    app.flyout.show_tab("prayer")
    app.refresh_ui()
    app.root.update()
    shot(app.flyout, "_preview_flyout.png")
    app.flyout.show_tab("calendar")
    app.refresh_ui()
    app.root.update()
    shot(app.flyout, "_preview_flyout_calendar.png")
    app.flyout.show_tab("reminders")
    app.flyout.reminders.show_form()
    app.root.update()
    shot(app.flyout, "_preview_flyout_form.png")

    if app.snapshot()["window"]:
        app.lock_dismissed = False
        app.show_main()
        app.refresh_ui()
        app.root.update()
        assert app.main.lock.winfo_ismapped()
        app.mark_prayed()
        app.refresh_ui()
        app.root.update()
        assert app.snapshot()["prayed_current"] is True
        assert app.snapshot()["show_lock"] is False

    app.quit()
    print("live ui ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
