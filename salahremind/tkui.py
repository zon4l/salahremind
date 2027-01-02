from __future__ import annotations

import tkinter as tk
from calendar import Calendar
from datetime import date
from typing import Callable

from salahremind.prayers import PRAYERS, SCHOOL_LABELS, format_elapsed
from salahremind.reminders import DAY_CHOICES, FREQUENCIES, HOUR_CHOICES, schedule_label

BG = "#1A1E1C"
CARD = "#232926"
INK = "#E6E1D6"
MUTED = "#9AA39A"
SOFT = "#C5C0B4"
ACCENT = "#8FB9A8"
ACCENT_INK = "#15201C"
LINE = "#323A36"
HOLIDAY_BG = "#3A3428"
HOLIDAY_INK = "#E8D7B0"
DANGER = "#D4A094"
GHOST = "#2A312E"
FIELD = "#151917"


def _font(size: int, weight: str = "normal") -> tuple:
    return ("Segoe UI", size, weight)


def _location_header(parent, app, wraplength: int) -> tk.Label:
    top = tk.Frame(parent, bg=BG)
    top.pack(fill="x")
    top.columnconfigure(0, weight=1, uniform="place")
    top.columnconfigure(1, weight=0)
    top.columnconfigure(2, weight=1, uniform="place")
    tk.Frame(top, bg=BG).grid(row=0, column=0, sticky="ew")
    place = tk.Label(
        top,
        text="",
        bg=BG,
        fg=SOFT,
        font=_font(10),
        wraplength=wraplength,
        justify="center",
        anchor="center",
    )
    place.grid(row=0, column=1)
    right = tk.Frame(top, bg=BG)
    right.grid(row=0, column=2, sticky="ew")
    change = tk.Label(right, text="Change", bg=BG, fg=ACCENT, font=_font(9, "bold"), cursor="hand2")
    change.pack(side="right")
    change.bind("<Button-1>", lambda _e: app.begin_change_location())
    return place


class Shell(tk.Toplevel):
    def __init__(self, master: tk.Tk, compact: bool, app) -> None:
        super().__init__(master)
        self.compact = compact
        self.app = app
        self.tab = "prayer"
        self._drag = None
        self.title("SalahRemind")
        self.configure(bg=BG)
        self.overrideredirect(True)
        self.attributes("-topmost", compact)
        width, height = (360, 680) if compact else (440, 760)
        self.geometry(f"{width}x{height}")
        self.protocol("WM_DELETE_WINDOW", self.hide_to_tray)
        self.bind("<Escape>", lambda _e: self.hide_to_tray())
        if compact:
            self.bind("<FocusOut>", self._maybe_hide)

        self.chrome = tk.Frame(self, bg=BG, highlightbackground=LINE, highlightthickness=1)
        self.chrome.pack(fill="both", expand=True)

        bar = tk.Frame(self.chrome, bg=BG)
        bar.pack(fill="x", padx=14, pady=(12, 6))
        title = tk.Label(bar, text="SalahRemind", bg=BG, fg=ACCENT, font=_font(11, "bold"))
        title.pack(side="left")
        close = tk.Label(bar, text="×", bg=BG, fg=MUTED, font=_font(14), cursor="hand2")
        close.pack(side="right")
        close.bind("<Button-1>", lambda _e: self.hide_to_tray())
        if not compact:
            hide = tk.Label(bar, text="–", bg=BG, fg=MUTED, font=_font(14), cursor="hand2")
            hide.pack(side="right", padx=(0, 10))
            hide.bind("<Button-1>", lambda _e: self.hide_to_tray())
        for widget in (bar, title):
            widget.bind("<ButtonPress-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._on_drag)

        self.tabs = tk.Frame(self.chrome, bg=BG)
        self.tabs.pack(fill="x", padx=14)
        self.tab_btns = {}
        for name, label in (("prayer", "Prayer"), ("calendar", "Calendar"), ("reminders", "Reminders")):
            btn = tk.Label(self.tabs, text=label, bg=BG, fg=MUTED, font=_font(10, "bold"), cursor="hand2")
            btn.pack(side="left", padx=(0, 16), pady=(0, 8))
            btn.bind("<Button-1>", lambda _e, tab=name: self.show_tab(tab))
            self.tab_btns[name] = btn

        if compact:
            open_full = tk.Label(
                self.chrome,
                text="Open SalahRemind",
                bg=BG,
                fg=MUTED,
                font=_font(9),
                cursor="hand2",
                anchor="center",
                justify="center",
            )
            open_full.pack(side="bottom", fill="x", pady=(0, 10))
            open_full.bind("<Button-1>", lambda _e: app.show_main())

        self.body = tk.Frame(self.chrome, bg=BG)
        self.body.pack(fill="both", expand=True, padx=14, pady=(4, 12))

        self.lock = LockView(self.body, app)
        self.prayer = PrayerView(self.body, app, compact)
        self.calendar = CalendarView(self.body, app, compact)
        self.reminders = RemindersView(self.body, app, compact)
        self.show_tab("prayer")
        self.withdraw()

    def _start_drag(self, event) -> None:
        self._drag = (event.x_root - self.winfo_x(), event.y_root - self.winfo_y())

    def _on_drag(self, event) -> None:
        if self._drag:
            self.geometry(f"+{event.x_root - self._drag[0]}+{event.y_root - self._drag[1]}")

    def _maybe_hide(self, _event) -> None:
        if self.compact and self.winfo_viewable() and self.focus_displayof() is None:
            self.after(120, self._hide_if_unfocused)

    def _hide_if_unfocused(self) -> None:
        if self.compact and self.winfo_viewable():
            try:
                focused = self.focus_get()
            except KeyError:
                focused = None
            if focused is None or focused.winfo_toplevel() is not self:
                self.hide_to_tray()

    def hide_to_tray(self) -> None:
        self.withdraw()
        if self.compact:
            self.app.note_flyout_closed()
        self.app.refresh_ui()

    def show_tab(self, name: str) -> None:
        self.tab = name
        for tab, btn in self.tab_btns.items():
            btn.configure(fg=ACCENT if tab == name else MUTED)
        self.render(self.app.snapshot())

    def render(self, snap: dict) -> None:
        for view in (self.lock, self.prayer, self.calendar, self.reminders):
            view.pack_forget()
        self.lock.render(snap)
        self.prayer.render(snap)
        self.calendar.render(snap)
        self.reminders.render(snap)
        if snap.get("show_lock"):
            self.tabs.pack_forget()
            self.lock.pack(fill="both", expand=True)
            return
        self.tabs.pack(fill="x", padx=14, before=self.body)
        view = {"prayer": self.prayer, "calendar": self.calendar, "reminders": self.reminders}[self.tab]
        view.pack(fill="both", expand=True)

    def place_near_tray(self) -> None:
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"+{sw - self.winfo_width() - 16}+{sh - self.winfo_height() - 56}")


class LockView(tk.Frame):
    def __init__(self, master, app) -> None:
        super().__init__(master, bg=BG)
        self.app = app
        tk.Label(self, text="PRAYER TIME", bg=BG, fg=MUTED, font=_font(9)).pack(pady=(80, 8))
        self.name = tk.Label(self, text="", bg=BG, fg=INK, font=_font(28, "bold"))
        self.name.pack()
        self.body = tk.Label(self, text="", bg=BG, fg=SOFT, font=_font(12), justify="center")
        self.body.pack(pady=12)
        yes = tk.Label(self, text="I have prayed", bg=ACCENT, fg=ACCENT_INK, font=_font(11, "bold"), pady=10, cursor="hand2")
        yes.pack(fill="x", pady=(24, 8))
        yes.bind("<Button-1>", lambda _e: app.mark_prayed())
        no = tk.Label(self, text="Not yet", bg=GHOST, fg=INK, font=_font(11, "bold"), pady=10, cursor="hand2")
        no.pack(fill="x")
        no.bind("<Button-1>", lambda _e: app.dismiss_lock())

    def render(self, snap: dict) -> None:
        window = snap.get("window") or {}
        self.name.configure(text=window.get("name") or "Prayer")
        self.body.configure(text=format_elapsed(int(window.get("elapsed") or 0)))


class LocationForm(tk.Frame):
    def __init__(self, master, app, compact: bool) -> None:
        super().__init__(master, bg=BG)
        self.app = app
        self._seeded = False
        tk.Label(self, text="Where are you?", bg=BG, fg=INK, font=_font(20 if not compact else 14, "bold")).pack(anchor="w")
        tk.Label(self, text="City, postcode, or address. Saved until you change it.", bg=BG, fg=MUTED, font=_font(9)).pack(anchor="w", pady=(4, 10))
        self.entry = tk.Entry(
            self,
            bg=FIELD,
            fg=INK,
            insertbackground=INK,
            relief="flat",
            font=_font(11),
            highlightthickness=1,
            highlightbackground=LINE,
            highlightcolor=ACCENT,
        )
        self.entry.pack(fill="x", ipady=8)
        self.entry.bind("<Return>", lambda _e: self.submit())
        self.error = tk.Label(self, text="", bg=BG, fg=DANGER, font=_font(9), wraplength=360, justify="left")
        self.error.pack(anchor="w", pady=(6, 0))
        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", pady=(10, 0))
        save = tk.Label(row, text="Save location", bg=ACCENT, fg=ACCENT_INK, font=_font(10, "bold"), pady=8, cursor="hand2")
        save.pack(side="left", fill="x", expand=True)
        save.bind("<Button-1>", lambda _e: self.submit())
        self.cancel = tk.Label(row, text="Cancel", bg=GHOST, fg=INK, font=_font(10, "bold"), pady=8, cursor="hand2")
        self.cancel.bind("<Button-1>", lambda _e: app.cancel_change_location())

    def submit(self) -> None:
        self.app.save_location(self.entry.get())

    def render(self, snap: dict) -> None:
        if not self._seeded and snap.get("location_query"):
            self.entry.delete(0, "end")
            self.entry.insert(0, snap.get("location_query") or "")
            self._seeded = True
        if not snap.get("editing_location") and not snap.get("needs_location"):
            self._seeded = False
        self.error.configure(text=snap.get("location_error") or snap.get("busy_message") or "")
        if snap.get("can_cancel_location"):
            self.cancel.pack(side="left", fill="x", expand=True, padx=(8, 0))
        else:
            self.cancel.pack_forget()


class PrayerView(tk.Frame):
    def __init__(self, master, app, compact: bool) -> None:
        super().__init__(master, bg=BG)
        self.app = app
        self.form = LocationForm(self, app, compact)
        self.board = tk.Frame(self, bg=BG)
        self.place = _location_header(self.board, app, 220 if compact else 280)
        self.kicker = tk.Label(self.board, text="NEXT", bg=BG, fg=MUTED, font=_font(9))
        self.kicker.pack(anchor="w", pady=(12, 0))
        self.hero = tk.Label(self.board, text="", bg=BG, fg=INK, font=_font(26, "bold"))
        self.hero.pack(anchor="w")
        self.meta = tk.Label(self.board, text="", bg=BG, fg=SOFT, font=_font(11))
        self.meta.pack(anchor="w", pady=(0, 10))
        self.rows = {}
        for name in PRAYERS:
            row = tk.Frame(self.board, bg=CARD, highlightbackground=LINE, highlightthickness=1)
            row.pack(fill="x", pady=3)
            left = tk.Label(row, text=name, bg=CARD, fg=INK, font=_font(11), padx=10, pady=7)
            left.pack(side="left")
            right = tk.Label(row, text="", bg=CARD, fg=INK, font=_font(11), padx=10)
            right.pack(side="right")
            self.rows[name] = (row, left, right)
        self.extra = tk.Label(self.board, text="", bg=BG, fg=MUTED, font=_font(9), justify="left")
        self.extra.pack(anchor="w", pady=(8, 0))
        school_row = tk.Frame(self.board, bg=BG)
        school_row.pack(fill="x", pady=(10, 0))
        tk.Label(school_row, text="Asr", bg=BG, fg=MUTED, font=_font(9)).pack(side="left", padx=(0, 8))
        self.school_btns = {}
        for key, label in SCHOOL_LABELS.items():
            btn = tk.Label(school_row, text=label, bg=GHOST, fg=SOFT, font=_font(8, "bold"), padx=8, pady=5, cursor="hand2")
            btn.pack(side="left", padx=(0, 6))
            btn.bind("<Button-1>", lambda _e, value=key: app.set_school(value))
            self.school_btns[key] = btn

    def render(self, snap: dict) -> None:
        self.form.pack_forget()
        self.board.pack_forget()
        if snap.get("needs_location") or snap.get("editing_location"):
            self.form.pack(fill="both", expand=True)
            self.form.render(snap)
            return
        self.board.pack(fill="both", expand=True)
        self.place.configure(text=snap.get("location_label") or "")
        window = snap.get("window")
        nxt = snap.get("next")
        if window and snap.get("prayed_current"):
            self.kicker.configure(text="PRAYED")
            self.hero.configure(text=window["name"])
            self.meta.configure(text="Marked as prayed")
        elif nxt:
            self.kicker.configure(text="NEXT")
            self.hero.configure(text=nxt["name"])
            self.meta.configure(text=f"{nxt['clock']}   ·   in {nxt['remaining']}")
        elif snap.get("loading_times"):
            self.kicker.configure(text="TODAY")
            self.hero.configure(text="Prayer")
            self.meta.configure(text="Loading prayer times…")
        else:
            self.kicker.configure(text="TODAY")
            self.hero.configure(text="Prayer")
            self.meta.configure(text=snap.get("times_error") or "Times unavailable")
        current = window["name"] if window else None
        times = snap.get("today_times") or {}
        for name, (row, left, right) in self.rows.items():
            active = name == current
            bg = "#2C3B35" if active else CARD
            row.configure(bg=bg, highlightbackground="#4A655A" if active else LINE)
            left.configure(bg=bg)
            right.configure(bg=bg, text=times.get(name, "—"))
        sunrise = times.get("Sunrise")
        school_label = snap.get("school_label") or "Hanafi"
        extra = f"Sunrise  {sunrise}\nUmm Al-Qura  ·  {school_label}" if sunrise else f"Umm Al-Qura  ·  {school_label}"
        if snap.get("times_error") and times:
            extra = f"{snap['times_error']}\n{extra}"
        self.extra.configure(text=extra)
        current_school = snap.get("school") or "hanafi"
        for key, btn in self.school_btns.items():
            active = key == current_school
            btn.configure(bg=ACCENT if active else GHOST, fg=ACCENT_INK if active else SOFT)


class CalendarView(tk.Frame):
    def __init__(self, master, app, compact: bool) -> None:
        super().__init__(master, bg=BG)
        self.app = app
        self.compact = compact
        today = date.today()
        self.year = today.year
        self.month = today.month
        self.selected = today.isoformat()
        self.form = LocationForm(self, app, compact)
        self.board = tk.Frame(self, bg=BG)
        self.place = _location_header(self.board, app, 220 if compact else 280)
        nav = tk.Frame(self.board, bg=BG)
        nav.pack(fill="x", pady=(10, 6))
        prev = tk.Label(nav, text="‹", bg=BG, fg=INK, font=_font(16), cursor="hand2")
        prev.pack(side="left")
        prev.bind("<Button-1>", lambda _e: self.shift(-1))
        self.month_label = tk.Label(nav, text="", bg=BG, fg=INK, font=_font(11, "bold"))
        self.month_label.pack(side="left", expand=True)
        nxt = tk.Label(nav, text="›", bg=BG, fg=INK, font=_font(16), cursor="hand2")
        nxt.pack(side="right")
        nxt.bind("<Button-1>", lambda _e: self.shift(1))
        week = tk.Frame(self.board, bg=BG)
        week.pack(fill="x")
        for name in ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"):
            tk.Label(week, text=name, bg=BG, fg=MUTED, font=_font(8), width=4).pack(side="left", expand=True)
        self.grid = tk.Frame(self.board, bg=BG)
        self.grid.pack(fill="x", pady=4)
        self.cells: list[tk.Label] = []
        for _ in range(42):
            cell = tk.Label(self.grid, text="", bg=CARD, fg=INK, font=_font(9, "bold"), width=4, pady=3 if compact else 4)
            cell.bind("<Button-1>", lambda _e, widget=cell: self.select(widget))
            self.cells.append(cell)
        self.detail = tk.Label(self.board, text="", bg=BG, fg=SOFT, font=_font(10), wraplength=360, justify="left")
        self.detail.pack(anchor="w", pady=(8, 4))
        self.holidays = tk.Label(self.board, text="", bg=BG, fg=MUTED, font=_font(9), justify="left")
        self.holidays.pack(anchor="w")
        self.status = tk.Label(self.board, text="", bg=BG, fg=MUTED, font=_font(9))
        self.status.pack(anchor="w", pady=(6, 0))

    def shift(self, delta: int) -> None:
        month = self.month + delta
        year = self.year
        if month < 1:
            month = 12
            year -= 1
        elif month > 12:
            month = 1
            year += 1
        self.month, self.year = month, year
        self.app.on_calendar_month(year, month)
        self.render(self.app.snapshot())

    def select(self, cell: tk.Label) -> None:
        stamp = getattr(cell, "stamp", "")
        if stamp:
            self.selected = stamp
            self.render(self.app.snapshot())

    def render(self, snap: dict) -> None:
        self.form.pack_forget()
        self.board.pack_forget()
        if snap.get("needs_location") or snap.get("editing_location"):
            self.form.pack(fill="both", expand=True)
            self.form.render(snap)
            return
        self.board.pack(fill="both", expand=True)
        self.place.configure(text=snap.get("location_label") or "")
        holidays = snap.get("holidays") or {}
        today = snap.get("today") or date.today().isoformat()
        self.month_label.configure(text=date(self.year, self.month, 1).strftime("%B %Y"))
        weeks = Calendar(firstweekday=0).monthdatescalendar(self.year, self.month)
        days = [day for week in weeks for day in week]
        for index, cell in enumerate(self.cells):
            if index >= len(days):
                cell.grid_forget()
                continue
            day = days[index]
            stamp = day.isoformat()
            cell.stamp = stamp
            holiday = stamp in holidays
            outside = day.month != self.month
            bg = HOLIDAY_BG if holiday else CARD
            fg = HOLIDAY_INK if holiday else (MUTED if outside else INK)
            if stamp == self.selected or stamp == today:
                cell.configure(highlightbackground=ACCENT, highlightthickness=1)
            else:
                cell.configure(highlightthickness=0)
            cell.configure(text=str(day.day), bg=bg, fg=fg)
            cell.grid(row=index // 7, column=index % 7, padx=2, pady=2, sticky="nsew")
        for col in range(7):
            self.grid.grid_columnconfigure(col, weight=1)
        names = holidays.get(self.selected) or []
        self.detail.configure(text=" · ".join(names))
        lines = []
        prefix = f"{self.year:04d}-{self.month:02d}-"
        for stamp, items in sorted(holidays.items()):
            if stamp.startswith(prefix):
                lines.append(f"{int(stamp[-2:])}  {' · '.join(items)}")
        self.holidays.configure(text="\n".join(lines) if lines else "No public holidays this month.")
        self.status.configure(text=snap.get("holiday_error") or ("Loading public holidays…" if snap.get("loading_holidays") else ""))


class RemindersView(tk.Frame):
    def __init__(self, master, app, compact: bool) -> None:
        super().__init__(master, bg=BG)
        self.app = app
        self.creating = False
        self._list_key = None
        header = tk.Frame(self, bg=BG)
        header.pack(fill="x")
        tk.Label(header, text="Reminders", bg=BG, fg=SOFT, font=_font(10)).pack(side="left")
        self.new_btn = tk.Label(header, text="New", bg=BG, fg=ACCENT, font=_font(9, "bold"), cursor="hand2")
        self.new_btn.pack(side="right")
        self.new_btn.bind("<Button-1>", lambda _e: self.show_form())
        self.list = tk.Frame(self, bg=BG)
        self.list.pack(fill="both", expand=True, pady=(8, 0))
        self.form = tk.Frame(self, bg=BG)
        self.title = tk.Entry(
            self.form,
            bg=FIELD,
            fg=INK,
            insertbackground=INK,
            relief="flat",
            font=_font(11),
            highlightthickness=1,
            highlightbackground=LINE,
            highlightcolor=ACCENT,
        )
        self.desc = tk.Text(
            self.form,
            bg=FIELD,
            fg=INK,
            insertbackground=INK,
            relief="flat",
            font=_font(10),
            height=3,
            highlightthickness=1,
            highlightbackground=LINE,
            highlightcolor=ACCENT,
        )
        self.days = tk.StringVar(value="all")
        self.hours = tk.StringVar(value="all")
        self.freq = tk.StringVar(value="60")
        self.error = tk.Label(self.form, text="", bg=BG, fg=DANGER, font=_font(9))
        self._build_form()

    def _choice_row(self, parent, label: str, variable: tk.StringVar, choices) -> None:
        tk.Label(parent, text=label, bg=BG, fg=MUTED, font=_font(9)).pack(anchor="w", pady=(8, 4))
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x")
        buttons = []

        def refresh() -> None:
            for key, btn in buttons:
                active = variable.get() == key
                btn.configure(bg=ACCENT if active else GHOST, fg=ACCENT_INK if active else SOFT)

        for key, text in choices:
            btn = tk.Label(row, text=text, bg=GHOST, fg=SOFT, font=_font(8, "bold"), padx=8, pady=5, cursor="hand2")
            btn.pack(side="left", padx=(0, 6))
            btn.bind("<Button-1>", lambda _e, value=key: (variable.set(value), refresh()))
            buttons.append((key, btn))
        refresh()
        variable.trace_add("write", lambda *_: refresh())

    def _build_form(self) -> None:
        self.title.pack(fill="x", ipady=7)
        self.desc.pack(fill="x", pady=(8, 0))
        self._choice_row(self.form, "Days", self.days, DAY_CHOICES)
        self._choice_row(self.form, "Hours", self.hours, HOUR_CHOICES)
        self._choice_row(self.form, "Every", self.freq, tuple((str(v), label) for v, label in FREQUENCIES))
        self.error.pack(anchor="w", pady=(8, 0))
        row = tk.Frame(self.form, bg=BG)
        row.pack(fill="x", pady=(10, 0))
        save = tk.Label(row, text="Save reminder", bg=ACCENT, fg=ACCENT_INK, font=_font(10, "bold"), pady=8, cursor="hand2")
        save.pack(side="left", fill="x", expand=True)
        save.bind("<Button-1>", lambda _e: self.save())
        cancel = tk.Label(row, text="Cancel", bg=GHOST, fg=INK, font=_font(10, "bold"), pady=8, cursor="hand2")
        cancel.pack(side="left", fill="x", expand=True, padx=(8, 0))
        cancel.bind("<Button-1>", lambda _e: self.show_list())

    def show_form(self) -> None:
        self.creating = True
        self.list.pack_forget()
        self.new_btn.pack_forget()
        self.form.pack(fill="both", expand=True, pady=(8, 0))
        self.title.delete(0, "end")
        self.desc.delete("1.0", "end")
        self.days.set("all")
        self.hours.set("all")
        self.freq.set("60")
        self.error.configure(text="")

    def show_list(self) -> None:
        self.creating = False
        self.form.pack_forget()
        self.new_btn.pack(side="right")
        self.list.pack(fill="both", expand=True, pady=(8, 0))

    def save(self) -> None:
        title = self.title.get().strip()
        if not title:
            self.error.configure(text="A title is required.")
            return
        self.app.add_reminder(
            {
                "title": title,
                "description": self.desc.get("1.0", "end").strip(),
                "days": self.days.get(),
                "hours": self.hours.get(),
                "frequency": int(self.freq.get()),
            }
        )
        self.show_list()

    def render(self, snap: dict) -> None:
        if self.creating:
            return
        reminders = snap.get("reminders") or []
        key = tuple(
            (
                item.get("id"),
                item.get("title"),
                item.get("description"),
                item.get("days"),
                item.get("hours"),
                item.get("frequency"),
            )
            for item in reminders
        )
        if key == self._list_key:
            return
        self._list_key = key
        for child in self.list.winfo_children():
            child.destroy()
        if not reminders:
            tk.Label(self.list, text="No reminders yet.", bg=BG, fg=MUTED, font=_font(10)).pack(anchor="w")
            return
        for reminder in reminders:
            card = tk.Frame(self.list, bg=CARD, highlightbackground=LINE, highlightthickness=1)
            card.pack(fill="x", pady=4)
            top = tk.Frame(card, bg=CARD)
            top.pack(fill="x", padx=10, pady=(8, 0))
            tk.Label(top, text=reminder.get("title") or "Reminder", bg=CARD, fg=INK, font=_font(10, "bold")).pack(side="left")
            remove = tk.Label(top, text="Remove", bg=CARD, fg=DANGER, font=_font(8), cursor="hand2")
            remove.pack(side="right")
            remove.bind("<Button-1>", lambda _e, rid=reminder.get("id"): self.app.delete_reminder(rid))
            if reminder.get("description"):
                tk.Label(card, text=reminder["description"], bg=CARD, fg=MUTED, font=_font(9), wraplength=340, justify="left").pack(anchor="w", padx=10)
            tk.Label(card, text=schedule_label(reminder), bg=CARD, fg=MUTED, font=_font(8)).pack(anchor="w", padx=10, pady=(2, 8))
