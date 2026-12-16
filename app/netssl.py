# -*- coding: utf-8 -*-
"""HTTPS for the frozen Mac app.

PyInstaller does not use the macOS keychain. Without a CA bundle, scoring
fails with a certificate error that looks like the network is down.
"""
from __future__ import annotations

import os
import ssl
import sys
import urllib.request


def ca_file() -> str:
    candidates = []
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", "") or ""
        candidates.append(os.path.join(base, "certifi", "cacert.pem"))
    try:
        import certifi

        candidates.append(certifi.where())
    except Exception:
        pass
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return ""


def install() -> None:
    path = ca_file()
    if not path:
        return
    os.environ.setdefault("SSL_CERT_FILE", path)
    os.environ.setdefault("REQUESTS_CA_BUNDLE", path)
    try:
        ssl._create_default_https_context = lambda: ssl.create_default_context(cafile=path)
    except Exception:
        return


def _context() -> ssl.SSLContext:
    path = ca_file()
    if path:
        return ssl.create_default_context(cafile=path)
    return ssl.create_default_context()


def open_https(request, timeout: int):
    ctx = _context()
    proxies = {}
    try:
        proxies = urllib.request.getproxies() or {}
    except Exception:
        proxies = {}
    if proxies:
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler(proxies),
            urllib.request.HTTPSHandler(context=ctx),
        )
        return opener.open(request, timeout=timeout)
    return urllib.request.urlopen(request, timeout=timeout, context=ctx)
