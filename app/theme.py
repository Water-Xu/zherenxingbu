# -*- coding: utf-8 -*-
from app.qtcompat import QColor


APP_NAME = "这人行不？"
BRAND = QColor("#2F6FED")
BRAND_HOVER = QColor("#4A86F5")
BRAND_PRESS = QColor("#1F5BD8")
BRAND_SOFT = QColor("#EAF1FE")
BRAND_LINE = QColor("#C9D8F5")
CARD_SOFT = QColor("#F7F8FB")
BG = QColor("#F4F5F8")
CARD = QColor("#FFFFFF")
TEXT = QColor("#1F2430")
MUTED = QColor("#5A6172")
LINE = QColor("#E4E7EE")
DANGER = QColor("#E5484D")
WARN = QColor("#D9A21B")
OK = QColor("#2F9E6E")


def score_color(score: int) -> QColor:
    value = max(0, min(100, int(score)))
    if value < 40:
        return DANGER
    if value < 70:
        return WARN
    return OK


def score_label(score: int) -> str:
    value = max(0, min(100, int(score)))
    if value < 40:
        return "不太匹配"
    if value < 70:
        return "再看看"
    if value < 85:
        return "比较对口"
    return "很对口"


def menu_qss() -> str:
    return """
    QMenu {
        background-color: #FFFFFF;
        color: #1F2430;
        border: 1px solid #E4E7EE;
        padding: 6px;
        font-family: "PingFang SC", "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", sans-serif;
        font-size: 14px;
    }
    QMenu::item {
        color: #1F2430;
        background-color: transparent;
        padding: 8px 28px 8px 16px;
        min-width: 148px;
    }
    QMenu::item:selected {
        background-color: #EAF1FE;
        color: #1F2430;
    }
    QMenu::item:disabled {
        color: #9AA0B3;
    }
    QMenu::separator {
        height: 1px;
        background: #E4E7EE;
        margin: 6px 10px;
    }
    """


def qss() -> str:
    return """
    QWidget {
        font-family: "PingFang SC", "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", sans-serif;
        font-size: 13px;
        color: #1F2430;
    }
    QMenu {
        background-color: #FFFFFF;
        color: #1F2430;
        border: 1px solid #E4E7EE;
    }
    QMenu::item {
        color: #1F2430;
        background-color: transparent;
        padding: 8px 28px 8px 16px;
    }
    QMenu::item:selected {
        background-color: #EAF1FE;
        color: #1F2430;
    }
    QLineEdit, QPlainTextEdit, QComboBox {
        background: #FFFFFF;
        color: #1F2430;
        border: 1px solid #E4E7EE;
        border-radius: 6px;
        padding: 8px 12px;
        selection-background-color: #2F6FED;
        selection-color: #FFFFFF;
    }
    QPlainTextEdit {
        background: #FFFFFF;
        border: 1px solid #E4E7EE;
        border-radius: 6px;
        padding: 8px 10px;
    }
    QLineEdit:hover, QPlainTextEdit:hover, QComboBox:hover {
        border: 1px solid #C9D8F5;
    }
    QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {
        border: 1px solid #2F6FED;
    }
    QComboBox::drop-down { border: none; width: 28px; }
    QComboBox QAbstractItemView {
        background: #FFFFFF;
        color: #1F2430;
        border: 1px solid #E4E7EE;
        selection-background-color: #EAF1FE;
        selection-color: #1F2430;
    }
    QCheckBox {
        color: #1F2430;
        spacing: 8px;
    }
    QCheckBox::indicator {
        width: 16px;
        height: 16px;
        border: 1px solid #C6CBD8;
        border-radius: 4px;
        background: #FFFFFF;
    }
    QCheckBox::indicator:checked {
        background: #2F6FED;
        border: 1px solid #2F6FED;
    }
    QScrollArea {
        background: #FFFFFF;
        border: none;
    }
    QScrollArea > QWidget > QWidget {
        background: #FFFFFF;
    }
    QScrollBar:vertical {
        background: transparent;
        width: 10px;
        margin: 4px 0;
    }
    QScrollBar::handle:vertical {
        background: #C6CBD8;
        border-radius: 4px;
        min-height: 24px;
    }
    QScrollBar::handle:vertical:hover {
        background: #A6ACC0;
    }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
    QScrollBar:horizontal {
        background: transparent;
        height: 10px;
        margin: 0 4px;
    }
    QScrollBar::handle:horizontal {
        background: #C6CBD8;
        border-radius: 4px;
        min-width: 24px;
    }
    QScrollBar::handle:horizontal:hover {
        background: #A6ACC0;
    }
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
    QListWidget {
        background: #FFFFFF;
        color: #1F2430;
        border: 1px solid #E4E7EE;
        border-radius: 8px;
        padding: 4px;
        outline: none;
    }
    QListWidget::item {
        border-radius: 6px;
        margin: 2px;
        padding: 0;
    }
    QListWidget::item:selected {
        background: #EAF1FE;
    }
    QListWidget::item:hover:!selected {
        background: #F4F5F8;
    }
    QSplitter::handle {
        background: #E4E7EE;
    }
    QSplitter::handle:horizontal {
        width: 1px;
    }
    QSplitter::handle:vertical {
        height: 1px;
    }
    QMessageBox {
        background: #FFFFFF;
        color: #1F2430;
    }
    QMessageBox QLabel { color: #1F2430; }
    QTabWidget::pane {
        border: none;
        background: transparent;
        top: 8px;
    }
    QTabBar::tab {
        background: transparent;
        color: #5A6172;
        padding: 9px 4px;
        margin-right: 22px;
        border: none;
        border-bottom: 2px solid transparent;
        border-radius: 0;
        min-width: 0;
    }
    QTabBar::tab:selected {
        background: transparent;
        color: #2F6FED;
        border: none;
        border-bottom: 2px solid #2F6FED;
    }
    QTabBar::tab:hover:!selected {
        background: transparent;
        color: #1F2430;
    }
    QTableWidget {
        background: #FFFFFF;
        color: #1F2430;
        gridline-color: #F0F1F5;
        border: 1px solid #E4E7EE;
        border-radius: 8px;
        outline: none;
    }
    QTableWidget::item {
        padding: 6px 8px;
        border-bottom: 1px solid #F0F1F5;
    }
    QTableWidget::item:selected {
        background: #EAF1FE;
        color: #1F2430;
    }
    QHeaderView::section {
        background: #FFFFFF;
        color: #5A6172;
        border: none;
        border-bottom: 1px solid #E4E7EE;
        padding: 8px;
        font-size: 12px;
        font-weight: 600;
    }
    QDialog {
        background: #FFFFFF;
        color: #1F2430;
    }
    """
