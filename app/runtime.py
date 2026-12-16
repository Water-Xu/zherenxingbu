# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from functools import lru_cache

from app.platform_support import user_data_dir

_MASK = 0xA7


def _dotenv_paths() -> list:
    paths = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")]
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        paths.append(os.path.join(exe_dir, ".env"))
        if sys.platform == "darwin":
            paths.append(os.path.abspath(os.path.join(exe_dir, "..", "..", "..", ".env")))
    return paths


def _load_dotenv() -> None:
    path = ""
    for candidate in _dotenv_paths():
        if os.path.isfile(candidate):
            path = candidate
            break
    if not path:
        return
    try:
        handle = open(path, "r", encoding="utf-8")
    except OSError:
        return
    try:
        for line in handle:
            text = line.strip()
            if not text or text.startswith("#") or "=" not in text:
                continue
            key, value = text.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    finally:
        handle.close()


_load_dotenv()


def _appdata() -> str:
    return user_data_dir()


def _xor_bytes(raw: bytes) -> bytes:
    return bytes(item ^ _MASK for item in raw)


def override_path() -> str:
    return os.path.join(_appdata(), "channel.bin")


def _env(name: str) -> str:
    return str(os.environ.get(name) or "").strip()


def builtin_credentials() -> dict[str, str]:
    return {
        "api_key": _env("ZRXB_API_KEY"),
        "base_url": _env("ZRXB_BASE_URL").rstrip("/"),
        "model": _env("ZRXB_MODEL"),
    }


def _utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def load_overrides() -> dict:
    path = override_path()
    if not os.path.exists(path):
        return {}
    try:
        raw = _xor_bytes(open(path, "rb").read())
        data = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError, json.JSONDecodeError, UnicodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {
        "api_key": str(data.get("api_key") or "").strip(),
        "base_url": str(data.get("base_url") or "").strip().rstrip("/"),
        "model": str(data.get("model") or "").strip(),
        "log_enabled": bool(data.get("log_enabled")),
        "updated_at": str(data.get("updated_at") or ""),
    }


def _channel_fields(data: dict) -> dict:
    return {
        "api_key": str((data or {}).get("api_key") or "").strip(),
        "base_url": str((data or {}).get("base_url") or "").strip().rstrip("/"),
        "model": str((data or {}).get("model") or "").strip(),
    }


def save_overrides(payload: dict, keep_stamp: bool = False) -> None:
    current = load_overrides()
    fields = _channel_fields(
        {
            "api_key": payload.get("api_key") or current.get("api_key") or "",
            "base_url": payload.get("base_url") or current.get("base_url") or "",
            "model": payload.get("model") or current.get("model") or "",
        }
    )
    if keep_stamp:
        stamp = str(payload.get("updated_at") or current.get("updated_at") or "")
    else:
        changed = any(fields[key] != str(current.get(key) or "") for key in fields)
        stamp = str(current.get("updated_at") or "")
        if changed or (not stamp and any(fields.values())):
            stamp = _utc_stamp()
    next_data = {
        "api_key": fields["api_key"],
        "base_url": fields["base_url"],
        "model": fields["model"],
        "log_enabled": bool(payload.get("log_enabled")) if "log_enabled" in payload else bool(current.get("log_enabled")),
        "updated_at": stamp,
    }
    blob = _xor_bytes(json.dumps(next_data, ensure_ascii=False).encode("utf-8"))
    path = override_path()
    tmp = path + ".tmp"
    with open(tmp, "wb") as handle:
        handle.write(blob)
    os.replace(tmp, path)
    credentials.cache_clear()


def channel_for_sync() -> dict:
    current = load_overrides()
    fields = _channel_fields(current)
    if any(fields.values()) and not str(current.get("updated_at") or ""):
        save_overrides(current)
        current = load_overrides()
        fields = _channel_fields(current)
    return {
        "model": fields["model"],
        "api_key": fields["api_key"],
        "base_url": fields["base_url"],
        "updated_at": str(current.get("updated_at") or ""),
    }


def apply_remote_channel(remote: dict) -> bool:
    if not isinstance(remote, dict):
        return False
    stamp = str(remote.get("updated_at") or "")
    if not stamp:
        return False
    current = load_overrides()
    local = str(current.get("updated_at") or "")
    if local and local > stamp:
        return False
    fields = _channel_fields(remote)
    same = local == stamp and all(fields[key] == str(current.get(key) or "") for key in fields)
    if same:
        return False
    save_overrides(
        {
            "api_key": fields["api_key"],
            "base_url": fields["base_url"],
            "model": fields["model"],
            "updated_at": stamp,
            "log_enabled": bool(current.get("log_enabled")),
        },
        keep_stamp=True,
    )
    return True


def log_enabled() -> bool:
    return bool(load_overrides().get("log_enabled"))


def gate_required() -> bool:
    return bool(_env("ZRXB_DEV_GATE"))


def gate_ok(text: str) -> bool:
    expected = _env("ZRXB_DEV_GATE")
    if not expected:
        return True
    probe = (text or "").strip()
    if len(probe) != len(expected):
        return False
    acc = 0
    for left, right in zip(probe, expected):
        acc |= ord(left) ^ ord(right)
    return acc == 0


@lru_cache(maxsize=1)
def credentials() -> dict[str, str]:
    data = builtin_credentials()
    extra = load_overrides()
    for key in ("api_key", "base_url", "model"):
        value = str(extra.get(key) or "").strip()
        if value:
            data[key] = value.rstrip("/") if key == "base_url" else value
    return data
