"""The Main window — the chrome: the toolbar, the tab bar, the search box,
the entry list and field tree in their splitter, the build-output dock, and
the window-level concerns: the title, the discard-unsaved-changes guard and
the Debug window (F12). Main assembles the editor: EditorMixin (the YAML
tabs), AssetsMixin (the Assets page), BuildMixin (Project / Build / Play)
and NewGameMixin (0.9.6: the New game wizard + the AI Game Maker)."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QDockWidget, QLineEdit, QMainWindow,
                               QMessageBox, QPlainTextEdit, QSplitter, QTabBar,
                               QTreeWidget, QVBoxLayout, QWidget)
from gameforge_log import DebugWindow
from gameforge_editor import EditorMixin
from gameforge_assets import AssetsMixin
from gameforge_build import BuildMixin
from gameforge_newgame import NewGameMixin


class Main(EditorMixin, AssetsMixin, BuildMixin, NewGameMixin, QMainWindow):
    """The GameForge window: one tab per file, one entry per top-level key,
    the Assets tab when the game's manifests are present."""

    def __init__(self):
        super().__init__()
        self.folder, self.docs, self.goto, self.proc = None, [], None, None
        self.clip = None
        self.assets_ok, self.last_asset_doc = False, None
        self.debug_win = None
        self.resize(1100, 700)
        bar = self.addToolBar("Main"); bar.setMovable(False)
        for label, fn, key in [("New file", self.new_file, ""), ("Open folder", self.open, "Ctrl+O"),
                ("Save all", self.save, "Ctrl+S"), ("Save a copy", self.save_as, "Ctrl+Shift+S"),
                ("Undo", self.undo, "Ctrl+Z"), ("Redo", self.redo, "Ctrl+Y"),
                ("Copy", self.copy, "Ctrl+C"), ("Paste", self.paste, "Ctrl+V"),
                ("Add entity", self.add, "Ctrl+N"), ("Duplicate", self.duplicate, "Ctrl+D"),
                ("Delete entity", self.delete, ""),
                ("Add field", self.add_field, "Ctrl+Shift+N"), ("Delete field", self.delete_field, "")]:
            a = bar.addAction(label, fn); a.setShortcut(QKeySequence(key))
        bar.addSeparator()
        for label, fn, key in [("Replace file…", self.replace_file, ""), ("Add new key…", self.add_asset_key, "")]:
            a = bar.addAction(label, fn); a.setShortcut(QKeySequence(key))
        bar.addSeparator()
        for label, fn, key in [("New game…", self.new_game, ""), ("AI handoff…", self.export_handoff, ""), ("Project", self.project, ""), ("Build", self.build, "Ctrl+B"), ("Play", self.play, "Ctrl+P")]:
            a = bar.addAction(label, fn); a.setShortcut(QKeySequence(key))
        bar.addSeparator()
        for label, fn, key in [("Restore backup", self.restore, ""), ("Reload", self.reload, "F5"),
                               ("Debug", self.debug, "F12")]:
            a = bar.addAction(label, fn); a.setShortcut(QKeySequence(key))
        self.search = QLineEdit(placeholderText="Search this tab"); self.search.textChanged.connect(self.fill_list)
        self.tabs = QTabBar(); self.tabs.currentChanged.connect(self.fill_list)
        self.names = QTreeWidget(); self.names.setHeaderHidden(True); self.names.currentItemChanged.connect(self.show_entity)
        self.fields = QTreeWidget(); self.fields.setHeaderLabels(["Field", "Value"]); self.fields.setColumnWidth(0, 240)
        split = QSplitter(); split.addWidget(self.names); split.addWidget(self.fields); split.setSizes([320, 720])
        box = QWidget(); layout = QVBoxLayout(box)
        for w in (self.tabs, self.search, split): layout.addWidget(w)
        self.setCentralWidget(box)
        self.out = QPlainTextEdit(readOnly=True)
        self.outd = QDockWidget("Build output", self); self.outd.setWidget(self.out)
        self.outd.setFeatures(QDockWidget.DockWidgetClosable); self.addDockWidget(Qt.BottomDockWidgetArea, self.outd)
        self.outd.hide()
        self.title()          # 0.9.1: the second setCentralWidget was dead code (X1)

    def title(self):
        game = f" - {self.profile.game}" if getattr(self, "profile", None) and self.profile.game else ""
        star = " *" if any(d.dirty() for d in self.docs) else ""
        self.setWindowTitle(f"GameForge{game} - {self.folder or 'no folder open'}{star}")
        if self.tabs.count() == len(self.docs) + (1 if self.assets_ok else 0):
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
    def closeEvent(self, e): e.accept() if self.discard_ok() else e.ignore()
    def debug(self):
        """0.9.1: F12 / Debug — the live log window (non-modal; the log files
        are never touched from here)."""
        if self.debug_win is None:
            self.debug_win = DebugWindow(self)
        self.debug_win.show(); self.debug_win.raise_(); self.debug_win.activateWindow()
