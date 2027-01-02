"""The Main window — the chrome: the menu bar (0.9.9's organization:
File / Edit / Assets / Game / View / Help — every action one shared QAction,
so the menu and the toolbar can never drift apart), the slim toolbar carrying
the high-frequency loop, the tab bar, the search box, the entry list and
field tree in their splitter, the build-output dock, and the window-level
concerns: the title, the discard-unsaved-changes guard and the Debug window
(F12). Main assembles the editor: EditorMixin (the YAML tabs), AssetsMixin
(the Assets page), BuildMixin (Project / Build / Play) and NewGameMixin
(0.9.6: the New game wizard + the AI Game Maker)."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QDockWidget, QLineEdit, QMainWindow,
                               QMessageBox, QPlainTextEdit, QSplitter, QTabBar,
                               QTreeWidget, QVBoxLayout, QWidget)
from gameforge_core import APP_VERSION
from gameforge_log import DebugWindow
from gameforge_editor import EditorMixin
from gameforge_assets import AssetsMixin
from gameforge_build import BuildMixin
from gameforge_newgame import NewGameMixin
from gameforge_layout import LayoutMixin, StageView
from gameforge_level import LevelMixin, LevelView
from gameforge_anim import AnimMixin, AnimView
from gameforge_packs import PackMixin, PackView
from gameforge_play import PlayMixin, PlayView


class Main(EditorMixin, AssetsMixin, BuildMixin, NewGameMixin, LayoutMixin, LevelMixin, AnimMixin, PackMixin, PlayMixin, QMainWindow):
    """The GameForge window: one tab per file, one entry per top-level key,
    the Assets tab when the game's manifests are present."""

    def __init__(self):
        super().__init__()
        self.folder, self.docs, self.goto, self.proc = None, [], None, None
        self.clip = None
        self.assets_ok, self.last_asset_doc = False, None
        self.layout_ok = False
        self.level_ok = False           # VE1: the world layer's Level tab
        self.anim_ok = False            # VE3: the sprite catalog's Animation tab
        self.packs_ok = False           # AP2: the brains' Packs tab
        self.play_ok = False            # VE4-L: the embedded play panel
        self.debug_win = None
        self.resize(1100, 700)
        self.search = QLineEdit(placeholderText="Search this tab"); self.search.textChanged.connect(self.fill_list)
        self.tabs = QTabBar(); self.tabs.currentChanged.connect(self.fill_list)
        self.names = QTreeWidget(); self.names.setHeaderHidden(True); self.names.currentItemChanged.connect(self.show_entity)
        self.fields = QTreeWidget(); self.fields.setHeaderLabels(["Field", "Value"]); self.fields.setColumnWidth(0, 240)
        split = QSplitter(); split.addWidget(self.names); split.addWidget(self.fields); split.setSizes([320, 720])
        box = QWidget(); layout = QVBoxLayout(box)
        for w in (self.tabs, self.search, split): layout.addWidget(w)
        self.split = split
        self.layout_view = StageView(); self.layout_view.hide()
        layout.addWidget(self.layout_view)
        self.level_view = LevelView(); self.level_view.hide()
        layout.addWidget(self.level_view)
        self.anim_view = AnimView(); self.anim_view.hide()
        layout.addWidget(self.anim_view)
        self.packs_view = PackView(); self.packs_view.hide()
        layout.addWidget(self.packs_view)
        self.play_view = PlayView(); self.play_view.hide()
        layout.addWidget(self.play_view)
        self.setCentralWidget(box)
        self.out = QPlainTextEdit(readOnly=True)
        self.outd = QDockWidget("Build output", self); self.outd.setWidget(self.out)
        self.outd.setFeatures(QDockWidget.DockWidgetClosable); self.addDockWidget(Qt.BottomDockWidgetArea, self.outd)
        self.outd.hide()
        self._actions(); self._menus(); self._toolbar()
        self.title()          # 0.9.1: the second setCentralWidget was dead code (X1)

    def _actions(self):
        """0.9.9: every editor action is one QAction owned by the window and
        shared by the menu bar and the toolbar — the shortcut lives on the
        action, not on whichever button showed it, so it fires once wherever
        the action appears and the two homes can never drift apart."""
        def act(text, fn, key=""):
            a = QAction(text, self)
            a.triggered.connect(fn)
            if key: a.setShortcut(QKeySequence(key))
            return a
        self.acts = {
            "new_file": act("New file", self.new_file),
            "open": act("Open folder\u2026", self.open, "Ctrl+O"),
            "save": act("Save all", self.save, "Ctrl+S"),
            "save_as": act("Save a copy\u2026", self.save_as, "Ctrl+Shift+S"),
            "reload": act("Reload", self.reload, "F5"),
            "restore": act("Restore backup\u2026", self.restore),
            "exit": act("Exit", self.close),
            "undo": act("Undo", self.undo, "Ctrl+Z"),
            "redo": act("Redo", self.redo, "Ctrl+Y"),
            "copy": act("Copy", self.copy, "Ctrl+C"),
            "paste": act("Paste", self.paste, "Ctrl+V"),
            "add": act("Add entity", self.add, "Ctrl+N"),
            "duplicate": act("Duplicate", self.duplicate, "Ctrl+D"),
            "delete": act("Delete entity", self.delete),
            "add_field": act("Add field", self.add_field, "Ctrl+Shift+N"),
            "delete_field": act("Delete field", self.delete_field),
            "replace_file": act("Replace file\u2026", self.replace_file),
            "add_key": act("Add new key\u2026", self.add_asset_key),
            "new_game": act("New game\u2026", self.new_game),
            "handoff": act("AI handoff\u2026", self.export_handoff),
            "project": act("Project\u2026", self.project),
            "build": act("Build", self.build, "Ctrl+B"),
            "play": act("Play", self.play, "Ctrl+P"),
            "debug": act("Debug window", self.debug, "F12"),
            "about": act("About GameForge", self.about),
        }
        # 0.9.9: View -> Build output. The dock was always closable, but once
        # closed it could never be brought back short of running another
        # build. The toggle stays in sync both ways: the dock's own X unchecks
        # it, and checking it shows the dock.
        out = QAction("Build output", self); out.setCheckable(True)
        out.toggled.connect(self.outd.setVisible)
        self.outd.visibilityChanged.connect(out.setChecked)
        self.acts["output"] = out

    def _menus(self):
        """0.9.9: the menu bar — every action in its logical home. File (the
        folder and file lifecycle), Edit (the entry/field editing set),
        Assets (the art & sound swaps — they explain themselves when called
        from a YAML tab), Game (the no-code loop), View (the panels) and
        Help. Menu titles carry Alt accelerators (Alt+F, Alt+E, Alt+A, Alt+G,
        Alt+V, Alt+H)."""
        mb = self.menuBar()
        A = self.acts
        def menu(title, items):
            m = mb.addMenu(title)
            for it in items:
                if it is None: m.addSeparator()
                else: m.addAction(it)
        menu("&File", [A["new_file"], A["open"], A["save"], A["save_as"], None,
                       A["reload"], A["restore"], None, A["exit"]])
        menu("&Edit", [A["undo"], A["redo"], None, A["copy"], A["paste"], None,
                       A["add"], A["duplicate"], A["delete"], A["add_field"], A["delete_field"]])
        menu("&Assets", [A["replace_file"], A["add_key"]])
        menu("&Game", [A["new_game"], A["handoff"], None, A["project"], A["build"], A["play"]])
        menu("&View", [A["output"], A["debug"]])
        menu("&Help", [A["about"]])

    def _toolbar(self):
        """0.9.9: the slim toolbar — the high-frequency loop only, in five
        labelled groups (it was 22 buttons in one flat row, which is what
        made the top of the window hard to scan). Everything else lives in
        the menus, the same shared actions one Alt key away."""
        bar = self.addToolBar("Main"); bar.setMovable(False)
        A = self.acts
        bar.addAction(A["new_game"]); bar.addSeparator()
        for k in ("open", "save"): bar.addAction(A[k])
        bar.addSeparator()
        for k in ("undo", "redo"): bar.addAction(A[k])
        bar.addSeparator()
        for k in ("add", "duplicate", "delete"): bar.addAction(A[k])
        bar.addSeparator()
        for k in ("build", "play"): bar.addAction(A[k])
        bar.addSeparator()
        bar.addAction(A["handoff"])

    def title(self):
        game = f" - {self.profile.game}" if getattr(self, "profile", None) and self.profile.game else ""
        star = " *" if any(d.dirty() for d in self.docs) else ""
        self.setWindowTitle(f"GameForge{game} - {self.folder or 'no folder open'}{star}")
        if self.tabs.count() == len(self.docs) + (1 if self.assets_ok else 0) \
                + (1 if self.layout_ok else 0) + (1 if self.level_ok else 0) \
                + (1 if self.anim_ok else 0) + (1 if self.packs_ok else 0) \
                + (1 if self.play_ok else 0):
            for i, d in enumerate(self.docs):
                self.tabs.setTabText(i, d.path.stem.replace("_", " ").title() + (" (error)" if d.error else "") + (" *" if d.dirty() else ""))
    def doc(self):
        i = self.tabs.currentIndex()
        return self.docs[i] if 0 <= i < len(self.docs) else None
    def key(self):
        item = self.names.currentItem()
        return tuple(item.data(0, Qt.UserRole)) if item else None

    def discard_ok(self):
        if not any(d.dirty() for d in self.docs): return True
        return QMessageBox.question(self, "Unsaved changes", "Discard unsaved changes?") == QMessageBox.Yes
    def closeEvent(self, e):
        self._stop_anim()          # G5: never leave a timer past the window's life
        e.accept() if self.discard_ok() else e.ignore()
    def debug(self):
        """0.9.1: F12 / Debug — the live log window (non-modal; the log files
        are never touched from here)."""
        if self.debug_win is None:
            self.debug_win = DebugWindow(self)
        self.debug_win.show(); self.debug_win.raise_(); self.debug_win.activateWindow()
    def about(self):
        """0.9.9: Help -> About GameForge — the version and the repo in one
        place (the Debug window keeps the full detail: every version, the
        open folder, the log)."""
        QMessageBox.about(self, "About GameForge",
            f"GameForge {APP_VERSION} — the no-code editor for YAML game data.\n\n"
            "Open a folder, edit the tabs, Build (Ctrl+B), Play (Ctrl+P).\n"
            "The repo and its docs: github.com/Kn-weather/GameForge")
