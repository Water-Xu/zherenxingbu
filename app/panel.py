# -*- coding: utf-8 -*-
from __future__ import annotations

from app.qtcompat import (
    QApplication,
    QEasingCurve,
    QFont,
    QFrame,
    QGraphicsDropShadowEffect,
    QGuiApplication,
    QHBoxLayout,
    QLabel,
    QPixmap,
    QPropertyAnimation,
    QRect,
    QScrollArea,
    QSize,
    Qt,
    QTimer,
    QVBoxLayout,
    QWidget,
    event_global_pos,
    pyqtSignal,
)

from app.theme import CARD, MUTED, TEXT, score_color, score_label
from app.widgets import Chip, GhostButton, PrimaryButton, ScoreRing


class ResultPanel(QWidget):
    more_requested = pyqtSignal()
    score_requested = pyqtSignal()
    undo_requested = pyqtSignal()
    pdf_requested = pyqtSignal()
    new_requested = pyqtSignal()
    settings_requested = pyqtSignal()
    session_closed = pyqtSignal()

    def __init__(self) -> None:
        super().__init__(None)
        self._pages: list[QPixmap] = []
        self._result: dict | None = None
        self._mode = "collect"
        self._from_pdf = False
        self._drag = None
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(460)

        shell = QVBoxLayout(self)
        shell.setContentsMargins(16, 16, 16, 16)

        self.card = QFrame()
        self.card.setObjectName("card")
        self.card.setStyleSheet(
            f"""
            QFrame#card {{
                background: {CARD.name()};
                color: #F4F5F8;
                border: 1px solid #2A2E3C;
                border-radius: 22px;
            }}
            QFrame#card QLabel {{ color: #F4F5F8; }}
            """
        )
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(36)
        shadow.setOffset(0, 10)
        shadow.setColor(CARD.darker(300))
        self.card.setGraphicsEffect(shadow)
        shell.addWidget(self.card)

        self.body = QVBoxLayout(self.card)
        self.body.setContentsMargins(22, 20, 22, 18)
        self.body.setSpacing(12)

        top = QHBoxLayout()
        title = QLabel("这人行不？")
        title.setFont(QFont("Microsoft YaHei UI", 16, QFont.Weight.Bold))
        self.close_btn = GhostButton("关闭")
        self.close_btn.setFixedHeight(34)
        self.close_btn.clicked.connect(self._close)
        top.addWidget(title)
        top.addStretch()
        top.addWidget(self.close_btn)
        self.body.addLayout(top)

        self.thumb_host = QWidget()
        self.thumb_row = QHBoxLayout(self.thumb_host)
        self.thumb_row.setContentsMargins(0, 0, 0, 0)
        self.thumb_row.setSpacing(8)
        self.thumb_row.addStretch()
        self.thumb_area = QScrollArea()
        self.thumb_area.setWidgetResizable(True)
        self.thumb_area.setFixedHeight(118)
        self.thumb_area.setFrameShape(QFrame.Shape.NoFrame)
        self.thumb_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.thumb_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.thumb_area.setWidget(self.thumb_host)
        self.thumb_area.setStyleSheet(
            "QScrollArea { background:#12141C; border-radius:14px; }"
            "QScrollBar:horizontal { height:6px; background:transparent; }"
            "QScrollBar::handle:horizontal { background:#3A3F51; border-radius:3px; }"
        )
        self.body.addWidget(self.thumb_area)

        self.status = QLabel("截完一页可以继续截")
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setStyleSheet(f"color:{MUTED.name()}; font-size:13px;")
        self.body.addWidget(self.status)

        self.dots = QLabel("·")
        self.dots.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.dots.setStyleSheet("color:#2F6FED; font-size:22px;")
        self.body.addWidget(self.dots)

        score_row = QHBoxLayout()
        self.ring = ScoreRing()
        self.ring.hide()
        meta = QVBoxLayout()
        self.score_hint = QLabel("")
        self.score_hint.setFont(QFont("Microsoft YaHei UI", 18, QFont.Weight.Bold))
        self.name_lab = QLabel("")
        self.name_lab.setStyleSheet(f"color:{TEXT.name()}; font-size:14px;")
        self.meta_lab = QLabel("")
        self.meta_lab.setStyleSheet(f"color:{MUTED.name()}; font-size:12px;")
        self.summary_lab = QLabel("")
        self.summary_lab.setWordWrap(True)
        self.summary_lab.setStyleSheet("font-size:13px; line-height:150%;")
        meta.addStretch()
        meta.addWidget(self.score_hint)
        meta.addWidget(self.name_lab)
        meta.addWidget(self.meta_lab)
        meta.addWidget(self.summary_lab)
        meta.addStretch()
        score_row.addWidget(self.ring)
        score_row.addLayout(meta, 1)
        self.body.addLayout(score_row)

        self.sub_box = QWidget()
        sub_layout = QVBoxLayout(self.sub_box)
        sub_layout.setContentsMargins(0, 0, 0, 0)
        sub_layout.setSpacing(6)
        self.sub_labels: dict[str, QLabel] = {}
        for key, title_text in (
            ("keyword", "硬性关键词"),
            ("depth", "是不是自己搭过"),
            ("robustness", "评测含量"),
            ("background", "年限 / 背景"),
        ):
            row = QHBoxLayout()
            name = QLabel(title_text)
            name.setStyleSheet(f"color:{MUTED.name()}; font-size:12px;")
            name.setFixedWidth(92)
            bar = QLabel("")
            bar.setStyleSheet("color:#F4F5F8; font-size:12px;")
            row.addWidget(name)
            row.addWidget(bar, 1)
            sub_layout.addLayout(row)
            self.sub_labels[key] = bar
        self.body.addWidget(self.sub_box)

        self.chip_host = QWidget()
        self.chip_layout = QVBoxLayout(self.chip_host)
        self.chip_layout.setContentsMargins(0, 0, 0, 0)
        self.chip_layout.setSpacing(6)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(self.chip_host)
        scroll.setMinimumHeight(72)
        scroll.setMaximumHeight(168)
        scroll.setStyleSheet("QScrollArea { background: transparent; }")
        self.scroll = scroll
        self.body.addWidget(scroll)

        self.reason_lab = QLabel("")
        self.reason_lab.setWordWrap(True)
        self.reason_lab.setStyleSheet(f"color:{MUTED.name()}; font-size:12px;")
        self.body.addWidget(self.reason_lab)

        collect = QVBoxLayout()
        collect.setContentsMargins(0, 0, 0, 0)
        collect.setSpacing(8)
        row1 = QHBoxLayout()
        self.more_btn = GhostButton("再截一页")
        self.pdf_btn = GhostButton("打开 PDF")
        self.undo_btn = GhostButton("撤掉一页")
        self.more_btn.clicked.connect(self.more_requested.emit)
        self.pdf_btn.clicked.connect(self.pdf_requested.emit)
        self.undo_btn.clicked.connect(self.undo_requested.emit)
        row1.addWidget(self.more_btn, 1)
        row1.addWidget(self.pdf_btn, 1)
        row1.addWidget(self.undo_btn)
        self.score_now_btn = PrimaryButton("就这些，打分")
        self.score_now_btn.clicked.connect(self.score_requested.emit)
        collect.addLayout(row1)
        collect.addWidget(self.score_now_btn)
        self.collect_box = QWidget()
        self.collect_box.setLayout(collect)
        self.body.addWidget(self.collect_box)

        actions = QHBoxLayout()
        self.copy_btn = PrimaryButton("复制结论")
        self.again_btn = GhostButton("再截一份")
        self.set_btn = GhostButton("设置")
        self.copy_btn.clicked.connect(self._copy)
        self.again_btn.clicked.connect(self.new_requested.emit)
        self.set_btn.clicked.connect(self.settings_requested.emit)
        actions.addWidget(self.copy_btn, 1)
        actions.addWidget(self.again_btn)
        actions.addWidget(self.set_btn)
        self.action_box = QWidget()
        self.action_box.setLayout(actions)
        self.body.addWidget(self.action_box)

        self._dot_n = 0
        self._dot_timer = QTimer(self)
        self._dot_timer.setInterval(320)
        self._dot_timer.timeout.connect(self._tick_dots)

        self._pop = QPropertyAnimation(self, b"geometry", self)
        self._pop.setDuration(260)
        self._pop.setEasingCurve(QEasingCurve.Type.OutBack)

        self._apply_mode("collect")

    def is_collecting(self) -> bool:
        return self._mode == "collect" and self.isVisible()

    def _apply_mode(self, mode: str) -> None:
        self._mode = mode
        loading = mode == "loading"
        collect = mode == "collect"
        done = mode in ("result", "error")
        self.dots.setVisible(loading)
        self.ring.setVisible(mode == "result")
        self.sub_box.setVisible(mode == "result")
        self.scroll.setVisible(mode == "result")
        self.reason_lab.setVisible(mode == "result")
        self.collect_box.setVisible(collect)
        self.action_box.setVisible(done)
        self.copy_btn.setEnabled(mode == "result")
        self.again_btn.setText("再传一份" if self._from_pdf else "再截一份")
        if loading:
            self._dot_timer.start()
        else:
            self._dot_timer.stop()

    def _tick_dots(self) -> None:
        self._dot_n = (self._dot_n + 1) % 4
        self.dots.setText("·" * (self._dot_n + 1))

    def _place(self, animate: bool = True) -> None:
        screen = QGuiApplication.screenAt(self.cursor().pos()) or QGuiApplication.primaryScreen()
        geo = screen.availableGeometry() if screen else QRect(0, 0, 1280, 800)
        self.adjustSize()
        width = self.width()
        height = min(max(self.sizeHint().height(), 280), geo.height() - 40)
        self.resize(width, height)
        x = geo.right() - width - 24
        y = geo.center().y() - height // 2
        end = QRect(x, y, width, height)
        if not animate or self.isVisible():
            self.setGeometry(end)
            return
        start = QRect(x + 24, y + 18, width, height)
        self.setGeometry(start)
        self._pop.stop()
        self._pop.setStartValue(start)
        self._pop.setEndValue(end)
        self._pop.start()

    def _fill_thumbs(self, pages: list[QPixmap]) -> None:
        self._pages = list(pages)
        while self.thumb_row.count():
            item = self.thumb_row.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        for index, pixmap in enumerate(pages, start=1):
            cell = QLabel()
            cell.setFixedSize(78, 100)
            cell.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cell.setStyleSheet(
                "background:#0F1118; border:1px solid #2A2E3C; border-radius:10px; color:#9AA0B3; font-size:11px;"
            )
            if not pixmap.isNull():
                scaled = pixmap.scaled(
                    QSize(74, 80),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                cell.setPixmap(scaled)
            cell.setToolTip(f"第 {index} 页")
            self.thumb_row.addWidget(cell)
        self.thumb_row.addStretch()

    def show_collecting(self, pages: list[QPixmap], from_pdf: bool = False) -> None:
        self._result = None
        self._from_pdf = from_pdf
        self._fill_thumbs(pages)
        count = len(pages)
        if from_pdf:
            self.status.setText(f"已导入 {count} 页，确认后就可以打分")
        else:
            self.status.setText(f"已截 {count} 页，简历没截完就继续截")
        self.score_hint.setText("")
        self.name_lab.setText("")
        self.meta_lab.setText("")
        self.summary_lab.setText("")
        self.reason_lab.setText("")
        self._clear_chips()
        self.undo_btn.setEnabled(count > 0)
        self.score_now_btn.setEnabled(count > 0)
        self._apply_mode("collect")
        was_hidden = not self.isVisible()
        self.show()
        self.raise_()
        self.activateWindow()
        self._place(animate=was_hidden)

    def show_loading(self, pages: list[QPixmap], from_pdf: bool = False) -> None:
        self._result = None
        self._from_pdf = from_pdf
        self._fill_thumbs(pages)
        count = len(pages)
        self.status.setText(f"正在打分，把 {count} 页当成同一份简历")
        self.score_hint.setText("")
        self.name_lab.setText("")
        self.meta_lab.setText("")
        self.summary_lab.setText("")
        self.reason_lab.setText("")
        self._clear_chips()
        self._apply_mode("loading")
        self.show()
        self.raise_()
        self._place(animate=not self.isVisible())

    def show_error(self, message: str) -> None:
        self._apply_mode("error")
        self.ring.hide()
        self.sub_box.hide()
        self.scroll.hide()
        self.status.setText(message)
        self.score_hint.setText("没打出分")
        self.score_hint.setStyleSheet("color:#F5A524;")
        QTimer.singleShot(30, lambda: self._place(animate=False))

    def show_result(self, result: dict) -> None:
        self._result = result
        score = int(result.get("score") or 0)
        color = score_color(score)
        self.ring.set_score(score)
        self._apply_mode("result")
        pages = len(self._pages)
        self.status.setText(f"打分完成 · {pages} 页一份")
        self.score_hint.setText(score_label(score))
        self.score_hint.setStyleSheet(f"color:{color.name()};")
        name = result.get("name") or "姓名看不清"
        self.name_lab.setText(name)
        bits = []
        if result.get("years") not in (None, ""):
            bits.append(f"{result['years']} 年")
        if result.get("school"):
            bits.append(str(result["school"]))
        self.meta_lab.setText(" · ".join(bits) if bits else "年限 / 学校未识别")
        self.summary_lab.setText(str(result.get("summary") or ""))
        subs = result.get("subscores") or {}
        for key, bar in self.sub_labels.items():
            value = int(subs.get(key) or 0)
            filled = max(0, min(10, value // 10))
            bar.setText(f"{'█' * filled}{'░' * (10 - filled)}  {value}")
        self._clear_chips()
        for item in result.get("blacklist") or []:
            self.chip_layout.addWidget(Chip(f"黑名单 · {item}", "bad"))
        for item in result.get("hits") or []:
            self.chip_layout.addWidget(Chip(f"命中 · {item}", "hit"))
        for item in result.get("misses") or []:
            self.chip_layout.addWidget(Chip(f"缺少 · {item}", "miss"))
        reasons = result.get("reasons") or []
        self.reason_lab.setText("\n".join(f"· {item}" for item in reasons))
        QTimer.singleShot(30, lambda: self._place(animate=False))

    def _clear_chips(self) -> None:
        while self.chip_layout.count():
            item = self.chip_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _copy(self) -> None:
        if not self._result:
            return
        result = self._result
        lines = [
            f"【这人行不？】{result.get('score')}分 · {score_label(int(result.get('score') or 0))}",
        ]
        if result.get("name"):
            lines.append(f"姓名：{result['name']}")
        if result.get("years") not in (None, ""):
            lines.append(f"年限：{result['years']} 年")
        if result.get("school"):
            lines.append(f"学校：{result['school']}")
        if result.get("summary"):
            lines.append(result["summary"])
        if result.get("blacklist"):
            lines.append("黑名单：" + "；".join(result["blacklist"]))
        if result.get("hits"):
            lines.append("命中：" + "；".join(result["hits"]))
        if result.get("misses"):
            lines.append("缺少：" + "；".join(result["misses"]))
        QApplication.clipboard().setText("\n".join(lines))
        old = self.copy_btn.text()
        self.copy_btn.setText("已复制")
        QTimer.singleShot(1400, lambda: self.copy_btn.setText(old))

    def _close(self) -> None:
        collecting = self._mode == "collect"
        self.hide()
        if collecting:
            self.session_closed.emit()

    def keyPressEvent(self, event) -> None:
        if self._mode == "collect" and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.score_now_btn.isEnabled():
                self.score_requested.emit()
            return
        super().keyPressEvent(event)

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
