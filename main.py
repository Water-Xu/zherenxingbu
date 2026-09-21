# -*- coding: utf-8 -*-
import ctypes
import os
import sys


def _enable_dpi() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _single_instance() -> bool:
    if sys.platform != "win32":
        return True
    handle = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\ZheRenXingBu.Single")
    last_error = ctypes.windll.kernel32.GetLastError()
    # 183 = ERROR_ALREADY_EXISTS
    return handle != 0 and last_error != 183


if __name__ == "__main__":
    _enable_dpi()
    if not _single_instance():
        ctypes.windll.user32.MessageBoxW(
            0,
            "这人行不？已经在运行了。\n点右下角托盘图标打开主窗口，快捷键 Ctrl+Alt+R 框选。",
            "这人行不？",
            0x40,
        )
        sys.exit(0)
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    from app.tray_app import run

    run()
