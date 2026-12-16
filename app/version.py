# -*- coding: utf-8 -*-
from __future__ import annotations

import re

APP_VERSION = "1.2.1"


def parse_version(text: str) -> tuple:
    parts = [int(bit) for bit in re.findall(r"\d+", str(text or ""))]
    if not parts:
        return (0,)
    return tuple(parts)


def remote_is_newer(remote: str, local: str = APP_VERSION) -> bool:
    return parse_version(remote) > parse_version(local)
