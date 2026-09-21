# -*- coding: utf-8 -*-
from __future__ import annotations

import ctypes
from ctypes import wintypes

from app.qtcompat import QAbstractNativeEventFilter, QObject, QWidget, pyqtSignal

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
HOTKEY_ID = 1

_VK_MAP = {
    "F1": 0x70,
    "F2": 0x71,
    "F3": 0x72,
    "F4": 0x73,
    "F5": 0x74,
    "F6": 0x75,
    "F7": 0x76,
    "F8": 0x77,
    "F9": 0x78,
    "F10": 0x79,
    "F11": 0x7A,
    "F12": 0x7B,
}


def parse_hotkey(text: str) -> tuple[int, int]:
    mods = 0
    key = ""
    for part in str(text or "").replace(" ", "").split("+"):
        token = part.strip()
        if not token:
            continue
        low = token.lower()
        if low in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif low == "alt":
            mods |= MOD_ALT
        elif low == "shift":
            mods |= MOD_SHIFT
        elif low in ("win", "meta"):
            mods |= MOD_WIN
        else:
            key = token.upper()
    if not key:
        raise ValueError("快捷键缺少主键")
    if key in _VK_MAP:
        vk = _VK_MAP[key]
    elif len(key) == 1:
        vk = ord(key)
    else:
        raise ValueError(f"不支持的键：{key}")
    if mods == 0 and key not in _VK_MAP:
        raise ValueError("至少加一个 Ctrl / Alt / Shift")
    return mods, vk


class _HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, callback) -> None:
        super().__init__()
        self._callback = callback

    def nativeEventFilter(self, event_type, message):
        try:
            kind = bytes(event_type).decode("ascii", errors="ignore")
        except Exception:
            kind = str(event_type)
        if kind not in ("windows_generic_MSG", "windows_dispatcher_MSG"):
            return False, 0
        try:
            msg = wintypes.MSG.from_address(int(message))
        except (TypeError, ValueError):
            return False, 0
        if msg.message == WM_HOTKEY and int(msg.wParam) == HOTKEY_ID:
            self._callback()
            return True, 1
        return False, 0


class GlobalHotkey(QObject):
    pressed = pyqtSignal()

    def __init__(self, host: QWidget) -> None:
        super().__init__(host)
        self._host = host
        self._filter = _HotkeyFilter(self.pressed.emit)
        self._registered = False

    def bind(self, app, combo: str) -> None:
        self.unbind()
        mods, vk = parse_hotkey(combo)
        hwnd = int(self._host.winId())
        ok = ctypes.windll.user32.RegisterHotKey(hwnd, HOTKEY_ID, mods | MOD_NOREPEAT, vk)
        if not ok:
            ok = ctypes.windll.user32.RegisterHotKey(0, HOTKEY_ID, mods | MOD_NOREPEAT, vk)
            self._hwnd = 0 if ok else hwnd
        else:
            self._hwnd = hwnd
        if not ok:
            raise RuntimeError("快捷键被别的软件占用了，换一组。")
        self._registered = True
        app.installNativeEventFilter(self._filter)

    def unbind(self) -> None:
        if not self._registered:
            return
        hwnd = getattr(self, "_hwnd", int(self._host.winId()))
        ctypes.windll.user32.UnregisterHotKey(hwnd, HOTKEY_ID)
        self._registered = False
