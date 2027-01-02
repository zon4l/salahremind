<p align="center">
  <img src="docs/icon.png" width="92" alt="SalahRemind crescent icon">
</p>

<h1 align="center">SalahRemind</h1>

<p align="center">
  A quiet Windows tray companion for prayer times, a holiday calendar, and simple reminders.
</p>

<p align="center">
  <img alt="Windows" src="https://img.shields.io/badge/Windows-tray%20app-7EAE9C?style=flat-square&labelColor=1A1E1C">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.11%2B-7EAE9C?style=flat-square&labelColor=1A1E1C">
  <img alt="Umm Al-Qura" src="https://img.shields.io/badge/Times-Umm%20Al--Qura-7EAE9C?style=flat-square&labelColor=1A1E1C">
  <img alt="Asr" src="https://img.shields.io/badge/Asr-Hanafi%20%7C%20Shafi%27i-7EAE9C?style=flat-square&labelColor=1A1E1C">
</p>

<p align="center">
  <a href="https://github.com/zon4l/salahremind-windows">Download the Windows build</a>
  ·
  <a href="#quick-start">Run from source</a>
  ·
  <a href="#screens">Screens</a>
</p>

SalahRemind stays in the system tray, starts with Windows, and opens only when you need it. Set a location once, then use the same place for prayer times and the holiday calendar.

## Screens

<p align="center">
  <img src="docs/prayer.png" width="280" alt="Prayer screen with Hanafi Asr times">
  <img src="docs/lock.png" width="280" alt="Prayer lock asking whether the current prayer has been prayed">
  <img src="docs/calendar.png" width="280" alt="Calendar with public holidays for the saved location">
</p>

<p align="center">
  <img src="docs/flyout.png" width="240" alt="Compact tray flyout">
  <img src="docs/reminders.png" width="240" alt="Reminder list">
  <img src="docs/reminder-form.png" width="240" alt="New reminder form">
</p>

| Screen | What it does |
| --- | --- |
| **Prayer** | Today’s times, the next prayer, sunrise, and Hanafi or Shafi'i Asr |
| **Prayer lock** | Elapsed time since the current prayer began, with **I have prayed** and **Not yet** |
| **Calendar** | Month view with public holidays for the saved country |
| **Reminders** | Repeating notes on a chosen day, hour, and interval |

## Tray

| Action | Result |
| --- | --- |
| Single-click the tray icon | Compact flyout near the tray |
| Double-click the tray icon | Full window |
| Close either window | Hide back to the tray |
| Right-click → **Open SalahRemind** | Full window |
| Right-click → **Quit** | Exit the app |

## First launch

1. Enter a city, postcode, or address.
2. SalahRemind saves that place until you change it.
3. Prayer and Calendar share the same location.

Times use the **Umm Al-Qura** method. On Prayer, choose **Hanafi** or **Shafi'i** for Asr. The default is Hanafi.

<p align="center">
  <img src="docs/prayer.png" width="280" alt="Hanafi Asr at 5:29 PM">
  <img src="docs/prayer-shafi.png" width="280" alt="Shafi'i Asr at 4:33 PM">
</p>

## Prayer reminders

Until a prayer is marked as prayed, SalahRemind notifies you:

- 15 minutes before the prayer
- when the prayer begins
- every 15 minutes after that, with the elapsed time

Opening the app during a prayer shows the lock screen with the elapsed time. **I have prayed** clears that prayer. **Not yet** dismisses the lock until you open the window again. The lock also clears when the next prayer starts.

## Reminders

Each reminder has a title and an optional description. You can limit it to:

- all days, weekdays, or weekends
- all day, or 9–5
- every 15 minutes, 30 minutes, 1 hour, 2 hours, or 3 hours

## Quick start

Ready-to-run Windows files live in [zon4l/salahremind-windows](https://github.com/zon4l/salahremind-windows). Keep `SalahRemind.exe` and the `_internal` folder together, then run `SalahRemind.exe`.

To run from this source tree on Windows:

```bat
python -m pip install -r requirements.txt
run.bat
```

Or:

```bat
pythonw main.py
```

SalahRemind registers itself to start with Windows. Settings, cached times, and reminders are stored in `%APPDATA%\SalahRemind\state.json`.

## Tests

```bat
python tests\test_logic.py
python tests\test_app.py
python tests\test_enrich.py
python tests\test_live_ui.py
```

The live UI test needs a desktop session and writes preview images under `assets/`.

## Data sources

| Need | Service |
| --- | --- |
| Prayer times | [Aladhan](https://aladhan.com/) |
| Location search | [OpenStreetMap Nominatim](https://nominatim.openstreetmap.org/) |
| Public holidays | [Nager.Date](https://date.nager.at/) |

An internet connection is required to look up a new place, refresh prayer times, and load holidays.
