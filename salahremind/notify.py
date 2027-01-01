from __future__ import annotations

from pathlib import Path

from salahremind import APP_ID, APP_NAME


class Notifier:
    def __init__(self, tray=None, icon_path: Path | None = None) -> None:
        self.tray = tray
        self.icon_path = icon_path
        self._toaster = None
        self._setup()

    def _setup(self) -> None:
        try:
            from windows_toasts import InteractableWindowsToaster, WindowsToaster
            from windows_toasts.register_hkey_aumid import register_hkey

            register_hkey(APP_ID, APP_NAME, self.icon_path if self.icon_path and self.icon_path.exists() else None)
            try:
                self._toaster = InteractableWindowsToaster(APP_NAME, APP_ID)
            except Exception:
                self._toaster = WindowsToaster(APP_NAME)
        except Exception:
            self._toaster = None

    def send(self, title: str, body: str) -> None:
        if self._toaster is not None:
            try:
                from windows_toasts import Toast

                toast = Toast()
                toast.text_fields = [title, body]
                self._toaster.show_toast(toast)
                return
            except Exception:
                pass
        if self.tray is not None and hasattr(self.tray, "set_tooltip"):
            self.tray.set_tooltip(f"{title}: {body}")
