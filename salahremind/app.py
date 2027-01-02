from __future__ import annotations

import ctypes
import queue
import socket
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from tkinter import Tk

from salahremind import APP_ID, APP_NAME
from salahremind.holidays import fetch_holidays, holidays_by_date
from salahremind.icons import ensure_icons
from salahremind.notify import Notifier
from salahremind.prayers import (
    Location,
    current_window,
    enrich_location,
    fetch_day,
    format_clock,
    format_remaining,
    next_prayer,
    normalize_school,
    now_in,
    resolve_location,
    SCHOOL_LABELS,
    suggest_location,
    times_for,
    zone_for,
)
from salahremind.reminders import is_due, new_reminder
from salahremind.scheduler import next_check_at
from salahremind.startup import enable as enable_startup
from salahremind.store import Store
from salahremind.tkui import Shell
from salahremind.tray import TrayIcon

INSTANCE_PORT = 47231


class SalahRemindApp:
    def __init__(self) -> None:
        self.store = Store()
        self.png_icon, self.ico_icon = ensure_icons()
        self.location = Location.from_dict(self.store.get("location"))
        self.school = normalize_school(self.store.get("school"))
        self.editing_location = self.location is None
        self.location_error = ""
        self.times_error = ""
        self.holiday_error = ""
        self.busy = False
        self.busy_message = ""
        self.lock_dismissed = False
        self.calendar_year = date.today().year
        self._fetching_times = False
        self._fetching_holidays = False
        self._times_token = 0
        self._holidays_token = 0
        self._wake_job = None
        self._ui_job = None
        self._jobs: queue.Queue = queue.Queue()
        self._job_poll = None
        self._flyout_closed_at = 0.0

        self.root = Tk()
        self.root.withdraw()
        self.root.title(APP_NAME)
        try:
            self.root.iconbitmap(str(self.ico_icon))
        except Exception:
            pass

        self.tray = TrayIcon(
            self.ico_icon,
            APP_NAME,
            on_single=self.toggle_flyout,
            on_double=self.show_main,
            on_open=self.show_main,
            on_quit=self.quit,
        )
        self.tray.bind_timers(self.root.after, self.root.after_cancel, self._post)
        self.tray.start()
        self.notifier = Notifier(self.tray, self.ico_icon)
        self.flyout = Shell(self.root, True, self)
        self.main = Shell(self.root, False, self)
        self._poll_jobs()

        enable_startup()
        self._start_instance_server()
        if self.location:
            self._drop_foreign_times()
            self.refresh_times()
            if not self.location.country_code:
                self._background(lambda: enrich_location(self.location), self._on_location_enriched, self._on_holidays_failed)
            else:
                self.refresh_holidays()
        else:
            self._background(suggest_location, self._on_suggestion, lambda _m: None)
            self.show_main()
        self.tick()

    def run(self) -> None:
        self.root.mainloop()

    def _post(self, callback) -> None:
        self._jobs.put(callback)

    def _poll_jobs(self) -> None:
        while True:
            try:
                callback = self._jobs.get_nowait()
            except queue.Empty:
                break
            callback()
        delay = 40
        self._job_poll = self.root.after(delay, self._poll_jobs)

    def _background(self, work, ok, fail) -> None:
        def runner() -> None:
            try:
                result = work()
            except Exception as exc:
                self._post(lambda message=str(exc): fail(message))
                return
            self._post(lambda value=result: ok(value))

        threading.Thread(target=runner, daemon=True).start()

    def snapshot(self) -> dict:
        location = self.location
        now = now_in(location)
        times = self.store.get("times") or {}
        window = current_window(times, location, now) if location else None
        prayed = False
        if window:
            prayed = bool(((self.store.get("prayed") or {}).get(window.started.date().isoformat()) or {}).get(window.name))
        show_lock = bool(window and not prayed and not self.lock_dismissed and not self.editing_location)

        today_times = {}
        if location:
            tz = zone_for(location.timezone)
            raw = times_for(times.get(now.date().isoformat()), now.date(), tz)
            today_times = {name: format_clock(when) for name, when in raw.items()}

        nxt = next_prayer(times, location, now) if location else None
        next_payload = None
        if nxt:
            next_payload = {
                "name": nxt.name,
                "clock": format_clock(nxt.when),
                "remaining": format_remaining(nxt.when - now),
            }
        window_payload = None
        if window:
            window_payload = {
                "name": window.name,
                "elapsed": window.elapsed_minutes(now),
                "started": window.started.isoformat(),
            }

        tooltip = APP_NAME
        if window and not prayed:
            tooltip = f"{APP_NAME}  ·  {window.name}  ·  {window.elapsed_minutes(now)} min"
        elif nxt:
            tooltip = f"{APP_NAME}  ·  {nxt.name} in {format_remaining(nxt.when - now)}"
        if getattr(self, "tray", None) is not None:
            self.tray.set_tooltip(tooltip)

        return {
            "needs_location": location is None,
            "editing_location": self.editing_location,
            "can_cancel_location": location is not None,
            "location_query": location.query if location else "",
            "location_label": location.label if location else "",
            "location_error": self.location_error,
            "times_error": self.times_error,
            "busy": self.busy,
            "busy_message": self.busy_message,
            "loading_times": bool(location and self._fetching_times and not today_times),
            "today_times": today_times,
            "next": next_payload,
            "window": window_payload,
            "prayed_current": prayed,
            "show_lock": show_lock,
            "reminders": self.store.get("reminders") or [],
            "today": now.date().isoformat(),
            "school": self.school,
            "school_label": SCHOOL_LABELS[self.school],
            "holidays": self._holiday_map(),
            "holiday_error": self.holiday_error,
            "loading_holidays": self._fetching_holidays,
        }

    def _holiday_map(self) -> dict:
        if not self.location or not self.location.country_code:
            return {}
        cached = self.store.get("holidays") or {}
        items = []
        prefix = f"{self.location.country_code}:"
        for key, value in cached.items():
            if key.startswith(prefix) and isinstance(value, list):
                items.extend(value)
        return holidays_by_date(items)

    def windows_visible(self) -> bool:
        return bool(self.main.winfo_viewable() or self.flyout.winfo_viewable())

    def refresh_ui(self) -> None:
        if not self.windows_visible():
            self.snapshot()
            self._stop_ui_timer()
            return
        snap = self.snapshot()
        if self.flyout.winfo_viewable():
            self.flyout.render(snap)
        if self.main.winfo_viewable():
            self.main.render(snap)
        self._start_ui_timer()

    def _start_ui_timer(self) -> None:
        if self._ui_job is None:
            self._ui_job = self.root.after(1000, self._ui_tick)

    def _stop_ui_timer(self) -> None:
        if self._ui_job is not None:
            self.root.after_cancel(self._ui_job)
            self._ui_job = None

    def _ui_tick(self) -> None:
        self._ui_job = None
        if self.windows_visible():
            self.refresh_ui()

    def note_flyout_closed(self) -> None:
        self._flyout_closed_at = time.monotonic()

    def toggle_flyout(self) -> None:
        if self.flyout.winfo_viewable():
            self.flyout.hide_to_tray()
            self.refresh_ui()
            return
        if time.monotonic() - self._flyout_closed_at < 0.45:
            return
        self.show_flyout()

    def show_flyout(self) -> None:
        self.main.withdraw()
        self.lock_dismissed = False
        self.flyout.place_near_tray()
        self.flyout.deiconify()
        self.flyout.lift()
        self.flyout.focus_force()
        self.refresh_ui()

    def show_main(self) -> None:
        self.flyout.withdraw()
        self.lock_dismissed = False
        self.main.update_idletasks()
        width = self.main.winfo_width() or 440
        height = self.main.winfo_height() or 760
        x = max(40, (self.main.winfo_screenwidth() - width) // 2)
        y = max(40, (self.main.winfo_screenheight() - height) // 2)
        self.main.geometry(f"+{x}+{y}")
        self.main.deiconify()
        self.main.lift()
        self.main.focus_force()
        self.refresh_ui()

    def quit(self) -> None:
        if self._job_poll is not None:
            self.root.after_cancel(self._job_poll)
            self._job_poll = None
        self.tray.destroy()
        self.root.quit()
        self.root.destroy()

    def _on_suggestion(self, suggestion: str | None) -> None:
        if not suggestion or self.location is not None:
            return
        for window in (self.main, self.flyout):
            if not window.prayer.form.entry.get():
                window.prayer.form.entry.insert(0, suggestion)
            if not window.calendar.form.entry.get():
                window.calendar.form.entry.insert(0, suggestion)

    def save_location(self, query: str) -> None:
        text = (query or "").strip()
        if not text:
            self.location_error = "Enter a city, postcode, or address."
            self.refresh_ui()
            return
        self.busy = True
        self.busy_message = "Finding that place…"
        self.location_error = ""
        self.refresh_ui()
        self._background(lambda: resolve_location(text), self._on_location_ready, self._on_location_failed)

    def _on_location_ready(self, location: Location) -> None:
        self.location = location
        self.store.set("location", location.to_dict())
        self.store.set("times", {})
        self.store.set("holidays", {})
        self._times_token += 1
        self._holidays_token += 1
        self._fetching_times = False
        self._fetching_holidays = False
        self.editing_location = False
        self.busy = False
        self.busy_message = ""
        self.location_error = ""
        self.times_error = ""
        self.holiday_error = ""
        self.refresh_times(force=True)
        self.refresh_holidays(force=True)
        self.refresh_ui()
        self._schedule_wake()

    def _on_location_failed(self, message: str) -> None:
        self.busy = False
        self.busy_message = ""
        self.location_error = message or "That place could not be found."
        self.refresh_ui()

    def begin_change_location(self) -> None:
        self.editing_location = True
        self.location_error = ""
        self.refresh_ui()

    def set_school(self, school: str) -> None:
        school = normalize_school(school)
        if school == self.school:
            return
        self.school = school
        self.store.set("school", school)
        self.store.set("times", {})
        self._times_token += 1
        self._fetching_times = False
        self.times_error = ""
        self.refresh_times(force=True)
        self.refresh_ui()
        self._schedule_wake()

    def cancel_change_location(self) -> None:
        if self.location is None:
            return
        self.editing_location = False
        self.location_error = ""
        self.refresh_ui()

    def _drop_foreign_times(self) -> None:
        if not self.location:
            return
        times = self.store.get("times") or {}
        kept = {
            day: payload
            for day, payload in times.items()
            if (payload or {}).get("timezone") == self.location.timezone
            and normalize_school((payload or {}).get("school")) == self.school
        }
        if kept != times:
            self.store.set("times", kept)

    def refresh_times(self, force: bool = False) -> None:
        if not self.location or self._fetching_times:
            return
        location = self.location
        now = now_in(location)
        needed = [(now.date() + timedelta(days=offset)).isoformat() for offset in (-1, 0, 1)]
        cached = self.store.get("times") or {}
        school = self.school
        stale = any(
            day not in cached or normalize_school((cached.get(day) or {}).get("school")) != school
            for day in needed
        )
        if not (force or stale):
            return
        self._fetching_times = True
        token = self._times_token

        def work():
            payload = dict(cached)
            days = [now.date() + timedelta(days=offset) for offset in (-1, 0, 1)]
            with ThreadPoolExecutor(max_workers=3) as pool:
                results = list(pool.map(lambda day: (day.isoformat(), fetch_day(location, day, school)), days))
            for key, value in results:
                payload[key] = value
            return payload

        def runner() -> None:
            try:
                result = work()
            except Exception as exc:
                if token == self._times_token:
                    self._post(lambda message=str(exc): self._on_times_failed(message))
                return
            if token != self._times_token:
                return
            self.store.set("times", result)
            self._post(self._on_times_ready)

        threading.Thread(target=runner, daemon=True).start()

    def _on_times_ready(self) -> None:
        self._fetching_times = False
        self.times_error = ""
        self.refresh_ui()
        self._schedule_wake()

    def _on_times_failed(self, message: str) -> None:
        self._fetching_times = False
        cached = self.store.get("times") or {}
        today = now_in(self.location).date().isoformat() if self.location else date.today().isoformat()
        self.times_error = "Showing saved times. Live update failed." if today in cached else (message or "Prayer times could not be loaded.")
        self.refresh_ui()

    def on_calendar_month(self, year: int, _month: int) -> None:
        self.calendar_year = year
        self.refresh_holidays()

    def refresh_holidays(self, force: bool = False) -> None:
        if not self.location or not self.location.country_code or self._fetching_holidays:
            return
        country = self.location.country_code
        years = {now_in(self.location).year, self.calendar_year}
        cached = self.store.get("holidays") or {}
        missing = [year for year in years if force or f"{country}:{year}" not in cached]
        if not missing:
            return
        self._fetching_holidays = True
        self.holiday_error = ""
        token = self._holidays_token

        def work():
            payload = dict(cached)
            for year in missing:
                payload[f"{country}:{year}"] = fetch_holidays(country, year)
            return payload

        def runner() -> None:
            try:
                result = work()
            except Exception as exc:
                if token == self._holidays_token:
                    self._post(lambda message=str(exc): self._on_holidays_failed(message))
                return
            if token != self._holidays_token:
                return
            self.store.set("holidays", result)
            self._post(self._on_holidays_ready)

        threading.Thread(target=runner, daemon=True).start()

    def _on_holidays_ready(self) -> None:
        self._fetching_holidays = False
        self.holiday_error = ""
        self.refresh_ui()

    def _on_holidays_failed(self, message: str) -> None:
        self._fetching_holidays = False
        self.holiday_error = "Showing saved holidays. Live update failed." if self._holiday_map() else (message or "Public holidays could not be loaded.")
        self.refresh_ui()

    def _on_location_enriched(self, location: Location) -> None:
        self.location = location
        self.store.set("location", location.to_dict())
        self.refresh_holidays(force=True)
        self.refresh_ui()

    def mark_prayed(self) -> None:
        if not self.location:
            return
        window = current_window(self.store.get("times") or {}, self.location)
        if not window:
            return
        prayed = self.store.get("prayed") or {}
        day = window.started.date().isoformat()
        prayed.setdefault(day, {})[window.name] = True
        self.store.set("prayed", prayed)
        self.lock_dismissed = True
        self.refresh_ui()
        self._schedule_wake()

    def dismiss_lock(self) -> None:
        self.lock_dismissed = True
        self.refresh_ui()

    def add_reminder(self, payload: dict) -> None:
        reminders = list(self.store.get("reminders") or [])
        reminders.append(
            new_reminder(
                payload["title"],
                payload.get("description") or "",
                payload.get("days") or "all",
                payload.get("hours") or "all",
                int(payload.get("frequency") or 60),
            )
        )
        self.store.set("reminders", reminders)
        self.refresh_ui()
        self._schedule_wake()

    def delete_reminder(self, reminder_id: str) -> None:
        reminders = [item for item in (self.store.get("reminders") or []) if item.get("id") != reminder_id]
        self.store.set("reminders", reminders)
        self.refresh_ui()
        self._schedule_wake()

    def tick(self) -> None:
        self.refresh_times()
        self.refresh_holidays()
        self._prune_logs()
        self._notify_prayers()
        self._notify_reminders()
        self.refresh_ui()
        self._schedule_wake()

    def _schedule_wake(self) -> None:
        if self._wake_job is not None:
            self.root.after_cancel(self._wake_job)
        wake = next_check_at(
            self.location,
            self.store.get("times") or {},
            self.store.get("prayed") or {},
            self.store.get("reminders") or [],
        )
        delay = max(1000, int((wake - datetime.now().astimezone()).total_seconds() * 1000))
        self._wake_job = self.root.after(delay, self.tick)

    def _prune_logs(self) -> None:
        keep_after = (date.today() - timedelta(days=3)).isoformat()
        changed = False
        for key in ("prayed", "notify_log", "times"):
            bucket = self.store.get(key) or {}
            trimmed = {day: value for day, value in bucket.items() if day >= keep_after}
            if trimmed != bucket:
                self.store.state[key] = trimmed
                changed = True
        if changed:
            self.store.save()

    def _day_log(self, day: str) -> dict:
        log = self.store.get("notify_log") or {}
        entry = log.get(day) or {"pre": [], "start": [], "nudge": {}}
        entry.setdefault("pre", [])
        entry.setdefault("start", [])
        entry.setdefault("nudge", {})
        log[day] = entry
        self.store.state["notify_log"] = log
        return entry

    def _notify_prayers(self) -> None:
        if not self.location:
            return
        now = now_in(self.location)
        times = self.store.get("times") or {}
        tz = zone_for(self.location.timezone)
        today = times_for(times.get(now.date().isoformat()), now.date(), tz)
        tomorrow_date = now.date() + timedelta(days=1)
        tomorrow = times_for(times.get(tomorrow_date.isoformat()), tomorrow_date, tz)
        changed = False
        upcoming = [(name, when, now.date().isoformat()) for name, when in today.items() if name != "Sunrise"]
        if "Fajr" in tomorrow:
            upcoming.append(("Fajr", tomorrow["Fajr"], tomorrow_date.isoformat()))
        for name, when, key in upcoming:
            delta = (when - now).total_seconds()
            target_log = self._day_log(key)
            if 0 < delta <= 15 * 60 and name not in target_log["pre"]:
                minutes = max(1, int(delta // 60))
                self.notifier.send(f"{name} in {minutes} minutes", "Prepare for prayer.")
                target_log["pre"].append(name)
                changed = True
            if -5 * 60 <= delta <= 0 and name not in target_log["start"]:
                self.notifier.send(f"{name} has begun", f"It is time for {name}.")
                target_log["start"].append(name)
                changed = True
        window = current_window(times, self.location, now)
        if window:
            prayed = bool(((self.store.get("prayed") or {}).get(window.started.date().isoformat()) or {}).get(window.name))
            elapsed = window.elapsed_minutes(now)
            slot = elapsed // 15
            start_log = self._day_log(window.started.date().isoformat())
            last_slot = int(start_log["nudge"].get(window.name, 0))
            if not prayed and slot >= 1 and slot > last_slot:
                self.notifier.send(
                    f"{window.name} reminder",
                    f"It has been {elapsed} minutes since {window.name} started.",
                )
                start_log["nudge"][window.name] = slot
                changed = True
        if changed:
            self.store.save()

    def _notify_reminders(self) -> None:
        now = datetime.now().astimezone()
        reminders = list(self.store.get("reminders") or [])
        changed = False
        for reminder in reminders:
            if is_due(reminder, now):
                self.notifier.send(reminder.get("title") or "Reminder", reminder.get("description") or "Reminder")
                reminder["last_fired"] = now.isoformat()
                changed = True
        if changed:
            self.store.set("reminders", reminders)

    def _start_instance_server(self) -> None:
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", INSTANCE_PORT))
        server.listen(1)
        server.settimeout(0.4)

        def loop() -> None:
            while True:
                try:
                    client, _ = server.accept()
                except OSError:
                    continue
                try:
                    client.recv(16)
                finally:
                    client.close()
                self._post(self.show_main)

        threading.Thread(target=loop, daemon=True).start()
        self._instance_server = server


def already_running() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", INSTANCE_PORT), timeout=0.2) as client:
            client.sendall(b"show")
        return True
    except OSError:
        return False


def run() -> int:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except Exception:
        pass
    if already_running():
        return 0
    SalahRemindApp().run()
    return 0
