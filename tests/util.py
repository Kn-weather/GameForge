"""Shared helpers for the GameForge tests."""
import shutil, struct, zlib
from pathlib import Path
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QLineEdit


def fresh(tmp_path, name, files=None, src=None):
    """A fresh data folder per test — never the originals."""
    d = tmp_path / name
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    if src:
        shutil.copytree(src, d, dirs_exist_ok=True)
    for fname, text in (files or {}).items():
        (d / fname).write_text(text, encoding="utf-8")
    return d


def make_png():
    """A real 1x1 PNG (passes the same IHDR check the app and build run)."""
    def chunk(t, data):
        c = struct.pack(">I", len(data)) + t + data
        return c + struct.pack(">I", zlib.crc32(t + data) & 0xffffffff)
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
    raw = zlib.compress(b"\x00\xff\x00\x00\xff")
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")


def make_game(tmp_path, name, build_py, yamls):
    """A fake game root: build.py beside a settings folder of YAML files."""
    root = fresh(tmp_path, name)
    (root / "build.py").write_text(build_py, encoding="utf-8")
    d = root / "settings"
    d.mkdir()
    for k, v in yamls.items():
        (d / k).write_text(v, encoding="utf-8")
    return root, d


def make_assets_game(tmp_path, name="g_assets"):
    """The synthetic RT-shaped assets fixture: one family, real PNG on disk."""
    root = fresh(tmp_path, name)
    (root / "build.py").write_text("print('ok')\n", encoding="utf-8")
    s = root / "settings"
    s.mkdir()
    (s / "graphics.yaml").write_text(
        "sprites:\n"
        "  bat_1: {file: 'assets_src/sprites/bat/bat_1.png', size: 5, format: 'png'}\n"
        "  bat_walk_1: {file: 'assets_src/sprites/bat/bat_walk_1.png', size: 5, format: 'png'}\n",
        encoding="utf-8")
    (s / "audio.yaml").write_text(
        "audio:\n  cue_a: {file: 'assets_src/audio/cue_a.ogg', size: 4, format: 'ogg', channel: 'effects'}\n",
        encoding="utf-8")
    (s / "sprites.yaml").write_text(
        "families:\n  bat:\n    flick: {frames: 1}\n    walk: {frames: 3, fps: 8}\nmodels: {}\nstatics: []\n",
        encoding="utf-8")
    png = root / "assets_src/sprites/bat/bat_1.png"
    png.parent.mkdir(parents=True, exist_ok=True)
    png.write_bytes(make_png())
    return root, s


def find_top(win, want):
    for i in range(win.names.topLevelItemCount()):
        it = win.names.topLevelItem(i)
        if it.text(0).split("  \u2014")[0].strip() == want:
            return it
    return None


def select(win, want, app):
    it = find_top(win, want)
    assert it is not None, f"entry {want} not in the list"
    win.names.setCurrentItem(it)
    app.processEvents()


def field_widget(win, label):
    for i in range(win.fields.topLevelItemCount()):
        row = win.fields.topLevelItem(i)
        if row.text(0) == label:
            return win.fields.itemWidget(row, 1)
    return None


def edit_field(win, app, label, text):
    """Type into a scalar field the way the UI does: focus, set, commit."""
    w = field_widget(win, label)
    if not isinstance(w, QLineEdit):
        return False
    w.setFocus(); app.processEvents()
    w.setText(text); w.editingFinished.emit()
    app.processEvents()
    return True


def spin(app, ms=15000):
    """Run the event loop until the timer fires (builds need this)."""
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def status(win):
    return win.statusBar().currentMessage()


def _block_bounds(lines, k):
    """A top-level entry's span: from its key line down to the next
    entry's key line, EXCLUDING the leading comments that belong to the
    next entry (comments stick to the entry that follows them)."""
    j = k + 1
    while j < len(lines) and not (lines[j] and lines[j][0].isalpha()):
        j += 1
    while j - 1 > k and lines[j - 1].lstrip().startswith("#"):
        j -= 1
    if j - 1 > k and lines[j - 1].strip() == "":
        j -= 1
    return k, j


def make_start_first_steps(serve):
    """The suite's fixtures need the reference geometry (first_steps),
    so every throwaway copy moves first_steps to the top of levels.yaml.
    The REPO's start level is owner data - the owner's VE2 pass made
    test_copy the start level (0.10.7, the feature working as designed) -
    and no test may depend on that choice. Text-level, dialect-true: the
    first_steps block moves above the file's first entry, the header
    comment kept at the top, the following entry's comments kept with it."""
    lv = serve / "settings" / "levels.yaml"
    lines = lv.read_text(encoding="utf-8").splitlines(keepends=True)
    keys = [k for k, l in enumerate(lines)
            if l and l[0].isalpha() and l.rstrip().endswith(":")]
    if not keys or lines[keys[0]].startswith("first_steps:"):
        return serve                       # already first (or nothing to do)
    fs = next((k for k in keys if lines[k].startswith("first_steps:")), None)
    if fs is None:
        return serve                       # no first_steps to promote
    a, b = _block_bounds(lines, fs)
    block = lines[a:b]
    rest = lines[:a] + lines[b:]
    head = keys[0] if keys[0] < fs else keys[0] - (b - a)   # the first key, after removal
    out = rest[:head] + ["\n"] + block + rest[head:]
    lv.write_text("".join(out), encoding="utf-8")
    return serve


# The reference geometry (the v0.10.6 layout): the suite's fixtures pin it
# in their throwaway copies, the same way they pin the start level - the
# owner's entity drags are real data (their VE2 passes moved the flag),
# and no test may depend on where the owner last dragged something.
REFERENCE_ENTITIES = {"knight": (64, 544), "flag": (1792, 576),
                      "pet_slime": (224, 576), "wild_slime": (1180, 576)}


def pin_reference_entities(serve):
    """Rewrite the copy's entities.yaml x/y to the reference layout,
    through the editor's own dialect writer (comments and quotes kept)."""
    from gameforge_core import yaml, dump
    path = serve / "settings" / "entities.yaml"
    data = yaml.load(path.read_text(encoding="utf-8"))
    for eid, (x, y) in REFERENCE_ENTITIES.items():
        if isinstance(data, dict) and isinstance(data.get(eid), dict):
            data[eid]["x"] = x
            data[eid]["y"] = y
    path.write_text(dump(data), encoding="utf-8")
    return serve
