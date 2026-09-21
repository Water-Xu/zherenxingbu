# -*- coding: utf-8 -*-
from __future__ import annotations

from app.qtcompat import (
    QCheckBox,
    QFont,
    QFrame,
    QGraphicsDropShadowEffect,
    QGuiApplication,
    QHBoxLayout,
    QKeyEvent,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    Qt,
    QVBoxLayout,
    QWidget,
    event_global_pos,
    pyqtSignal,
)

from app.config import DEFAULTS
from app.criteria import DEFAULT_RULES
from app.theme import CARD
from app.widgets import GhostButton, PrimaryButton


class HotkeyEdit(QLineEdit):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setPlaceholderText("点这里，再按下快捷键")

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Backspace):
            return
        parts: list[str] = []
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


class SettingsWindow(QWidget):
    saved = pyqtSignal(dict)

    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowTitle("这人行不？ · 设置")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(560, 620)
        self._drag = None

        shell = QVBoxLayout(self)
        shell.setContentsMargins(16, 16, 16, 16)
        card = QFrame()
        card.setObjectName("card")
        card.setStyleSheet(
            f"QFrame#card {{ background:{CARD.name()}; color:#F4F5F8; border:1px solid #2A2E3C; border-radius:22px; }}"
            " QFrame#card QLabel, QFrame#card QCheckBox { color:#F4F5F8; }"
        )
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 8)
        card.setGraphicsEffect(shadow)
        shell.addWidget(card)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(10)

        head = QHBoxLayout()
        title = QLabel("快捷键和录用规则")
        title.setFont(QFont("Microsoft YaHei UI", 16, QFont.Weight.Bold))
        close_btn = GhostButton("关闭")
        close_btn.clicked.connect(self.hide)
        head.addWidget(title)
        head.addStretch()
        head.addWidget(close_btn)
        layout.addLayout(head)

        tip = QLabel("打分通道已经内置，这里只改快捷键和怎么卡人。")
        tip.setWordWrap(True)
        tip.setStyleSheet("color:#D0D4E0;")
        layout.addWidget(tip)

        layout.addWidget(self._label("截图快捷键"))
        self.hotkey = HotkeyEdit()
        self.hotkey.setStyleSheet(
            "QLineEdit { background:#12141C; color:#FFFFFF; border:1px solid #3A3F51;"
            " border-radius:10px; padding:10px 12px; font-size:14px; }"
        )
        layout.addWidget(self.hotkey)

        self.autostart = QCheckBox("开机后自己起来（只在托盘里）")
        layout.addWidget(self.autostart)

        layout.addWidget(self._label("录用规则"))
        self.rules = QPlainTextEdit()
        self.rules.setPlaceholderText("项目经理怎么卡人，写在这里")
        self.rules.setStyleSheet(
            "QPlainTextEdit { background:#12141C; color:#FFFFFF; border:1px solid #3A3F51;"
            " border-radius:10px; padding:10px 12px; font-size:13px; }"
        )
        layout.addWidget(self.rules, 1)

        actions = QHBoxLayout()
        reset_btn = GhostButton("规则恢复默认")
        reset_btn.clicked.connect(self._reset_rules)
        save_btn = PrimaryButton("保存")
        save_btn.clicked.connect(self._save)
        actions.addWidget(reset_btn)
        actions.addStretch()
        actions.addWidget(save_btn)
        layout.addLayout(actions)

    def _label(self, text: str) -> QLabel:
        lab = QLabel(text)
        lab.setStyleSheet("color:#D8DCE8; font-size:13px; padding-top:4px;")
        return lab

    def load_values(self, cfg: dict) -> None:
        self.hotkey.setText(str(cfg.get("hotkey") or DEFAULTS["hotkey"]))
        self.rules.setPlainText(str(cfg.get("rules") or DEFAULT_RULES))
        self.autostart.setChecked(bool(cfg.get("autostart")))

    def _reset_rules(self) -> None:
        self.rules.setPlainText(DEFAULT_RULES)

    def _save(self) -> None:
        data = {
            "hotkey": self.hotkey.text().strip() or DEFAULTS["hotkey"],
            "rules": self.rules.toPlainText().strip() or DEFAULT_RULES,
            "autostart": self.autostart.isChecked(),
        }
        self.saved.emit(data)
        self.hide()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        self.move(geo.center() - self.rect().center())

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag = event_global_pos(event) - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event_global_pos(event) - self._drag)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag = None
        super().mouseReleaseEvent(event)
