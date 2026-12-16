# -*- coding: utf-8 -*-
from __future__ import annotations

from app.applog import open_log, read_tail, write as log_write
from app.qtcompat import (
    QCheckBox,
    QDialog,
    QFont,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
    pyqtSignal,
)
from app.platform_support import standalone
from app.runtime import credentials, gate_ok, gate_required, save_overrides
from app.theme import MUTED, TEXT
from app.version import APP_VERSION
from app.widgets import GhostButton, HotkeyEdit, PrimaryButton


class GateDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("开发者模式")
        self.setModal(True)
        self.resize(360, 160)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        tip = QLabel("请输入开发者密钥")
        tip.setWordWrap(True)
        tip.setStyleSheet("color:%s; font-size:13px;" % MUTED.name())
        layout.addWidget(tip)
        self.box = QLineEdit()
        self.box.setEchoMode(QLineEdit.EchoMode.Password)
        self.box.setPlaceholderText("开发者密钥")
        self.box.returnPressed.connect(self._ok)
        layout.addWidget(self.box)
        row = QHBoxLayout()
        cancel = GhostButton("取消")
        ok = PrimaryButton("确定")
        cancel.clicked.connect(self.reject)
        ok.clicked.connect(self._ok)
        row.addStretch()
        row.addWidget(cancel)
        row.addWidget(ok)
        layout.addLayout(row)

    def _ok(self) -> None:
        if gate_ok(self.box.text().strip()):
            self.accept()
            return
        self.box.clear()
        self.box.setPlaceholderText("密钥不对")


class LogDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("运行日志")
        self.resize(720, 480)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        layout.addWidget(self.view, 1)
        row = QHBoxLayout()
        refresh = GhostButton("刷新")
        open_btn = GhostButton("打开文件")
        close_btn = PrimaryButton("关闭")
        refresh.clicked.connect(self.reload)
        open_btn.clicked.connect(self._open)
        close_btn.clicked.connect(self.accept)
        row.addWidget(refresh)
        row.addWidget(open_btn)
        row.addStretch()
        row.addWidget(close_btn)
        layout.addLayout(row)
        self.reload()

    def reload(self) -> None:
        self.view.setPlainText(read_tail(500))
        bar = self.view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _open(self) -> None:
        open_log()


class SettingsPanel(QWidget):
    prefs_changed = pyqtSignal(dict)
    channel_changed = pyqtSignal()
    sync_requested = pyqtSignal()
    check_update_requested = pyqtSignal()
    apply_update_requested = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._unlocked = False
        self._mute = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        title = QLabel("设置")
        title.setFont(QFont("Microsoft YaHei UI", 14, QFont.Weight.Bold))
        title.setStyleSheet("color:%s;" % TEXT.name())
        layout.addWidget(title)
        layout.addWidget(_lab("截图快捷键"))
        self.hotkey = HotkeyEdit()
        self.hotkey.setMaximumWidth(220)
        self.hotkey.editingFinished.connect(self._emit_prefs)
        self.hotkey.textChanged.connect(self._emit_prefs)
        layout.addWidget(self.hotkey)

        self.autostart = QCheckBox("开机自动启动")
        self.autostart.stateChanged.connect(self._emit_prefs)
        layout.addWidget(self.autostart)

        self.sync_box = None
        self.sync_status = None
        self.update_hint = None
        if standalone():
            local_tip = QLabel("单机版。岗位、偏好、进展和打分通道只存在这台 Mac 上。")
            local_tip.setWordWrap(True)
            local_tip.setStyleSheet("color:%s; font-size:12px;" % MUTED.name())
            layout.addWidget(local_tip)
        else:
            self.sync_box = QCheckBox("岗位标准联机同步")
            self.sync_box.stateChanged.connect(self._emit_prefs)
            layout.addWidget(self.sync_box)
            sync_tip = QLabel("岗位标准，以及模型、密钥、API，一起同步。同时改时以最后保存的为准。")
            sync_tip.setWordWrap(True)
            sync_tip.setStyleSheet("color:%s; font-size:12px;" % MUTED.name())
            layout.addWidget(sync_tip)
            sync_row = QHBoxLayout()
            sync_btn = GhostButton("立即同步")
            sync_btn.clicked.connect(self.sync_requested.emit)
            sync_row.addWidget(sync_btn)
            sync_row.addStretch()
            layout.addLayout(sync_row)
            self.sync_status = QLabel("")
            self.sync_status.setWordWrap(True)
            self.sync_status.setStyleSheet("color:%s; font-size:12px;" % MUTED.name())
            layout.addWidget(self.sync_status)

            layout.addWidget(_lab("软件更新"))
            upd_row = QHBoxLayout()
            check_btn = GhostButton("检查更新")
            update_btn = PrimaryButton("立即更新")
            check_btn.clicked.connect(self.check_update_requested.emit)
            update_btn.clicked.connect(self.apply_update_requested.emit)
            upd_row.addWidget(check_btn)
            upd_row.addWidget(update_btn)
            upd_row.addStretch()
            layout.addLayout(upd_row)
            self.update_hint = QLabel("同事装好后，以后发新版本可以在这里直接更新。")
            self.update_hint.setWordWrap(True)
            self.update_hint.setStyleSheet("color:%s; font-size:12px;" % MUTED.name())
            layout.addWidget(self.update_hint)

        layout.addWidget(_lab("版本"))
        self.ver_lab = QLabel("当前版本 %s" % APP_VERSION)
        self.ver_lab.setStyleSheet("color:%s; font-size:13px;" % TEXT.name())
        layout.addWidget(self.ver_lab)

        self.dev_box = QCheckBox("开发者模式")
        self.dev_box.stateChanged.connect(self._on_dev)
        layout.addWidget(self.dev_box)

        self.dev_host = QWidget()
        self.dev_host.setVisible(False)
        dev = QVBoxLayout(self.dev_host)
        dev.setContentsMargins(0, 8, 0, 0)
        dev.setSpacing(8)
        dev.addWidget(_lab("模型"))
        self.model = QLineEdit()
        self.model.setPlaceholderText("模型名")
        dev.addWidget(self.model)
        dev.addWidget(_lab("密钥"))
        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key.setPlaceholderText("密钥")
        dev.addWidget(self.api_key)
        dev.addWidget(_lab("API"))
        self.base_url = QLineEdit()
        self.base_url.setPlaceholderText("https://…/v1")
        dev.addWidget(self.base_url)
        self.log_box = QCheckBox("记录日志")
        self.log_box.stateChanged.connect(self._save_channel)
        dev.addWidget(self.log_box)
        row = QHBoxLayout()
        save_btn = PrimaryButton("保存")
        log_btn = GhostButton("查看日志")
        save_btn.clicked.connect(self._save_channel)
        log_btn.clicked.connect(self._show_logs)
        row.addWidget(save_btn)
        row.addWidget(log_btn)
        row.addStretch()
        dev.addLayout(row)
        self.dev_hint = QLabel("")
        self.dev_hint.setStyleSheet("color:%s; font-size:12px;" % MUTED.name())
        self.dev_hint.setWordWrap(True)
        dev.addWidget(self.dev_hint)
        layout.addWidget(self.dev_host)
        layout.addStretch()

        for widget in (self.model, self.api_key, self.base_url):
            widget.editingFinished.connect(self._save_channel)

    def load(self, cfg: dict) -> None:
        self._mute = True
        self.hotkey.setText(str((cfg or {}).get("hotkey") or "Ctrl+Alt+R"))
        self.autostart.setChecked(bool((cfg or {}).get("autostart")))
        if self.sync_box is not None:
            self.sync_box.setChecked(bool((cfg or {}).get("sync_enabled", True)))
        self._mute = False

    def set_sync_status(self, text: str) -> None:
        if self.sync_status is None:
            return
        self.sync_status.setText(str(text or ""))

    def apply_remote_channel(self) -> None:
        self._fill_channel()

    def set_update_status(self, text: str) -> None:
        if self.update_hint is None:
            return
        self.update_hint.setText(str(text or ""))

    def _emit_prefs(self) -> None:
        if self._mute:
            return
        payload = {
            "hotkey": self.hotkey.text().strip() or "Ctrl+Alt+R",
            "autostart": self.autostart.isChecked(),
        }
        if self.sync_box is not None:
            payload["sync_enabled"] = self.sync_box.isChecked()
        self.prefs_changed.emit(payload)

    def _on_dev(self) -> None:
        if self._mute:
            return
        if not self.dev_box.isChecked():
            self._unlocked = False
            self.dev_host.setVisible(False)
            return
        if gate_required():
            dialog = GateDialog(self)
            if dialog.exec_() != QDialog.DialogCode.Accepted:
                self._mute = True
                self.dev_box.setChecked(False)
                self._mute = False
                return
        self._unlocked = True
        self._fill_channel()
        self.dev_host.setVisible(True)
        log_write("dev", "unlocked")

    def _fill_channel(self) -> None:
        creds = credentials()
        self._mute = True
        self.model.setText(str(creds.get("model") or ""))
        self.api_key.setText(str(creds.get("api_key") or ""))
        self.base_url.setText(str(creds.get("base_url") or ""))
        from app.runtime import log_enabled

        self.log_box.setChecked(bool(log_enabled()))
        self._mute = False

    def _save_channel(self) -> None:
        if self._mute or not self._unlocked:
            return
        save_overrides(
            {
                "model": self.model.text().strip(),
                "api_key": self.api_key.text().strip(),
                "base_url": self.base_url.text().strip(),
                "log_enabled": self.log_box.isChecked(),
            }
        )
        self.dev_hint.setText("已保存")
        log_write("dev", "channel saved log=%s" % int(self.log_box.isChecked()))
        self.channel_changed.emit()

    def _show_logs(self) -> None:
        LogDialog(self).exec_()


def _lab(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setStyleSheet("color:%s; font-size:12px;" % MUTED.name())
    return lab
