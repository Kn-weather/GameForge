"""GameForge: edit a folder of YAML game data. One file = one tab, one top-level key = one entity.

0.5: the no-code loop — edit, Build (Ctrl+B), Play. Round-trips the strict
YAML dialects (single-quoted text, indented lists, bare {dotted.refs}).
0.6: Browse pickers in Project (folder for the build, file for the game).
0.7: Redo, copy/paste for entities and fields, new files and Save As copies.
0.9: the Assets page (Dev-RPT0.2) — the game's art & sound manifest as a
     browsable tree (families / party models / statics / audio), per-key
     Replace file… and Add new key…, a sprite preview, and a build-error
     jump that lands on the key the build complained about. Swaps copy the
     picked file into assets_src/ under the key's own path — the key never
     changes, so no game code or catalog edit is needed.
0.9.1 (S0 stabilization): an error log (GameForge/logs in the user folder,
     last 5 files at 1 MB each) and a Debug window (F12) showing it live with
     level filters; unhandled exceptions, thread errors, Qt warnings and
     build failures are captured, and errors also show a short plain message
     in the app. Approved S0 bug fixes land with regression tests
     (tests/ — py -m pytest -x): the Assets page shape-guards its manifests,
     a build that fails to start no longer kills the Build button, load()
     and the Project button survive missing folders, Replace/Add survive
     filesystem errors (and refuse a same-file swap or a colliding new
     frame), shortcuts no longer discard uncommitted edits, a failed save
     never leaves a stray .tmp, the remembered folder is stored absolute,
     and a damaged profile says so. Bare {dotted.ref} shapes the editor does
     not mark are detected and warned about — nothing about them changes.
0.9.2 (pre-push hardening): Restore now flushes a typed-but-uncommitted edit
     first — the last destructive shortcut missing the D2 rule — so the
     discard guard can actually warn before a backup overwrites it; and
     requirements.txt pins the tested dependency versions (PySide6,
     ruamel.yaml, pytest, PyInstaller) that build_exe.bat installs from.
"""
import copy, hashlib, io, platform, re, shutil, sys, threading, traceback
from datetime import datetime
from pathlib import Path
import PySide6
from PySide6.QtCore import QProcess, Qt, QTimer, QUrl, qInstallMessageHandler
from PySide6.QtGui import QColor, QDesktopServices, QKeySequence, QPixmap
from PySide6.QtWidgets import *
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap
from ruamel.yaml.scalarstring import SingleQuotedScalarString

yaml = YAML()
yaml.preserve_quotes = True
yaml.width = 4096
yaml.indent(sequence=4, offset=2)      # list dashes sit two under their key

HOME = Path.home() / "GameForge"
BACKUPS = Path.home() / "GameForgeBackups"
CONFIG = HOME / "config.yaml"
PROFILES = HOME / "profiles"
LOGS = HOME / "logs"
APP_VERSION = "0.9.2"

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

# ── the {dotted.ref} dialect: some games read bare refs as values ───────────
REF_RX = re.compile(r"\{([a-z0-9_]+(?:\.[a-z0-9_]+){2})\}")
MARK_RX = re.compile(r"<<REF:([a-z0-9_]+(?:\.[a-z0-9_]+){2})>>")
LOOSE_REF_RX = re.compile(r"\{([a-z0-9_]+(?:\.[a-z0-9_]+)+)\}")   # any dotted shape

def ref_note_lines(text):
    """Bare-ref shapes the marker does NOT cover (2- or 4+-part refs, list
    positions). Warning-only: the file loads and saves exactly as before —
    the owner is told, nothing is rewritten."""
    out = []
    for i, line in enumerate(mark_refs(text).splitlines(), 1):
        if line.lstrip().startswith("#"): continue
        for m in LOOSE_REF_RX.finditer(line):
            out.append((i, m.group(1)))
    return out

def mark_refs(text):
    """Bare {a.b.c} values become quoted markers so YAML sees plain strings."""
    return re.sub(r"(?m)^(\s*-?\s*[A-Za-z_]\w*:\s+)\{([a-z0-9_]+(?:\.[a-z0-9_]+){2})\}(\s*(?:#.*)?)$",
                  r"\1'<<REF:\2>>'\3", text)

def unmark_refs(text):
    # ruamel always writes the forced single quotes around the marker, and
    # only mark_refs/convert ever create markers, so this form is unambiguous
    return re.sub(r"'<<REF:([a-z0-9_]+(?:\.[a-z0-9_]+){2})>>'", r"{\1}", text)

def display(v):
    """The text the editor shows for a stored value."""
    s = str(v)
    m = MARK_RX.fullmatch(s)
    return "{" + m.group(1) + "}" if m else s

def dump(data):
    out = io.StringIO(); yaml.dump(data, out); return unmark_refs(out.getvalue())

def convert(old, text):
    """Typed text -> the value to store. Text is stored single-quoted (the
    strict dialect most games read), and {a.b.c} typing becomes a live ref."""
    t = text.strip()
    m = REF_RX.fullmatch(t)
    if m:
        return SingleQuotedScalarString("<<REF:" + m.group(1) + ">>")
    if text == "" and old is None:
        return None
    if isinstance(old, int) and not isinstance(old, bool):
        return int(text)
    if isinstance(old, float):
        return float(text)
    return SingleQuotedScalarString(text)

def blank(v):
    if isinstance(v, dict): return {k: blank(x) for k, x in v.items()}
    if isinstance(v, list): return []
    if isinstance(v, str): return SingleQuotedScalarString("")
    return None if v is None else False if isinstance(v, bool) else 0.0 if isinstance(v, float) else 0

def used(node, found):
    """Every field name in the file, with the values it has."""
    pairs = node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else ()
    for k, v in pairs:
        if isinstance(node, dict): found.setdefault(str(k), []).append(v)
        used(v, found)
    return found

def label_of(value, fields):
    """A short name for the entity list: the id's own name/title field."""
    if isinstance(value, dict):
        for f in fields:
            v = value.get(f)
            if isinstance(v, str) and v.strip() and "\n" not in v:
                return display(v)
    return None

# ── 0.9: the Assets page — the no-code swap over the game's asset manifests ──
PNG_SIG = b"\x89PNG\r\n\x1a\n"
ASSET_KEY_RX = re.compile(r"[a-z0-9_]+")        # pack keys are snake_case

def png_wh(data):
    """(width, height) for real PNG bytes, else None — the same signature +
    IHDR check the game's build runs (a renamed or truncated file refuses)."""
    if len(data) < 24 or not data.startswith(PNG_SIG) or data[12:16] != b"IHDR":
        return None
    w = int.from_bytes(data[16:20], "big")
    h = int.from_bytes(data[20:24], "big")
    return (w, h) if w > 0 and h > 0 else None

def audio_fmt(data):
    """'ogg' or 'wav' for real audio bytes, else None."""
    if data[:4] == b"OggS": return "ogg"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE": return "wav"
    return None

def family_of(key, families):
    """The family a sprite key belongs to (longest prefix wins — the build's
    own classification), or None for a bare static."""
    for fam in sorted(families, key=len, reverse=True):
        if key.startswith(fam + "_"): return fam
    return None

def clip_map(fam_block):
    """A family block's clips (the sub-maps), in file order — 'facing' and
    other scalars are not clips."""
    return {k: v for k, v in fam_block.items() if isinstance(v, dict)}

def frame_keys(fam, clips):
    """The frame keys a family's clips declare, in file order — the flick
    fixture shape numbers its frames bare (flame_1, not flame_flick_1)."""
    out = []
    for clip, meta in clips.items():
        first = int(meta.get("first", 1) or 1)
        n = int(meta.get("frames", 0) or 0)
        out += [f"{fam}_{k}" if clip == "flick" else f"{fam}_{clip}_{k}"
                for k in range(first, first + n)]
    return out

def new_row(fields):
    """A fresh manifest row in the strict dialect (quoted text, bare numbers)
    with no file position — exactly the shape a duplicated entry gets."""
    row = CommentedMap()
    for k, v in fields.items():
        row[k] = v
    row.lc.line = row.lc.col = None
    return row

class Combo(QComboBox):
    def wheelEvent(self, e): e.ignore()  # scrolling the page must not change values

def is_group(v):
    return isinstance(v, dict) and bool(v) and all(isinstance(x, dict) for x in v.values())

def lookup(data, path):
    for k in path: data = data[k]
    return data

class Doc:
    def __init__(self, path):
        self.path, self.error, self.data, self.undo, self.redo = path, "", {}, [], []
        self.ref_notes = []
        try:
            if not path.exists():          # a brand-new file, not written yet
                self.disk = None
                raise StopIteration
            self.disk = path.read_bytes()
            data = yaml.load(mark_refs(self.disk.decode("utf-8-sig")))
            if data is not None and not isinstance(data, dict):
                raise ValueError("The top level must be named entries (key: value).")
            self.data = data if data is not None else {}
        except StopIteration:
            self.clean = ""                # new file: dirty until saved
        except Exception as e:
            self.error = str(e)
        if not self.error and self.disk is not None:
            self.clean = dump(self.data)
            self.ref_notes = ref_note_lines(self.disk.decode("utf-8-sig"))
        self.original = copy.deepcopy(self.data)
    def dirty(self): return not self.error and dump(self.data) != self.clean
    def remember(self):
        self.undo.append(copy.deepcopy(self.data)); self.redo.clear()

class Profile:
    """Per-folder settings, stored OUTSIDE the game folder (a stray file there
    can break a game's repo hygiene). Auto-detects the common layout:
    a settings folder whose parent holds build.py + index.html."""
    def __init__(self, folder):
        self.folder = folder
        self.load_error = ""
        self.tag = hashlib.sha1(str(folder.resolve()).encode()).hexdigest()[:6]
        self.path = PROFILES / f"{folder.name}-{self.tag}.yaml"
        self.game, self.build_cmd, self.build_dir, self.play, self.enums, self.labels = "", "", "", "", {}, {}
        self.detect()
        self.load()
    def detect(self):
        parent = self.folder.parent
        if (parent / "build.py").is_file():
            self.game = parent.name
            self.build_dir = str(parent)
            self.build_cmd = "python build.py"
            if (parent / "index.html").is_file(): self.play = str(parent / "index.html")
    def load(self):
        if not self.path.is_file(): return
        try:
            d = yaml.load(self.path.read_text(encoding="utf-8")) or {}
            for k in ("game", "build_cmd", "build_dir", "play"):
                if d.get(k): setattr(self, k, str(d[k]))
            if isinstance(d.get("enums"), dict): self.enums = d["enums"]
            if isinstance(d.get("labels"), dict): self.labels = d["labels"]
        except Exception as e:
            self.load_error = str(e)      # W10: a damaged profile is reported, not silent
    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        out = io.StringIO(); yaml.dump({"game": self.game, "build_cmd": self.build_cmd,
            "build_dir": self.build_dir, "play": self.play,
            "enums": self.enums or {}, "labels": self.labels or {}}, out)
        self.path.write_text(out.getvalue(), encoding="utf-8")
    def label_fields(self, doc):
        return [str(x) for x in self.labels.get(doc.path.stem, [])] or ["name", "title"]

class Main(QMainWindow):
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
        for label, fn, key in [("Project", self.project, ""), ("Build", self.build, "Ctrl+B"), ("Play", self.play, "Ctrl+P")]:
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

    # ── 0.9: the Assets page — the game's art & sound, no code ───────────
    def doc_by_name(self, name):
        return next((d for d in self.docs if d.path.name == name and not d.error), None)
    def asset_docs(self):
        """(graphics, audio, sprites) — the three files the Assets page reads.
        All three must parse AND carry the game's manifest shape, or the page
        doesn't open (C1/C5: a broken or foreign-shaped manifest is the YAML
        tabs' problem to fix, with the build's error to guide)."""
        g, a, s = (self.doc_by_name("graphics.yaml"), self.doc_by_name("audio.yaml"),
                   self.doc_by_name("sprites.yaml"))
        if not (g and a and s): return None
        shape = (isinstance(g.data.get("sprites"), dict)
                 and isinstance(a.data.get("audio"), dict)
                 and isinstance(s.data.get("families"), dict)
                 and isinstance(s.data.get("models"), dict)
                 and isinstance(s.data.get("statics"), (dict, list)))
        return (g, a, s) if shape else None
    def on_assets(self):
        return self.assets_ok and self.tabs.currentIndex() == len(self.docs)
    def repo_root(self):
        """The game root that holds build.py, assets_src/ and index.html —
        the settings folder's parent (the auto-detected layout)."""
        return self.folder.parent
    def asset_selection(self):
        item = self.names.currentItem()
        data = item.data(0, Qt.UserRole) if item else None
        return (data[1], data[2]) if data and data[0] == "asset" else None
    def assets_only(self, what):
        QMessageBox.information(self, what, f"{what} works on the YAML tabs — the Assets page "
                                            f"edits art through its own buttons.")

    def fill_assets(self, select=None):
        """The Assets tree: the manifest grouped like the game's inventory
        docs — sprite families, party models, statics, then audio by channel."""
        trio = self.asset_docs()
        if not trio: return
        gfx, aud, spr = trio
        if select is None:
            sel = self.asset_selection()
            select = sel[1] if sel else None
        self.fields.clear()
        self.names.blockSignals(True); self.names.clear()
        au, sp = aud.data["audio"], spr.data
        text = self.search.text().lower()
        def leaf(parent, kind, key):
            if text and text not in key.lower(): return None
            item = QTreeWidgetItem(parent, [key])
            item.setData(0, Qt.UserRole, ("asset", kind, key))
            self.paint_asset(item, gfx, aud, key)
            return item
        def group(caption, kind, name=None, expanded=False):
            item = QTreeWidgetItem(self.names.invisibleRootItem(), [caption])
            item.setData(0, Qt.UserRole, ("assetgroup", kind, name))
            item.setExpanded(expanded)
            return item
        fams = sp["families"]
        top = group(f"Sprite families ({len(fams)})", "family")
        for fam, block in fams.items():
            clips = clip_map(block)
            fit = QTreeWidgetItem(top, [f"{fam}  —  " + " ".join(
                f"{c}({clips[c].get('frames')})" for c in clips)])
            fit.setData(0, Qt.UserRole, ("assetgroup", "family", fam))
            for key in frame_keys(fam, clips): leaf(fit, "frame", key)
        models = sp["models"]
        mtop = group(f"Party models ({len(models)})", "models")
        for mid, m in models.items():
            fam = display(m.get("family", ""))
            mit = QTreeWidgetItem(mtop, [f"{mid}  —  {fam}"])
            mit.setData(0, Qt.UserRole, ("assetgroup", "models", mid))
            if fam in fams:
                for key in frame_keys(fam, clip_map(fams[fam])): leaf(mit, "frame", key)
        stats = sp["statics"]
        stop = group(f"Statics ({len(stats)})", "statics")
        for key in stats: leaf(stop, "static", key)
        for ch in ("music", "effects"):
            keys = [k for k, row in au.items() if isinstance(row, dict) and str(row.get("channel")) == ch]
            atop = group(f"Audio · {ch} ({len(keys)})", "audio")
            for key in keys: leaf(atop, "audio", key)
        self.names.blockSignals(False)
        chosen = None
        if select:
            for item in self.names.findItems("*", Qt.MatchWildcard | Qt.MatchRecursive):
                data = item.data(0, Qt.UserRole)
                if data and data[0] == "asset" and data[2] == select:
                    chosen = item; break
        if chosen:
            self.names.setCurrentItem(chosen); self.show_asset()
        else:
            self.show_asset()
        self.title()
    def paint_asset(self, item, gfx, aud, key):
        doc = aud if key in aud.data["audio"] else gfx
        group_name = "audio" if doc is aud else "sprites"
        try: old = doc.original[group_name][key]
        except (KeyError, TypeError):
            return item.setForeground(0, QColor("#2e9e44"))   # a brand-new key
        if doc.data[group_name][key] != old:
            item.setForeground(0, QColor("#d97706"))          # a swapped row

    def show_asset(self):
        """The right panel: a key's file, size, format and preview, with the
        Replace button; a group node explains itself and offers Add new key."""
        trio = self.asset_docs()
        if not trio: return
        gfx, aud, spr = trio
        item = self.names.currentItem()
        data = item.data(0, Qt.UserRole) if item else None
        if data is None: return
        self.fields.clear()
        def row(label, value=""):
            r = QTreeWidgetItem(self.fields, [label, str(value)])
            return r
        def button(caption, fn):
            r = QTreeWidgetItem(self.fields, [""])
            b = QPushButton(caption); b.clicked.connect(fn)
            self.fields.setItemWidget(r, 1, b)
        if data[0] == "assetgroup":
            kind, name = data[1], data[2]
            if kind == "family":
                if name is None:
                    row("The animation families", f"{len(spr.data['families'])} families — pick a frame to replace its art.")
                else:
                    block = spr.data["families"][name]
                    clips = clip_map(block)
                    row("Family", name)
                    row("Facing", display(block.get("facing", "west")) if "facing" in block else "west")
                    row("Clips", ", ".join(f"{c} ×{clips[c].get('frames')} @{clips[c].get('fps')}fps"
                                             for c in clips))
                button("Add new key…  (a new frame for a clip)", lambda: self.add_asset_key("frame", name))
            elif kind == "models":
                row("The party models", "the nine runtime ids, each bound to its pack family in sprites.yaml")
                for mid, m in spr.data["models"].items():
                    row(" " + mid, "→ " + display(m.get("family", "")))
                row("", "A new model binding is a sprites.yaml edit — duplicate one there.")
            elif kind == "statics":
                row("The statics", f"{len(spr.data['statics'])} single-image keys — the closed catalog")
                button("Add new key…  (a new static)", lambda: self.add_asset_key("static"))
            else:
                au = aud.data["audio"]
                for ch in ("music", "effects"):
                    row(f"{ch} channel", f"{sum(1 for r in au.values() if isinstance(r, dict) and str(r.get('channel')) == ch)} cues")
                button("Add new key…  (a new cue)", lambda: self.add_asset_key("audio"))
            self.fields.expandAll()
            return
        kind, key = data[1], data[2]
        doc, group_name = (aud, "audio") if kind == "audio" else (gfx, "sprites")
        entry = doc.data[group_name].get(key)
        if entry is None:
            return row("Missing", f"{key} has no manifest row — the build will refuse.")
        if not isinstance(entry, dict):
            return row("Unreadable", f"{key}'s manifest row is not a mapping — the build will refuse it.")
        head = QTreeWidgetItem(self.fields, ["ID"])
        ident = QLineEdit(key); ident.setReadOnly(True)
        self.fields.setItemWidget(head, 1, ident)
        row("File", display(entry.get("file", "")))
        raw_size = entry.get("size", 0)
        size = raw_size if isinstance(raw_size, int) and not isinstance(raw_size, bool) else 0
        src = self.repo_root() / str(entry.get("file", ""))
        disk = src.stat().st_size if src.is_file() else None
        note = f"  —  the file on disk is {disk:,}" if disk is not None and disk != size else ""
        row("Size", f"{size:,} bytes{note}")
        if kind == "audio":
            row("Format · channel", f"{display(entry.get('format', ''))} · {display(entry.get('channel', ''))}")
        else:
            row("Format", display(entry.get("format", "")))
        if src.is_file():
            data_bytes = src.read_bytes()
            if kind != "audio":
                wh = png_wh(data_bytes)
                if wh:
                    pm = QPixmap(str(src))
                    if not pm.isNull():
                        r = QTreeWidgetItem(self.fields, ["Preview"])
                        lab = QLabel()
                        lab.setPixmap(pm.scaled(220, 220, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                        self.fields.setItemWidget(r, 1, lab)
                        row("Dimensions", f"{wh[0]} × {wh[1]} px")
                else:
                    row("Preview", "the file does not decode as a PNG — the build will refuse it")
        else:
            row("File status", "missing — the build will refuse this key")
        button("Replace file…", self.replace_file)
        self.fields.expandAll()
    def open(self):
        if not self.discard_ok(): return
        path = QFileDialog.getExistingDirectory(self, "Choose your YAML folder",
                                                str(self.folder) if self.folder else "")
        if path: self.load(Path(path))
    def reload(self):
        self.commit()                      # 0.9.1 (D2): never drop a typed-but-uncommitted edit
        if self.folder and self.discard_ok(): self.load(self.folder)
    def files(self):
        return sorted(p for p in self.folder.iterdir() if p.suffix.lower() in (".yaml", ".yml") and p.stem.lower() != "schema")
    def load(self, folder):
        if not folder.is_dir():             # 0.9.1 (C3): a missing folder is a message, not a crash
            QMessageBox.warning(self, "Open folder", f"{folder} does not exist or is not a folder.")
            LOG.warning("open", file=str(folder), detail="folder not found; nothing loaded")
            return
        self.folder = folder; self.docs = [Doc(p) for p in self.files()]
        self.sweep_tmp()
        self.profile = Profile(folder)
        if self.profile.load_error:         # 0.9.1 (W10): a damaged profile is no longer silent
            self.statusBar().showMessage("The saved Project settings could not be read — defaults are in use (Debug, F12, has the details).", 10000)
            LOG.warning("profile", file=self.profile.path.name, detail=self.profile.load_error)
        for d in self.docs:
            if d.error:
                LOG.warning("load", file=d.path.name, detail=d.error.replace("\n", " ")[:300])
            for ln, ref in d.ref_notes:     # 0.9.1: warn about unmarked bare-ref shapes — change nothing
                LOG.warning("ref", file=d.path.name,
                            detail=f"line {ln}: {{{ref}}} is not the marked 3-part key shape — left exactly as-is")
        if any(d.ref_notes for d in self.docs):
            self.statusBar().showMessage("A bare {dotted.ref} shape the editor does not mark was left untouched — see Debug (F12).", 10000)
        self.assets_ok = False; self.last_asset_doc = None
        self.tabs.blockSignals(True)
        while self.tabs.count(): self.tabs.removeTab(0)
        for d in self.docs: self.tabs.addTab(d.path.stem.replace("_", " ").title() + (" (error)" if d.error else ""))
        # 0.9: the Assets page rides on the game's three asset files — the
        # two manifests + the catalog — and needs the game root beside them
        if self.asset_docs() and (folder.parent / "build.py").is_file():
            self.assets_ok = True
            self.tabs.addTab("Assets")
        elif (folder.parent / "build.py").is_file() and \
             {d.path.name for d in self.docs if not d.error} >= {"graphics.yaml", "audio.yaml", "sprites.yaml"}:
            self.statusBar().showMessage("The Assets page is off: graphics/audio/sprites are present but not the game's manifest shape.", 10000)
            LOG.warning("assets", detail="Assets page disabled — the manifest shape check failed")
        self.tabs.blockSignals(False); self.fill_list()
        try:
            HOME.mkdir(exist_ok=True); CONFIG.write_text(str(folder.resolve()), encoding="utf-8")
        except OSError:
            pass

    def sweep_tmp(self):
        """0.9.1 (W1): remove our own stale <name>.tmp from a save that died
        mid-write — only when the same-named .yaml/.yml sits beside it."""
        for p in self.folder.glob("*.tmp"):
            if p.with_suffix(".yaml").exists() or p.with_suffix(".yml").exists():
                try:
                    p.unlink(); LOG.info("save", file=p.name, detail="stale .tmp removed on load")
                except OSError:
                    pass

    def fill_list(self, *_, select=None):
        if self.on_assets(): return self.fill_assets(select=select)
        select = select if select is not None else self.key()
        d = self.doc(); self.fields.clear()
        self.names.blockSignals(True); self.names.clear()
        chosen, text = None, self.search.text().lower()
        def node(parent, path, caption):
            item = QTreeWidgetItem(parent, [caption]); item.setData(0, Qt.UserRole, list(path))
            self.paint(item, d, path); return item
        if d and d.error:
            self.fields.addTopLevelItem(QTreeWidgetItem(["File not loaded (left unchanged)", d.error.replace("\n", " ")]))
        elif d:
            fields = self.profile.label_fields(d)
            for k, v in d.data.items():
                children = list(v.items()) if is_group(v) else []
                found = [(c, x) for c, x in children if text in f"{k} {c} {label_of(x, fields) if isinstance(x, dict) else x} {x}".lower()]
                if (not found) if children else (text not in f"{k} {v}".lower()): continue
                top = node(self.names.invisibleRootItem(), (k,), str(k))
                for item, path in [(top, (k,))] + [
                        (node(top, (k, c), f"{c}  \u2014  {lab}" if (lab := label_of(x, fields)) else str(c)), (k, c))
                        for c, x in found]:
                    if path == select: chosen = item
                top.setExpanded(True)
        self.names.blockSignals(False)
        if chosen: self.names.setCurrentItem(chosen); self.show_entity()
        self.title()
    def paint(self, item, d, path):
        try: old = lookup(d.original, path)
        except (KeyError, TypeError): return item.setForeground(0, QColor("#2e9e44"))
        changed = lookup(d.data, path) != old
        item.setData(0, Qt.ForegroundRole, QColor("#d97706") if changed else None)

    def show_entity(self, *_):
        self.fields.clear(); self.refs = []
        if self.on_assets(): return self.show_asset()
        d, path = self.doc(), self.key()
        if d is None or path is None: return
        self.known = used(d.data, {})
        value = lookup(d.data, path)
        head = QTreeWidgetItem(self.fields, ["ID"])
        ident = QLineEdit(str(path[-1])); ident.setReadOnly(True)
        self.fields.setItemWidget(head, 1, ident)
        if is_group(value) and len(path) == 1:
            QTreeWidgetItem(self.fields, ["", "Group: pick an entry under it on the left."])
        elif isinstance(value, (dict, list)): self.branch(self.fields.invisibleRootItem(), value)
        else: self.field(self.fields.invisibleRootItem(), lookup(d.data, path[:-1]), path[-1])
        self.fields.expandAll()
        for i, (box, name) in enumerate(self.refs):
            if self.goto and box is self.goto[0] and name == self.goto[1]:
                for row in self.fields.findItems("*", Qt.MatchWildcard | Qt.MatchRecursive):
                    if row.data(0, Qt.UserRole) == i:
                        self.fields.setCurrentItem(row); self.fields.scrollToItem(row)
                        w = self.fields.itemWidget(row, 1)
                        if w: w.setFocus()
                self.goto = None
    def branch(self, parent, box):
        for k in (box.keys() if isinstance(box, dict) else range(len(box))):
            self.field(parent, box, k)
    def field(self, parent, box, k):
        value = box[k]; row = QTreeWidgetItem(parent, [str(k)])
        row.setData(0, Qt.UserRole, len(self.refs)); self.refs.append((box, k))
        if isinstance(value, (dict, list)): return self.branch(row, value)
        flag = type(value).__name__ == "ScalarBoolean"
        if isinstance(value, bool) or flag:
            w = QCheckBox(); w.setChecked(bool(value))
            w.toggled.connect(lambda on: self.change(box, k, on))
        elif isinstance(value, str) and "\n" in str(value):
            w = QPlainTextEdit(display(value)); w.setFixedHeight(80)
            w.textChanged.connect(lambda: self.change(box, k, SingleQuotedScalarString(w.toPlainText())))
        else:
            shown = "" if value is None else display(value)
            choices = sorted({display(x) for x in self.known.get(str(k), []) if isinstance(x, str) and str(x) and "\n" not in str(x)})
            choices += [x for x in self.profile.enums.get(str(k), []) if x not in choices]
            if isinstance(value, str) and len(choices) > 1:
                combo = Combo(); combo.setEditable(True); combo.setInsertPolicy(QComboBox.NoInsert)
                combo.addItems(choices); combo.setCurrentText(shown)
                w, holder = combo.lineEdit(), combo
                combo.textActivated.connect(lambda _: done())
            else:
                w = holder = QLineEdit(shown)
            def done(w=w):
                if w.text() == ("" if box[k] is None else display(box[k])): return
                try:
                    self.change(box, k, convert(box[k], w.text()))
                except ValueError:
                    w.setText(display(box[k])); self.statusBar().showMessage(f"{k} needs a number", 5000)
                    return
                t = w.text().strip()          # 0.9.1: a typed ref that is not live is said, not silent
                if REF_RX.fullmatch(t) is None and LOOSE_REF_RX.fullmatch(t):
                    self.statusBar().showMessage(f"Stored as text — only 3-part {{a.b.c}} refs are live.", 6000)
                    LOG.info("ref", detail=f"typed {t} stored as text — not a live-ref shape")
            w.editingFinished.connect(done)
            w = holder
        self.fields.setItemWidget(row, 1, w)
    def change(self, box, k, value):
        d = self.doc()
        d.remember(); box[k] = value
        self.repaint_names(); self.title()

    def selected(self):
        row = self.fields.currentItem()
        index = row.data(0, Qt.UserRole) if row else None
        return None if index is None else self.refs[index]
    def repaint_names(self):
        item = self.names.currentItem()
        while item:
            self.paint(item, self.doc(), tuple(item.data(0, Qt.UserRole))); item = item.parent()
    def refresh(self):
        self.repaint_names()
        QTimer.singleShot(0, self.show_entity); self.title()
    def add_field(self):
        self.commit()
        if self.on_assets(): return self.assets_only("Add field")
        if self.key() is None or (self.key() == self.group()):
            return QMessageBox.information(self, "Add field", "Pick an entry on the left first.")
        target = lookup(self.doc().data, self.key())
        if self.selected():
            box, k = self.selected()
            target = box[k] if isinstance(box[k], (dict, list)) else box
        if not isinstance(target, (dict, list)):
            return QMessageBox.information(self, "Add field", "This entry is a single value, so it can't hold fields.")
        types = {"Text": "", "Whole number": 0, "Decimal": 0.0, "True/False": False, "Group": {}, "List": []}
        name, sample = None, None
        if isinstance(target, dict):
            known = used(self.doc().data, {})
            options = sorted(n for n in known if n not in target)
            name, ok = QInputDialog.getItem(self, "Add field", "Pick a field or type a new name:", options, 0, True)
            name = name.strip()
            if not ok or not name: return
            if name in target: return QMessageBox.warning(self, "Add field", "That field already exists.")
            if name in known: sample = known[name][0]
        if sample is None:
            kind, ok = QInputDialog.getItem(self, "Add field", "Type:", list(types), 0, False)
            if not ok: return
            sample = types[kind]
        self.doc().remember()
        if name is None: target.append(blank(sample)); name = len(target) - 1
        else: target[name] = blank(sample)
        self.goto = (target, name)
        self.refresh()
    def delete_field(self):
        self.commit()                      # 0.9.1 (D2)
        if self.on_assets(): return self.assets_only("Delete field")
        ref = self.selected()
        if not ref: return
        box, k = ref
        if QMessageBox.question(self, "Delete field", f"Delete {k}?") != QMessageBox.Yes: return
        self.doc().remember(); del box[k]; self.refresh()

    def commit(self):
        w = QApplication.focusWidget()
        if isinstance(w, QLineEdit): w.editingFinished.emit()
    def group(self):
        """Path of the group that new entries go into."""
        path, d = self.key(), self.doc()
        return path[:1] if path and is_group(d.data[path[0]]) else ()
    def insert(self, group, value, suggest=None):
        d = self.doc(); box = lookup(d.data, group)
        name, ok = QInputDialog.getText(self, "Entity ID", "New permanent ID:", text=suggest or "new_id")
        name = name.strip()
        if not ok: return
        if not name or name in box: return QMessageBox.warning(self, "Not added", "The ID is empty or already used.")
        d.remember()
        if isinstance(value, dict):
            try: value.lc.line = value.lc.col = None   # a copied entry has no file position yet
            except AttributeError: pass
        box[name] = value
        self.search.clear(); self.fill_list(select=group + (name,))
    def add(self):
        self.commit()
        if self.on_assets(): return self.add_asset_key()
        d = self.doc()
        if not d or d.error: return
        group = self.group()
        self.insert(group, blank(next(iter(d.data[group[0]].values()))) if group else {"name": ""})
    def duplicate(self):
        self.commit()
        if self.on_assets(): return self.assets_only("Duplicate")
        if self.key():
            suggest = self.key()[-1] + "_copy"; n = 2
            box = lookup(self.doc().data, self.key()[:-1])
            while suggest in box: suggest = self.key()[-1] + "_copy" + str(n); n += 1
            self.insert(self.key()[:-1], copy.deepcopy(lookup(self.doc().data, self.key())), suggest)
    def delete(self):
        self.commit()                      # 0.9.1 (D2)
        if self.on_assets(): return self.assets_only("Delete")
        path = self.key()
        if not path or QMessageBox.question(self, "Delete", f"Delete {path[-1]} and everything in it? Other entries that use this ID are not updated.") != QMessageBox.Yes: return
        d = self.doc(); d.remember(); del lookup(d.data, path[:-1])[path[-1]]; self.fill_list()
    def undo(self):
        self.commit()                      # 0.9.1 (D2): flush a pending edit first
        if self.on_assets():
            trio = self.asset_docs()
            d = self.last_asset_doc
            if (d is None or not d.undo) and trio:
                d = next((x for x in trio if x.undo), None)
            if d and d.undo:
                d.redo.append(copy.deepcopy(d.data)); d.data = d.undo.pop()
                self.fill_assets()
            return
        d = self.doc()
        if d and d.undo:
            d.redo.append(copy.deepcopy(d.data)); d.data = d.undo.pop(); self.fill_list()

    def redo(self):
        self.commit()                      # 0.9.1 (D2)
        if self.on_assets():
            trio = self.asset_docs()
            d = self.last_asset_doc
            if (d is None or not d.redo) and trio:
                d = next((x for x in trio if x.redo), None)
            if d and d.redo:
                d.undo.append(copy.deepcopy(d.data)); d.data = d.redo.pop()
                self.fill_assets()
            return
        d = self.doc()
        if d and d.redo:
            d.undo.append(copy.deepcopy(d.data)); d.data = d.redo.pop(); self.fill_list()

    # ── 0.9: Replace file… / Add new key… — the no-code art & sound swap ───
    def asset_dest(self, kind, key, fmt, spr):
        """Where a swap lands: assets_src/ under the key's own path (the
        owner's tools/ library files are never overwritten — a key that
        pointed at a tools/ source is repointed at its own assets_src copy)."""
        if kind == "audio":
            return f"assets_src/audio/{key}.{fmt}"
        fam = family_of(key, spr.data["families"])
        return f"assets_src/sprites/{fam or 'statics'}/{key}.{fmt}"

    def replace_file(self):
        self.commit()
        if not self.on_assets():
            return QMessageBox.information(self, "Replace file",
                "That one lives on the Assets tab — the art & sound page.")
        sel = self.asset_selection()
        if not sel:
            return QMessageBox.information(self, "Replace file", "Pick a key on the left first.")
        trio = self.asset_docs()
        if not trio: return
        gfx, aud, spr = trio
        kind, key = sel
        doc, group_name = (aud, "audio") if kind == "audio" else (gfx, "sprites")
        entry = doc.data[group_name].get(key)
        if entry is None:
            return QMessageBox.warning(self, "Replace file", f"{key} has no manifest row.")
        if not isinstance(entry, dict):
            return QMessageBox.warning(self, "Replace file", f"{key}'s manifest row is not a mapping.")
        fmt = display(entry.get("format", ""))
        root = self.repo_root()
        cur = root / str(entry.get("file", ""))
        flt = ("PNG image (*.png)" if group_name == "sprites"
               else f"{'OGG' if fmt == 'ogg' else 'WAV'} audio (*.{fmt})")
        start = str(cur.parent) if cur.is_file() else str(root)
        path, _ = QFileDialog.getOpenFileName(self, f"Replace {key} — pick the new {fmt.upper()}", start, flt)
        if not path: return
        data = self.read_picked(path, "Not replaced")
        if data is None: return
        if group_name == "sprites":
            wh = png_wh(data)
            if wh is None:
                return QMessageBox.warning(self, "Not replaced",
                    "That file's bytes are not a readable PNG — nothing was changed.")
        else:
            if audio_fmt(data) != fmt:
                return QMessageBox.warning(self, "Not replaced",
                    f"That file's bytes are not a readable .{fmt} — nothing was changed.")
            wh = None
        dest_rel = self.asset_dest(kind, key, fmt, spr)
        dest = root / dest_rel
        if Path(path).resolve() == dest.resolve():   # 0.9.1 (C4): the same-file pick is a no-op, not a crash
            return QMessageBox.information(self, "Replace file",
                f"That is already the file behind {key} — nothing to change.")
        raw_old = entry.get("size", 0)
        old = raw_old if isinstance(raw_old, int) and not isinstance(raw_old, bool) else 0
        new = len(data)
        size_note = f"  ·  {wh[0]}×{wh[1]} px" if wh else ""
        warn = ("\n\nHeads-up: that is a big file for the pack — the game embeds "
                "it as base64." if new > 4 * old or new > 262144 else "")
        if QMessageBox.question(self, "Replace file",
                f"Replace the {fmt.upper()} behind {key}?\n\n"
                f"Now:  {display(entry.get('file', ''))}  ({old:,} bytes)\n"
                f"New:  {dest_rel}  ({new:,} bytes{size_note}){warn}\n\n"
                f"The key never changes — Save all (Ctrl+S), then Build (Ctrl+B)."
                ) != QMessageBox.Yes:
            return
        if self.copy_asset(path, dest) is False: return
        doc.remember(); self.last_asset_doc = doc
        entry["file"] = SingleQuotedScalarString(dest_rel)
        entry["size"] = new
        self.fill_assets(select=key); self.title()
        self.statusBar().showMessage(f"Replaced {key} — Save all (Ctrl+S), then Build (Ctrl+B).", 8000)
        LOG.info("replace", file=key, detail=f"{new:,} bytes -> {dest_rel}")

    def read_picked(self, path, what):
        """0.9.1 (C4): reading the picked file can fail (locked, vanished) —
        a clear refusal instead of an unhandled exception."""
        try:
            return Path(path).read_bytes()
        except OSError as e:
            QMessageBox.warning(self, what, f"The picked file could not be read: {e}")
            LOG.error("read", file=Path(path).name, detail=str(e))
            return None

    def copy_asset(self, src, dest):
        """0.9.1 (C4): the copy behind Replace/Add. Returns True on success,
        None when the pick is already the destination (nothing to copy),
        False on a filesystem error (refused, nothing changed, logged)."""
        dest = Path(dest)
        if Path(src).resolve() == dest.resolve():
            return None
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
        except (OSError, shutil.SameFileError) as e:
            QMessageBox.warning(self, "Not saved",
                f"The file could not be copied: {e}\nNothing was changed.")
            LOG.error("copy", file=dest.name, detail=str(e))
            return False
        return True

    def ok_new_key(self, name, doc, group_name, spr=None):
        """The build's own name rules, checked before anything is written:
        snake_case, no collision, and a static may not look like a family
        frame (the catalog classifies by prefix — a static named bat_x would
        ride the wrong bucket)."""
        if not ASSET_KEY_RX.fullmatch(name):
            QMessageBox.warning(self, "Not added", "Keys are lowercase snake_case (a-z, 0-9, _).")
            return False
        if name in doc.data[group_name]:
            QMessageBox.warning(self, "Not added", f"{name} already exists.")
            return False
        if spr is not None:
            fam = family_of(name, spr.data["families"])
            if fam is not None:
                QMessageBox.warning(self, "Not added",
                    f"{name} looks like a frame of the {fam} family ({fam}_…) — statics use bare names.")
                return False
        return True

    def add_asset_key(self, kind=None, fam=None):
        self.commit()
        if not self.on_assets():
            return QMessageBox.information(self, "Add new key",
                "That one lives on the Assets tab — the art & sound page.")
        trio = self.asset_docs()
        if not trio: return
        gfx, aud, spr = trio
        root = self.repo_root()
        added = None
        if kind is None:
            kinds = ["Sprite — a new frame for a family's clip",
                     "Sprite — a new static",
                     "Audio — a new cue"]
            pick, ok = QInputDialog.getItem(self, "Add new key", "What kind of asset?", kinds, 0, False)
            if not ok: return
            kind = ("frame" if pick == kinds[0] else "static" if pick == kinds[1] else "audio")
        if kind == "frame":
            fams = list(spr.data["families"])
            if fam is None or fam not in fams:
                fam, ok = QInputDialog.getItem(self, "Add new key", "Family:", fams, 0, False)
                if not ok: return
            clips = clip_map(spr.data["families"][fam])
            clip, ok = QInputDialog.getItem(self, "Add new key", f"Which of {fam}'s clips gets the new last frame?",
                                            list(clips), 0, False)
            if not ok: return
            meta = clips[clip]
            first = int(meta.get("first", 1) or 1)
            have = int(meta.get("frames", 0) or 0)
            nxt = first + have
            key = f"{fam}_{nxt}" if clip == "flick" else f"{fam}_{clip}_{nxt}"
            if key in gfx.data["sprites"]:    # 0.9.1 (D1): never silently overwrite a row
                return QMessageBox.warning(self, "Not added",
                    f"{key} already exists in graphics.yaml — the clip's first/frames no longer "
                    f"match its rows. Nothing was added; fix the clip's numbers on the Sprites tab first.")
            path, _ = QFileDialog.getOpenFileName(self, f"Add {key} — pick the PNG", str(root), "PNG image (*.png)")
            if not path: return
            data = self.read_picked(path, "Not added")
            if data is None: return
            wh = png_wh(data)
            if wh is None:
                return QMessageBox.warning(self, "Not added",
                    "That file's bytes are not a readable PNG — nothing was added.")
            dest_rel = f"assets_src/sprites/{fam}/{key}.png"
            if QMessageBox.question(self, "Add new key",
                    f"Add {key} as the last {clip} frame of {fam}?\n\n"
                    f"File:  {dest_rel}  ({len(data):,} bytes  ·  {wh[0]}×{wh[1]} px)\n"
                    f"sprites.yaml: {fam} {clip} frames {have} → {have + 1}\n\n"
                    f"Save all (Ctrl+S), then Build (Ctrl+B)."
                    ) != QMessageBox.Yes: return
            if self.copy_asset(path, root / dest_rel) is False: return
            gfx.remember(); spr.remember(); self.last_asset_doc = gfx
            gfx.data["sprites"][key] = new_row({"file": SingleQuotedScalarString(dest_rel),
                                                "size": len(data), "format": SingleQuotedScalarString("png")})
            meta["frames"] = have + 1
            added = key
        elif kind == "static":
            name, ok = QInputDialog.getText(self, "Add new key", "The new static's key (snake_case):", text="new_static")
            name = name.strip()
            if not ok or not self.ok_new_key(name, gfx, "sprites", spr): return
            path, _ = QFileDialog.getOpenFileName(self, f"Add {name} — pick the PNG", str(root), "PNG image (*.png)")
            if not path: return
            data = self.read_picked(path, "Not added")
            if data is None: return
            wh = png_wh(data)
            if wh is None:
                return QMessageBox.warning(self, "Not added",
                    "That file's bytes are not a readable PNG — nothing was added.")
            dest_rel = f"assets_src/sprites/statics/{name}.png"
            if QMessageBox.question(self, "Add new key",
                    f"Add the static {name}?\n\n"
                    f"File:  {dest_rel}  ({len(data):,} bytes  ·  {wh[0]}×{wh[1]} px)\n"
                    f"graphics.yaml gains the key; sprites.yaml declares the static.\n\n"
                    f"Save all (Ctrl+S), then Build (Ctrl+B)."
                    ) != QMessageBox.Yes: return
            if self.copy_asset(path, root / dest_rel) is False: return
            gfx.remember(); spr.remember(); self.last_asset_doc = gfx
            gfx.data["sprites"][name] = new_row({"file": SingleQuotedScalarString(dest_rel),
                                                 "size": len(data), "format": SingleQuotedScalarString("png")})
            spr.data["statics"][name] = True
            added = name
        else:
            name, ok = QInputDialog.getText(self, "Add new key", "The new cue's key (snake_case):", text="new_cue")
            name = name.strip()
            if not ok or not self.ok_new_key(name, aud, "audio"): return
            channel, ok = QInputDialog.getItem(self, "Add new key", "Channel:", ["effects", "music"], 0, False)
            if not ok: return
            path, _ = QFileDialog.getOpenFileName(self, f"Add {name} — pick the audio", str(root),
                                                  "Audio (*.ogg *.wav)")
            if not path: return
            data = self.read_picked(path, "Not added")
            if data is None: return
            fmt = audio_fmt(data)
            if fmt is None:
                return QMessageBox.warning(self, "Not added",
                    "That file's bytes are not a readable OGG or WAV — nothing was added.")
            dest_rel = f"assets_src/audio/{name}.{fmt}"
            if QMessageBox.question(self, "Add new key",
                    f"Add the cue {name} on the {channel} channel?\n\n"
                    f"File:  {dest_rel}  ({len(data):,} bytes  ·  {fmt})\n\n"
                    f"Save all (Ctrl+S), then Build (Ctrl+B). The game plays a cue\n"
                    f"only where its code asks for it by key — a new die_<chassis>\n"
                    f"cue, for example, needs the matching mobs.yaml chassis."
                    ) != QMessageBox.Yes: return
            if self.copy_asset(path, root / dest_rel) is False: return
            aud.remember(); self.last_asset_doc = aud
            aud.data["audio"][name] = new_row({"file": SingleQuotedScalarString(dest_rel),
                                               "size": len(data),
                                               "format": SingleQuotedScalarString(fmt),
                                               "channel": SingleQuotedScalarString(channel)})
            added = name
        self.fill_assets(select=added)
        self.title()
        self.statusBar().showMessage("Added — Save all (Ctrl+S), then Build (Ctrl+B).", 8000)

    # ── copy & paste: entities and fields, with the ID always renamed ──────
    def text_focus(self):
        """A widget that handles its own copy/paste of selected text."""
        w = QApplication.focusWidget()
        return isinstance(w, (QLineEdit, QTextEdit, QPlainTextEdit, QComboBox))

    def copy(self):
        if self.text_focus(): return                    # let the text edit copy text
        self.commit()
        if self.on_assets(): return self.assets_only("Copy")
        ref, path = self.selected(), self.key()
        if ref:
            box, k = ref
            self.clip = ("field", str(k), copy.deepcopy(box[k]))
        elif path is not None:
            self.clip = ("entity", str(path[-1]), copy.deepcopy(lookup(self.doc().data, path)))
        else:
            return QMessageBox.information(self, "Copy", "Select an entry or a field to copy.")
        name, value = self.clip[1], self.clip[2]
        try: QApplication.clipboard().setText(dump({name: value}))
        except Exception: pass                          # the internal copy still works
        self.statusBar().showMessage(f"Copied {name} — also on the clipboard as YAML text.", 3000)

    def paste(self):
        if self.text_focus(): return                    # let the text edit paste text
        self.commit()
        if self.on_assets(): return self.assets_only("Paste")
        d = self.doc()
        if not d or d.error: return
        if not self.clip:
            return QMessageBox.information(self, "Paste", "Nothing has been copied yet.")
        kind, name, value = self.clip
        if kind == "entity":
            group = self.group()
            box = lookup(d.data, group)
            suggest = name + "_copy"; n = 2
            while suggest in box: suggest = f"{name}_copy{n}"; n += 1
            return self.insert(group, copy.deepcopy(value), suggest)
        target = lookup(d.data, self.key()) if self.key() is not None else None
        if self.selected():
            box, k = self.selected()
            target = box[k] if isinstance(box[k], (dict, list)) else box
        if not isinstance(target, (dict, list)):
            return QMessageBox.information(self, "Paste", "Pick an entry to paste into.")
        val = copy.deepcopy(value)
        d.remember()
        if isinstance(target, list):
            target.append(val); self.goto = (target, len(target) - 1)
        else:
            fname = name
            if fname in target:
                fname, ok = QInputDialog.getText(self, "Paste field",
                    f"{name} already exists here. Field name:", text=fname + "_copy")
                fname = fname.strip()
                if not ok or not fname or fname in target:
                    d.undo.pop(); return
            target[fname] = val; self.goto = (target, fname)
        self.refresh()

    # ── new files and Save As copies ───────────────────────────────────────
    def fresh_name(self, title, label, suggest):
        name, ok = QInputDialog.getText(self, title, label, text=suggest)
        name = name.strip().replace("\\", "/").split("/")[-1]
        if not ok or not name: return None
        if name.lower()[-5:] not in (".yaml", ".yml"): name += ".yaml"
        if (self.folder / name).exists():
            QMessageBox.warning(self, "Not created", f"{name} already exists in this folder.")
            return None
        return name

    def new_file(self):
        if not self.folder:
            return QMessageBox.information(self, "New file", "Open a folder first.")
        name = self.fresh_name("New file", "File name:", "new_data.yaml")
        if not name: return
        self.docs.append(Doc(self.folder / name))
        idx = len(self.docs) - 1
        if self.assets_ok: self.tabs.insertTab(idx, self.docs[-1].path.stem.replace("_", " ").title())
        else: self.tabs.addTab(self.docs[-1].path.stem.replace("_", " ").title())
        self.tabs.setCurrentIndex(idx)
        self.search.clear()
        self.statusBar().showMessage(f"{name} created — add entities, then Save.", 5000)

    def save_as(self):
        self.commit()
        d = self.doc()
        if not d or d.error: return
        name = self.fresh_name("Save a copy", "New file name:", d.path.stem + "_copy.yaml")
        if not name: return
        text = dump(d.data)
        (self.folder / name).write_text(text, encoding="utf-8", newline="\n")
        self.docs.append(Doc(self.folder / name))
        idx = len(self.docs) - 1
        if self.assets_ok: self.tabs.insertTab(idx, self.docs[-1].path.stem.replace("_", " ").title())
        else: self.tabs.addTab(self.docs[-1].path.stem.replace("_", " ").title())
        self.tabs.setCurrentIndex(idx)
        self.statusBar().showMessage(f"Copy saved as {name} (the original is unchanged).", 6000)

    # ── project / build / play: the no-code loop ───────────────────────────
    def pick_dir(self, w, title):
        """Folder picker that fills a path field, opening where it points."""
        start = w.text().strip() or (str(self.folder.parent) if self.folder else "")
        p = QFileDialog.getExistingDirectory(self, title, start)
        if p: w.setText(p)

    def pick_file(self, w, title):
        """File picker that fills a path field, opening where it points."""
        start = w.text().strip() or (str(self.folder.parent) if self.folder else "")
        p, _ = QFileDialog.getOpenFileName(self, title, start, "Game file (*.html *.htm);;All files (*)")
        if p: w.setText(p)

    def project_ui(self):
        """Build the Project dialog; returns (dialog, widgets) for project()."""
        p = self.profile
        dlg = QDialog(self); dlg.setWindowTitle("Project")
        form = QFormLayout(dlg)
        widgets = {"game": QLineEdit(p.game), "cmd": QLineEdit(p.build_cmd),
                   "wdir": QLineEdit(p.build_dir), "play": QLineEdit(p.play)}
        def with_browse(key, fn, title):
            b = QPushButton("Browse…"); b.clicked.connect(lambda: fn(widgets[key], title))
            box = QWidget(); lay = QHBoxLayout(box)
            lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(4)
            lay.addWidget(widgets[key], 1); lay.addWidget(b)
            widgets["browse_" + key] = b
            return box
        enums = QPlainTextEdit(", ".join(f"{k}: {', '.join(v)}" for k, v in p.enums.items()))
        enums.setPlaceholderText("one per line:  facing: west, east")
        widgets["enums"] = enums
        rows = [("Game name", widgets["game"]), ("Build command", widgets["cmd"]),
                ("Build folder", with_browse("wdir", self.pick_dir, "Choose the build folder")),
                ("Play file", with_browse("play", self.pick_file, "Choose the game file")),
                ("Drop-down lists", enums)]
        for label, w in rows: form.addRow(label, w)
        hint = QLabel("Changes are stored outside the game folder, so the game's repo checks stay green.")
        hint.setWordWrap(True); form.addRow(hint)
        btns = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Close); form.addRow(btns)
        btns.accepted.connect(dlg.accept)
        return dlg, widgets

    def project(self):
        if getattr(self, "profile", None) is None:   # 0.9.1: no folder open is a message, not a crash
            return QMessageBox.information(self, "Project",
                "Open a folder first — Project settings are per folder.")
        dlg, w = self.project_ui()
        if dlg.exec() != QDialog.Accepted: return
        p = self.profile
        p.game, p.build_cmd, p.build_dir, p.play = (w["game"].text().strip(), w["cmd"].text().strip(),
            w["wdir"].text().strip(), w["play"].text().strip())
        p.enums = {}
        for line in w["enums"].toPlainText().splitlines():
            if ":" in line:
                k, _, rest = line.partition(":")
                vals = [x.strip() for x in rest.split(",") if x.strip()]
                if k.strip() and vals: p.enums[k.strip()] = vals
        p.save(); self.title()
        self.statusBar().showMessage(f"Project saved for {p.game or self.folder.name}.", 5000)

    def build(self):
        self.commit()
        p = getattr(self, "profile", None)
        if not p or not p.build_cmd or not p.build_dir:
            return QMessageBox.information(self, "Build", "No build command is set. Use the Project button.")
        if any(d.dirty() for d in self.docs):
            if QMessageBox.question(self, "Build", "Save the changes first, then build?") != QMessageBox.Yes:
                return
            self.save()
            if any(d.dirty() for d in self.docs):
                return QMessageBox.critical(self, "Build", "The files did not save, so nothing was built.")
        if self.proc is not None:
            return QMessageBox.information(self, "Build", "A build is already running.")
        self.outd.show(); self.out.clear()
        self.out.appendPlainText(f"$ {p.build_cmd}   (in {p.build_dir})\n")
        args = QProcess.splitCommand(p.build_cmd)
        self.proc = QProcess(self)
        self.proc.setWorkingDirectory(p.build_dir)
        self.proc.readyReadStandardOutput.connect(lambda: self.out.appendPlainText(
            bytes(self.proc.readAllStandardOutput()).decode("utf-8", "replace").rstrip("\n")))
        self.proc.readyReadStandardError.connect(lambda: self.out.appendPlainText(
            bytes(self.proc.readAllStandardError()).decode("utf-8", "replace").rstrip("\n")))
        self.proc.finished.connect(self.built)
        self.proc.errorOccurred.connect(self.build_failed_to_start)   # 0.9.1 (C2)
        self.proc.start(args[0], args[1:])
        self.statusBar().showMessage("Building…")
    def build_failed_to_start(self, err):
        """0.9.1 (C2): QProcess could not run the command at all (a bad
        executable or interpreter) — say so, clean up, log; the Build button
        stays usable instead of dying until restart."""
        if self.proc is None: return
        self.proc.deleteLater(); self.proc = None
        note = f"The build command could not start (error {err}). Check the Project build command."
        self.out.appendPlainText(note)
        self.statusBar().showMessage("Build failed to start — see the output panel.", 8000)
        LOG.error("build", detail=note)
    def built(self, code, _status):
        if self.proc is None: return        # 0.9.1 (C2): errorOccurred already handled it
        self.proc.deleteLater(); self.proc = None
        out = self.out.toPlainText()
        if code == 0:
            self.statusBar().showMessage("Build OK — the game is updated. Press Play.", 8000)
        else:
            self.statusBar().showMessage("Build failed — see the output panel.", 8000)
            LOG.error("build", detail=f"exit {code}\n{out[-4000:]}")   # 0.9.1: build failures are logged
            m = re.search(r"([A-Za-z0-9_ .\-\/]+\.ya?ml)[^\n]*?line (\d+)", out)
            if not m:
                m = re.search(r"([A-Za-z0-9_ .\-\/]+\.ya?ml)", out)
            if m:
                self.jump(m.group(1).strip(), int(m.group(2)) if m.lastindex == 2 else None)
    def jump(self, filename, line):
        """Switch to the erroring file's tab and, when the build names a line,
        select the entity that line belongs to (entries keep their own start
        lines from the parser). 0.9: a manifest failure names a KEY, not a
        line — land on that key in the Assets page instead."""
        name = Path(filename).name
        if (getattr(self, "assets_ok", False) and name in ("graphics.yaml", "audio.yaml")):
            m = re.search(r"(?:graphics|audio)\.ya?ml:\s*([a-z0-9_]+):", self.out.toPlainText())
            if m:
                self.tabs.setCurrentIndex(len(self.docs))
                self.fill_assets(select=m.group(1))
                self.statusBar().showMessage(f"Jumped to {m.group(1)} on the Assets page — see the output panel.", 8000)
                return
        for i, d in enumerate(self.docs):
            if d.path.name == name:
                self.tabs.setCurrentIndex(i)
                if line:
                    starts = []
                    def collect(node, path):
                        for k, v in (node.items() if isinstance(node, dict) else []):
                            start = getattr(getattr(v, "lc", None), "line", None)
                            if start is not None and start < line:
                                starts.append((start, path + (k,)))
                            if isinstance(v, dict) and len(path) < 2:
                                collect(v, path + (k,))
                    collect(d.data, ())
                    if starts:
                        starts.sort()
                        self.fill_list(select=starts[-1][1])
                self.statusBar().showMessage(f"Jumped to {name}" + (f" line {line}" if line else "") + " — see the output panel.", 8000)
                return
    def play(self):
        p = getattr(self, "profile", None)
        if not p or not p.play:
            return QMessageBox.information(self, "Play", "No game file is set. Use the Project button.")
        target = Path(p.play)
        if not target.is_absolute() and self.folder:
            target = (self.folder / target).resolve()
        if not target.is_file():
            return QMessageBox.warning(self, "Play", f"Can't find {target}.\nBuild the game first?")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    def backup(self):
        tag = hashlib.sha1(str(self.folder.resolve()).encode()).hexdigest()[:6]
        dest = BACKUPS / f"{self.folder.name}-{tag}" / datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")
        dest.mkdir(parents=True)
        for p in self.files(): shutil.copy2(p, dest / p.name)
        return dest
    def save(self):
        self.commit()
        dirty = [d for d in self.docs if d.dirty()]
        if not dirty: return
        try:
            for d in dirty:
                if d.disk is not None and d.path.read_bytes() != d.disk:
                    raise OSError(f"{d.path.name} changed outside GameForge. Nothing was saved; reload first.")
                if d.disk is None and d.path.exists():    # 0.9.1: a new file's name may be taken meanwhile
                    raise OSError(f"{d.path.name} was created by another program after GameForge "
                                  f"made it. Nothing was saved; reload to see it.")
            self.backup()
            for d in dirty:
                text = dump(d.data); temp = d.path.with_suffix(".tmp")
                temp.write_text(text, encoding="utf-8", newline="\n"); temp.replace(d.path)
                d.clean, d.disk = text, d.path.read_bytes()
            self.statusBar().showMessage(f"Saved {len(dirty)} file(s). Backup made first.", 5000)
            LOG.info("save", detail=f"{len(dirty)} file(s)")
        except OSError as e:
            QMessageBox.critical(self, "Save failed", str(e))
            LOG.error("save", detail=str(e))
            for d in dirty:                    # 0.9.1 (W1): never leave a stray .tmp in the game folder
                try: d.path.with_suffix(".tmp").unlink(missing_ok=True)
                except OSError: pass
        self.title()
    def restore(self):
        self.commit()                      # 0.9.2 (D2): never drop a typed-but-uncommitted edit
        if not self.folder or not self.discard_ok(): return
        src = QFileDialog.getExistingDirectory(self, "Choose a backup to restore", str(BACKUPS))
        if not src: return
        found = [p for p in Path(src).iterdir() if p.suffix.lower() in (".yaml", ".yml")]
        if not found: return QMessageBox.warning(self, "Restore", "No YAML files in that folder.")
        if QMessageBox.question(self, "Restore", f"Overwrite {len(found)} file(s) in {self.folder}?") != QMessageBox.Yes: return
        self.backup()
        for p in found: shutil.copy2(p, self.folder / p.name)
        self.load(self.folder)

    def debug(self):
        """0.9.1: F12 / Debug — the live log window (non-modal; the log files
        are never touched from here)."""
        if self.debug_win is None:
            self.debug_win = DebugWindow(self)
        self.debug_win.show(); self.debug_win.raise_(); self.debug_win.activateWindow()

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

if __name__ == "__main__":
    app = QApplication(sys.argv); win = Main(); win.show()
    install_error_hooks(win)          # 0.9.1: unhandled errors, thread errors and Qt warnings are captured
    start = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if start is not None and not start.is_dir():   # 0.9.1 (C3): a bad CLI path is a message, not a crash
        QMessageBox.warning(win, "GameForge", f"{sys.argv[1]} is not a folder — opening without one.")
        LOG.warning("open", file=str(start), detail="startup folder missing; opened with none")
        start = None
    if start is None and CONFIG.is_file():
        try:
            last = Path(CONFIG.read_text(encoding="utf-8").strip())
            if last.is_dir(): start = last
        except OSError:
            pass
    if start: win.load(start)
    sys.exit(app.exec())
