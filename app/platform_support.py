# -*- coding: utf-8 -*-
"""本机路径、打开文件，以及 Mac 单机版开关。

Mac 包不联机：不同步岗位，不检查更新，也不把同步服务打进应用。
"""
from __future__ import annotations

import os
import subprocess
import sys


def standalone() -> bool:
    return sys.platform == "darwin"


def user_data_dir() -> str:
    if sys.platform == "darwin":
        root = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    elif sys.platform == "win32":
        root = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        root = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    path = os.path.join(root, "ZheRenXingBu")
    os.makedirs(path, exist_ok=True)
    return path


def open_file(path: str) -> bool:
    target = (path or "").strip()
    if not target or not os.path.exists(target):
        return False
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", target])
        elif sys.platform == "win32":
            os.startfile(target)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", target])
        return True
    except OSError:
        return False


def install_ui_font(qt) -> None:
    if sys.platform != "darwin":
        return
    from app.qtcompat import QFont

    QFont.insertSubstitution("Microsoft YaHei UI", "PingFang SC")
    QFont.insertSubstitution("Microsoft YaHei", "PingFang SC")
    qt.setFont(QFont("PingFang SC", 13))


def open_screen_recording_settings() -> None:
    if sys.platform != "darwin":
        return
    urls = (
        "x-apple.systempreferences:com.apple.settings.PrivacySecurity.extension?Privacy_ScreenCapture",
        "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture",
    )
    for url in urls:
        try:
            subprocess.Popen(["open", url])
            return
        except OSError:
            continue
