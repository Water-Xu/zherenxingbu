# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import plistlib
import subprocess
import sys

from app.config import exe_path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "ZheRenXingBu"
MAC_LABEL = "com.zherenxingbu.standalone"


def _plist_path() -> str:
    return os.path.expanduser("~/Library/LaunchAgents/%s.plist" % MAC_LABEL)


def _program_args() -> list:
    exe = exe_path()
    if exe.endswith(".py"):
        return [sys.executable, exe]
    return [exe]


def _set_mac(enabled: bool) -> None:
    path = _plist_path()
    uid = str(os.getuid())
    domain = "gui/%s" % uid
    if not enabled:
        if os.path.exists(path):
            subprocess.call(["launchctl", "bootout", domain, path])
            try:
                os.remove(path)
            except OSError:
                pass
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    payload = {
        "Label": MAC_LABEL,
        "ProgramArguments": _program_args(),
        "RunAtLoad": True,
        "LimitLoadToSessionType": "Aqua",
    }
    with open(path, "wb") as handle:
        plistlib.dump(payload, handle)
    subprocess.call(["launchctl", "bootout", domain, path])
    status = subprocess.call(["launchctl", "bootstrap", domain, path])
    if status != 0:
        subprocess.call(["launchctl", "load", path])


def _set_windows(enabled: bool) -> None:
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            command = '"%s"' % exe_path()
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, VALUE_NAME)
            except FileNotFoundError:
                pass


def set_autostart(enabled: bool) -> None:
    if sys.platform == "darwin":
        _set_mac(bool(enabled))
        return
    if sys.platform != "win32":
        return
    _set_windows(bool(enabled))


def is_autostart() -> bool:
    if sys.platform == "darwin":
        return os.path.exists(_plist_path())
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, VALUE_NAME)
        return True
    except FileNotFoundError:
        return False
