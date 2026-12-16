# -*- coding: utf-8 -*-
from __future__ import annotations

import base64

from app.qtcompat import (
    QAction,
    QApplication,
    QBuffer,
    QColor,
    QFileDialog,
    QFont,
    QIcon,
    QImage,
    QIODevice,
    QLinearGradient,
    QMenu,
    QMessageBox,
    QObject,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    Qt,
    QStyleFactory,
    QSystemTrayIcon,
    QThread,
    QTimer,
    QWidget,
    pyqtSignal,
)

from app import config
from app.applog import write as log_write
from app.ai_client import AnalyzeError, analyze_resume, generate_rules, phrase_pref_item, update_prefs
from app.autostart import set_autostart
from app.hotkey import GlobalHotkey
from app.jobs import has_rules, job_by_id, positive_pref_item, utc_stamp
from app.main_window import MainWindow
from app.platform_support import install_ui_font, open_screen_recording_settings, standalone
from app.version import APP_VERSION


def _load(name: str):
    import importlib

    return importlib.import_module(name)
from app.overlay import CaptureOverlay
from app.pdfio import PdfError, render_pdf_pages
from app.scrollcap import scroll_capture
from app.store import (
    STATUS_REJECTED,
    clip_prefs,
    name_key,
    open_path,
    save_resume_bundle,
    update_status,
    upsert_score,
)
from app.theme import APP_NAME, menu_qss, qss

MAX_PAGES = 8


def make_icon() -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    gradient = QLinearGradient(0, 4, 0, 60)
    gradient.setColorAt(0.0, QColor("#4A86F5"))
    gradient.setColorAt(1.0, QColor("#1F5BD8"))
    painter.setBrush(gradient)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(4, 4, 56, 56, 15, 15)
    pen = QPen(QColor("white"), 7)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    path = QPainterPath()
    path.moveTo(18, 33)
    path.lineTo(28, 43)
    path.lineTo(47, 22)
    painter.drawPath(path)
    painter.end()
    return QIcon(pix)


def image_to_jpeg_b64(image: QImage, max_width: int = 1600) -> str:
    if image.width() > max_width:
        image = image.scaledToWidth(max_width, Qt.TransformationMode.SmoothTransformation)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "JPG", 85)
    return base64.b64encode(bytes(buffer.data())).decode("ascii")


def slice_images(pixmaps: list, max_pages: int = MAX_PAGES) -> list:
    images = []
    for pix in pixmaps:
        if pix is None or pix.isNull():
            continue
        image = pix.toImage()
        if image.isNull():
            continue
        if image.width() > 1600:
            image = image.scaledToWidth(1600, Qt.TransformationMode.SmoothTransformation)
        if image.height() <= 2400:
            images.append(image)
            continue
        remain = max_pages - len(images)
        if remain <= 0:
            break
        seg_h = max(1400, (image.height() + remain - 1) // remain)
        y = 0
        while y < image.height() and len(images) < max_pages:
            height = min(seg_h, image.height() - y)
            images.append(image.copy(0, y, image.width(), height))
            y += height
    return images[:max_pages]


class AnalyzeWorker(QThread):
    ok = pyqtSignal(dict)
    fail = pyqtSignal(str)

    def __init__(self, images: list, rules: str, job_name: str, prefs: str = "") -> None:
        super().__init__()
        self._images = images
        self._rules = rules
        self._job_name = job_name
        self._prefs = prefs

    def run(self) -> None:
        try:
            width = 1600 if len(self._images) == 1 else 1400
            payload = [image_to_jpeg_b64(image, max_width=width) for image in self._images]
            self.ok.emit(analyze_resume(payload, self._rules, self._job_name, self._prefs))
        except AnalyzeError as exc:
            self.fail.emit(exc.message)
        except Exception:
            self.fail.emit("打分失败，再试一次")


class GenerateWorker(QThread):
    ok = pyqtSignal(str)
    fail = pyqtSignal(str)

    def __init__(self, name: str, jd: str, prefs: str) -> None:
        super().__init__()
        self._name = name
        self._jd = jd
        self._prefs = prefs

    def run(self) -> None:
        try:
            self.ok.emit(generate_rules(self._name, self._jd, self._prefs))
        except AnalyzeError as exc:
            self.fail.emit(exc.message)
        except Exception:
            self.fail.emit("没生成出来，再试一次")


class PhraseWorker(QThread):
    ok = pyqtSignal(str, str, str)
    fail = pyqtSignal(str, str, str)

    def __init__(self, job_id: str, kind: str, item: str) -> None:
        super().__init__()
        self._job_id = job_id
        self._kind = kind
        self._item = item

    def run(self) -> None:
        try:
            self.ok.emit(self._job_id, self._kind, phrase_pref_item(self._item, self._kind))
        except AnalyzeError:
            self.fail.emit(self._job_id, self._kind, self._item)
        except Exception:
            self.fail.emit(self._job_id, self._kind, self._item)


class PrefsFeedWorker(QThread):
    ok = pyqtSignal(str, str)
    fail = pyqtSignal(str)

    def __init__(self, job_id: str, job_name: str, prefs: str, reason: str, snapshot: str) -> None:
        super().__init__()
        self._job_id = job_id
        self._job_name = job_name
        self._prefs = prefs
        self._reason = reason
        self._snapshot = snapshot

    def run(self) -> None:
        try:
            self.ok.emit(
                self._job_id,
                update_prefs(self._job_name, self._prefs, self._reason, self._snapshot),
            )
        except AnalyzeError as exc:
            self.fail.emit(exc.message)
        except Exception:
            self.fail.emit("偏好没更新成功")


class SyncWorker(QThread):
    ok = pyqtSignal(list, dict, dict)
    fail = pyqtSignal(str)

    def __init__(self, jobs: list, deleted: dict, channel: dict) -> None:
        super().__init__()
        self._jobs = list(jobs or [])
        self._deleted = dict(deleted or {})
        self._channel = dict(channel or {})

    def run(self) -> None:
        try:
            jobs, deleted, channel = _load("app.hub").sync_jobs(self._jobs, self._deleted, self._channel)
            self.ok.emit(jobs, deleted, channel)
        except Exception as exc:
            if type(exc).__name__ == "HubError":
                self.fail.emit(str(exc))
                return
            self.fail.emit("联机失败，稍后再试")


class UpdateCheckWorker(QThread):
    ok = pyqtSignal(dict)
    fail = pyqtSignal(str)

    def run(self) -> None:
        try:
            self.ok.emit(_load("app.hub").fetch_update())
        except Exception as exc:
            if type(exc).__name__ == "HubError":
                self.fail.emit(str(exc))
                return
            self.fail.emit("检查更新失败")


class UpdateApplyWorker(QThread):
    ready = pyqtSignal(str)
    fail = pyqtSignal(str)

    def __init__(self, url: str, sha256: str) -> None:
        super().__init__()
        self._url = url
        self._sha256 = sha256

    def run(self) -> None:
        try:
            self.ready.emit(_load("app.updater").download_release(self._url, self._sha256))
        except Exception as exc:
            if type(exc).__name__ == "HubError":
                self.fail.emit(str(exc))
                return
            self.fail.emit("新版本下载失败")


class App(QObject):
    def __init__(self, qt: QApplication) -> None:
        super().__init__()
        self.qt = qt
        self.cfg = config.load()
        self._busy = False
        self._score_seq = 0
        self._active_score = 0
        self._pages = []
        self._has_snip = False
        self._has_pdf = False
        self._main_state = "normal"
        self._capturing = False
        self._worker = None
        self._gen_worker = None
        self._prefs_worker = None
        self._phrase_worker = None
        self._sync_worker = None
        self._update_worker = None
        self._apply_worker = None
        self._pending_prefs = None
        self._resume_path = ""
        self._sync_again = False
        self._applying_sync = False
        self._quiet_update = True
        self._apply_after_check = False
        self._update_info = {}

        self.host = QWidget()
        self.host.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.host.setGeometry(-32, -32, 1, 1)
        self.host.show()
        int(self.host.winId())
        self.host.hide()

        self.overlay = CaptureOverlay()
        self.overlay.captured.connect(self._on_captured)
        self.overlay.cancelled.connect(self._on_cancelled)

        self.main = MainWindow()
        self.main.load_prefs(self.cfg)
        last = str(self.cfg.get("last_job_id") or "")
        self.main.load_jobs(self.cfg.get("jobs") or [], last, last)
        picked = self.main.score_job_id()
        if picked and picked != last:
            self.cfg["last_job_id"] = picked
        config.save(self.cfg)
        self.main.more_requested.connect(self._capture_next)
        self.main.pdf_requested.connect(self.open_pdf)
        self.main.reset_requested.connect(self._reset_score_page)
        self.main.remove_page_requested.connect(self._remove_page)
        self.main.score_requested.connect(self._start_score)
        self.main.again_requested.connect(self._again)
        self.main.generate_requested.connect(self._generate_rules)
        self.main.jobs_saved.connect(self._on_jobs_saved)
        self.main.prefs_changed.connect(self._on_prefs)
        self.main.channel_changed.connect(self._on_channel)
        self.main.score_job_changed.connect(self._on_score_job_changed)
        self.main.progress_status_changed.connect(self._on_progress_status)
        self.main.progress_open_resume.connect(self._on_open_resume)
        self.main.tag_pref_requested.connect(self._phrase_tag_pref)
        self.main.job_removed.connect(self._on_job_removed)
        self.main.sync_now_requested.connect(lambda: self._schedule_sync(0))
        self.main.check_update_requested.connect(lambda: self._check_update(quiet=False))
        self.main.apply_update_requested.connect(self._apply_update)

        self._pref_timer = QTimer(self)
        self._pref_timer.setSingleShot(True)
        self._pref_timer.setInterval(400)
        self._pref_timer.timeout.connect(self._apply_prefs)

        self.hotkey = GlobalHotkey(self.host)
        self.hotkey.pressed.connect(self._hotkey_pressed)

        self.tray = QSystemTrayIcon(make_icon(), self.host)
        self.tray.setToolTip("%s  %s  v%s" % (APP_NAME, self.cfg.get("hotkey"), APP_VERSION))
        menu = QMenu()
        fusion = QStyleFactory.create("Fusion")
        if fusion is not None:
            menu.setStyle(fusion)
        menu.setStyleSheet(menu_qss())
        act_main = QAction("打开主窗口", self.host)
        act_main.triggered.connect(self.open_main)
        act_cap = QAction("截简历", self.host)
        act_cap.triggered.connect(self._hotkey_pressed)
        act_pdf = QAction("打开 PDF", self.host)
        act_pdf.triggered.connect(self.open_pdf)
        act_quit = QAction("退出", self.host)
        act_quit.triggered.connect(self.qt.quit)
        menu.addAction(act_main)
        menu.addAction(act_cap)
        menu.addAction(act_pdf)
        if not standalone():
            act_upd = QAction("检查更新", self.host)
            act_upd.triggered.connect(lambda: self._check_update(quiet=False))
            menu.addAction(act_upd)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_clicked)
        self.tray.show()

        self._sync_timer = QTimer(self)
        self._sync_timer.setSingleShot(True)
        self._sync_timer.setInterval(800)
        self._sync_timer.timeout.connect(self._run_sync)
        self._sync_loop = QTimer(self)
        self._sync_loop.setInterval(90 * 1000)
        self._sync_loop.timeout.connect(lambda: self._schedule_sync(0))
        self._update_loop = QTimer(self)
        self._update_loop.setInterval(4 * 60 * 60 * 1000)
        self._update_loop.timeout.connect(lambda: self._check_update(quiet=True))
        if not standalone() and bool(self.cfg.get("sync_enabled", True)):
            self._sync_loop.start()
        if not standalone():
            self._update_loop.start()

        self._bind_hotkey(announce=False)
        log_write("app", "start")
        QTimer.singleShot(0, self.open_main)
        QTimer.singleShot(
            500,
            lambda: self._balloon("按 %s 截简历，点托盘图标打开窗口" % self.cfg.get("hotkey")),
        )
        if not standalone():
            QTimer.singleShot(900, lambda: self._schedule_sync(0))
            QTimer.singleShot(1800, lambda: self._check_update(quiet=True))
        if standalone():
            from app.qtcompat import QEvent

            activate = getattr(QEvent, "ApplicationActivate", None)
            if activate is None:
                activate = getattr(getattr(QEvent, "Type", None), "ApplicationActivate", None)
            if activate is not None:
                self._mac_activate = activate
                self.qt.installEventFilter(self)

    def eventFilter(self, obj, event):
        if (
            standalone()
            and event.type() == getattr(self, "_mac_activate", None)
            and not self._capturing
            and not self.overlay.isVisible()
            and not self.main.isVisible()
        ):
            self.open_main()
        return False

    def _balloon(self, text: str) -> None:
        self.tray.showMessage(APP_NAME, text, QSystemTrayIcon.MessageIcon.Information, 4000)

    def open_main(self) -> None:
        if self._capturing:
            return
        self.main.show()
        if self.main.isMinimized():
            self.main.showNormal()
        self.main.raise_()
        self.main.activateWindow()

    def _tray_clicked(self, reason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.open_main()

    def _bind_hotkey(self, announce: bool) -> None:
        try:
            self.hotkey.bind(self.qt, str(self.cfg.get("hotkey") or "Ctrl+Alt+R"))
        except Exception as exc:
            self.tray.setToolTip("%s  快捷键无效" % APP_NAME)
            self._balloon(str(exc).strip() or "这组快捷键被占用了，去设置里换一组")
            return
        self.tray.setToolTip("%s  %s" % (APP_NAME, self.cfg.get("hotkey")))
        if announce:
            self._balloon("快捷键已改成 %s" % self.cfg.get("hotkey"))


    def _on_jobs_saved(self, jobs: list, selected_id: str) -> None:
        del selected_id
        self.cfg["jobs"] = jobs
        last = str(self.cfg.get("last_job_id") or "")
        if last and job_by_id(jobs, last) is None:
            last = str((jobs[0].get("id") if jobs else "") or "")
            self.cfg["last_job_id"] = last
            self.main.set_score_job(last)
        config.save(self.cfg)
        self.cfg = config.load()
        if not self._applying_sync:
            self._schedule_sync()

    def _on_job_removed(self, job_id: str) -> None:
        target = str(job_id or "").strip()
        if not target:
            return
        deleted = dict(self.cfg.get("deleted_jobs") or {})
        deleted[target] = utc_stamp()
        self.cfg["deleted_jobs"] = deleted
        config.save(self.cfg)
        self._schedule_sync()

    def _schedule_sync(self, delay: int = 800) -> None:
        if standalone() or not bool(self.cfg.get("sync_enabled", True)):
            return
        if delay <= 0:
            self._sync_timer.stop()
            self._run_sync()
            return
        self._sync_timer.start(delay)

    def _run_sync(self) -> None:
        if standalone() or not bool(self.cfg.get("sync_enabled", True)):
            return
        if self._sync_worker is not None and self._sync_worker.isRunning():
            self._sync_again = True
            return
        self.main.editor.flush_pending()
        from app.runtime import channel_for_sync

        worker = SyncWorker(
            self.cfg.get("jobs") or [],
            self.cfg.get("deleted_jobs") or {},
            channel_for_sync(),
        )
        worker.ok.connect(self._on_sync_ok)
        worker.fail.connect(self._on_sync_fail)
        self._sync_worker = worker
        self.main.set_sync_status("正在同步…")
        worker.start()

    def _on_sync_ok(self, jobs: list, deleted: dict, channel: dict) -> None:
        self._applying_sync = True
        try:
            self.cfg["jobs"] = jobs
            self.cfg["deleted_jobs"] = deleted
            last = str(self.cfg.get("last_job_id") or "")
            if last and job_by_id(jobs, last) is None:
                last = str((jobs[0].get("id") if jobs else "") or "")
                self.cfg["last_job_id"] = last
            config.save(self.cfg)
            self.cfg = config.load()
            self.main.apply_synced_jobs(self.cfg.get("jobs") or [])
            if last:
                self.main.set_score_job(last)
            from app.runtime import apply_remote_channel

            changed = apply_remote_channel(channel if isinstance(channel, dict) else {})
            self.main.apply_synced_channel(changed)
            self.main.set_sync_status("岗位和打分通道已同步")
        finally:
            self._applying_sync = False
        if self._sync_again:
            self._sync_again = False
            self._schedule_sync(400)

    def _on_sync_fail(self, message: str) -> None:
        self.main.set_sync_status(message)

    def _check_update(self, quiet: bool = True) -> None:
        if standalone():
            return
        if self._update_worker is not None and self._update_worker.isRunning():
            return
        self._quiet_update = quiet
        if not quiet:
            self.main.set_update_status("正在检查更新…")
        worker = UpdateCheckWorker()
        worker.ok.connect(self._on_update_info)
        worker.fail.connect(self._on_update_fail)
        self._update_worker = worker
        worker.start()

    def _on_update_info(self, info: dict) -> None:
        self._update_info = info if isinstance(info, dict) else {}
        ver = str(self._update_info.get("version") or "")
        if self._apply_after_check:
            self._apply_after_check = False
            if self._update_info.get("newer"):
                self._start_download(self._update_info)
            else:
                self.main.set_update_status("已经是最新版 %s" % APP_VERSION)
            return
        if self._update_info.get("newer"):
            self.main.set_update_status("有新版本 %s" % ver)
            if self._quiet_update:
                self._balloon("有新版本 %s，去设置里更新" % ver)
            else:
                self._ask_update()
            return
        text = "已是最新版 %s" % APP_VERSION
        if ver:
            text = "已是最新版（服务器 %s）" % ver
        self.main.set_update_status(text)
        if not self._quiet_update:
            self._balloon(text)

    def _on_update_fail(self, message: str) -> None:
        self.main.set_update_status(message)
        self._apply_after_check = False
        if not self._quiet_update:
            self._balloon(message)

    def _ask_update(self) -> None:
        info = self._update_info or {}
        box = QMessageBox(self.main)
        box.setWindowTitle(APP_NAME)
        notes = str(info.get("notes") or "").strip()
        text = "发现新版本 %s，要现在更新吗？" % (info.get("version") or "")
        if notes:
            text = "%s\n\n%s" % (text, notes)
        box.setText(text)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if box.exec_() == QMessageBox.StandardButton.Yes:
            self._apply_update()

    def _apply_update(self) -> None:
        if standalone():
            return
        info = self._update_info or {}
        if not info.get("url"):
            if self._update_worker is not None and self._update_worker.isRunning():
                return
            self._apply_after_check = True
            self._check_update(quiet=False)
            return
        if not info.get("newer"):
            self.main.set_update_status("已经是最新版 %s" % APP_VERSION)
            return
        self._start_download(info)

    def _start_download(self, info: dict) -> None:
        if self._apply_worker is not None and self._apply_worker.isRunning():
            return
        self.main.set_update_status("正在下载新版本…")
        worker = UpdateApplyWorker(str(info.get("url") or ""), str(info.get("sha256") or ""))
        worker.ready.connect(self._on_update_ready)
        worker.fail.connect(self._on_update_fail)
        self._apply_worker = worker
        worker.start()

    def _on_update_ready(self, path: str) -> None:
        self.main.set_update_status("即将重启并替换…")
        try:
            _load("app.updater").apply_and_restart(path)
        except Exception as exc:
            message = str(exc).strip() or "更新失败"
            self.main.set_update_status(message)
            self._balloon(message)

    def _on_channel(self) -> None:
        from app.runtime import credentials

        credentials.cache_clear()
        log_write("app", "channel updated")
        if not self._applying_sync:
            self._schedule_sync()

    def _on_prefs(self, data: dict) -> None:
        self._pending_prefs = data
        self._pref_timer.start()

    def _phrase_tag_pref(self, job_id: str, kind: str, item: str) -> None:
        if kind == "bad":
            self.main.apply_phrased_pref(job_id, kind, item)
            return
        if self._phrase_worker is not None and self._phrase_worker.isRunning():
            self.main.apply_phrased_pref(job_id, kind, positive_pref_item(item, kind))
            return
        worker = PhraseWorker(job_id, kind, item)
        worker.ok.connect(self._on_phrase_ok)
        worker.fail.connect(self._on_phrase_fail)
        self._phrase_worker = worker
        worker.start()

    def _on_phrase_ok(self, job_id: str, kind: str, phrase: str) -> None:
        self.main.apply_phrased_pref(job_id, kind, phrase)

    def _on_phrase_fail(self, job_id: str, kind: str, item: str) -> None:
        self.main.apply_phrased_pref(job_id, kind, positive_pref_item(item, kind))

    def _apply_prefs(self) -> None:
        data = self._pending_prefs or {}
        hotkey = str(data.get("hotkey") or self.cfg.get("hotkey") or "Ctrl+Alt+R")
        autostart = bool(data.get("autostart"))
        sync_enabled = bool(data.get("sync_enabled", self.cfg.get("sync_enabled", True)))
        changed = hotkey != self.cfg.get("hotkey") or autostart != bool(self.cfg.get("autostart"))
        self.cfg["hotkey"] = hotkey
        self.cfg["autostart"] = autostart
        self.cfg["sync_enabled"] = sync_enabled
        config.save(self.cfg)
        self.cfg = config.load()
        try:
            set_autostart(autostart)
        except OSError:
            pass
        if changed:
            self._bind_hotkey(announce=True)
        if standalone():
            return
        if sync_enabled:
            if not self._sync_loop.isActive():
                self._sync_loop.start()
            self._schedule_sync(0)
        else:
            self._sync_loop.stop()
            self.main.set_sync_status("联机同步已关闭")

    def _reset_pages(self) -> None:
        self._pages = []
        self._has_snip = False
        self._has_pdf = False
        self._resume_path = ""

    def _reset_score_page(self) -> None:
        self._score_seq += 1
        self._busy = False
        self.overlay.hide()
        self._capturing = False
        self._reset_pages()
        self.main.show_idle()
        self.main.show_score_tab()

    def _from_pdf_only(self) -> bool:
        return self._has_pdf and not self._has_snip

    def _hotkey_pressed(self) -> None:
        if self._busy:
            self._balloon("正在打分，稍等一下")
            return
        if self.overlay.isVisible() or self._capturing:
            return
        if self.main.is_collecting() and self._pages:
            self._capture_next()
            return
        self._new_resume()

    def _new_resume(self) -> None:
        if self._busy:
            self._balloon("正在打分，稍等一下")
            return
        self.overlay.hide()
        self._reset_pages()
        self.main.show_idle()
        self._open_overlay(1)

    def _again(self) -> None:
        if self._busy:
            self._balloon("正在打分，稍等一下")
            return
        if self._from_pdf_only():
            self.overlay.hide()
            self._reset_pages()
            self.open_pdf()
            return
        self._new_resume()

    def _capture_next(self) -> None:
        if self._busy or self.overlay.isVisible() or self._capturing:
            return
        if len(self._pages) >= MAX_PAGES:
            self._balloon("最多 %s 页，可以打分了" % MAX_PAGES)
            if self._pages:
                self.main.show_collecting(self._pages, from_pdf=self._from_pdf_only())
            return
        self._open_overlay(len(self._pages) + 1)

    def _open_overlay(self, page_no: int) -> None:
        if not config.ready():
            self._balloon("打分通道没有就绪，联系内部的人看一下。")
            return
        if self.overlay.isVisible() or self._capturing:
            return
        self._capturing = True
        self._main_state = "max" if self.main.isMaximized() else "normal"
        if self.main.isVisible() or self.main.isMinimized():
            self.main.hide()
        self.qt.processEvents()
        QTimer.singleShot(320, lambda: self.overlay.start(page_no))

    def _restore_main(self) -> None:
        self._capturing = False
        if self._main_state == "max":
            self.main.showMaximized()
        else:
            self.main.show()
            self.main.showNormal()
        self.main.raise_()
        self.main.activateWindow()

    def _on_cancelled(self) -> None:
        err = str(getattr(self.overlay, "last_error", "") or "")
        self.overlay.last_error = ""
        self._restore_main()
        if err:
            self._balloon(err)
            if "屏幕录制" in err:
                open_screen_recording_settings()
        if self._pages:
            self.main.show_collecting(self._pages, from_pdf=self._from_pdf_only())

    def _on_captured(self, pixmap: QPixmap, rect) -> None:
        if len(self._pages) >= MAX_PAGES:
            self._restore_main()
            self._balloon("最多 %s 页，可以打分了" % MAX_PAGES)
            self.main.show_collecting(self._pages, from_pdf=self._from_pdf_only())
            return
        self._balloon("正在截长图…")
        QTimer.singleShot(40, lambda: self._finish_long(pixmap, rect))

    def _finish_long(self, first: QPixmap, rect) -> None:
        if standalone():
            self.qt.processEvents()
        try:
            long_img, scrolled = scroll_capture(rect, first)
        except Exception:
            long_img, scrolled = first, False
        piece = first
        if long_img is not None and not long_img.isNull():
            piece = long_img
        self._restore_main()
        if piece is None or piece.isNull():
            self.main.show_collecting(self._pages, from_pdf=self._from_pdf_only(), hint="这一页没截到")
            return
        self._has_snip = True
        self._pages.append(piece)
        hint = "已截成一张长图" if scrolled else "已截 1 页"
        self.main.show_collecting(self._pages, from_pdf=False, hint=hint)

    def open_pdf(self) -> None:
        if self._busy:
            self._balloon("正在打分，稍等一下")
            return
        self.overlay.hide()
        self.open_main()
        path, _unused = QFileDialog.getOpenFileName(
            self.main if self.main.isVisible() else None,
            "选择 PDF 简历",
            "",
            "PDF (*.pdf)",
        )
        if not path:
            return
        try:
            pages, file_pages = render_pdf_pages(path, MAX_PAGES)
        except PdfError as exc:
            self._balloon(exc.message)
            return
        except Exception:
            self._balloon("这个 PDF 打不开")
            return
        if self.main.is_collecting() and self._pages:
            room = MAX_PAGES - len(self._pages)
            self._pages.extend(pages[:room])
            if not self._resume_path:
                self._resume_path = path
        else:
            self._has_snip = False
            self._pages = list(pages)
            self._resume_path = path
        self._has_pdf = True
        extra = "（只取前 %s 页）" % MAX_PAGES if file_pages > MAX_PAGES else ""
        self.main.show_collecting(
            self._pages,
            from_pdf=self._from_pdf_only(),
            hint="已导入 %s 页%s" % (len(self._pages), extra),
        )

    def _remove_page(self, index: int) -> None:
        if index < 0 or index >= len(self._pages):
            return
        self._pages.pop(index)
        if self._pages:
            self.main.show_collecting(self._pages, from_pdf=self._from_pdf_only())
        else:
            self._reset_pages()
            self.main.show_idle()

    def _undo_page(self) -> None:
        if self._pages:
            self._remove_page(len(self._pages) - 1)

    def _on_score_job_changed(self, job_id: str) -> None:
        if not job_id:
            return
        self.cfg["last_job_id"] = job_id
        config.save(self.cfg)

    def _current_job(self, job_id: str = "") -> dict:
        picked = job_id or self.main.score_job_id() or str(self.cfg.get("last_job_id") or "")
        return job_by_id(self.cfg.get("jobs") or [], picked)

    def _start_score(self) -> None:
        if self._busy or not self._pages:
            return
        job_id = self.main.score_job_id()
        if not job_id:
            self.main.show_error("先选一个岗位")
            return
        self._score_with_job(job_id)

    def _score_with_job(self, job_id: str) -> None:
        if self._busy or not self._pages:
            return
        self.main.editor.flush_pending()
        job = self._current_job(job_id)
        if job is None or not has_rules(job):
            self.main.show_error("这个岗位还没有评分标准，先去「岗位标准」生成")
            return
        self._score_seq += 1
        self._active_score = self._score_seq
        self._busy = True
        self.cfg["last_job_id"] = job["id"]
        config.save(self.cfg)
        self.main.show_loading(self._pages, from_pdf=self._from_pdf_only())
        images = slice_images(self._pages)
        self._stop_worker(self._worker)
        self._worker = AnalyzeWorker(
            images,
            str(job.get("rules") or ""),
            str(job.get("name") or ""),
            str(job.get("prefs") or ""),
        )
        self._worker.ok.connect(self._on_ok)
        self._worker.fail.connect(self._on_fail)
        self._worker.finished.connect(self._clear_busy)
        self._worker.start()

    def _score_current(self) -> bool:
        return self._active_score == self._score_seq

    def _on_ok(self, result: dict) -> None:
        if not self._score_current():
            return
        self._busy = False
        job = job_by_id(self.cfg.get("jobs") or [], str(self.cfg.get("last_job_id") or ""))
        name = str((job or {}).get("name") or "")
        self.main.show_result(result, job_name=name)
        self._record_score(job, result)

    def _record_score(self, job, result: dict) -> None:
        if job is None:
            return
        job_id = str(job.get("id") or "")
        person = str(result.get("name") or "")
        phone = str(result.get("phone") or "")
        key = name_key(person, phone)
        try:
            resume_path = save_resume_bundle(self._pages, self._resume_path, job_id, key)
        except Exception:
            resume_path = self._resume_path or ""
        try:
            upsert_score(
                {
                    "job_id": job_id,
                    "job_name": str(job.get("name") or ""),
                    "name": person,
                    "phone": phone,
                    "school": result.get("school") or "",
                    "years": result.get("years"),
                    "score": result.get("score") or 0,
                    "result": result,
                    "resume_path": resume_path,
                }
            )
        except Exception:
            return
        self.main.refresh_progress()

    def _on_progress_status(self, row_id: int, status: str, reason: str) -> None:
        try:
            rec = update_status(int(row_id), status, reason)
        except Exception:
            self.main.refresh_progress()
            return
        self.main.refresh_progress()
        if status != STATUS_REJECTED or not (reason or "").strip():
            return
        job = job_by_id(self.cfg.get("jobs") or [], str(rec.get("job_id") or ""))
        if job is None:
            return
        summary = str((rec.get("result") or {}).get("summary") or rec.get("school") or "")
        snapshot = ("%s分 %s" % (rec.get("score") or "", summary)).strip()
        self._stop_worker(self._prefs_worker)
        self._prefs_worker = PrefsFeedWorker(
            str(job.get("id") or ""),
            str(job.get("name") or ""),
            str(job.get("prefs") or ""),
            reason,
            snapshot,
        )
        self._prefs_worker.ok.connect(self._on_prefs_fed)
        self._prefs_worker.fail.connect(self._on_prefs_feed_fail)
        self._prefs_worker.start()

    def _on_prefs_fed(self, job_id: str, prefs: str) -> None:
        text = clip_prefs(prefs)
        if not text:
            return
        self.main.apply_job_prefs(job_id, text)

    def _on_prefs_feed_fail(self, _message: str) -> None:
        return

    def _on_open_resume(self, path: str) -> None:
        if not open_path(path):
            self._balloon("简历文件找不到了。")

    def _on_fail(self, message: str) -> None:
        if not self._score_current():
            return
        self._busy = False
        self.main.show_error(message)

    def _clear_busy(self) -> None:
        self._busy = False

    def _generate_rules(self, job: dict) -> None:
        if self._gen_worker is not None and self._gen_worker.isRunning():
            self._balloon("上一条标准还在生成。")
            return
        if not config.ready():
            self._balloon("打分通道没有就绪，联系内部的人看一下。")
            return
        self.main.set_generating(True)
        self._stop_worker(self._gen_worker)
        self._gen_worker = GenerateWorker(
            str(job.get("name") or ""),
            str(job.get("jd") or ""),
            str(job.get("prefs") or ""),
        )
        self._gen_worker.ok.connect(self._on_generated)
        self._gen_worker.fail.connect(self._on_gen_fail)
        self._gen_worker.start()

    def _on_generated(self, text: str) -> None:
        self.main.set_generating(False)
        self.main.set_generated_rules(text)
        self._balloon("评分标准已写好，可以直接改。")

    def _on_gen_fail(self, message: str) -> None:
        self.main.set_generating(False)
        self._balloon(message)

    def _stop_worker(self, worker) -> None:
        if worker is None:
            return
        for signal in (getattr(worker, "ok", None), getattr(worker, "fail", None), getattr(worker, "finished", None)):
            if signal is None:
                continue
            try:
                signal.disconnect()
            except TypeError:
                pass


def run() -> None:
    qt = QApplication([])
    install_ui_font(qt)
    qt.setApplicationName(APP_NAME)
    qt.setQuitOnLastWindowClosed(False)
    qt.setStyleSheet(qss())
    holder = App(qt)
    qt.aboutToQuit.connect(holder.hotkey.unbind)
    qt.exec()
