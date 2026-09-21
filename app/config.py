# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
import sys
from copy import deepcopy

from app.jobs import clone_jobs, migrate_jobs
from app.runtime import credentials

APP_DIR_NAME = "ZheRenXingBu"
USER_KEYS = ("hotkey", "autostart", "jobs", "last_job_id")

DEFAULTS = {
    "hotkey": "Ctrl+Alt+R",
    "autostart": False,
    "jobs": [],
    "last_job_id": "",
}


def appdata_dir() -> str:
    root = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(root, APP_DIR_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def config_path() -> str:
    return os.path.join(appdata_dir(), "config.json")


def exe_path() -> str:
    if getattr(sys, "frozen", False):
        return sys.executable
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "main.py"))


def _user_slice(raw: dict) -> dict:
    data = deepcopy(DEFAULTS)
    if not isinstance(raw, dict):
        jobs, last = migrate_jobs({})
        data["jobs"] = jobs
        data["last_job_id"] = last
        return data
    if "hotkey" in raw:
        data["hotkey"] = str(raw.get("hotkey") or DEFAULTS["hotkey"])
    if "autostart" in raw:
        data["autostart"] = bool(raw.get("autostart"))
    jobs, last = migrate_jobs(raw)
    data["jobs"] = jobs
    data["last_job_id"] = last
    return data


def load() -> dict:
    data = deepcopy(DEFAULTS)
    path = config_path()
    saved = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict):
                saved = loaded
        except (OSError, json.JSONDecodeError):
            saved = {}
    return _user_slice(saved)


def save(data: dict) -> None:
    path = config_path()
    payload = {
        "hotkey": str((data or {}).get("hotkey") or DEFAULTS["hotkey"]),
        "autostart": bool((data or {}).get("autostart")),
        "jobs": clone_jobs((data or {}).get("jobs") or []),
        "last_job_id": str((data or {}).get("last_job_id") or ""),
    }
    if not payload["jobs"]:
        jobs, last = migrate_jobs({})
        payload["jobs"] = jobs
        payload["last_job_id"] = last
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def ready() -> bool:
    creds = credentials()
    return bool(creds.get("api_key") and creds.get("base_url") and creds.get("model"))
