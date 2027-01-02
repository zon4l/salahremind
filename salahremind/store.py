from __future__ import annotations

import json
import os
from copy import deepcopy
from pathlib import Path
from typing import Any


DEFAULT_STATE: dict[str, Any] = {
    "location": None,
    "times": {},
    "prayed": {},
    "notify_log": {},
    "reminders": [],
    "holidays": {},
    "school": "hanafi",
    "started_hidden": False,
}


def data_dir() -> Path:
    root = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    path = root / "SalahRemind"
    path.mkdir(parents=True, exist_ok=True)
    return path


def state_path() -> Path:
    return data_dir() / "state.json"


class Store:
    def __init__(self) -> None:
        self.path = state_path()
        self.state = deepcopy(DEFAULT_STATE)
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(raw, dict):
            return
        merged = deepcopy(DEFAULT_STATE)
        merged.update(raw)
        for key in ("times", "prayed", "notify_log", "holidays"):
            if not isinstance(merged.get(key), dict):
                merged[key] = {}
        if not isinstance(merged.get("reminders"), list):
            merged["reminders"] = []
        school = str(merged.get("school") or "hanafi").strip().lower()
        merged["school"] = "shafi" if "shafi" in school else "hanafi"
        self.state = merged

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def get(self, key: str, default: Any = None) -> Any:
        return self.state.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.state[key] = value
        self.save()
