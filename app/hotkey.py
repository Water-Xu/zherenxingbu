# -*- coding: utf-8 -*-
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

from app.qtcompat import QAbstractNativeEventFilter, QObject, QTimer, QWidget, pyqtSignal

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

# Carbon / HIToolbox virtual key codes. Not ASCII.
_MAC_KEY = {
    "A": 0x00,
    "S": 0x01,
    "D": 0x02,
    "F": 0x03,
    "H": 0x04,
    "G": 0x05,
    "Z": 0x06,
    "X": 0x07,
    "C": 0x08,
    "V": 0x09,
    "B": 0x0B,
    "Q": 0x0C,
    "W": 0x0D,
    "E": 0x0E,
    "R": 0x0F,
    "Y": 0x10,
    "T": 0x11,
    "1": 0x12,
    "2": 0x13,
    "3": 0x14,
    "4": 0x15,
    "6": 0x16,
    "5": 0x17,
    "9": 0x19,
    "7": 0x1A,
    "8": 0x1C,
    "0": 0x1D,
    "O": 0x1F,
    "U": 0x20,
    "I": 0x22,
    "P": 0x23,
    "L": 0x25,
    "J": 0x26,
    "K": 0x28,
    "N": 0x2D,
    "M": 0x2E,
    "F5": 0x60,
    "F6": 0x61,
    "F7": 0x62,
    "F3": 0x63,
    "F8": 0x64,
    "F9": 0x65,
    "F11": 0x67,
    "F10": 0x6D,
    "F12": 0x6F,
    "F4": 0x76,
    "F2": 0x78,
    "F1": 0x7A,
}

_MAC_CMD = 1 << 8
_MAC_SHIFT = 1 << 9
_MAC_OPTION = 1 << 11
_MAC_CONTROL = 1 << 12
_NS_SHIFT = 1 << 17
_NS_CONTROL = 1 << 18
_NS_OPTION = 1 << 19
_NS_COMMAND = 1 << 20


def _parts(text: str) -> tuple:
    mods = []
    key = ""
    for part in str(text or "").replace(" ", "").split("+"):
        token = part.strip()
        if not token:
            continue
        low = token.lower()
        if low in ("ctrl", "control"):
            mods.append("ctrl")
        elif low == "alt":
            mods.append("alt")
        elif low == "shift":
            mods.append("shift")
        elif low in ("win", "meta", "cmd", "command"):
            mods.append("win")
        else:
            key = token.upper()
    return mods, key


def parse_hotkey(text: str) -> tuple:
    names, key = _parts(text)
    mods = 0
    if "ctrl" in names:
        mods |= MOD_CONTROL
    if "alt" in names:
        mods |= MOD_ALT
    if "shift" in names:
        mods |= MOD_SHIFT
    if "win" in names:
        mods |= MOD_WIN
    if not key:
        raise ValueError("快捷键缺少主键")
    if key in _VK_MAP:
        vk = _VK_MAP[key]
    elif len(key) == 1:
        vk = ord(key)
    else:
        raise ValueError("不支持的键：%s" % key)
    if mods == 0 and key not in _VK_MAP:
        raise ValueError("至少加一个 Ctrl / Alt / Shift")
    return mods, vk


def mac_hotkey(text: str) -> tuple:
    names, key = _parts(text)
    if not key:
        raise ValueError("快捷键缺少主键")
    if key not in _MAC_KEY:
        raise ValueError("不支持的键：%s" % key)
    mods = 0
    if "ctrl" in names:
        mods |= _MAC_CONTROL
    if "alt" in names:
        mods |= _MAC_OPTION
    if "shift" in names:
        mods |= _MAC_SHIFT
    if "win" in names:
        mods |= _MAC_CMD
    if mods == 0 and not key.startswith("F"):
        raise ValueError("至少加一个 Ctrl / Alt / Shift")
    return mods, _MAC_KEY[key]


def mac_ns_hotkey(text: str) -> tuple:
    names, key = _parts(text)
    if not key:
        raise ValueError("快捷键缺少主键")
    if key not in _MAC_KEY:
        raise ValueError("不支持的键：%s" % key)
    mods = 0
    if "ctrl" in names:
        mods |= _NS_CONTROL
    if "alt" in names:
        mods |= _NS_OPTION
    if "shift" in names:
        mods |= _NS_SHIFT
    if "win" in names:
        mods |= _NS_COMMAND
    if mods == 0 and not key.startswith("F"):
        raise ValueError("至少加一个 Ctrl / Alt / Shift")
    return mods, _MAC_KEY[key]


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
        self._mac_global = None
        self._mac_local = None
        self._mac_handlers = None

    def bind(self, app, combo: str) -> None:
        self.unbind()
        if sys.platform == "darwin":
            self._bind_mac(combo)
            return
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

    def _bind_mac(self, combo: str) -> None:
        mods, keycode = mac_ns_hotkey(combo)
        try:
            import AppKit
        except Exception:
            raise RuntimeError("快捷键组件没装上，用菜单里的「截简历」。")
        mask = getattr(AppKit, "NSEventMaskKeyDown", None) or getattr(AppKit, "NSKeyDownMask", None)
        if mask is None:
            raise RuntimeError("这台系统的快捷键接口对不上，用菜单里的「截简历」。")
        interesting = _NS_SHIFT | _NS_CONTROL | _NS_OPTION | _NS_COMMAND

        def matches(event) -> bool:
            try:
                flags = int(event.modifierFlags()) & interesting
                return flags == mods and int(event.keyCode()) == keycode
            except Exception:
                return False

        def on_global(event) -> None:
            if matches(event):
                QTimer.singleShot(0, self._fire)

        def on_local(event):
            if matches(event):
                QTimer.singleShot(0, self._fire)
                return None
            return event

        try:
            global_mon = AppKit.NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(mask, on_global)
            local_mon = AppKit.NSEvent.addLocalMonitorForEventsMatchingMask_handler_(mask, on_local)
        except Exception:
            raise RuntimeError("这台 Mac 没能注册快捷键，用菜单里的「截简历」。")
        self._mac_global = global_mon
        self._mac_local = local_mon
        self._mac_handlers = (on_global, on_local)
        if global_mon is None:
            raise RuntimeError("要在「系统设置 → 隐私与安全性 → 辅助功能」里允许这人行不，全局快捷键才能用。")

    def _fire(self) -> None:
        self.pressed.emit()

    def _unbind_mac(self) -> None:
        monitors = (self._mac_global, self._mac_local)
        self._mac_global = None
        self._mac_local = None
        self._mac_handlers = None
        try:
            import AppKit
        except Exception:
            return
        for item in monitors:
            if item is None:
                continue
            try:
                AppKit.NSEvent.removeMonitor_(item)
            except Exception:
                pass

    def unbind(self) -> None:
        if sys.platform == "darwin":
            self._unbind_mac()
            return
        if not self._registered:
            return
        hwnd = getattr(self, "_hwnd", int(self._host.winId()))
        ctypes.windll.user32.UnregisterHotKey(hwnd, HOTKEY_ID)
        self._registered = False
