# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
from functools import lru_cache

_MASK = 0xA7


def _load_dotenv() -> None:
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    if not os.path.isfile(path):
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
    root = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(root, "ZheRenXingBu")
    os.makedirs(path, exist_ok=True)
    return path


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
    }


def save_overrides(payload: dict) -> None:
    current = load_overrides()
    next_data = {
        "api_key": str(payload.get("api_key") or current.get("api_key") or "").strip(),
        "base_url": str(payload.get("base_url") or current.get("base_url") or "").strip().rstrip("/"),
        "model": str(payload.get("model") or current.get("model") or "").strip(),
        "log_enabled": bool(payload.get("log_enabled")) if "log_enabled" in payload else bool(current.get("log_enabled")),
    }
    blob = _xor_bytes(json.dumps(next_data, ensure_ascii=False).encode("utf-8"))
    path = override_path()
    tmp = path + ".tmp"
    with open(tmp, "wb") as handle:
        handle.write(blob)
    os.replace(tmp, path)
    credentials.cache_clear()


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
