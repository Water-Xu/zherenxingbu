# -*- coding: utf-8 -*-
from __future__ import annotations

from app.jobs import MAX_JOBS, NAME_MAX, apply_tag_feedback, empty_job, has_rules, positive_pref_item, utc_stamp
from app.qtcompat import (
    QApplication,
    QComboBox,
    QFont,
    QFrame,
    QGuiApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPixmap,
    QPlainTextEdit,
    QRect,
    QScrollArea,
    QSize,
    QSizePolicy,
    QSplitter,
    QTabWidget,
    QTimer,
    QVBoxLayout,
    QWidget,
    Qt,
    pyqtSignal,
)
from app.progress import ProgressPanel
from app.settings_page import SettingsPanel
from app.store import format_brief
from app.theme import BG, BRAND, BRAND_LINE, CARD, CARD_SOFT, LINE, MUTED, TEXT, WARN, score_color, score_label
from app.version import APP_VERSION
from app.widgets import (
    Chip,
    FitScrollArea,
    FlowLayout,
    GhostButton,
    JobRow,
    PlusTile,
    PrimaryButton,
    ScoreRing,
    ThumbCard,
    sync_flow_height,
)

def _label(text: str, muted: bool = True) -> QLabel:
    lab = QLabel(text)
    color = MUTED.name() if muted else TEXT.name()
    lab.setStyleSheet("color:%s; font-size:12px;" % color)
    return lab


class JobListPanel(QWidget):
    current_changed = pyqtSignal(str)
    add_requested = pyqtSignal()
    delete_requested = pyqtSignal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumWidth(168)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(8)
        head = QHBoxLayout()
        title = QLabel("岗位")
        title.setFont(QFont("Microsoft YaHei UI", 14, QFont.Weight.Bold))
        title.setStyleSheet("color:%s;" % TEXT.name())
        head.addWidget(title)
        head.addStretch()
        self.add_btn = GhostButton("新建")
        self.add_btn.setFixedHeight(32)
        self.add_btn.clicked.connect(self.add_requested.emit)
        head.addWidget(self.add_btn)
        layout.addLayout(head)
        self.list = QListWidget()
        self.list.setSpacing(2)
        self.list.setWordWrap(True)
        self.list.currentItemChanged.connect(self._on_current)
        layout.addWidget(self.list, 1)
        self._mute = False

    def _on_current(self, current, _previous) -> None:
        if self._mute or current is None:
            return
        self.current_changed.emit(str(current.data(Qt.ItemDataRole.UserRole) or ""))

    def selected_id(self) -> str:
        item = self.list.currentItem()
        if item is None:
            return ""
        return str(item.data(Qt.ItemDataRole.UserRole) or "")

    def reload(self, jobs: list, selected_id: str = "") -> None:
        self._mute = True
        self.list.clear()
        pick = None
        can_delete = len(jobs) > 1
        for job in jobs:
            item = QListWidgetItem()
            job_id = str(job.get("id") or "")
            item.setData(Qt.ItemDataRole.UserRole, job_id)
            status = "可以打分" if has_rules(job) else "还没有标准"
            row = JobRow(job_id, str(job.get("name") or "未命名"), status, can_delete)
            row.delete_clicked.connect(self.delete_requested.emit)
            item.setSizeHint(row.sizeHint())
            self.list.addItem(item)
            self.list.setItemWidget(item, row)
            if job_id == selected_id:
                pick = item
        if pick is None and self.list.count():
            pick = self.list.item(0)
        if pick is not None:
            self.list.setCurrentItem(pick)
        self._mute = False
        self.add_btn.setEnabled(len(jobs) < MAX_JOBS)

    def update_row(self, job_id: str, name: str, status: str) -> None:
        target = str(job_id or "")
        if not target:
            return
        for index in range(self.list.count()):
            item = self.list.item(index)
            if item is None or str(item.data(Qt.ItemDataRole.UserRole) or "") != target:
                continue
            row = self.list.itemWidget(item)
            if row is not None:
                row.set_info(name, status)
            return


class JobEditorPanel(QWidget):
    generate_requested = pyqtSignal()
    changed = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._job_id = ""
        self._updated_at = ""
        self._mute = False
        self.setMinimumWidth(360)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 0, 0, 0)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        title = QLabel("评分标准")
        title.setFont(QFont("Microsoft YaHei UI", 14, QFont.Weight.Bold))
        title.setStyleSheet("color:%s;" % TEXT.name())
        title.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        layout.addWidget(title)
        tip = QLabel("打分时会把评分标准和偏好拼在一起。改偏好不用重生成标准。岗位会联机同步，冲突留最后改的那份。")
        tip.setWordWrap(True)
        tip.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        tip.setStyleSheet("color:%s; font-size:12px;" % MUTED.name())
        layout.addWidget(tip)
        layout.addWidget(_label("岗位名称"))
        self.name = QLineEdit()
        self.name.setMaxLength(NAME_MAX)
        self.name.setPlaceholderText("例如：Java 后端")
        self.name.setMinimumHeight(36)
        self.name.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout.addWidget(self.name)
        layout.addWidget(_label("岗位 JD"))
        self.jd = QPlainTextEdit()
        self.jd.setPlaceholderText("把 JD 贴进来")
        self._fix_box(self.jd, 128)
        layout.addWidget(self.jd)
        layout.addWidget(_label("我们的偏好"))
        self.prefs = QPlainTextEdit()
        self.prefs.setPlaceholderText("想要什么样的人，不要什么样的人")
        self._fix_box(self.prefs, 96)
        layout.addWidget(self.prefs)
        gen_row = QHBoxLayout()
        self.gen_btn = PrimaryButton("生成评分标准")
        self.gen_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.gen_btn.clicked.connect(self.generate_requested.emit)
        self.gen_hint = QLabel("")
        self.gen_hint.setStyleSheet("color:%s; font-size:12px;" % MUTED.name())
        gen_row.addWidget(self.gen_btn)
        gen_row.addWidget(self.gen_hint, 1)
        layout.addLayout(gen_row)
        layout.addWidget(_label("评分标准"))
        self.rules = QPlainTextEdit()
        self.rules.setPlaceholderText("点上面生成，也可以自己写")
        self._fix_box(self.rules, 160)
        layout.addWidget(self.rules)
        layout.addStretch(1)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(450)
        self._save_timer.timeout.connect(self.changed.emit)
        self.name.textChanged.connect(self._on_edit)
        self.jd.textChanged.connect(self._on_edit)
        self.prefs.textChanged.connect(self._on_edit)
        self.rules.textChanged.connect(self._on_edit)

    def _fix_box(self, box: QPlainTextEdit, height: int) -> None:
        box.setFixedHeight(height)
        box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def _on_edit(self) -> None:
        if self._mute:
            return
        self._save_timer.start()

    def flush_pending(self) -> None:
        if self._save_timer.isActive():
            self._save_timer.stop()
            if not self._mute:
                self.changed.emit()

    def load_job(self, job: dict) -> None:
        job = job or {}
        self._mute = True
        self._save_timer.stop()
        self._job_id = str(job.get("id") or "")
        self._updated_at = str(job.get("updated_at") or "")
        self.name.setText(str(job.get("name") or ""))
        self.jd.setPlainText(str(job.get("jd") or ""))
        self.prefs.setPlainText(str(job.get("prefs") or ""))
        self.rules.setPlainText(str(job.get("rules") or ""))
        self.gen_hint.setText("可以打分了" if has_rules(job) else "还没有标准")
        self.set_generating(False)
        self._mute = False

    def collect(self) -> dict:
        job = empty_job()
        job["id"] = self._job_id or job["id"]
        job["name"] = self.name.text().strip() or "未命名岗位"
        job["jd"] = self.jd.toPlainText()
        job["prefs"] = self.prefs.toPlainText()
        job["rules"] = self.rules.toPlainText()
        job["updated_at"] = self._updated_at
        return job

    def touch(self) -> None:
        self._updated_at = utc_stamp()

    def set_rules(self, text: str, hint: str = None) -> None:
        self._mute = True
        self.rules.setPlainText(text)
        if hint is None:
            self.gen_hint.setText("生成好了，可以直接改")
        elif hint:
            self.gen_hint.setText(hint)
        self._mute = False

    def set_prefs(self, text: str, stamp: str = "") -> None:
        self._mute = True
        self.prefs.setPlainText(text)
        if stamp:
            self._updated_at = str(stamp)
        self._mute = False

    def set_generating(self, busy: bool) -> None:
        self.gen_btn.setEnabled(not busy)
        self.gen_btn.setText("生成中…" if busy else "生成评分标准")


class ScoreBench(QWidget):
    more_requested = pyqtSignal()
    pdf_requested = pyqtSignal()
    remove_page_requested = pyqtSignal(int)
    score_requested = pyqtSignal()
    again_requested = pyqtSignal()
    reset_requested = pyqtSignal()
    tag_clicked = pyqtSignal(str, str)
    job_changed = pyqtSignal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._pages: list = []
        self._from_pdf = False
        self._mode = "idle"
        self._mute_combo = False
        self._result = None

        self.setObjectName("scoreBench")
        self.setAutoFillBackground(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.setStyleSheet(
            "QWidget#scoreBench { background:%s; color:%s; }" % (CARD.name(), TEXT.name())
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        title = QLabel("打分")
        title.setFont(QFont("Microsoft YaHei UI", 14, QFont.Weight.Bold))
        title.setStyleSheet("color:%s;" % TEXT.name())
        title.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        layout.addWidget(title)

        self.pdf_btn = GhostButton("打开 PDF")
        self.pdf_btn.setMinimumSize(168, 44)
        self.pdf_btn.setStyleSheet(
            "QPushButton { background:#FFFFFF; color:#1F2430; border:1px solid #C9D8F5; "
            "border-radius:8px; padding:10px 22px; font-size:15px; font-weight:600; }"
            "QPushButton:hover { background:#EAF1FE; border-color:#2F6FED; }"
            "QPushButton:pressed { background:#DCE7FC; }"
        )
        self.pdf_btn.clicked.connect(self.pdf_requested.emit)
        self.reset_btn = GhostButton("初始化")
        self.reset_btn.setMinimumSize(112, 44)
        self.reset_btn.setStyleSheet(
            "QPushButton { background:#FFFFFF; color:#1F2430; border:1px solid #C9D8F5; "
            "border-radius:8px; padding:10px 18px; font-size:15px; font-weight:600; }"
            "QPushButton:hover { background:#EAF1FE; border-color:#2F6FED; }"
            "QPushButton:pressed { background:#DCE7FC; }"
        )
        self.reset_btn.clicked.connect(self.reset_requested.emit)
        pdf_row = QHBoxLayout()
        pdf_row.setSpacing(10)
        pdf_row.addWidget(self.pdf_btn)
        pdf_row.addWidget(self.reset_btn)
        pdf_row.addStretch()
        layout.addLayout(pdf_row)

        self.thumb_host = QWidget()
        self.thumb_host.setStyleSheet("background:%s;" % CARD_SOFT.name())
        self.thumb_row = QHBoxLayout(self.thumb_host)
        self.thumb_row.setContentsMargins(10, 10, 10, 10)
        self.thumb_row.setSpacing(10)
        self.thumb_area = QScrollArea()
        self.thumb_area.setWidgetResizable(True)
        self.thumb_area.setFixedHeight(148)
        self.thumb_area.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.thumb_area.setFrameShape(QFrame.Shape.NoFrame)
        self.thumb_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.thumb_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.thumb_area.setWidget(self.thumb_host)
        self.thumb_area.viewport().setStyleSheet("background:%s;" % CARD_SOFT.name())
        self.thumb_area.setStyleSheet(
            "QScrollArea { background:%s; border:1px solid %s; border-radius:8px; }"
            "QScrollBar:horizontal { height:6px; background:transparent; }"
            "QScrollBar::handle:horizontal { background:%s; border-radius:3px; }"
            % (CARD_SOFT.name(), LINE.name(), BRAND_LINE.name())
        )
        layout.addWidget(self.thumb_area)

        self.status = QLabel("点 + 截简历，或打开 PDF")
        self.status.setWordWrap(True)
        self.status.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.status.setStyleSheet("color:%s; font-size:13px;" % MUTED.name())
        layout.addWidget(self.status)

        job_row = QHBoxLayout()
        job_row.addWidget(_label("岗位"))
        self.job_combo = QComboBox()
        self.job_combo.setMinimumHeight(36)
        self.job_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.job_combo.currentIndexChanged.connect(self._on_combo)
        job_row.addWidget(self.job_combo, 1)
        layout.addLayout(job_row)

        self.score_btn = PrimaryButton("打分")
        self.score_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.score_btn.setMinimumHeight(40)
        self.score_btn.clicked.connect(self.score_requested.emit)
        layout.addWidget(self.score_btn)

        self.dots = QLabel("")
        self.dots.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.dots.setStyleSheet("color:%s; font-size:22px;" % BRAND.name())
        layout.addWidget(self.dots)

        score_row = QHBoxLayout()
        score_row.setSpacing(16)
        self.ring = ScoreRing()
        self.ring.hide()
        meta = QVBoxLayout()
        meta.setSpacing(4)
        self.score_hint = QLabel("")
        self.score_hint.setFont(QFont("Microsoft YaHei UI", 18, QFont.Weight.Bold))
        self.score_hint.setWordWrap(True)
        self.score_hint.setStyleSheet("background:transparent; border:none;")
        self.job_used = QLabel("")
        self.job_used.setWordWrap(True)
        self.job_used.setStyleSheet(
            "color:%s; font-size:13px; background:transparent; border:none;" % MUTED.name()
        )
        self.name_lab = QLabel("")
        self.name_lab.setWordWrap(True)
        self.name_lab.setStyleSheet(
            "color:%s; font-size:15px; background:transparent; border:none;" % TEXT.name()
        )
        self.meta_lab = QLabel("")
        self.meta_lab.setWordWrap(True)
        self.meta_lab.setStyleSheet(
            "color:%s; font-size:12px; background:transparent; border:none;" % MUTED.name()
        )
        self.summary_lab = QLabel("")
        self.summary_lab.setWordWrap(True)
        self.summary_lab.setStyleSheet(
            "font-size:13px; line-height:150%%; color:%s;" % TEXT.name()
        )
        meta.addWidget(self.score_hint)
        meta.addWidget(self.job_used)
        meta.addWidget(self.name_lab)
        meta.addWidget(self.meta_lab)
        self.summary_lab.hide()
        meta.addStretch()
        score_row.addWidget(self.ring, 0, Qt.AlignmentFlag.AlignTop)
        score_row.addLayout(meta, 1)
        self.score_box = QWidget()
        self.score_box.setMinimumHeight(0)
        self.score_box.setStyleSheet("background:transparent; border:none;")
        score_row.setContentsMargins(14, 12, 14, 12)
        self.score_box.setLayout(score_row)
        layout.addWidget(self.score_box)

        self.sub_box = QWidget()
        self.sub_box.setStyleSheet(
            "background:%s; border:1px solid %s; border-radius:10px; padding:8px 10px;"
            % (CARD_SOFT.name(), LINE.name())
        )
        sub_layout = QVBoxLayout(self.sub_box)
        sub_layout.setContentsMargins(10, 8, 10, 8)
        sub_layout.setSpacing(6)
        self.sub_labels = {}
        for key, title_text in (
            ("keyword", "硬性关键词"),
            ("depth", "是不是自己搭过"),
            ("robustness", "评测含量"),
            ("background", "年限 / 背景"),
        ):
            row = QHBoxLayout()
            name = QLabel(title_text)
            name.setStyleSheet("color:%s; font-size:12px;" % MUTED.name())
            name.setFixedWidth(92)
            bar = QLabel("")
            bar.setStyleSheet("color:%s; font-size:12px;" % TEXT.name())
            row.addWidget(name)
            row.addWidget(bar, 1)
            sub_layout.addLayout(row)
            self.sub_labels[key] = bar
        layout.addWidget(self.sub_box)

        self.chip_host = QWidget()
        self.chip_host.setStyleSheet("background:%s;" % CARD.name())
        self.chip_host.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.chip_layout = FlowLayout(self.chip_host, spacing=8)
        layout.addWidget(self.chip_host)

        self.reason_lab = QLabel("")
        self.reason_lab.setWordWrap(True)
        self.reason_lab.setStyleSheet(
            "color:%s; font-size:13px; line-height:165%%;" % TEXT.name()
        )
        layout.addWidget(self.reason_lab)

        bottom = QHBoxLayout()
        self.copy_btn = PrimaryButton("复制结论")
        self.retry_btn = PrimaryButton("重试")
        self.again_btn = GhostButton("再截一份")
        self.copy_btn.clicked.connect(self._copy)
        self.retry_btn.clicked.connect(self.score_requested.emit)
        self.again_btn.clicked.connect(self.again_requested.emit)
        bottom.addWidget(self.copy_btn, 1)
        bottom.addWidget(self.retry_btn, 1)
        bottom.addWidget(self.again_btn)
        self.action_box = QWidget()
        self.action_box.setStyleSheet(
            "background:%s; border:1px solid %s; border-radius:10px;" % (CARD.name(), LINE.name())
        )
        bottom.setContentsMargins(12, 10, 12, 10)
        self.action_box.setLayout(bottom)
        layout.addWidget(self.action_box)
        layout.addStretch(1)

        self._dot_n = 0
        self._dot_timer = QTimer(self)
        self._dot_timer.setInterval(320)
        self._dot_timer.timeout.connect(self._tick_dots)
        self.show_idle()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._sync_scroll()

    def _sync_scroll(self) -> None:
        if self.chip_host.isVisible():
            sync_flow_height(self.chip_host)
        else:
            self.chip_host.setMinimumHeight(0)
        self.updateGeometry()
        parent = self.parent()
        while parent is not None:
            if hasattr(parent, "fit_content"):
                parent.fit_content()
                break
            parent = parent.parent()

    def _on_combo(self, _index: int) -> None:
        if self._mute_combo:
            return
        self.job_changed.emit(self.score_job_id())

    def score_job_id(self) -> str:
        return str(self.job_combo.currentData() or "")

    def reload_jobs(self, jobs: list, selected_id: str = "") -> None:
        self._mute_combo = True
        self.job_combo.clear()
        pick = 0
        for index, job in enumerate(jobs):
            label = str(job.get("name") or "未命名岗位")
            if not has_rules(job):
                label += "（还没有标准）"
            self.job_combo.addItem(label, job.get("id"))
            if selected_id and job.get("id") == selected_id:
                pick = index
        if self.job_combo.count():
            self.job_combo.setCurrentIndex(pick)
        self._mute_combo = False

    def set_score_job(self, job_id: str) -> None:
        target = str(job_id or "")
        self._mute_combo = True
        for index in range(self.job_combo.count()):
            if str(self.job_combo.itemData(index) or "") == target:
                self.job_combo.setCurrentIndex(index)
                break
        self._mute_combo = False

    def is_collecting(self) -> bool:
        return self._mode == "collect"

    def is_result(self) -> bool:
        return self._mode == "result"

    def from_pdf(self) -> bool:
        return self._from_pdf

    def _can_edit_pages(self) -> bool:
        return self._mode in ("idle", "collect")

    def _fill_thumbs(self, pages: list) -> None:
        self._pages = list(pages)
        while self.thumb_row.count():
            item = self.thumb_row.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        can_remove = self._can_edit_pages()
        for index, pixmap in enumerate(pages):
            card = ThumbCard(pixmap, index, can_remove=can_remove)
            card.remove_requested.connect(self.remove_page_requested.emit)
            self.thumb_row.addWidget(card)
        plus = PlusTile()
        plus.clicked.connect(self.more_requested.emit)
        plus.setEnabled(self._can_edit_pages() and len(pages) < 8)
        self.thumb_row.addWidget(plus)
        if not pages:
            tip = QLabel("点 + 开始")
            tip.setStyleSheet("color:%s; font-size:14px;" % MUTED.name())
            self.thumb_row.addWidget(tip)
        self.thumb_row.addStretch()

    def _add_chip(self, item, kind: str, prefix: str) -> None:
        token = str(item or "").strip()
        if not token:
            return
        chip = Chip("%s · %s" % (prefix, token), kind, item=token, clickable=True)
        chip.clicked.connect(self.tag_clicked.emit)
        self.chip_layout.addWidget(chip)

    def _clear_chips(self) -> None:
        while self.chip_layout.count():
            item = self.chip_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _tick_dots(self) -> None:
        self._dot_n = (self._dot_n + 1) % 4
        self.dots.setText("·" * (self._dot_n + 1))

    def _apply_mode(self, mode: str) -> None:
        self._mode = mode
        loading = mode == "loading"
        collect = mode in ("idle", "collect")
        done = mode in ("result", "error")
        self.dots.setVisible(loading)
        self.score_box.setVisible(mode == "result")
        self.ring.setVisible(mode == "result")
        self.sub_box.setVisible(mode == "result")
        self.chip_host.setVisible(mode == "result")
        self.reason_lab.setVisible(mode == "result")
        self.action_box.setVisible(done)
        self.score_btn.setVisible(collect)
        self.copy_btn.setVisible(mode == "result")
        self.copy_btn.setEnabled(mode == "result")
        self.retry_btn.setVisible(mode == "error")
        self.retry_btn.setEnabled(bool(self._pages) and mode == "error")
        self.again_btn.setText("再传一份" if self._from_pdf else "再截一份")
        self.score_btn.setEnabled(bool(self._pages) and mode == "collect")
        if mode != "error":
            self.status.setStyleSheet("color:%s; font-size:13px;" % MUTED.name())
        if loading:
            self._dot_timer.start()
        else:
            self._dot_timer.stop()
            self.dots.setText("")

    def show_idle(self, message: str = "") -> None:
        self._result = None
        self._from_pdf = False
        self._mode = "idle"
        self._fill_thumbs([])
        self.status.setText(message or "点 + 截简历，或打开 PDF")
        self._clear_result_text()
        self._apply_mode("idle")

    def show_collecting(self, pages: list, from_pdf: bool = False, hint: str = "") -> None:
        self._result = None
        self._from_pdf = from_pdf
        self._mode = "collect"
        self._fill_thumbs(pages)
        count = len(pages)
        if hint:
            self.status.setText(hint)
        elif from_pdf:
            self.status.setText("已导入 %s 页" % count)
        else:
            self.status.setText("已截 %s 页" % count)
        self._clear_result_text()
        self._apply_mode("collect")

    def show_loading(self, pages: list, from_pdf: bool = False) -> None:
        self._from_pdf = from_pdf
        self._mode = "loading"
        self._fill_thumbs(pages)
        self.status.setText("正在打分…")
        self._clear_result_text()
        self._apply_mode("loading")

    def show_error(self, message: str) -> None:
        self._mode = "error"
        self._apply_mode("error")
        self._fill_thumbs(self._pages)
        self.ring.hide()
        self.sub_box.hide()
        self.chip_host.hide()
        self.status.setText(message)
        self.status.setStyleSheet("color:%s; font-size:13px;" % WARN.name())
        self.score_hint.setText("没打出分")
        self.score_hint.setStyleSheet("color:%s;" % WARN.name())

    def show_result(self, result: dict, job_name: str = "") -> None:
        self._result = result
        score = int(result.get("score") or 0)
        color = score_color(score)
        self.ring.set_score(score)
        self._mode = "result"
        self._apply_mode("result")
        self._fill_thumbs(self._pages)
        self.status.setText("打分完成 · 共 %s 页" % len(self._pages))
        self.score_hint.setText(score_label(score))
        self.score_hint.setStyleSheet("color:%s;" % color.name())
        self.job_used.setText("按：%s" % (job_name or "当前岗位"))
        self.name_lab.setText(result.get("name") or "没认出姓名")
        bits = []
        if result.get("years") not in (None, ""):
            bits.append("%s 年" % result["years"])
        if result.get("school"):
            bits.append(str(result["school"]))
        self.meta_lab.setText(" · ".join(bits) if bits else "年限 / 学校未识别")
        self.summary_lab.setText("")
        brief = format_brief(result, include_summary=True)
        self.reason_lab.setText(brief or "这次没有写出简介")
        self.reason_lab.setVisible(True)
        subs = result.get("subscores") or {}
        has_sub = False
        for key, bar in self.sub_labels.items():
            value = int(subs.get(key) or 0)
            if value:
                has_sub = True
            filled = max(0, min(10, value // 10))
            bar.setText("%s%s  %s" % ("█" * filled, "░" * (10 - filled), value))
        self.sub_box.setVisible(has_sub)
        self._clear_chips()
        for item in result.get("blacklist") or []:
            self._add_chip(item, "bad", "不符")
        for item in result.get("hits") or []:
            self._add_chip(item, "hit", "命中")
        for item in result.get("misses") or []:
            self._add_chip(item, "miss", "待补")
        self.chip_host.setVisible(self.chip_layout.count() > 0)
        self._sync_scroll()
        QTimer.singleShot(0, self._sync_scroll)

    def _clear_result_text(self) -> None:
        self.score_hint.setText("")
        self.job_used.setText("")
        self.name_lab.setText("")
        self.meta_lab.setText("")
        self.summary_lab.setText("")
        self.reason_lab.setText("")
        self._clear_chips()

    def _copy(self) -> None:
        if not self._result:
            return
        from app.qtcompat import QApplication

        result = self._result
        lines = [
            "【这人行不？】%s分 · %s" % (result.get("score"), score_label(int(result.get("score") or 0))),
        ]
        if self.job_used.text():
            lines.append(self.job_used.text())
        if result.get("name"):
            lines.append("姓名：%s" % result["name"])
        if result.get("years") not in (None, ""):
            lines.append("年限：%s 年" % result["years"])
        if result.get("school"):
            lines.append("学校：%s" % result["school"])
        brief = format_brief(result)
        if brief:
            lines.append(brief)
        if result.get("blacklist"):
            lines.append("不符：" + "；".join(result["blacklist"]))
        if result.get("hits"):
            lines.append("命中：" + "；".join(result["hits"]))
        if result.get("misses"):
            lines.append("待补：" + "；".join(result["misses"]))
        QApplication.clipboard().setText("\n".join(lines))
        old = self.copy_btn.text()
        self.copy_btn.setText("已复制")
        QTimer.singleShot(1400, lambda: self.copy_btn.setText(old))


class MainWindow(QWidget):
    more_requested = pyqtSignal()
    pdf_requested = pyqtSignal()
    reset_requested = pyqtSignal()
    remove_page_requested = pyqtSignal(int)
    score_requested = pyqtSignal()
    again_requested = pyqtSignal()
    generate_requested = pyqtSignal(dict)
    jobs_saved = pyqtSignal(list, str)
    job_removed = pyqtSignal(str)
    prefs_changed = pyqtSignal(dict)
    score_job_changed = pyqtSignal(str)
    job_switched = pyqtSignal(str)
    progress_status_changed = pyqtSignal(int, str, str)
    progress_open_resume = pyqtSignal(str)
    channel_changed = pyqtSignal()
    tag_pref_requested = pyqtSignal(str, str, str)
    check_update_requested = pyqtSignal()
    apply_update_requested = pyqtSignal()
    sync_now_requested = pyqtSignal()

    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowTitle("这人行不？")
        self.setMinimumSize(720, 560)
        self.setStyleSheet(
            "MainWindow, QWidget#root { background:%s; color:%s; }" % (BG.name(), TEXT.name())
        )
        self.setObjectName("root")
        self._jobs = []

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(12)

        head = QHBoxLayout()
        title = QLabel("这人行不？")
        title.setFont(QFont("Microsoft YaHei UI", 20, QFont.Weight.Bold))
        title.setStyleSheet("color:%s;" % TEXT.name())
        sub = QLabel("截简历，看得分")
        sub.setStyleSheet("color:%s; font-size:13px; padding-left:10px;" % MUTED.name())
        ver = QLabel(APP_VERSION)
        ver.setStyleSheet("color:%s; font-size:12px;" % MUTED.name())
        head.addWidget(title)
        head.addWidget(sub)
        head.addStretch()
        head.addWidget(ver)
        root.addLayout(head)

        self.job_list = JobListPanel()
        self.editor = JobEditorPanel()
        self.bench = ScoreBench()
        self.progress = ProgressPanel()
        self.settings = SettingsPanel()

        jobs_page = QFrame()
        jobs_page.setObjectName("card")
        jobs_page.setStyleSheet(
            "QFrame#card { background:%s; border:1px solid %s; border-radius:10px; }"
            % (CARD.name(), LINE.name())
        )
        jobs_split = QSplitter(Qt.Orientation.Horizontal)
        jobs_split.setChildrenCollapsible(False)
        editor_scroll = FitScrollArea()
        editor_scroll.setWidgetResizable(True)
        editor_scroll.setFrameShape(QFrame.Shape.NoFrame)
        editor_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        editor_scroll.setWidget(self.editor)
        editor_scroll.setStyleSheet(
            "QScrollArea { background:%s; border: none; }"
            "QScrollArea > QWidget > QWidget { background:%s; }" % (CARD.name(), CARD.name())
        )
        editor_scroll.viewport().setAutoFillBackground(True)
        editor_scroll.viewport().setStyleSheet("background:%s;" % CARD.name())
        jobs_split.addWidget(self.job_list)
        jobs_split.addWidget(editor_scroll)
        jobs_split.setStretchFactor(0, 2)
        jobs_split.setStretchFactor(1, 7)
        jobs_split.setSizes([200, 740])
        jobs_l = QVBoxLayout(jobs_page)
        jobs_l.setContentsMargins(16, 14, 16, 14)
        jobs_l.addWidget(jobs_split)

        score_page = QFrame()
        score_page.setObjectName("card")
        score_page.setStyleSheet(
            "QFrame#card { background:%s; border:1px solid %s; border-radius:10px; }"
            % (CARD.name(), LINE.name())
        )
        score_l = QVBoxLayout(score_page)
        score_l.setContentsMargins(16, 14, 16, 14)
        score_scroll = FitScrollArea()
        score_scroll.setWidgetResizable(True)
        score_scroll.setFrameShape(QFrame.Shape.NoFrame)
        score_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        score_scroll.setWidget(self.bench)
        self._score_scroll = score_scroll
        score_scroll.setStyleSheet(
            "QScrollArea { background:%s; border: none; }"
            "QScrollArea > QWidget > QWidget { background:%s; }" % (CARD.name(), CARD.name())
        )
        score_scroll.viewport().setAutoFillBackground(True)
        score_scroll.viewport().setStyleSheet("background:%s;" % CARD.name())
        score_l.addWidget(score_scroll)

        progress_page = QFrame()
        progress_page.setObjectName("card")
        progress_page.setStyleSheet(
            "QFrame#card { background:%s; border:1px solid %s; border-radius:10px; }"
            % (CARD.name(), LINE.name())
        )
        progress_l = QVBoxLayout(progress_page)
        progress_l.setContentsMargins(16, 14, 16, 14)
        progress_l.addWidget(self.progress)

        settings_page = QFrame()
        settings_page.setObjectName("card")
        settings_page.setStyleSheet(
            "QFrame#card { background:%s; border:1px solid %s; border-radius:10px; }"
            % (CARD.name(), LINE.name())
        )
        settings_l = QVBoxLayout(settings_page)
        settings_l.setContentsMargins(16, 14, 16, 14)
        settings_scroll = FitScrollArea()
        settings_scroll.setWidgetResizable(True)
        settings_scroll.setFrameShape(QFrame.Shape.NoFrame)
        settings_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        settings_scroll.setWidget(self.settings)
        settings_scroll.setStyleSheet("QScrollArea { background:transparent; border: none; }")
        settings_l.addWidget(settings_scroll)

        self.tabs = QTabWidget()
        self.tabs.addTab(score_page, "打分")
        self.tabs.addTab(progress_page, "招聘进展")
        self.tabs.addTab(jobs_page, "岗位标准")
        self.tabs.addTab(settings_page, "设置")
        self.tabs.setCurrentIndex(0)
        root.addWidget(self.tabs, 1)

        self.job_list.current_changed.connect(self._on_job_clicked)
        self.job_list.add_requested.connect(self._add_job)
        self.job_list.delete_requested.connect(self._delete_job)
        self.editor.generate_requested.connect(self._on_generate)
        self.editor.changed.connect(self._flush_jobs)
        self.bench.more_requested.connect(self.more_requested.emit)
        self.bench.pdf_requested.connect(self.pdf_requested.emit)
        self.bench.reset_requested.connect(self.reset_requested.emit)
        self.bench.remove_page_requested.connect(self.remove_page_requested.emit)
        self.bench.score_requested.connect(self.score_requested.emit)
        self.bench.again_requested.connect(self.again_requested.emit)
        self.bench.tag_clicked.connect(self._on_tag_clicked)
        self.bench.job_changed.connect(self.score_job_changed.emit)
        self.progress.status_changed.connect(self.progress_status_changed.emit)
        self.progress.open_resume.connect(self.progress_open_resume.emit)
        self.settings.prefs_changed.connect(self.prefs_changed.emit)
        self.settings.channel_changed.connect(self.channel_changed.emit)
        self.settings.sync_requested.connect(self.sync_now_requested.emit)
        self.settings.check_update_requested.connect(self.check_update_requested.emit)
        self.settings.apply_update_requested.connect(self.apply_update_requested.emit)
        self.tabs.currentChanged.connect(self._on_tab)
        self._fit_startup_size()

    def _available_rect(self) -> QRect:
        screen = None
        app = QApplication.instance()
        if app is not None:
            screen = app.primaryScreen()
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        if screen is None:
            return QRect(0, 0, 1280, 800)
        return screen.availableGeometry()

    def _content_height(self) -> int:
        heights = []
        for widget in (self.editor, self.bench, self.settings, self.progress):
            layout = widget.layout()
            if layout is not None:
                heights.append(int(layout.sizeHint().height()))
            heights.append(int(widget.sizeHint().height()))
        return max(heights) if heights else 560

    def _fit_startup_size(self) -> None:
        geo = self._available_rect()
        chrome = 16 + 14 + 18 + 18 + 12 + 40 + 46 + 28 + 28
        need_w = 1320
        need_h = max(self._content_height() + chrome, 900)
        min_w = min(720, geo.width())
        min_h = min(560, geo.height())
        self.setMinimumSize(max(1, min_w), max(1, min_h))
        width = min(need_w, geo.width())
        height = min(need_h, geo.height())
        width = max(width, min_w)
        height = max(height, min_h)
        left = geo.x() + max(0, (geo.width() - width) // 2)
        top = geo.y() + max(0, (geo.height() - height) // 2)
        self.setGeometry(left, top, width, height)

    def load_prefs(self, cfg: dict) -> None:
        self.settings.load(cfg)

    def apply_synced_jobs(self, jobs: list) -> None:
        pick = str(self.editor.collect().get("id") or "")
        score = self.bench.score_job_id()
        self.load_jobs(jobs, pick, score or pick)

    def apply_synced_channel(self, changed: bool) -> None:
        if changed:
            self.settings.apply_remote_channel()

    def set_sync_status(self, text: str) -> None:
        self.settings.set_sync_status(text)

    def set_update_status(self, text: str) -> None:
        self.settings.set_update_status(text)

    def load_jobs(self, jobs: list, selected_id: str = "", score_job_id: str = "") -> None:
        self._jobs = list(jobs or [])
        if not self._jobs:
            self._jobs = [empty_job("AI 测试 / Agent 测试")]
        pick = selected_id or self._jobs[0]["id"]
        self.job_list.reload(self._jobs, pick)
        job = None
        for item in self._jobs:
            if item.get("id") == pick:
                job = item
                break
        self.editor.load_job(job or self._jobs[0])
        self.bench.reload_jobs(self._jobs, score_job_id or pick)
        self.progress.reload_jobs(self._jobs, pick)

    def current_edit_job(self) -> dict:
        return self.editor.collect()

    def score_job_id(self) -> str:
        return self.bench.score_job_id()

    def set_score_job(self, job_id: str) -> None:
        self.bench.set_score_job(job_id)

    def set_generating(self, busy: bool) -> None:
        self.editor.set_generating(busy)

    def set_generated_rules(self, text: str) -> None:
        self.editor.set_rules(text)
        self._flush_jobs()

    def _sync_editor_into_jobs(self) -> None:
        current = self.editor.collect()
        found = False
        for index, job in enumerate(self._jobs):
            if job.get("id") == current.get("id"):
                self._jobs[index] = current
                found = True
                break
        if not found:
            self._jobs.append(current)

    def _flush_jobs(self) -> None:
        self.editor.touch()
        self._sync_editor_into_jobs()
        current = self.editor.collect()
        job_id = str(current.get("id") or "")
        self.jobs_saved.emit(list(self._jobs), job_id)
        self.job_list.update_row(
            job_id,
            str(current.get("name") or "未命名"),
            "可以打分" if has_rules(current) else "还没有标准",
        )
        self.bench.reload_jobs(self._jobs, self.bench.score_job_id() or job_id)
        self.progress.reload_jobs(self._jobs, job_id)

    def _on_job_clicked(self, job_id: str) -> None:
        if not job_id:
            return
        self.editor.flush_pending()
        self._sync_editor_into_jobs()
        for job in self._jobs:
            if job.get("id") == job_id:
                self.editor.load_job(job)
                break
        self.jobs_saved.emit(list(self._jobs), job_id)
        self.job_switched.emit(job_id)

    def _add_job(self) -> None:
        if len(self._jobs) >= MAX_JOBS:
            return
        self.editor.flush_pending()
        self._sync_editor_into_jobs()
        job = empty_job()
        job["updated_at"] = utc_stamp()
        self._jobs.append(job)
        self.editor.load_job(job)
        self.jobs_saved.emit(list(self._jobs), job["id"])
        self.job_list.reload(self._jobs, job["id"])
        self.bench.reload_jobs(self._jobs, self.bench.score_job_id())
        self.progress.reload_jobs(self._jobs, job["id"])

    def _delete_job(self, job_id: str = "") -> None:
        if len(self._jobs) <= 1:
            return
        target = str(job_id or "").strip() or self.editor.collect().get("id")
        job = None
        for item in self._jobs:
            if item.get("id") == target:
                job = item
                break
        if job is None:
            return
        box = QMessageBox(self)
        box.setWindowTitle("这人行不？")
        box.setText("删除岗位「%s」？" % (job.get("name") or "未命名"))
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if box.exec_() != QMessageBox.StandardButton.Yes:
            return
        self.editor.flush_pending()
        self._sync_editor_into_jobs()
        self._jobs = [item for item in self._jobs if item.get("id") != target]
        if not self._jobs:
            self._jobs = [empty_job()]
            self._jobs[0]["updated_at"] = utc_stamp()
        nxt = self._jobs[0]
        self.editor.load_job(nxt)
        self.job_removed.emit(str(target))
        self.jobs_saved.emit(list(self._jobs), nxt["id"])
        self.job_list.reload(self._jobs, nxt["id"])
        self.bench.reload_jobs(self._jobs, self.bench.score_job_id() or nxt["id"])
        self.progress.reload_jobs(self._jobs, nxt["id"])

    def _on_tab(self, index: int) -> None:
        self.editor.flush_pending()
        if index == 1:
            self.progress.refresh()

    def refresh_progress(self) -> None:
        self.progress.refresh()

    def apply_job_prefs(self, job_id: str, prefs: str) -> None:
        self._sync_editor_into_jobs()
        text = (prefs or "").strip()
        if not job_id or not text:
            return
        found = None
        for index, job in enumerate(self._jobs):
            if job.get("id") == job_id:
                updated = dict(job)
                updated["prefs"] = text
                updated["updated_at"] = utc_stamp()
                self._jobs[index] = updated
                found = updated
                break
        if found is None:
            return
        if self.editor.collect().get("id") == job_id:
            self.editor.set_prefs(text, found.get("updated_at"))
        self.jobs_saved.emit(list(self._jobs), self.editor.collect()["id"])
        self.job_list.reload(self._jobs, self.editor.collect()["id"])
        self.bench.reload_jobs(self._jobs, self.bench.score_job_id())
        self.progress.reload_jobs(self._jobs, self.progress.current_job_id())

    def _on_tag_clicked(self, kind: str, item: str) -> None:
        token = str(item or "").strip()
        if not token:
            return
        if kind in ("hit", "miss"):
            preview = positive_pref_item(token, kind)
            ask = "是否把%s当作该岗位的必备项？" % preview
            done = "已把「%s」记成必备项" % preview
        elif kind == "bad":
            ask = "是否把%s从招聘偏好中移除？" % token
            done = "已从偏好里去掉「%s」" % token
        else:
            return
        box = QMessageBox(self)
        box.setWindowTitle("这人行不？")
        box.setText(ask)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if box.exec_() != QMessageBox.StandardButton.Yes:
            return
        job_id = self.bench.score_job_id()
        if not job_id:
            self.bench.status.setText("先选一个岗位")
            return
        if kind in ("hit", "miss"):
            self.bench.status.setText("正在改写成偏好…")
            self.bench.status.setStyleSheet("color:%s; font-size:13px;" % MUTED.name())
            self.tag_pref_requested.emit(job_id, kind, token)
            return
        self.apply_phrased_pref(job_id, kind, token, done)

    def apply_phrased_pref(self, job_id: str, kind: str, item: str, done: str = "") -> None:
        token = str(item or "").strip()
        if not job_id or not token:
            return
        self._sync_editor_into_jobs()
        target = None
        index = -1
        for pos, job in enumerate(self._jobs):
            if job.get("id") == job_id:
                target = job
                index = pos
                break
        if target is None:
            return
        updated, _changed = apply_tag_feedback(target, kind, token)
        self._jobs[index] = updated
        if self.editor.collect().get("id") == job_id:
            self.editor.set_prefs(str(updated.get("prefs") or ""), str(updated.get("updated_at") or ""))
        self.jobs_saved.emit(list(self._jobs), self.editor.collect()["id"])
        self.job_list.update_row(
            job_id,
            str(updated.get("name") or "未命名"),
            "可以打分" if has_rules(updated) else "还没有标准",
        )
        self.bench.reload_jobs(self._jobs, job_id)
        self.progress.reload_jobs(self._jobs, self.progress.current_job_id())
        if kind in ("hit", "miss"):
            hint = done or ("已把「%s」记成必备项" % token)
        else:
            hint = done or ("已从偏好里去掉「%s」" % token)
        self.bench.status.setText(hint)
        self.bench.status.setStyleSheet("color:%s; font-size:13px;" % MUTED.name())

    def _on_generate(self) -> None:
        self.editor.flush_pending()
        self._sync_editor_into_jobs()
        self.generate_requested.emit(self.editor.collect())

    def show_score_tab(self) -> None:
        self.tabs.setCurrentIndex(0)

    def show_collecting(self, pages, from_pdf=False, hint=""):
        self.show_score_tab()
        self.bench.show_collecting(pages, from_pdf=from_pdf, hint=hint)

    def show_loading(self, pages, from_pdf=False):
        self.show_score_tab()
        self.bench.show_loading(pages, from_pdf=from_pdf)

    def show_result(self, result, job_name=""):
        self.show_score_tab()
        self.bench.show_result(result, job_name=job_name)

    def show_error(self, message):
        self.show_score_tab()
        self.bench.show_error(message)

    def show_idle(self, message=""):
        self.bench.show_idle(message)

    def is_collecting(self) -> bool:
        return self.bench.is_collecting()

    def is_result(self) -> bool:
        return self.bench.is_result()

    def from_pdf(self) -> bool:
        return self.bench.from_pdf()

    def closeEvent(self, event) -> None:
        self.editor.flush_pending()
        event.ignore()
        self.hide()
