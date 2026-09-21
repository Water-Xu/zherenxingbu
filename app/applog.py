# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import re
import time

_MAX_BYTES = 2 * 1024 * 1024
_KEEP_BYTES = 800 * 1024
_SECRET_RE = re.compile(r"(Bearer\s+)\S+|(sk-[A-Za-z0-9\-_.]+)|(key[=:]\s*)\S+", re.I)


def _root() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(base, "ZheRenXingBu", "logs")
    os.makedirs(path, exist_ok=True)
    return path


def log_path() -> str:
    return os.path.join(_root(), "app.log")


def enabled() -> bool:
    from app.runtime import log_enabled

    return bool(log_enabled())


def _scrub(text: str) -> str:
    cleaned = _SECRET_RE.sub(lambda m: (m.group(1) or m.group(3) or "") + "***", text or "")
    return cleaned.replace("\r", " ")[:2000]


def write(tag: str, message: str) -> None:
    if not enabled():
        return
    line = "%s [%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), (tag or "app")[:20], _scrub(message))
    path = log_path()
    try:
        if os.path.exists(path) and os.path.getsize(path) > _MAX_BYTES:
            with open(path, "rb") as handle:
                handle.seek(-_KEEP_BYTES, os.SEEK_END)
                tail = handle.read()
            with open(path, "wb") as handle:
                handle.write(tail)
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(line)
    except OSError:
        return


def read_tail(limit: int = 400) -> str:
    path = log_path()
    if not os.path.exists(path):
        return "还没有日志。先勾上「记录日志」，再打一次分。"
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            lines = handle.readlines()
    except OSError:
        return "日志打不开。"
    return "".join(lines[-max(20, int(limit)) :])


def open_log() -> bool:
    path = log_path()
    if not os.path.exists(path):
        try:
            open(path, "a", encoding="utf-8").close()
        except OSError:
            return False
    try:
        os.startfile(path)  # type: ignore[attr-defined]
        return True
    except OSError:
        return False
