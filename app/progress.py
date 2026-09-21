# -*- coding: utf-8 -*-
from __future__ import annotations

from app.qtcompat import (
    QAbstractItemView,
    QAction,
    QComboBox,
    QDialog,
    QFont,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSize,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTimer,
    QVBoxLayout,
    QWidget,
    Qt,
    pyqtSignal,
)
from app.store import (
    STATUS_CONSIDERING,
    STATUS_INTERVIEW,
    STATUS_LABELS,
    STATUS_PASSED,
    STATUS_REJECTED,
    delete_candidates,
    format_brief,
    get_candidate,
    list_candidates,
    status_label,
)
from app.theme import CARD, CARD_SOFT, LINE, MUTED, TEXT
from app.widgets import Chip, FitScrollArea, FlowLayout, GhostButton, PrimaryButton, sync_flow_height


class RejectDialog(QDialog):
    def __init__(self, name: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("不合适原因")
        self.setModal(True)
        self.resize(420, 260)
        self.setStyleSheet(
            "QDialog { background:%s; color:%s; }" % (CARD.name(), TEXT.name())
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(10)
        tip = QLabel("为什么「%s」不合适？写一句，以后打分会更准。" % (name or "这位"))
        tip.setWordWrap(True)
        tip.setStyleSheet("color:%s; font-size:13px;" % MUTED.name())
        layout.addWidget(tip)
        self.reason = QPlainTextEdit()
        self.reason.setPlaceholderText("例如：年限不够、没做过相关项目…")
        layout.addWidget(self.reason, 1)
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
        if len(self.reason.toPlainText().strip()) < 2:
            self.reason.setPlaceholderText("写一句再确定")
            return
        self.accept()

    def value(self) -> str:
        return self.reason.toPlainText().strip()


class ProgressPanel(QWidget):
    status_changed = pyqtSignal(int, str, str)
    open_resume = pyqtSignal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._jobs = []
        self._mute = False
        self._current_id = 0
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        title = QLabel("招聘进展")
        title.setFont(QFont("Microsoft YaHei UI", 14, QFont.Weight.Bold))
        title.setStyleSheet("color:%s;" % TEXT.name())
        layout.addWidget(title)
        tip = QLabel("打过分的人都在这里。右键删除，拖可选多条")
        tip.setStyleSheet("color:%s; font-size:12px;" % MUTED.name())
        layout.addWidget(tip)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        left = QWidget()
        left.setMinimumWidth(128)
        left_l = QVBoxLayout(left)
        left_l.setContentsMargins(0, 0, 8, 0)
        left_l.addWidget(self._lab("岗位"))
        self.job_list = QListWidget()
        self.job_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.job_list.currentItemChanged.connect(self._on_job)
        left_l.addWidget(self.job_list, 1)
        split.addWidget(left)

        right = QWidget()
        right_l = QVBoxLayout(right)
        right_l.setContentsMargins(8, 0, 0, 0)
        right_l.setSpacing(8)
        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜姓名、手机号")
        self.search.textChanged.connect(self.refresh)
        self.sort = QComboBox()
        self.sort.setMinimumWidth(132)
        self.sort.addItem("时间 · 新到旧", "time_desc")
        self.sort.addItem("时间 · 旧到新", "time_asc")
        self.sort.addItem("分数 · 高到低", "score_desc")
        self.sort.addItem("分数 · 低到高", "score_asc")
        self.sort.addItem("按状态", "status")
        self.sort.currentIndexChanged.connect(self.refresh)
        filters.addWidget(self.search, 1)
        filters.addWidget(self.sort)
        right_l.addLayout(filters)

        self.COL_NAME = 0
        self.COL_JOB = 1
        self.COL_PHONE = 2
        self.COL_SCORE = 3
        self.COL_STATUS = 4
        self.COL_TIME = 5
        self.COL_RESUME = 6
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["姓名", "岗位", "手机", "分数", "状态", "时间", "简历"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.table.setMinimumHeight(200)
        self.table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.table.setColumnHidden(self.COL_JOB, True)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._on_menu)
        self.table.itemSelectionChanged.connect(self._on_select)
        self._apply_columns(False)

        top = QWidget()
        top_l = QVBoxLayout(top)
        top_l.setContentsMargins(0, 0, 0, 0)
        top_l.setSpacing(8)
        top_l.addWidget(self.table, 1)

        self.detail = QLabel("点一行看详情")
        self.detail.setWordWrap(True)
        self.detail.setStyleSheet(
            "color:%s; font-size:13px; line-height:150%%;" % TEXT.name()
        )
        self.chip_host = QWidget()
        self.chip_host.setStyleSheet("background:transparent;")
        self.chip_host.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.chip_layout = FlowLayout(self.chip_host, spacing=8)
        self.reason_lab = QLabel("")
        self.reason_lab.setWordWrap(True)
        self.reason_lab.setStyleSheet("color:%s; font-size:12px;" % MUTED.name())
        detail_host = QWidget()
        detail_host.setStyleSheet("background:%s;" % CARD.name())
        detail_host.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._detail_host = detail_host
        detail_l = QVBoxLayout(detail_host)
        detail_l.setContentsMargins(0, 4, 8, 4)
        detail_l.setSpacing(8)
        detail_l.addWidget(self.detail)
        detail_l.addWidget(self.chip_host)
        detail_l.addWidget(self.reason_lab)
        detail_l.addStretch()
        self.detail_scroll = FitScrollArea()
        self.detail_scroll.setWidgetResizable(True)
        self.detail_scroll.setWidget(detail_host)
        self.detail_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.detail_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.detail_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.detail_scroll.setMinimumHeight(72)
        self.detail_scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.detail_scroll.viewport().setStyleSheet("background:%s;" % CARD.name())
        self.detail_scroll.setStyleSheet(
            "QScrollArea { background:%s; border: none; }" % CARD.name()
        )

        self._vsplit = QSplitter(Qt.Orientation.Vertical)
        self._vsplit.setChildrenCollapsible(False)
        self._vsplit.addWidget(top)
        self._vsplit.addWidget(self.detail_scroll)
        self._vsplit.setStretchFactor(0, 3)
        self._vsplit.setStretchFactor(1, 2)
        self._vsplit.setSizes([360, 160])
        right_l.addWidget(self._vsplit, 1)
        split.addWidget(right)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 7)
        split.setSizes([200, 740])
        self._hsplit = split
        layout.addWidget(split, 1)

    def _lab(self, text: str) -> QLabel:
        lab = QLabel(text)
        lab.setStyleSheet("color:%s; font-size:12px;" % MUTED.name())
        return lab

    def _show_job_col(self) -> bool:
        return not self.current_job_id()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit_columns()

    def _apply_columns(self, show_job: bool) -> None:
        self.table.setColumnHidden(self.COL_JOB, not show_job)
        self._fit_columns()

    def _text_width(self, text: str) -> int:
        metrics = self.table.fontMetrics()
        value = text or ""
        if hasattr(metrics, "horizontalAdvance"):
            return int(metrics.horizontalAdvance(value))
        return int(metrics.width(value))

    def _col_needed(self, col: int) -> int:
        floors = {
            self.COL_NAME: 84,
            self.COL_JOB: 120,
            self.COL_PHONE: 148,
            self.COL_SCORE: 56,
            self.COL_STATUS: 148,
            self.COL_TIME: 176,
            self.COL_RESUME: 88,
        }
        pad = 28
        header_item = self.table.horizontalHeaderItem(col)
        widest = self._text_width(header_item.text() if header_item else "") + pad
        for row in range(self.table.rowCount()):
            widget = self.table.cellWidget(row, col)
            if widget is not None:
                hint = max(int(widget.sizeHint().width()), int(widget.minimumWidth()))
                widest = max(widest, hint + 20)
                continue
            item = self.table.item(row, col)
            if item is not None:
                widest = max(widest, self._text_width(item.text()) + pad)
        return max(floors.get(col, 72), widest)

    def _fit_columns(self) -> None:
        if not hasattr(self, "table"):
            return
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(56)
        used = 0
        for col in range(self.table.columnCount()):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
            if self.table.isColumnHidden(col):
                continue
            width = self._col_needed(col)
            self.table.setColumnWidth(col, width)
            used += width
        extra = self.table.viewport().width() - used - 2
        if extra > 0:
            grow = self.COL_JOB if self._show_job_col() else self.COL_NAME
            self.table.setColumnWidth(grow, self.table.columnWidth(grow) + extra)

    def reload_jobs(self, jobs: list, selected_id: str = "") -> None:
        stay_all = bool(self.job_list.count()) and not self.current_job_id()
        self._jobs = list(jobs or [])
        self._mute = True
        self.job_list.clear()
        all_item = QListWidgetItem("全部岗位")
        all_item.setData(Qt.ItemDataRole.UserRole, "")
        all_item.setSizeHint(QSize(0, 36))
        self.job_list.addItem(all_item)
        pick = all_item
        if stay_all:
            selected_id = ""
        for job in self._jobs:
            item = QListWidgetItem(str(job.get("name") or "未命名岗位"))
            item.setData(Qt.ItemDataRole.UserRole, job.get("id"))
            item.setSizeHint(QSize(0, 36))
            self.job_list.addItem(item)
            if selected_id and job.get("id") == selected_id:
                pick = item
        self.job_list.setCurrentItem(pick)
        self._mute = False
        self.refresh()

    def current_job_id(self) -> str:
        item = self.job_list.currentItem()
        if item is None:
            return ""
        return str(item.data(Qt.ItemDataRole.UserRole) or "")

    def _on_job(self, current, _previous) -> None:
        if self._mute or current is None:
            return
        self.refresh()

    def refresh(self) -> None:
        rows = list_candidates(
            self.current_job_id(),
            self.search.text().strip(),
            str(self.sort.currentData() or "time_desc"),
        )
        self._apply_columns(self._show_job_col())
        self._fill_table(rows)
        if not rows:
            self.detail.setText("还没有记录")
            self.reason_lab.setText("")
            self._clear_chips()
            self._sync_detail_scroll()
        QTimer.singleShot(0, self._fit_columns)

    def _status_combo(self, row: dict) -> QComboBox:
        combo = QComboBox()
        combo.setFixedHeight(30)
        combo.setMinimumWidth(128)
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        combo.setStyleSheet(
            "QComboBox { padding: 2px 24px 2px 8px; min-width: 128px; font-size: 12px; border-radius: 6px; }"
            "QComboBox::drop-down { width: 22px; border: none; }"
        )
        for code, label in STATUS_LABELS:
            combo.addItem(label, code)
        status = row.get("status") or STATUS_CONSIDERING
        for pos in range(combo.count()):
            if combo.itemData(pos) == status:
                combo.setCurrentIndex(pos)
                break
        combo.currentIndexChanged.connect(
            lambda _i, rid=row["id"], box=combo: self._status_picked(rid, box)
        )
        return combo

    def _open_btn(self, path: str) -> QPushButton:
        btn = QPushButton("打开")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFixedSize(72, 30)
        btn.setStyleSheet(
            "QPushButton { background:%s; color:%s; border:1px solid %s; "
            "border-radius:6px; padding:2px 8px; font-size:12px; }"
            "QPushButton:hover { background:%s; }"
            "QPushButton:disabled { color:%s; }"
            % (CARD.name(), TEXT.name(), LINE.name(), CARD_SOFT.name(), MUTED.name())
        )
        btn.setEnabled(bool(path))
        btn.clicked.connect(lambda _=False, p=path: self.open_resume.emit(p))
        return btn

    def _fill_table(self, rows: list) -> None:
        self._mute = True
        keep = self._current_id
        self.table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            self._put_text(index, self.COL_NAME, row.get("name") or "没认出姓名", row["id"])
            self._put_text(index, self.COL_JOB, row.get("job_name") or "未命名岗位", row["id"])
            self._put_text(index, self.COL_PHONE, row.get("phone") or "—", row["id"])
            self._put_text(
                index,
                self.COL_SCORE,
                str(row.get("score") if row.get("score") is not None else "—"),
                row["id"],
            )
            self.table.setCellWidget(index, self.COL_STATUS, self._status_combo(row))
            self._put_text(
                index,
                self.COL_TIME,
                row.get("updated_at") or row.get("scored_at") or "",
                row["id"],
            )
            self.table.setCellWidget(index, self.COL_RESUME, self._open_btn(str(row.get("resume_path") or "")))
            self.table.setRowHeight(index, 42)
        self._mute = False
        if keep:
            for index in range(self.table.rowCount()):
                item = self.table.item(index, 0)
                if item and int(item.data(Qt.ItemDataRole.UserRole) or 0) == keep:
                    self.table.selectRow(index)
                    return
        if rows:
            self.table.selectRow(0)
        else:
            self._show_detail(None)

    def _put_text(self, row: int, col: int, text: str, row_id: int) -> None:
        item = QTableWidgetItem(text)
        item.setData(Qt.ItemDataRole.UserRole, row_id)
        item.setToolTip(text)
        self.table.setItem(row, col, item)

    def _status_picked(self, row_id: int, combo: QComboBox) -> None:
        if self._mute:
            return
        code = str(combo.currentData() or STATUS_CONSIDERING)
        reason = ""
        if code == STATUS_REJECTED:
            rec = get_candidate(row_id) or {}
            dialog = RejectDialog(str(rec.get("name") or ""), self)
            if dialog.exec_() != QDialog.DialogCode.Accepted:
                self.refresh()
                return
            reason = dialog.value()
        self.status_changed.emit(int(row_id), code, reason)

    def _on_select(self) -> None:
        if self._mute:
            return
        row = self.table.currentRow()
        item = self.table.item(row, self.COL_NAME) if row >= 0 else None
        if item is None:
            return
        row_id = int(item.data(Qt.ItemDataRole.UserRole) or 0)
        if not row_id:
            return
        self._current_id = row_id
        self._show_detail(get_candidate(row_id))

    def _row_id_at(self, pos) -> int:
        index = self.table.indexAt(pos)
        if not index.isValid():
            return 0
        item = self.table.item(index.row(), self.COL_NAME)
        if item is None:
            return 0
        return int(item.data(Qt.ItemDataRole.UserRole) or 0)

    def _selected_ids(self) -> list:
        ids = []
        seen = set()
        for item in self.table.selectedItems():
            rid = int(item.data(Qt.ItemDataRole.UserRole) or 0)
            if rid and rid not in seen:
                seen.add(rid)
                ids.append(rid)
        return ids

    def _on_menu(self, pos) -> None:
        rid = self._row_id_at(pos)
        if rid:
            if rid not in set(self._selected_ids()):
                self.table.clearSelection()
                self.table.selectRow(self.table.indexAt(pos).row())
        ids = self._selected_ids()
        if not ids:
            return
        menu = QMenu(self)
        if len(ids) == 1:
            rec = get_candidate(ids[0]) or {}
            label = "删除「%s」" % (rec.get("name") or "这条")
        else:
            label = "删除选中的 %s 条" % len(ids)
        action = QAction(label, menu)
        action.triggered.connect(lambda: self._confirm_delete(ids))
        menu.addAction(action)
        menu.exec_(self.table.viewport().mapToGlobal(pos))

    def _confirm_delete(self, ids: list) -> None:
        ids = [int(item) for item in ids if int(item or 0) > 0]
        if not ids:
            return
        box = QMessageBox(self)
        box.setWindowTitle("这人行不？")
        if len(ids) == 1:
            rec = get_candidate(ids[0]) or {}
            box.setText("删除「%s」这条记录？" % (rec.get("name") or "这位"))
        else:
            box.setText("删除选中的 %s 条记录？" % len(ids))
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        yes = box.button(QMessageBox.StandardButton.Yes)
        no = box.button(QMessageBox.StandardButton.No)
        if yes is not None:
            yes.setText("删除")
        if no is not None:
            no.setText("取消")
        if box.exec_() != QMessageBox.StandardButton.Yes:
            return
        delete_candidates(ids)
        if self._current_id in ids:
            self._current_id = 0
        self.refresh()

    def _clear_chips(self) -> None:
        while self.chip_layout.count():
            item = self.chip_layout.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.deleteLater()

    def _show_detail(self, row) -> None:
        self._clear_chips()
        if not row:
            self.detail.setText("点一行看详情")
            self.reason_lab.setText("")
            self._sync_detail_scroll()
            return
        result = row.get("result") or {}
        bits = [
            "%s分" % (row.get("score") if row.get("score") is not None else "—"),
            status_label(row.get("status") or ""),
            row.get("job_name") or "",
        ]
        if row.get("school"):
            bits.append(str(row["school"]))
        if row.get("years") not in (None, ""):
            bits.append("%s 年" % row["years"])
        head = " · ".join([item for item in bits if item])
        brief = format_brief(result)
        self.detail.setText("%s\n%s" % (head, brief or "这条没有留下简介"))
        for item in result.get("blacklist") or []:
            self.chip_layout.addWidget(Chip("不符 · %s" % item, "bad"))
        for item in result.get("hits") or []:
            self.chip_layout.addWidget(Chip("命中 · %s" % item, "hit"))
        for item in result.get("misses") or []:
            self.chip_layout.addWidget(Chip("待补 · %s" % item, "miss"))
        if row.get("reject_reason"):
            self.reason_lab.setText("不合适：%s" % row["reject_reason"])
        else:
            self.reason_lab.setText("")
        self._sync_detail_scroll()
        QTimer.singleShot(0, self._sync_detail_scroll)

    def _sync_detail_scroll(self) -> None:
        sync_flow_height(self.chip_host)
        self._detail_host.updateGeometry()
        self.detail_scroll.fit_content()
