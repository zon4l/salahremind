from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TEMP = Path(tempfile.mkdtemp(prefix="salahremind-enrich-"))
os.environ["APPDATA"] = str(TEMP)

state_dir = TEMP / "SalahRemind"
state_dir.mkdir(parents=True)
(state_dir / "state.json").write_text(
    json.dumps(
        {
            "location": {
                "query": "Singapore, Singapore",
                "label": "Singapore",
                "latitude": 1.2899175,
                "longitude": 103.8519072,
                "timezone": "Asia/Singapore",
            },
            "times": {},
            "prayed": {},
            "notify_log": {},
            "reminders": [],
            "holidays": {},
        }
    ),
    encoding="utf-8",
)

from salahremind.app import SalahRemindApp


def wait_until(app, predicate, timeout=30.0, label="condition"):
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.root.update()
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError(f"Timed out waiting for {label}")


def main() -> int:
    import salahremind.app as app_module

    app_module.enable_startup = lambda: None

    app = SalahRemindApp()
    wait_until(app, lambda: app.location is not None and bool(app.location.country_code), label="country enrich")
    assert app.location.country_code == "SG"
    wait_until(app, lambda: bool(app.store.get("times")), label="times after enrich")
    wait_until(app, lambda: bool(app._holiday_map()), label="holidays after enrich")
    saved = json.loads((state_dir / "state.json").read_text(encoding="utf-8"))
    assert saved["location"]["country_code"] == "SG"
    app.quit()
    print("enrich ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
