# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import subprocess
import sys
import tempfile

from app.qtcompat import (
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QPainter,
    QPen,
    QPixmap,
    QPoint,
    QRect,
    QRectF,
    Qt,
    QWidget,
    event_pos,
    pyqtSignal,
)


def grab_virtual_desktop():
    screens = list(QGuiApplication.screens() or [])
    primary = QGuiApplication.primaryScreen()
    if not screens and primary is not None:
        screens = [primary]
    if not screens:
        return QPixmap(), QRect(), 1.0
    virtual = primary.virtualGeometry() if primary is not None else screens[0].virtualGeometry()
    max_dpr = 1.0
    for screen in screens:
        try:
            max_dpr = max(max_dpr, float(screen.devicePixelRatio() or 1.0))
        except Exception:
            pass
    width = max(1, int(virtual.width() * max_dpr))
    height = max(1, int(virtual.height() * max_dpr))
    canvas = QPixmap(width, height)
    canvas.fill(Qt.GlobalColor.black)
    painter = QPainter(canvas)
    for screen in screens:
        grab = screen.grabWindow(0)
        if grab.isNull():
            continue
        geo = screen.geometry()
        dest = QRect(
            int((geo.x() - virtual.x()) * max_dpr),
            int((geo.y() - virtual.y()) * max_dpr),
            max(1, int(geo.width() * max_dpr)),
            max(1, int(geo.height() * max_dpr)),
        )
        painter.drawPixmap(dest, grab, QRect(0, 0, grab.width(), grab.height()))
    painter.end()
    canvas.setDevicePixelRatio(max_dpr)
    return canvas, QRect(virtual), max_dpr


def crop_virtual(canvas: QPixmap, virtual: QRect, dpr: float, local: QRect) -> QPixmap:
    crop = QRect(
        int(local.x() * dpr),
        int(local.y() * dpr),
        max(1, int(local.width() * dpr)),
        max(1, int(local.height() * dpr)),
    )
    piece = canvas.copy(crop)
    piece.setDevicePixelRatio(dpr)
    return piece


def _looks_blank(pix: QPixmap) -> bool:
    if pix is None or pix.isNull() or pix.width() < 2 or pix.height() < 2:
        return True
    image = pix.toImage()
    if image.isNull():
        return True
    hits = 0
    total = 0
    step_x = max(1, image.width() // 8)
    step_y = max(1, image.height() // 6)
    for y in range(0, image.height(), step_y):
        for x in range(0, image.width(), step_x):
            total += 1
            color = image.pixelColor(x, y)
            if color.red() < 8 and color.green() < 8 and color.blue() < 8:
                hits += 1
    return total > 0 and (hits / float(total)) > 0.92


def _screencapture_rect(geo: QRect) -> QPixmap:
    fd, path = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    cmd = [
        "screencapture",
        "-x",
        "-t",
        "png",
        "-R",
        "%d,%d,%d,%d" % (geo.x(), geo.y(), max(1, geo.width()), max(1, geo.height())),
        path,
    ]
    try:
        subprocess.run(cmd, timeout=8, check=False)
        pix = QPixmap(path)
    except Exception:
        pix = QPixmap()
    try:
        os.remove(path)
    except OSError:
        pass
    return pix


def _canvas_from_grab(grab: QPixmap, geo: QRect, dpr: float) -> tuple:
    width = max(1, int(geo.width() * dpr))
    height = max(1, int(geo.height() * dpr))
    canvas = QPixmap(width, height)
    canvas.fill(Qt.GlobalColor.black)
    painter = QPainter(canvas)
    painter.drawPixmap(QRect(0, 0, width, height), grab, QRect(0, 0, grab.width(), grab.height()))
    painter.end()
    canvas.setDevicePixelRatio(dpr)
    return canvas, QRect(geo), dpr


def grab_current_screen():
    screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
    if screen is None:
        return QPixmap(), QRect(), 1.0, "没有找到屏幕"
    geo = screen.geometry()
    dpr = float(screen.devicePixelRatio() or 1.0)
    grab = screen.grabWindow(0)
    if _looks_blank(grab):
        grab = _screencapture_rect(geo)
        if not grab.isNull() and geo.width() > 0:
            dpr = max(1.0, grab.width() / float(geo.width()))
    if _looks_blank(grab):
        return (
            QPixmap(),
            QRect(),
            1.0,
            "需要允许屏幕录制：系统设置 → 隐私与安全性 → 屏幕录制，勾选「这人行不」，然后重新打开。",
        )
    canvas, virtual, dpr = _canvas_from_grab(grab, geo, dpr)
    return canvas, virtual, dpr, ""


def _grab_global_rect_mac(rect: QRect) -> QPixmap:
    if rect.width() < 2 or rect.height() < 2:
        return QPixmap()
    screen = QGuiApplication.screenAt(rect.center()) or QGuiApplication.primaryScreen()
    if screen is None:
        return QPixmap()
    geo = screen.geometry()
    dpr = float(screen.devicePixelRatio() or 1.0)
    grab = screen.grabWindow(0)
    if _looks_blank(grab):
        grab = _screencapture_rect(geo)
        if not grab.isNull() and geo.width() > 0:
            dpr = max(1.0, grab.width() / float(geo.width()))
    if _looks_blank(grab):
        return QPixmap()
    canvas, virtual, dpr = _canvas_from_grab(grab, geo, dpr)
    local = QRect(rect.x() - virtual.x(), rect.y() - virtual.y(), rect.width(), rect.height())
    return crop_virtual(canvas, virtual, dpr, local)


def grab_global_rect(rect: QRect) -> QPixmap:
    if sys.platform == "darwin":
        return _grab_global_rect_mac(rect)
    canvas, virtual, dpr = grab_virtual_desktop()
    if canvas.isNull() or rect.width() < 2 or rect.height() < 2:
        return QPixmap()
    local = QRect(rect.x() - virtual.x(), rect.y() - virtual.y(), rect.width(), rect.height())
    return crop_virtual(canvas, virtual, dpr, local)


class CaptureOverlay(QWidget):
    captured = pyqtSignal(QPixmap, QRect)
    cancelled = pyqtSignal()

    def __init__(self) -> None:
        super().__init__(None)
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        if sys.platform != "darwin":
            flags = flags | Qt.WindowType.Tool
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self._shot = QPixmap()
        self._virtual = QRect()
        self._origin = QPoint()
        self._current = QPoint()
        self._dragging = False
        self._dpr = 1.0
        self._page_no = 1
        self.last_error = ""

    def start(self, page_no: int = 1) -> None:
        self._page_no = max(1, int(page_no))
        self.last_error = ""
        if sys.platform == "darwin":
            shot, virtual, dpr, err = grab_current_screen()
        else:
            shot, virtual, dpr = grab_virtual_desktop()
            err = ""
        if shot.isNull() or virtual.isEmpty():
            self.last_error = err or "没有截到屏幕"
            self.cancelled.emit()
            return
        self._shot = shot
        self._virtual = virtual
        self._dpr = dpr
        self._dragging = False
        self._origin = QPoint()
        self._current = QPoint()
        self.setGeometry(virtual)
        self.show()
        if sys.platform == "darwin":
            handle = self.windowHandle()
            screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            if handle is not None and screen is not None:
                handle.setScreen(screen)
            self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.FocusReason.ActiveWindowFocusReason)

    def _selection(self) -> QRect:
        return QRect(self._origin, self._current).normalized()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            self.cancelled.emit()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self._dragging = True
        self._origin = event_pos(event)
        self._current = self._origin
        self.update()

    def mouseMoveEvent(self, event) -> None:
        self._current = event_pos(event)
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton or not self._dragging:
            return
        self._dragging = False
        self._current = event_pos(event)
        rect = self._selection()
        if rect.width() < 24 or rect.height() < 24:
            self.hide()
            self.cancelled.emit()
            return
        piece = crop_virtual(self._shot, self._virtual, self._dpr, rect)
        global_rect = QRect(
            self._virtual.x() + rect.x(),
            self._virtual.y() + rect.y(),
            rect.width(),
            rect.height(),
        )
        self.hide()
        self.captured.emit(piece, global_rect)

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self._shot.isNull():
            painter.drawPixmap(self.rect(), self._shot)
        painter.fillRect(self.rect(), QColor(8, 10, 16, 120))

        if self._dragging or (self._origin != self._current and not self._origin.isNull()):
            rect = self._selection()
            source = QRect(
                int(rect.x() * self._dpr),
                int(rect.y() * self._dpr),
                int(rect.width() * self._dpr),
                int(rect.height() * self._dpr),
            )
            painter.drawPixmap(rect, self._shot, source)
            pen = QPen(QColor("#2F6FED"), 2)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(rect).adjusted(1, 1, -1, -1), 4, 4)
            painter.setFont(QFont("Microsoft YaHei UI", 10))
            painter.setPen(QColor("#FFFFFF"))
            label = "%s × %s" % (rect.width(), rect.height())
            painter.drawText(
                rect.adjusted(8, 6, -8, -6),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                label,
            )

        painter.setPen(QColor("#FFFFFF"))
        painter.setFont(QFont("Microsoft YaHei UI", 13, QFont.Weight.DemiBold))
        hint = "第 %s 页 · 拖动框选简历，Esc 取消" % self._page_no
        painter.drawText(
            self.rect().adjusted(0, 28, 0, 0),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
            hint,
        )
