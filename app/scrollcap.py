# -*- coding: utf-8 -*-
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

from app.overlay import grab_global_rect
from app.qtcompat import QEventLoop, QImage, QPainter, QPixmap, QRect, QTimer, Qt

WM_MOUSEWHEEL = 0x020A
WHEEL_DELTA = 120
MOUSEEVENTF_WHEEL = 0x0800
INPUT_MOUSE = 0
MAX_HEIGHT = 24000
MAX_STEPS = 80
SAME_LIMIT = 4

ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("padding", wintypes.DWORD),
        ("mi", MOUSEINPUT),
    ]


def _sleep_ms(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(max(1, int(ms)), loop.quit)
    loop.exec_()


def _to_image(pix: QPixmap) -> QImage:
    image = pix.toImage()
    if image.isNull():
        return image
    if image.format() != QImage.Format_RGB32:
        image = image.convertToFormat(QImage.Format_RGB32)
    return image


def _row_sig(image: QImage, y: int, width: int) -> int:
    step = max(1, width // 40)
    acc = 0
    for x in range(0, width, step):
        acc = (acc * 31 + (image.pixel(x, y) & 0xFFFFFF)) & 0xFFFFFFFF
    return acc


def _fingerprint(image: QImage) -> int:
    small = image.scaled(48, 48, Qt.AspectRatioMode.KeepAspectRatio)
    acc = 0
    step_x = max(1, small.width() // 16)
    step_y = max(1, small.height() // 16)
    for y in range(0, small.height(), step_y):
        for x in range(0, small.width(), step_x):
            acc = (acc * 33 + (small.pixel(x, y) & 0xFFFFFF)) & 0xFFFFFFFF
    return acc


def _overlap_offset(prev: QImage, curr: QImage) -> int:
    width = min(prev.width(), curr.width())
    if width < 8 or prev.height() < 16 or curr.height() < 16:
        return -1
    sample = min(80, curr.height())
    curr_sig = [_row_sig(curr, y, width) for y in range(sample)]
    prev_sig = [_row_sig(prev, y, width) for y in range(prev.height())]
    best_off = -1
    best = 0.0
    for off in range(0, prev.height()):
        n = min(len(curr_sig), prev.height() - off)
        if n < 15:
            break
        hit = 0
        for i in range(n):
            if prev_sig[off + i] == curr_sig[i]:
                hit += 1
        score = hit / float(n)
        if score > best:
            best = score
            best_off = off
    if best < 0.55:
        return -1
    return best_off


def _send_wheel_mac(x: int, y: int, notches: int) -> None:
    quartz = getattr(_send_wheel_mac, "_quartz", None)
    core = getattr(_send_wheel_mac, "_core", None)
    if quartz is None or core is None:
        class CGPoint(ctypes.Structure):
            _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]

        quartz = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/Quartz.framework/Quartz")
        core = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        quartz.CGWarpMouseCursorPosition.argtypes = [CGPoint]
        quartz.CGWarpMouseCursorPosition.restype = ctypes.c_int32
        quartz.CGEventCreate.argtypes = [ctypes.c_void_p]
        quartz.CGEventCreate.restype = ctypes.c_void_p
        quartz.CGEventSetType.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        quartz.CGEventSetType.restype = None
        quartz.CGEventSetIntegerValueField.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int64]
        quartz.CGEventSetIntegerValueField.restype = None
        quartz.CGEventSetLocation.argtypes = [ctypes.c_void_p, CGPoint]
        quartz.CGEventSetLocation.restype = None
        quartz.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
        quartz.CGEventPost.restype = None
        core.CFRelease.argtypes = [ctypes.c_void_p]
        core.CFRelease.restype = None
        _send_wheel_mac._quartz = quartz
        _send_wheel_mac._core = core
        _send_wheel_mac._point = CGPoint
    point = _send_wheel_mac._point(float(x), float(y))
    quartz.CGWarpMouseCursorPosition(point)
    event = quartz.CGEventCreate(None)
    if not event:
        return
    try:
        lines = int(notches)
        pixels = lines * 48
        quartz.CGEventSetType(event, 22)
        quartz.CGEventSetIntegerValueField(event, 11, lines)
        quartz.CGEventSetIntegerValueField(event, 96, pixels)
        quartz.CGEventSetIntegerValueField(event, 93, pixels)
        quartz.CGEventSetLocation(event, point)
        quartz.CGEventPost(0, event)
    finally:
        core.CFRelease(event)


def _send_wheel(x: int, y: int, notches: int = -3) -> None:
    if sys.platform == "darwin":
        _send_wheel_mac(x, y, notches)
        return
    if sys.platform != "win32":
        return
    user32 = ctypes.windll.user32
    user32.SetCursorPos(int(x), int(y))
    point = wintypes.POINT(int(x), int(y))
    hwnd = user32.WindowFromPoint(point)
    inp = INPUT()
    inp.type = INPUT_MOUSE
    inp.mi.dx = 0
    inp.mi.dy = 0
    inp.mi.mouseData = int(notches * WHEEL_DELTA) & 0xFFFFFFFF
    inp.mi.dwFlags = MOUSEEVENTF_WHEEL
    inp.mi.time = 0
    inp.mi.dwExtraInfo = 0
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
    if hwnd:
        wparam = (ctypes.c_short(int(notches * WHEEL_DELTA)).value << 16) & 0xFFFFFFFF
        lparam = (int(y) << 16) | (int(x) & 0xFFFF)
        user32.PostMessageW(hwnd, WM_MOUSEWHEEL, wparam, lparam)


def _stitch(prev: QImage, curr: QImage, offset: int) -> QImage:
    if curr.width() != prev.width():
        curr = curr.scaled(
            prev.width(),
            max(1, int(curr.height() * (float(prev.width()) / max(1, curr.width())))),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    height = offset + curr.height()
    out = QImage(prev.width(), height, QImage.Format_RGB32)
    out.fill(0xFF101218)
    painter = QPainter(out)
    painter.drawImage(0, 0, prev)
    painter.drawImage(0, offset, curr)
    painter.end()
    return out


def scroll_capture(global_rect: QRect, fallback: QPixmap) -> tuple:
    if fallback is None or fallback.isNull():
        live = grab_global_rect(global_rect)
        return live if live is not None else QPixmap(), False
    current = _to_image(fallback)
    if current.isNull():
        return fallback, False

    cx = global_rect.center().x()
    cy = global_rect.center().y()
    last_fp = _fingerprint(current)
    same = 0
    scrolled = False

    for _step in range(MAX_STEPS):
        if current.height() >= MAX_HEIGHT:
            break
        _send_wheel(cx, cy, -4)
        _sleep_ms(160)
        nxt_pix = grab_global_rect(global_rect)
        if nxt_pix.isNull():
            break
        nxt = _to_image(nxt_pix)
        if nxt.isNull():
            break
        fp = _fingerprint(nxt)
        if fp == last_fp:
            same += 1
            if same >= SAME_LIMIT:
                break
            continue
        same = 0
        last_fp = fp
        offset = _overlap_offset(current, nxt)
        if offset < 0:
            offset = max(1, current.height() - max(40, int(nxt.height() * 0.4)))
        new_height = offset + nxt.height()
        if new_height <= current.height() + 6:
            same += 1
            if same >= SAME_LIMIT:
                break
            continue
        current = _stitch(current, nxt, offset)
        scrolled = True

    if not scrolled or current.isNull():
        return fallback, False
    return QPixmap.fromImage(current), True
