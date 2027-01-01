from __future__ import annotations

import ctypes
import threading
import time
from ctypes import wintypes
from pathlib import Path

user32 = ctypes.windll.user32
shell32 = ctypes.windll.shell32
kernel32 = ctypes.windll.kernel32

WM_USER = 0x0400
WM_TRAY = WM_USER + 21
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002
NIM_ADD = 0x0000
NIM_MODIFY = 0x0001
NIM_DELETE = 0x0002
NIF_MESSAGE = 0x0001
NIF_ICON = 0x0002
NIF_TIP = 0x0004
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
TPM_RIGHTBUTTON = 0x0002
TPM_RETURNCMD = 0x0100
MF_STRING = 0x0000
MF_SEPARATOR = 0x0800
IDI_APPLICATION = 32512
CS_DBLCLKS = 0x0008

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

user32.DefWindowProcW.restype = LRESULT
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = ctypes.c_int
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.GetDoubleClickTime.restype = wintypes.UINT


class ClickGate:
    def __init__(self, double_ms: int | None = None) -> None:
        self.double_ms = int(double_ms or user32.GetDoubleClickTime() or 500)
        self._last_up = 0.0
        self._armed = False
        self._swallow_up = False

    def on_up(self, now_ms: float | None = None) -> str | None:
        now = time.monotonic() * 1000 if now_ms is None else now_ms
        if self._swallow_up:
            self._swallow_up = False
            return None
        if self._armed and (now - self._last_up) <= self.double_ms:
            self._armed = False
            self._last_up = 0.0
            return "double"
        self._last_up = now
        self._armed = True
        return "arm"

    def on_double(self) -> str:
        self._armed = False
        self._last_up = 0.0
        self._swallow_up = True
        return "double"

    def clear_arm(self) -> None:
        self._armed = False


class WNDCLASS(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


class NOTIFYICONDATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", ctypes.c_byte * 16),
        ("hBalloonIcon", wintypes.HICON),
    ]


class TrayIcon:
    def __init__(self, icon_path: Path, tooltip: str, on_single, on_double, on_open, on_quit) -> None:
        self.on_single = on_single
        self.on_double = on_double
        self.on_open = on_open
        self.on_quit = on_quit
        self.icon_path = icon_path
        self.tooltip = tooltip
        self._click_job = None
        self._schedule = None
        self._cancel = None
        self._post = None
        self._clicks = ClickGate()
        self.hicon = None
        self.hwnd = None
        self._nid = None
        self._wndproc = WNDPROC(self._proc)
        self.class_name = "SalahRemindTrayWindow"
        self._ready = threading.Event()
        self._thread = None
        self._error = None

    def bind_timers(self, schedule, cancel, post=None) -> None:
        self._schedule = schedule
        self._cancel = cancel
        self._post = post

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="SalahRemindTray", daemon=True)
        self._thread.start()
        if not self._ready.wait(5):
            raise RuntimeError("The tray icon could not be created.")
        if self._error:
            raise RuntimeError(self._error)

    def _load_icon(self, icon_path: Path):
        if icon_path.exists():
            handle = user32.LoadImageW(None, str(icon_path), IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
            if handle:
                return handle
        return user32.LoadIconW(None, IDI_APPLICATION)

    def _run(self) -> None:
        try:
            self.hicon = self._load_icon(self.icon_path)
            hinstance = kernel32.GetModuleHandleW(None)
            wndclass = WNDCLASS()
            wndclass.style = CS_DBLCLKS
            wndclass.lpfnWndProc = self._wndproc
            wndclass.hInstance = hinstance
            wndclass.lpszClassName = self.class_name
            user32.RegisterClassW(ctypes.byref(wndclass))
            self.hwnd = user32.CreateWindowExW(
                0,
                self.class_name,
                "SalahRemindTray",
                0,
                0,
                0,
                0,
                0,
                None,
                None,
                hinstance,
                None,
            )
            if not self.hwnd:
                raise RuntimeError("The tray window could not be created.")
            self._nid = NOTIFYICONDATA()
            self._nid.cbSize = ctypes.sizeof(NOTIFYICONDATA)
            self._nid.hWnd = self.hwnd
            self._nid.uID = 1
            self._nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
            self._nid.uCallbackMessage = WM_TRAY
            self._nid.hIcon = self.hicon
            self._nid.szTip = self.tooltip[:127]
            if not shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self._nid)):
                raise RuntimeError("The tray icon could not be added.")
        except Exception as exc:
            self._error = str(exc)
            self._ready.set()
            return
        self._ready.set()
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def set_tooltip(self, text: str) -> None:
        if self._nid is None:
            return
        self._nid.szTip = text[:127]
        shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self._nid))

    def destroy(self) -> None:
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None

    def _dispatch(self, callback) -> None:
        if self._post:
            self._post(callback)
        elif self._schedule:
            self._schedule(0, callback)
        else:
            callback()

    def _proc(self, hwnd, msg, wparam, lparam):
        if msg == WM_TRAY:
            if lparam == WM_LBUTTONUP:
                action = self._clicks.on_up()
                if action == "arm":
                    self._dispatch(self._arm_single)
                elif action == "double":
                    self._dispatch(self._handle_double)
            elif lparam == WM_LBUTTONDBLCLK:
                self._clicks.on_double()
                self._dispatch(self._handle_double)
            elif lparam == WM_RBUTTONUP:
                self._show_menu()
            return 0
        if msg == WM_CLOSE:
            if self._nid is not None:
                shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid))
            user32.DestroyWindow(hwnd)
            return 0
        if msg == WM_DESTROY:
            user32.PostQuitMessage(0)
            self.hwnd = None
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _arm_single(self) -> None:
        self._cancel_single()
        if self._schedule:
            self._click_job = self._schedule(self._clicks.double_ms, self._fire_single)

    def _cancel_single(self) -> None:
        if self._click_job is not None and self._cancel:
            self._cancel(self._click_job)
        self._click_job = None

    def _handle_double(self) -> None:
        self._cancel_single()
        self._clicks.clear_arm()
        self.on_double()

    def _fire_single(self) -> None:
        self._click_job = None
        self._clicks.clear_arm()
        self.on_single()

    def _show_menu(self) -> None:
        menu = user32.CreatePopupMenu()
        user32.AppendMenuW(menu, MF_STRING, 1, "Open SalahRemind")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, 2, "Quit")
        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        user32.SetForegroundWindow(self.hwnd)
        command = user32.TrackPopupMenu(
            menu, TPM_RIGHTBUTTON | TPM_RETURNCMD, point.x, point.y, 0, self.hwnd, None
        )
        user32.DestroyMenu(menu)
        if command == 1:
            self._dispatch(self.on_open)
        elif command == 2:
            self._dispatch(self.on_quit)
