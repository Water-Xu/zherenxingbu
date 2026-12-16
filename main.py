# -*- coding: utf-8 -*-
import ctypes
import os
import subprocess
import sys
import time

_INSTANCE_LOCK = None
_FAULT_FILE = None


def _boot(message: str) -> None:
    if sys.platform != "darwin":
        return
    try:
        root = os.path.expanduser("~/Library/Application Support/ZheRenXingBu")
        os.makedirs(root, exist_ok=True)
        with open(os.path.join(root, "crash.log"), "a", encoding="utf-8") as handle:
            handle.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), message))
    except OSError:
        return


def _alert(message: str) -> None:
    if sys.platform != "darwin":
        return
    text = str(message or "启动失败").replace("\\", " ").replace('"', "'").replace("\n", " ")[:240]
    subprocess.call(
        ["osascript", "-e", 'display alert "这人行不？启动失败" message "%s"' % text]
    )


def _install_crash_hook() -> None:
    global _FAULT_FILE
    if sys.platform != "darwin":
        return
    try:
        import faulthandler

        root = os.path.expanduser("~/Library/Application Support/ZheRenXingBu")
        os.makedirs(root, exist_ok=True)
        _FAULT_FILE = open(os.path.join(root, "crash.log"), "ab")
        faulthandler.enable(_FAULT_FILE, all_threads=True)
    except Exception:
        return

    def _hook(exc_type, value, tb) -> None:
        import traceback

        text = "".join(traceback.format_exception(exc_type, value, tb))
        _boot(text)
        _alert(str(value))

    sys.excepthook = _hook


def _enable_dpi() -> None:
    if sys.platform == "darwin":
        return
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
    global _INSTANCE_LOCK
    if sys.platform == "win32":
        handle = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\ZheRenXingBu.Single")
        last_error = ctypes.windll.kernel32.GetLastError()
        # 183 = ERROR_ALREADY_EXISTS
        return handle != 0 and last_error != 183
    if sys.platform != "darwin":
        return True
    import fcntl

    root = os.path.expanduser("~/Library/Application Support/ZheRenXingBu")
    try:
        os.makedirs(root, exist_ok=True)
        handle = open(os.path.join(root, "instance.lock"), "a+")
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    except OSError:
        return True
    _INSTANCE_LOCK = handle
    return True


def _already_running() -> None:
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(
            0,
            "这人行不？已经在运行了。\n点右下角托盘图标打开主窗口，快捷键 Ctrl+Alt+R 框选。",
            "这人行不？",
            0x40,
        )
        return
    if sys.platform == "darwin":
        subprocess.call(
            [
                "osascript",
                "-e",
                'display alert "这人行不？" message "已经在运行了。点屏幕顶部的图标打开主窗口，快捷键是 Ctrl+Alt+R。" as informational',
            ]
        )


if __name__ == "__main__":
    _install_crash_hook()
    from app.netssl import install as install_https

    install_https()
    _enable_dpi()
    _boot("start %s %s" % (sys.platform, getattr(sys, "version", "").split()[0]))
    if not _single_instance():
        _already_running()
        sys.exit(0)
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    try:
        from app.tray_app import run

        _boot("imported")
        run()
        _boot("exit")
    except Exception as exc:
        _boot("fatal %s: %s" % (type(exc).__name__, exc))
        _alert(str(exc))
        raise
