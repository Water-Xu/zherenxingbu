# -*- coding: utf-8 -*-
try:
    from PyQt6.QtCore import (
        QAbstractNativeEventFilter,
        QBuffer,
        QEasingCurve,
        QEvent,
        QEventLoop,
        QIODevice,
        QObject,
        QPoint,
        QPropertyAnimation,
        QRect,
        QRectF,
        QSize,
        QThread,
        QTimer,
        Qt,
        pyqtSignal,
    )
    from PyQt6.QtGui import (
        QAction,
        QColor,
        QCursor,
        QFont,
        QFontMetrics,
        QGuiApplication,
        QIcon,
        QImage,
        QKeyEvent,
        QLinearGradient,
        QPainter,
        QPainterPath,
        QPen,
        QPixmap,
    )
    from PyQt6.QtWidgets import (
        QAbstractItemView,
        QApplication,
        QCheckBox,
        QComboBox,
        QDialog,
        QFileDialog,
        QFrame,
        QGraphicsDropShadowEffect,
        QGraphicsOpacityEffect,
        QHBoxLayout,
        QHeaderView,
        QLabel,
        QLayout,
        QLineEdit,
        QListWidget,
        QListWidgetItem,
        QMenu,
        QMessageBox,
        QPlainTextEdit,
        QPushButton,
        QScrollArea,
        QSizePolicy,
        QSplitter,
        QStyleFactory,
        QSystemTrayIcon,
        QTabBar,
        QTableWidget,
        QTableWidgetItem,
        QTabWidget,
        QVBoxLayout,
        QWidget,
    )
except ImportError:
    from PyQt5.QtCore import (
        QAbstractNativeEventFilter,
        QBuffer,
        QEasingCurve,
        QEvent,
        QEventLoop,
        QIODevice,
        QObject,
        QPoint,
        QPropertyAnimation,
        QRect,
        QRectF,
        QSize,
        QThread,
        QTimer,
        Qt,
        pyqtSignal,
    )
    from PyQt5.QtGui import (
        QColor,
        QCursor,
        QFont,
        QFontMetrics,
        QGuiApplication,
        QIcon,
        QImage,
        QKeyEvent,
        QLinearGradient,
        QPainter,
        QPainterPath,
        QPen,
        QPixmap,
    )
    from PyQt5.QtWidgets import (
        QAction,
        QAbstractItemView,
        QApplication,
        QCheckBox,
        QComboBox,
        QDialog,
        QFileDialog,
        QFrame,
        QGraphicsDropShadowEffect,
        QGraphicsOpacityEffect,
        QHBoxLayout,
        QHeaderView,
        QLabel,
        QLayout,
        QLineEdit,
        QListWidget,
        QListWidgetItem,
        QMenu,
        QMessageBox,
        QPlainTextEdit,
        QPushButton,
        QScrollArea,
        QSizePolicy,
        QSplitter,
        QStyleFactory,
        QSystemTrayIcon,
        QTabBar,
        QTableWidget,
        QTableWidgetItem,
        QTabWidget,
        QVBoxLayout,
        QWidget,
    )


def _ns(**values):
    return type("NS", (), values)


def _qt6_native() -> bool:
    scoped = getattr(Qt, "WindowType", None)
    return scoped is not None and hasattr(scoped, "FramelessWindowHint")


def _install_qt5_names() -> None:
    if _qt6_native():
        return
    _install_qt5_names_body()


def _install_qt5_names_body() -> None:
    Qt.WindowType = _ns(
        FramelessWindowHint=Qt.FramelessWindowHint,
        WindowStaysOnTopHint=Qt.WindowStaysOnTopHint,
        Tool=Qt.Tool,
    )
    Qt.WidgetAttribute = _ns(
        WA_TranslucentBackground=Qt.WA_TranslucentBackground,
        WA_DontShowOnScreen=Qt.WA_DontShowOnScreen,
        WA_OpaquePaintEvent=Qt.WA_OpaquePaintEvent,
    )
    Qt.AlignmentFlag = _ns(
        AlignCenter=Qt.AlignCenter,
        AlignHCenter=Qt.AlignHCenter,
        AlignVCenter=Qt.AlignVCenter,
        AlignTop=Qt.AlignTop,
        AlignBottom=Qt.AlignBottom,
        AlignLeft=Qt.AlignLeft,
        AlignRight=Qt.AlignRight,
    )
    Qt.ItemDataRole = _ns(UserRole=Qt.UserRole, DisplayRole=Qt.DisplayRole)
    Qt.ItemFlag = _ns(
        ItemIsEnabled=Qt.ItemIsEnabled,
        ItemIsSelectable=Qt.ItemIsSelectable,
    )
    Qt.Orientation = _ns(Horizontal=Qt.Horizontal, Vertical=Qt.Vertical)
    Qt.CursorShape = _ns(
        PointingHandCursor=Qt.PointingHandCursor,
        CrossCursor=Qt.CrossCursor,
    )
    Qt.MouseButton = _ns(LeftButton=Qt.LeftButton)
    Qt.Key = _ns(
        Key_Escape=Qt.Key_Escape,
        Key_Backspace=Qt.Key_Backspace,
        Key_Return=Qt.Key_Return,
        Key_Enter=Qt.Key_Enter,
        Key_Control=Qt.Key_Control,
        Key_Shift=Qt.Key_Shift,
        Key_Alt=Qt.Key_Alt,
        Key_Meta=Qt.Key_Meta,
        Key_F1=Qt.Key_F1,
        Key_F2=Qt.Key_F2,
        Key_F3=Qt.Key_F3,
        Key_F4=Qt.Key_F4,
        Key_F5=Qt.Key_F5,
        Key_F6=Qt.Key_F6,
        Key_F7=Qt.Key_F7,
        Key_F8=Qt.Key_F8,
        Key_F9=Qt.Key_F9,
        Key_F10=Qt.Key_F10,
        Key_F11=Qt.Key_F11,
        Key_F12=Qt.Key_F12,
    )
    Qt.FocusReason = _ns(ActiveWindowFocusReason=Qt.ActiveWindowFocusReason)
    Qt.ContextMenuPolicy = _ns(CustomContextMenu=Qt.CustomContextMenu)
    Qt.ScrollBarPolicy = _ns(
        ScrollBarAsNeeded=Qt.ScrollBarAsNeeded,
        ScrollBarAlwaysOff=Qt.ScrollBarAlwaysOff,
    )
    Qt.AspectRatioMode = _ns(
        KeepAspectRatio=Qt.KeepAspectRatio,
        IgnoreAspectRatio=Qt.IgnoreAspectRatio,
    )
    Qt.TransformationMode = _ns(SmoothTransformation=Qt.SmoothTransformation)
    Qt.PenStyle = _ns(NoPen=Qt.NoPen)
    Qt.BrushStyle = _ns(NoBrush=Qt.NoBrush)
    Qt.KeyboardModifier = _ns(
        ControlModifier=Qt.ControlModifier,
        AltModifier=Qt.AltModifier,
        ShiftModifier=Qt.ShiftModifier,
        NoModifier=Qt.NoModifier,
    )
    Qt.GlobalColor = _ns(transparent=Qt.transparent, black=Qt.black)
    QIODevice.OpenModeFlag = _ns(WriteOnly=QIODevice.WriteOnly)
    QLineEdit.EchoMode = _ns(Password=QLineEdit.Password)
    QFrame.Shape = _ns(NoFrame=QFrame.NoFrame)
    QSystemTrayIcon.MessageIcon = _ns(Information=QSystemTrayIcon.Information)
    QSystemTrayIcon.ActivationReason = _ns(
        Trigger=QSystemTrayIcon.Trigger,
        DoubleClick=QSystemTrayIcon.DoubleClick,
    )
    QMessageBox.StandardButton = _ns(
        Yes=QMessageBox.Yes,
        No=QMessageBox.No,
    )
    QSizePolicy.Policy = _ns(
        Expanding=QSizePolicy.Expanding,
        Preferred=QSizePolicy.Preferred,
        Fixed=QSizePolicy.Fixed,
        Maximum=QSizePolicy.Maximum,
        Minimum=QSizePolicy.Minimum,
    )
    QFont.Weight = _ns(
        Bold=QFont.Bold,
        DemiBold=QFont.DemiBold,
        Normal=QFont.Normal,
    )
    QPainter.RenderHint = _ns(Antialiasing=QPainter.Antialiasing)
    Qt.TextElideMode = _ns(ElideNone=Qt.ElideNone, ElideRight=Qt.ElideRight)
    QAbstractItemView.SelectionBehavior = _ns(SelectRows=QAbstractItemView.SelectRows)
    QAbstractItemView.SelectionMode = _ns(
        SingleSelection=QAbstractItemView.SingleSelection,
        ExtendedSelection=QAbstractItemView.ExtendedSelection,
        MultiSelection=QAbstractItemView.MultiSelection,
    )
    QAbstractItemView.EditTrigger = _ns(NoEditTriggers=QAbstractItemView.NoEditTriggers)
    QDialog.DialogCode = _ns(Accepted=QDialog.Accepted, Rejected=QDialog.Rejected)
    QHeaderView.ResizeMode = _ns(
        Stretch=QHeaderView.Stretch,
        ResizeToContents=QHeaderView.ResizeToContents,
        Interactive=QHeaderView.Interactive,
        Fixed=QHeaderView.Fixed,
    )
    QComboBox.SizeAdjustPolicy = _ns(
        AdjustToContents=QComboBox.AdjustToContents,
        AdjustToMinimumContentsLengthWithIcon=QComboBox.AdjustToMinimumContentsLengthWithIcon,
    )


def _lift_enum(owner, scope_name: str, names: tuple) -> None:
    scoped = getattr(owner, scope_name, None)
    if scoped is None:
        return
    for name in names:
        if hasattr(owner, name) or not hasattr(scoped, name):
            continue
        try:
            setattr(owner, name, getattr(scoped, name))
        except Exception:
            continue


def _alias_exec(cls) -> None:
    if hasattr(cls, "exec_") or not hasattr(cls, "exec"):
        return

    def exec_(self, *args, **kwargs):
        return self.exec(*args, **kwargs)

    cls.exec_ = exec_


def _finish_qt() -> None:
    for cls in (QApplication, QDialog, QMessageBox, QMenu, QEventLoop):
        _alias_exec(cls)
    _lift_enum(QImage, "Format", ("Format_RGB32", "Format_RGB888", "Format_ARGB32"))
    _lift_enum(QEvent, "Type", ("ApplicationActivate",))


_install_qt5_names()
_finish_qt()


def event_pos(event):
    if hasattr(event, "position"):
        return event.position().toPoint()
    return event.pos()


def event_global_pos(event):
    if hasattr(event, "globalPosition"):
        return event.globalPosition().toPoint()
    return event.globalPos()
