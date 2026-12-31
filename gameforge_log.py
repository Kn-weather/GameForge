"""GameForge observability (0.9.1) — the error log, the hooks that feed it
and the window that shows it. Log writes the last five 1 MB files to
GameForge/logs in the user folder (never inside a game folder, never a
password or a whole file's contents; if logging itself fails, the app keeps
running). install_error_hooks captures unhandled exceptions from any
thread, thread errors and Qt warnings. DebugWindow (F12) shows the log live
with level filters, the versions and the open folder."""
import platform, sys, threading, traceback
from datetime import datetime
from PySide6.QtCore import QTimer, QUrl, qInstallMessageHandler
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QHBoxLayout,
                               QLabel, QPlainTextEdit, QPushButton, QVBoxLayout,
                               QWidget)
import PySide6
from gameforge_core import APP_VERSION, LOGS

# ── 0.9.1: the error log — the owner's safety net for silent failures ──────
class Log:
    """Append-only records to GameForge/logs (never inside a game folder).
    Keeps the last `keep` files at `max_bytes` each; never writes passwords
    or whole file contents (paths, sizes and tracebacks only). If logging
    itself fails, it gives up quietly — the app keeps running."""
    def __init__(self, folder, max_bytes=1_000_000, keep=5):
        self.folder, self.max_bytes, self.keep = folder, max_bytes, keep
        self.buf = []                       # (level, text) — the debug window's live view
        self.path, self.dead = None, False
        self._open(); self._prune()
    def _open(self):
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            self.path = self.folder / (datetime.now().strftime("gameforge_%Y%m%d_%H%M%S") + ".log")
            if not self.path.exists(): self.path.touch()
        except OSError:
            self.dead, self.path = True, None
    def _prune(self):
        try:
            for old in sorted(self.folder.glob("gameforge_*.log"))[:-self.keep]:
                old.unlink()
        except OSError:
            pass
    def record(self, level, action, file="", detail="", exc=None):
        text = (f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | {level} | v{APP_VERSION} | "
                f"{action} | {file or '-'}" + (f" | {detail}" if detail else ""))
        if exc is not None:
            text += "\n" + "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        self.buf.append((level, text))
        del self.buf[:-4000]
        try:
            if not self.dead and self.path is not None:
                with self.path.open("a", encoding="utf-8") as f:
                    f.write(text + "\n")
                if self.path.stat().st_size > self.max_bytes:
                    self._open(); self._prune()
        except OSError:
            self.dead = True                  # logging failed — the app keeps running
    def info(self, action, file="", detail="", exc=None):    self.record("INFO", action, file, detail, exc)
    def warning(self, action, file="", detail="", exc=None): self.record("WARNING", action, file, detail, exc)
    def error(self, action, file="", detail="", exc=None):   self.record("ERROR", action, file, detail, exc)

LOG = Log(LOGS)
_PREV_EXCEPTHOOK, _PREV_THREAD_HOOK = sys.excepthook, threading.excepthook

def install_error_hooks(window=None):
    """Capture unhandled exceptions (any thread) and Qt warnings into the
    log, and show a short plain message in the app — not only in the log.
    Console behaviour is preserved (the previous hooks still run)."""
    def on_unhandled(t, v, tb):
        LOG.error("unhandled", detail=f"{t.__name__}: {v}", exc=v)
        try:
            if window is not None:
                window.statusBar().showMessage("Something failed — open Debug (F12) for the details.", 8000)
                if getattr(window, "debug_win", None) is not None: window.debug_win.refresh()
        except Exception:
            pass
        _PREV_EXCEPTHOOK(t, v, tb)
    def on_thread(args):
        LOG.error("unhandled-thread", detail=f"{args.exc_type.__name__}: {args.exc_value}")
        try: _PREV_THREAD_HOOK(args)
        except Exception: pass
    def on_qt(mode, _ctx, message):
        LOG.record("INFO" if mode.name == "QtInfoMsg" else "WARNING", "qt", detail=message[:500])
    global _PREV_EXCEPTHOOK, _PREV_THREAD_HOOK
    _PREV_EXCEPTHOOK, _PREV_THREAD_HOOK = sys.excepthook, threading.excepthook
    sys.excepthook = on_unhandled
    threading.excepthook = on_thread
    qInstallMessageHandler(on_qt)

class DebugWindow(QDialog):
    """The live log viewer: versions and the open folder at the top, the
    records filtered by level, Copy report / Open log folder / Clear view
    (the display only — the files stay)."""
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("GameForge debug"); self.resize(780, 500)
        self.cleared = 0
        v = QVBoxLayout(self)
        ryv = "?"
        try:
            import ruamel.yaml as _ry
            ryv = getattr(_ry, "__version__", "") or ".".join(map(str, getattr(_ry, "version_info", tuple()) or ()))
        except Exception:
            pass
        self.head = QLabel(f"GameForge {APP_VERSION}  ·  Python {platform.python_version()}  ·  "
                           f"PySide6 {PySide6.__version__}  ·  ruamel.yaml {ryv}")
        self.head.setWordWrap(True); v.addWidget(self.head)
        self.folder_lab = QLabel(""); self.folder_lab.setWordWrap(True); v.addWidget(self.folder_lab)
        row = QWidget(); h = QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0)
        self.box_i = QCheckBox("Info"); self.box_w = QCheckBox("Warning"); self.box_e = QCheckBox("Error")
        for b in (self.box_i, self.box_w, self.box_e):
            b.setChecked(True); b.toggled.connect(self.refresh); h.addWidget(b)
        h.addStretch(1)
        for cap, fn in (("Copy report", self.copy_report), ("Open log folder", self.open_logs),
                        ("Clear view", self.clear_view)):
            b = QPushButton(cap); b.clicked.connect(fn); h.addWidget(b)
        v.addWidget(row)
        self.view = QPlainTextEdit(readOnly=True); v.addWidget(self.view, 1)
        self.timer = QTimer(self); self.timer.setInterval(1000); self.timer.timeout.connect(self.refresh)
    def showEvent(self, e):
        self.refresh(); self.timer.start(); super().showEvent(e)
    def closeEvent(self, e):
        self.timer.stop(); super().closeEvent(e)
    def levels(self):
        return [lv for lv, b in (("INFO", self.box_i), ("WARNING", self.box_w), ("ERROR", self.box_e)) if b.isChecked()]
    def visible(self):
        keep = set(self.levels())
        return [text for lv, text in LOG.buf[self.cleared:] if lv in keep]
    def refresh(self):
        self.folder_lab.setText(f"Open folder: {self.main.folder or 'none'}   ·   Log folder: {LOG.folder}")
        self.view.setPlainText("\n".join(self.visible()))
        sb = self.view.verticalScrollBar(); sb.setValue(sb.maximum())
    def copy_report(self):
        QApplication.clipboard().setText(self.head.text() + "\n" + self.folder_lab.text() + "\n\n" + "\n".join(self.visible()))
        self.main.statusBar().showMessage("Debug report copied.", 3000)
    def open_logs(self):
        try:
            LOG.folder.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(LOG.folder)))
        except OSError:
            self.main.statusBar().showMessage("The log folder could not be opened.", 5000)
    def clear_view(self):
        self.cleared = len(LOG.buf); self.refresh()
