"""The Play tab (VE4, the L option, plan v4) — the game plays inside the
app: an embedded QtWebEngine panel loads the built game file, so the
edit→play gap drops to one keystroke cycle (Save all, then Play — with
the project's auto-build opted in, Save all builds too, and Play shows
the fresh build immediately).

The panel is the plan's heavyweight option, taken deliberately: the
exe grows (QtWebEngine's Chromium runtime rides along) and the
PyInstaller build gains its hooks — the owner's call, recorded here.
When QtWebEngine is not installed, the tab never appears and Play
keeps opening the game externally — the app works everywhere.

Honesty split (the suite's rule): headless, the panel LOADS the page,
BOOTS the game (window.STARTER, the knight, DATA all live) and answers
JavaScript — all machine-proven. What headless cannot show is the
ANIMATION: engine Loop is requestAnimationFrame-driven, and Chromium
suspends rAF for pages whose view is not exposed — an offscreen widget
never is. On a visible desktop window the loop runs at full rate; that
half is the owner's pass. No gameplay claim is made from headless
probes.

The panel keeps every existing guarantee: the stale-build warning
still fires before anything loads (a settings file newer than the game
file is a question, not a surprise), the game's localStorage persists
(a named profile with its storage under GameForge's own user folder —
game saves survive restarts, and uninstall is one folder), Reload
re-loads the same file, and Open outside keeps the old behavior one
click away. The engine, build.py and index.html are untouched — the
panel is a window onto the same deterministic build."""
import os

from PySide6.QtCore import QCoreApplication, Qt, QUrl
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout, QWidget)

try:                                       # Chromium rides only when present
    from PySide6.QtWebEngineCore import QWebEngineProfile
    from PySide6.QtWebEngineWidgets import QWebEngineView
    PLAY_AVAILABLE = True
    # QtWebEngine wants shared GL contexts decided before the QApplication
    # exists — this module is imported by gameforge_window, which is
    # imported before the app is created in both main() and the suite.
    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)
except ImportError:                        # the app still works; Play goes external
    QWebEngineView = QWebEngineProfile = None
    PLAY_AVAILABLE = False

from gameforge_log import LOG

_PROFILE = None                            # one persistent profile per process


def play_profile():
    """The panel's persistent browser profile: named (persistent), with its
    storage and cache under GameForge's own user folder — the game's
    localStorage (its Save system) survives restarts, and uninstall is
    deleting the folder. One per process (Qt's rule for named profiles)."""
    global _PROFILE
    if _PROFILE is None and PLAY_AVAILABLE:
        from gameforge_core import HOME
        root = HOME / "webdata"
        try:
            root.mkdir(parents=True, exist_ok=True)
            (root / "cache").mkdir(exist_ok=True)
        except OSError:
            pass
        _PROFILE = QWebEngineProfile("gameforge-play")
        _PROFILE.setPersistentStoragePath(str(root))
        _PROFILE.setCachePath(str(root / "cache"))
    return _PROFILE


class PlayView(QWidget):
    """The Play tab's widget: a slim toolbar (Reload, Open outside, the
    game file's path) above the embedded browser view. When QtWebEngine
    is absent the view area explains itself (the tab is gated off long
    before this matters, but the widget stays constructible)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.game_path = None
        self.open_hook = None                 # the window's open-externally path
        self.setMinimumSize(520, 300)
        self.reload_btn = QPushButton("Reload")
        self.outside_btn = QPushButton("Open outside")
        self.path_lab = QLabel("no game loaded — press Play (Ctrl+P)")
        self.path_lab.setStyleSheet("color: #8a8074;")
        bar = QWidget()
        self._bar_box = QHBoxLayout(bar)
        self._bar_box.setContentsMargins(0, 0, 0, 0)
        for w in (self.reload_btn, self.outside_btn):
            self._bar_box.addWidget(w)
        self._bar_box.addSpacing(12)
        self._bar_box.addWidget(self.path_lab, 1)

        # the browser view is LAZY: it materializes on the first load_game,
        # so a window that never plays never spawns a Chromium renderer
        self.view = None
        self._holder = QLabel("no game loaded — press Play (Ctrl+P)")
        self._holder.setAlignment(Qt.AlignCenter)
        self._holder.setWordWrap(True)
        if not PLAY_AVAILABLE:
            self._holder.setText("The embedded play panel needs QtWebEngine — "
                                 "Play opens the game in your browser instead.")
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(bar)
        box.addWidget(self._holder, 1)

    def _ensure_view(self):
        """Materialize the browser view on first use (one page per window,
        all pages on the one persistent profile)."""
        if self.view is not None or not PLAY_AVAILABLE:
            return self.view
        from PySide6.QtWebEngineCore import QWebEnginePage
        self.view = QWebEngineView()
        self._page = QWebEnginePage(play_profile(), self)
        self.view.setPage(self._page)
        self._holder.hide()
        self.layout().addWidget(self.view, 1)
        return self.view

        self.reload_btn.clicked.connect(self._reload)      # bound methods
        self.outside_btn.clicked.connect(self._open_outside)   # (the G5 rule)

    def load_game(self, path):
        """Load the built game file; the view takes focus (the game wants
        the keyboard)."""
        self.game_path = path
        self.path_lab.setText(str(path))
        view = self._ensure_view()
        if view is not None:
            view.load(QUrl.fromLocalFile(str(path)))
            view.setFocus()

    def _reload(self, _c=False):
        if self.view is not None and self.game_path is not None:
            self.view.reload()

    def _open_outside(self, _c=False):
        if self.open_hook is not None and self.game_path is not None:
            self.open_hook(self.game_path)


class PlayMixin:
    """The Play tab: appears (after Packs) when QtWebEngine is installed
    and a play file is set. The Play action loads the game file into the
    panel — the stale-build warning still fires first."""

    def play_tab_index(self):
        return len(self.docs) + (1 if self.assets_ok else 0) + \
            (1 if self.layout_ok else 0) + (1 if self.level_ok else 0) + \
            (1 if self.anim_ok else 0) + (1 if self.packs_ok else 0)

    def on_play(self):
        return bool(getattr(self, "play_ok", False)) and \
            self.tabs.currentIndex() == self.play_tab_index()

    def play_panel_available(self):
        """The routing check: can this build play inside the app?"""
        return bool(getattr(self, "play_ok", False)) and PLAY_AVAILABLE

    def fill_play(self):
        self.search.hide()
        self.split.hide()
        self.play_view.show()
        self.play_view.open_hook = self._play_open_outside
        if self.play_view.view is not None:
            self.play_view.view.setFocus()
        self.fields.clear()
        self.names.clear()
        self.title()

    def leave_play(self):
        """Restore the YAML-tab chrome when another tab is picked."""
        self.search.show()
        self.split.show()
        self.play_view.hide()

    def play_in_app(self, target):
        """The VE4-L act: the fresh-built game loads inside the app, the
        tab switches to it, the view takes the keyboard."""
        self.tabs.setCurrentIndex(self.play_tab_index())
        self.fill_play()
        self.play_view.load_game(target)
        self.statusBar().showMessage(
            "Playing inside GameForge — Reload after a rebuild, Open outside for the browser.",
            8000)
        LOG.info("play", detail=f"embedded panel: {target}")

    def _play_open_outside(self, path):
        """The panel's Open outside keeps the pre-VE4 behavior a click away."""
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
