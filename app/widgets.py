# -*- coding: utf-8 -*-
from app.qtcompat import (
    QColor,
    QEasingCurve,
    QFont,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QKeyEvent,
    QLabel,
    QLayout,
    QLineEdit,
    QPainter,
    QPen,
    QPoint,
    QPropertyAnimation,
    QPushButton,
    QRect,
    QRectF,
    QScrollArea,
    QSize,
    QSizePolicy,
    Qt,
    QVBoxLayout,
    QWidget,
    pyqtSignal,
)

from app.theme import BRAND, BRAND_SOFT, BRAND_LINE, CARD, CARD_SOFT, LINE, MUTED, TEXT, score_color


class ScoreRing(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._display = 0
        self.setFixedSize(168, 168)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)

    def set_score(self, score: int, animate: bool = False) -> None:
        del animate
        self._display = max(0, min(100, int(score)))
        self.update()
        self.repaint()

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), CARD)
        track = QPen(LINE, 12)
        track.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(track)
        box = QRectF(12, 12, self.width() - 24, self.height() - 24)
        painter.drawArc(box, 0, 360 * 16)

        color = score_color(self._display)
        progress = QPen(color, 12)
        progress.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(progress)
        span = int(360 * 16 * (self._display / 100.0))
        painter.drawArc(box, 90 * 16, -span)

        painter.setPen(TEXT)
        font = QFont("Microsoft YaHei UI", 36, QFont.Weight.Bold)
        painter.setFont(font)
        painter.drawText(self.rect().adjusted(0, -8, 0, -8), Qt.AlignmentFlag.AlignCenter, str(self._display))
        painter.setPen(MUTED)
        small = QFont("Microsoft YaHei UI", 10)
        painter.setFont(small)
        painter.drawText(self.rect().adjusted(0, 46, 0, 0), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, "分")


class FlowLayout(QLayout):
    def __init__(self, parent=None, spacing=8) -> None:
        super().__init__(parent)
        self._items = []
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(spacing)

    def addItem(self, item) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index):
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index):
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width) -> int:
        return self._fill(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect) -> None:
        super().setGeometry(rect)
        self._fill(rect, False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        width = 0
        parent = self.parentWidget()
        if parent is not None:
            width = max(0, parent.width())
        if width < 40:
            width = 400
        height = self._fill(QRect(0, 0, width, 0), True)
        min_w = 0
        for item in self._items:
            min_w = max(min_w, item.minimumSize().width())
        margins = self.contentsMargins()
        return QSize(
            min_w + margins.left() + margins.right(),
            max(1, height) + margins.top() + margins.bottom(),
        )

    def _fill(self, rect, test_only) -> int:
        x = rect.x()
        y = rect.y()
        line_h = 0
        gap = self.spacing()
        for item in self._items:
            hint = item.sizeHint()
            nxt = x + hint.width() + gap
            if line_h and nxt - gap > rect.right():
                x = rect.x()
                y += line_h + gap
                nxt = x + hint.width() + gap
                line_h = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = nxt
            line_h = max(line_h, hint.height())
        return max(0, y + line_h - rect.y())


def sync_flow_height(host) -> None:
    layout = host.layout() if host is not None else None
    if layout is None or not hasattr(layout, "heightForWidth"):
        return
    width = max(1, host.width())
    height = max(1, int(layout.heightForWidth(width)))
    if host.minimumHeight() != height:
        host.setMinimumHeight(height)
        host.updateGeometry()


class FitScrollArea(QScrollArea):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.fit_content()

    def setWidget(self, widget) -> None:
        super().setWidget(widget)
        self.fit_content()

    def fit_content(self) -> None:
        inner = self.widget()
        if inner is None:
            return
        vw = max(1, self.viewport().width())
        inner.setMinimumWidth(vw)
        for child in inner.findChildren(QWidget):
            layout = child.layout()
            if isinstance(layout, FlowLayout):
                sync_flow_height(child)
        hint = inner.sizeHint().height()
        if inner.hasHeightForWidth():
            hint = max(hint, inner.heightForWidth(vw))
        layout = inner.layout()
        if layout is not None:
            hint = max(hint, layout.sizeHint().height())
        inner.setMinimumHeight(max(1, hint))
        inner.updateGeometry()


class Chip(QLabel):
    clicked = pyqtSignal(str, str)

    def __init__(self, text: str, kind: str = "neutral", item: str = "", clickable: bool = False, parent=None) -> None:
        super().__init__(text, parent)
        self._kind = kind
        self._item = (item or "").strip()
        self._clickable = clickable
        colors = {
            "hit": ("#E3F3EC", "#2F9E6E", "#C9E4D8"),
            "miss": ("#F8F0DA", "#A8791B", "#EBD9A8"),
            "bad": ("#FBE7E8", "#C93A3E", "#F0C6C7"),
            "info": ("#EAF1FE", "#1F5BD8", "#C9D8F5"),
            "neutral": ("#F1F2F7", "#5A6172", "#E4E7EE"),
        }
        bg, fg, border = colors.get(kind, colors["neutral"])
        self.setWordWrap(False)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            "background:%s; color:%s; border:1px solid %s; border-radius:6px; padding:5px 10px; font-size:12px;"
            % (bg, fg, border)
        )
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            tips = {
                "hit": "记成这个岗位的必备项",
                "miss": "记成这个岗位的必备项",
                "bad": "从招聘偏好里去掉这条",
            }
            self.setToolTip(tips.get(kind, ""))
        self.adjustSize()

    def mousePressEvent(self, event) -> None:
        if self._clickable and event.button() == Qt.MouseButton.LeftButton and self._item:
            self.clicked.emit(self._kind, self._item)
            return
        super().mousePressEvent(event)


class GhostButton(QPushButton):
    def __init__(self, text: str, parent=None) -> None:
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            """
            QPushButton {
                background: #FFFFFF;
                color: #1F2430;
                border: 1px solid #E4E7EE;
                border-radius: 6px;
                padding: 8px 14px;
                font-size: 13px;
            }
            QPushButton:hover { background: #F4F5F8; border-color: #C9D8F5; }
            QPushButton:pressed { background: #EAF1FE; }
            """
        )


class PlusTile(QPushButton):
    def __init__(self, parent=None) -> None:
        super().__init__("+", parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(104, 124)
        self.setToolTip("截一页简历")
        self.setStyleSheet(
            """
            QPushButton {
                background: #F7F8FB;
                color: #2F6FED;
                border: 1px dashed #C9D8F5;
                border-radius: 8px;
                font-size: 30px;
                font-weight: 500;
            }
            QPushButton:hover {
                background: #EAF1FE;
                color: #1F2430;
                border: 1px solid #2F6FED;
            }
            QPushButton:pressed { background: #DCE7FC; }
            QPushButton:disabled {
                color: #9AA0B3;
                border: 1px dashed #E4E7EE;
            }
            """
        )


class ThumbCard(QWidget):
    remove_requested = pyqtSignal(int)

    def __init__(self, pixmap, index: int, can_remove: bool = True, parent=None) -> None:
        super().__init__(parent)
        self._index = index
        self.setFixedSize(88, 112)
        image = QLabel(self)
        image.setGeometry(0, 0, 88, 112)
        image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        image.setStyleSheet(
            "background:#F7F8FB; border:1px solid #E4E7EE; border-radius:8px;"
        )
        if pixmap is not None and not pixmap.isNull():
            scaled = pixmap.scaled(
                QSize(80, 104),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            image.setPixmap(scaled)
        image.setToolTip("第 %s 页" % (index + 1))
        if can_remove:
            close = QPushButton("×", self)
            close.setCursor(Qt.CursorShape.PointingHandCursor)
            close.setGeometry(64, 4, 20, 20)
            close.setToolTip("删掉这一页")
            close.setStyleSheet(
                """
                QPushButton {
                    background: #FBE7E8;
                    color: #C93A3E;
                    border: none;
                    border-radius: 10px;
                    font-size: 13px;
                    font-weight: 700;
                }
                QPushButton:hover { background: #E5484D; color: #FFFFFF; }
                """
            )
            close.clicked.connect(lambda: self.remove_requested.emit(self._index))


class JobRow(QWidget):
    delete_clicked = pyqtSignal(str)

    def __init__(self, job_id: str, name: str, status: str, can_delete: bool, parent=None) -> None:
        super().__init__(parent)
        self._job_id = job_id
        self.setStyleSheet("background: transparent;")
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 6, 6, 6)
        row.setSpacing(6)
        texts = QVBoxLayout()
        texts.setContentsMargins(0, 0, 0, 0)
        texts.setSpacing(2)
        self._title = QLabel(name or "未命名")
        self._title.setWordWrap(True)
        self._title.setStyleSheet("color:#1F2430; font-size:13px; background:transparent;")
        self._sub = QLabel(status)
        self._sub.setStyleSheet("color:#5A6172; font-size:11px; background:transparent;")
        texts.addWidget(self._title)
        texts.addWidget(self._sub)
        row.addLayout(texts, 1)
        if can_delete:
            btn = QPushButton("×")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedSize(22, 22)
            btn.setToolTip("删除")
            btn.setStyleSheet(
                """
                QPushButton {
                    background: #FBE7E8;
                    color: #C93A3E;
                    border: none;
                    border-radius: 11px;
                    font-size: 13px;
                    font-weight: 700;
                }
                QPushButton:hover { background: #E5484D; color: #FFFFFF; }
                """
            )
            btn.clicked.connect(lambda: self.delete_clicked.emit(self._job_id))
            row.addWidget(btn, 0, Qt.AlignmentFlag.AlignTop)
        self.setMinimumHeight(52)

    def set_info(self, name: str, status: str) -> None:
        self._title.setText(name or "未命名")
        self._sub.setText(status)

    def sizeHint(self):
        return QSize(160, 56)


class PrimaryButton(QPushButton):
    def __init__(self, text: str, parent=None) -> None:
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            """
            QPushButton {
                background: #2F6FED;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton:hover { background: #4A86F5; }
            QPushButton:pressed { background: #1F5BD8; }
            QPushButton:disabled { background: #E4E7EE; color: #9AA0B3; }
            """
        )


class HotkeyEdit(QLineEdit):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setPlaceholderText("点这里，按下想用的键")

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Backspace):
            return
        parts = []
        mods = event.modifiers()
        if mods & Qt.KeyboardModifier.ControlModifier:
            parts.append("Ctrl")
        if mods & Qt.KeyboardModifier.AltModifier:
            parts.append("Alt")
        if mods & Qt.KeyboardModifier.ShiftModifier:
            parts.append("Shift")
        key = event.key()
        if key in (
            Qt.Key.Key_Control,
            Qt.Key.Key_Shift,
            Qt.Key.Key_Alt,
            Qt.Key.Key_Meta,
        ):
            return
        name = event.text().upper().strip()
        if not name:
            mapping = {
                Qt.Key.Key_F1: "F1",
                Qt.Key.Key_F2: "F2",
                Qt.Key.Key_F3: "F3",
                Qt.Key.Key_F4: "F4",
                Qt.Key.Key_F5: "F5",
                Qt.Key.Key_F6: "F6",
                Qt.Key.Key_F7: "F7",
                Qt.Key.Key_F8: "F8",
                Qt.Key.Key_F9: "F9",
                Qt.Key.Key_F10: "F10",
                Qt.Key.Key_F11: "F11",
                Qt.Key.Key_F12: "F12",
            }
            name = mapping.get(key, "")
        if not name:
            return
        parts.append(name)
        self.setText("+".join(parts))


class FadeIn(QWidget):
    def __init__(self, widget: QWidget) -> None:
        super().__init__(widget)
        self._effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(self._effect)
        self._anim = QPropertyAnimation(self._effect, b"opacity", widget)
        self._anim.setDuration(280)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def start(self) -> None:
        self._anim.start()
