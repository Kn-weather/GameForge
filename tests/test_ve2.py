"""The VE2 suite (0.10.5, plan v4) — tile painting + entity placement:
whole levels built without code.

VE2 adds to the Level tab: the palette (Select / Erase / one Paint
button per tiles.yaml tile / one Place button per entities.yaml id /
New level…), paint strokes committed as ONE undoable write (one Ctrl+Z
reverts a whole press-move-release), placement clicks writing the
entity's grid-snapped x/y (the VE1 path), and New level… creating a
well-formed 40×14 empty entry in the dialect's exact shape.

The plan's done-when — *a whole new level is built entirely in
GameForge, zero hand-edits, and plays as built* — is the owner's
manual pass; the suite proves everything a machine can: the stroke
loop (paint → the dialect text → --check → the built game's DATA
carries the painted world), the new-level creation, the placement,
the single-undo semantics, and the guardrails (only levels.yaml and
entities.yaml are ever written; ragged rows repair; the palette
reflects the real sheets)."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "build"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

STARTER_PF = REPO / "starter-platformer"
PY = sys.executable


def pf_copy(tmp_path):
    serve = tmp_path / "pf"
    shutil.copytree(STARTER_PF, serve)
    if (serve / "index.html").exists():
        (serve / "index.html").unlink()
    from util import make_start_first_steps, pin_reference_entities
    return pin_reference_entities(make_start_first_steps(serve))


def open_level_tab(win, app):
    names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
    win.tabs.setCurrentIndex(names.index("Level"))
    app.processEvents()


def qmouse(canvas, kind, wx, wy):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    px, py = canvas._to_px(wx, wy)
    return QMouseEvent(kind, QPointF(px, py), QPointF(px, py),
                       Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)


def stroke(canvas, cells, letter):
    """A press-move-...-release paint stroke over the given world cells."""
    from PySide6.QtCore import QEvent
    canvas.set_mode(f"paint:{letter}" if letter != "." else "erase")
    first = cells[0]
    canvas.mousePressEvent(qmouse(canvas, QEvent.MouseButtonPress,
                                  first[1] * 32 + 4, first[0] * 32 + 4))
    for r, c in cells[1:]:
        canvas.mouseMoveEvent(qmouse(canvas, QEvent.MouseMove,
                                     c * 32 + 4, r * 32 + 4))
    canvas.mouseReleaseEvent(qmouse(canvas, QEvent.MouseButtonRelease, 0, 0))


# ═══════════════════════════ the palette ══════════════════════════════════

class TestThePalette:
    def test_the_buttons_reflect_the_sheets(self, win, app, tmp_path):
        """Select, Erase, one Paint per tiles.yaml tile (with its claimed
        letter), one Place per entity id, and New level…."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        texts = [win.level_view._bar_box.itemAt(i).widget().text()
                 for i in range(win.level_view._bar_box.count())
                 if win.level_view._bar_box.itemAt(i).widget()]
        assert texts[0] == "Select" and texts[1] == "Erase"
        assert "Paint G" in texts and "Paint S" in texts       # the tiles' own letters
        assert "Place knight" in texts and "Place pet_slime" in texts
        assert "New level…" in texts

    def test_the_paint_mode_uses_the_claimed_letter(self, win, app, tmp_path):
        """The plan's 'letter allocation automatic and stable': painting
        with the grass button writes 'G' - the tile's own tiles.yaml
        claim, never an allocation the editor invents."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        canvas = win.level_view.canvas
        from PySide6.QtCore import QEvent
        canvas.set_mode("paint:G")
        canvas.mousePressEvent(qmouse(canvas, QEvent.MouseButtonPress,
                                      0 * 32 + 4, 4 * 32 + 4))
        assert canvas._stroke["letter"] == "G"


# ═════════════════════════ the paint strokes ══════════════════════════════

class TestPaintStrokes:
    def test_a_stroke_paints_and_one_undo_reverts_it(self, win, app, tmp_path):
        """The core semantics: press-move-release across three cells lands
        in levels.yaml (one dirty write), and ONE Ctrl+Z reverts the
        whole stroke."""
        from PySide6.QtCore import QEvent
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        d = win.level_doc()
        row_before = str(d.data["first_steps"]["rows"][4])
        canvas = win.level_view.canvas
        stroke(canvas, [(4, 10), (4, 11), (5, 12)], "S")
        rows = d.data["first_steps"]["rows"]
        assert str(rows[4])[10:12] == "SS" and str(rows[5])[12] == "S"
        win.undo()                                    # ONE undo - the whole stroke
        assert str(d.data["first_steps"]["rows"][4]) == row_before
        assert "." * 5 in str(d.data["first_steps"]["rows"][5]) or \
            str(d.data["first_steps"]["rows"][5])[12] == "."

    def test_the_dialect_text_round_trips(self, win, app, tmp_path):
        """The saved file stays the dialect's shape: single-quoted rows in
        the flow list, and the build's own --check accepts the result."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        stroke(win.level_view.canvas, [(6, 20), (6, 21)], "G")
        win.save(); app.processEvents()
        text = (root / "settings" / "levels.yaml").read_text(encoding="utf-8")
        assert "'....GG" in text or "GG'" in text, "painted letters ride the quoted rows"
        c = subprocess.run([PY, "build.py", "--check"], cwd=str(root),
                           capture_output=True, text=True)
        assert c.returncode == 0, c.stderr

    def test_erase_writes_dots(self, win, app, tmp_path):
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        d = win.level_doc()
        assert str(d.data["first_steps"]["rows"][19])[0] == "G"
        stroke(win.level_view.canvas, [(19, 0)], ".")
        assert str(d.data["first_steps"]["rows"][19])[0] == "."

    def test_painting_over_the_spawn_is_data_honest(self, win, app, tmp_path):
        """Paint replaces any letter - including P (a level may have no
        spawn; the game falls back to the entity sheet's x/y). The tab
        never invents placement rules the data doesn't have."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        d = win.level_doc()
        assert "P" in str(d.data["first_steps"]["rows"][17])
        stroke(win.level_view.canvas, [(17, 2)], "G")
        assert "P" not in str(d.data["first_steps"]["rows"][17])
        c = subprocess.run([PY, "build.py", "--check"], cwd=str(root),
                           capture_output=True, text=True)
        assert c.returncode == 0, c.stderr

    def test_ragged_rows_repair_on_paint(self, win, app, tmp_path):
        """A hand-shortened row (a build would refuse it) pads with '.' to
        the canvas's width when painted - the write is always well-formed."""
        root = pf_copy(tmp_path)
        lv = root / "settings" / "levels.yaml"
        text = lv.read_text(encoding="utf-8")
        i = text.index("'GGGG")
        lv.write_text(text[:i] + "'GGGGGG" + text[i + len("'GGGGGGGGGG") + 1:]
                      if False else text.replace("'GGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGG'",
                                                 "'GGGG'", 1), encoding="utf-8")
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        stroke(win.level_view.canvas, [(19, 30)], "S")
        win.save(); app.processEvents()
        c = subprocess.run([PY, "build.py", "--check"], cwd=str(root),
                           capture_output=True, text=True)
        assert c.returncode == 0, c.stderr


# ═══════════════════ the done-when loop, machine-proven ═══════════════════

class TestThePaintedWorldPlays:
    def test_paint_build_and_the_games_data_carries_it(self, win, app, tmp_path):
        """The VE1 done-when loop, painted: a stroke into the live level →
        Save all → build → the moved world is what the built game's DATA
        carries (what the played game reads)."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        stroke(win.level_view.canvas, [(17, 40), (18, 40), (17, 41), (18, 41)], "S")
        win.save(); app.processEvents()
        b = subprocess.run([PY, "build.py"], cwd=str(root), capture_output=True, text=True)
        assert b.returncode == 0, b.stderr
        page = (root / "index.html").read_text(encoding="utf-8")
        i = page.index('"first_steps"')
        assert "..SS.." in page[i:i + 1400] or "SS" in page[i:i + 1400], \
            "the built game's DATA carries the painted wall"

    def test_placement_click_writes_the_grid_position(self, win, app, tmp_path):
        """Place mode: pick an entity from the palette, click the canvas -
        its x/y lands on the grid cell (the VE1 write path)."""
        from PySide6.QtCore import QEvent
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        canvas = win.level_view.canvas
        canvas.set_mode("place:pet_slime")
        canvas.mousePressEvent(qmouse(canvas, QEvent.MouseButtonPress,
                                      30 * 32 + 4, 16 * 32 + 4))
        d = win.doc_by_name("entities.yaml")
        assert d.data["pet_slime"]["x"] == 30 * 32 and d.data["pet_slime"]["y"] == 16 * 32
        win.undo()
        assert d.data["pet_slime"]["x"] == 224


# ═══════════════════════ New level… (the zero-hand-edit loop) ═════════════

class TestNewLevel:
    def test_a_new_level_is_created_in_the_dialect_shape(self, win, app, tmp_path, monkeypatch):
        """New level… writes a well-formed entry - snake_case id, a
        single-quoted name, tile_size, a FLOW-style list of single-quoted
        40-wide rows - selectable and paintable, and the build accepts
        the project with it."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        monkeypatch.setattr("gameforge_level.QInputDialog.getText",
                            lambda *a, **k: ("cave_home", True))
        win.level_new(); app.processEvents()
        d = win.level_doc()
        assert "cave_home" in d.data
        entry = d.data["cave_home"]
        assert str(entry["name"]) == "Cave Home" and entry["tile_size"] == 32
        assert len(entry["rows"]) == 14
        # selected in the picker + paintable
        assert win.level_view.current_level()["id"] == "cave_home"
        stroke(win.level_view.canvas, [(7, 5)], "G")
        assert str(d.data["cave_home"]["rows"][7])[5] == "G"
        # the dialect shape survives the save, and the build accepts it
        win.save(); app.processEvents()
        text = (root / "settings" / "levels.yaml").read_text(encoding="utf-8")
        assert "cave_home:" in text and "'Cave Home'" in text
        c = subprocess.run([PY, "build.py", "--check"], cwd=str(root),
                           capture_output=True, text=True)
        assert c.returncode == 0, c.stderr

    def test_a_rejected_id_touches_nothing(self, win, app, tmp_path, monkeypatch):
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        for bad in ("Not-An-Id", "first_steps"):
            monkeypatch.setattr("gameforge_level.QInputDialog.getText",
                                lambda *a, _b=bad, **k: (_b, True))
            win.level_new(); app.processEvents()
            assert "Not-An-Id" not in win.level_doc().data
        assert win.level_doc().data["first_steps"]["tile_size"] == 32   # untouched

    def test_only_levels_and_entities_are_ever_written(self, win, app, tmp_path, monkeypatch):
        """The guardrail, painting edition: a session of painting AND
        placing touches exactly two sheets - levels.yaml and
        entities.yaml - and never the tiles, packs, teams or art."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        before = {p.name: p.read_text(encoding="utf-8")
                  for p in (root / "settings").glob("*.yaml")}
        stroke(win.level_view.canvas, [(8, 3), (8, 4)], "S")
        win.level_view.canvas.set_mode("place:flag")
        from PySide6.QtCore import QEvent
        win.level_view.canvas.mousePressEvent(
            qmouse(win.level_view.canvas, QEvent.MouseButtonPress, 40 * 32, 17 * 32))
        win.save(); app.processEvents()
        after = {p.name: p.read_text(encoding="utf-8")
                 for p in (root / "settings").glob("*.yaml")}
        changed = {k for k in after if before[k] != after[k]}
        assert changed == {"levels.yaml", "entities.yaml"}


# ═════════════════ 0.10.7: the "plays as built" fix (the owner's ════════════
# ═════════════════ VE2 report: the new level never played)      ════════════

class TestThePlaysAsBuiltFix:
    """The owner's report — 'New level… → paint → place → build → play
    still showed the sample level' — had three roots, each fixed and each
    checked here: (1) the game hardcoded first_steps, so a new level never
    played even from a green build — the game now loads the file's FIRST
    level and the tab writes that order (Make start level); (2) an
    uppercase id (Test_copy) made the build REFUSE the whole file — the
    build is the gate, but the editor now gates the ids it creates and the
    Level tab flags a bad one before any build; (3) Play opened a stale
    build silently — it now says so."""

    def test_make_start_level_writes_the_order_and_undoes(self, win, app, tmp_path):
        """Make start level moves the selected level to the top of
        levels.yaml as ONE undoable write; the saved text round-trips the
        dialect (header comment, quoted rows) and --check stays green;
        the built page's DATA carries the new order."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        v = win.level_view
        d = win.level_doc()
        assert list(d.data.keys()) == ["first_steps", "test_copy"]
        i = v.pick.findData("test_copy")
        v.pick.setCurrentIndex(i); app.processEvents()
        win.level_make_start(); app.processEvents()
        assert list(d.data.keys()) == ["test_copy", "first_steps"]
        assert v.pick.currentData() == "test_copy"          # the view follows
        win.save(); app.processEvents()
        text = (root / "settings" / "levels.yaml").read_text(encoding="utf-8")
        assert text.index("test_copy:") < text.index("first_steps:")
        assert text.startswith("# The world")               # the header survives
        c = subprocess.run([PY, "build.py", "--check"], cwd=str(root),
                           capture_output=True, text=True)
        assert c.returncode == 0, c.stderr
        b = subprocess.run([PY, "build.py"], cwd=str(root), capture_output=True, text=True)
        assert b.returncode == 0, b.stderr
        page = (root / "index.html").read_text(encoding="utf-8")
        assert page.index('"test_copy"') < page.index('"first_steps"')
        win.undo(); app.processEvents()                      # ONE undo reverts
        assert list(d.data.keys()) == ["first_steps", "test_copy"]

    def test_making_the_first_level_start_is_a_noop_message(self, win, app, tmp_path):
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        d = win.level_doc()
        win.level_make_start(); app.processEvents()          # first_steps picked
        assert list(d.data.keys()) == ["first_steps", "test_copy"]   # untouched
        assert not d.undo

    def test_the_refill_keeps_the_painted_level(self, win, app, tmp_path):
        """The Animation tab's rule, come to the Level tab: a write must
        never bounce the picker — painting on the second level used to
        snap the canvas back to the first."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        v = win.level_view
        v.pick.setCurrentIndex(v.pick.findData("test_copy")); app.processEvents()
        stroke(v.canvas, [(3, 7)], "S")
        assert v.pick.currentData() == "test_copy"

    def test_a_bad_level_id_flags_before_the_build(self, win, app, tmp_path):
        """The owner's actual file (an uppercase Test_copy key): the model
        flags it — the build is still the gate, but the tab says so first."""
        from gameforge_level import level_model
        from gameforge_core import yaml
        root = pf_copy(tmp_path)
        lv = root / "settings" / "levels.yaml"
        lv.write_text(lv.read_text(encoding="utf-8")
                      .replace("test_copy:", "Test_copy:", 1), encoding="utf-8")
        m = level_model({"levels.yaml": yaml.load(lv.read_text(encoding="utf-8"))})
        assert m["bad_ids"] == ["Test_copy"]
        c = subprocess.run([PY, "build.py", "--check"], cwd=str(root),
                           capture_output=True, text=True)
        assert c.returncode != 0 and "Test_copy" in c.stderr

    def test_the_id_gate_refuses_what_the_build_would(self, win, app, tmp_path, monkeypatch):
        """The editor now refuses to create the id the build would refuse
        (the owner's Test_copy path: Duplicate -> an uppercase id): a
        format-2 project's insert gates snake_case; a v1-style project
        keeps accepting any id (its build is its own)."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
        win.tabs.setCurrentIndex(names.index("Levels")); app.processEvents()
        d = win.level_doc()
        monkeypatch.setattr("gameforge_editor.QMessageBox.warning", lambda *a, **k: None)
        monkeypatch.setattr("gameforge_editor.QInputDialog.getText",
                            lambda *a, **k: ("Test", True))
        n = len(d.data)
        win.insert((), {"name": "X"}, "Test"); app.processEvents()
        assert "Test" not in d.data and len(d.data) == n and not d.undo
        monkeypatch.setattr("gameforge_editor.QInputDialog.getText",
                            lambda *a, **k: ("my_level", True))
        win.insert((), {"name": "X"}, "my_level"); app.processEvents()
        assert "my_level" in d.data
        # a v1-style folder (the repo sample) keeps any-case ids
        win.load(REPO / "docs" / "sample"); app.processEvents()
        monkeypatch.setattr("gameforge_editor.QInputDialog.getText",
                            lambda *a, **k: ("MixedCase", True))
        doc = win.doc()
        before = set(doc.data)
        win.insert((), {"name": "X"}, "MixedCase"); app.processEvents()
        assert "MixedCase" in doc.data and set(before) <= set(doc.data)

    def test_play_warns_when_the_build_is_stale(self, win, app, tmp_path, monkeypatch):
        """Play opens the game file without rebuilding — when a settings
        file is newer than the game file, it says so now (the owner's
        'didn't update the index.html' half). No keeps the old build
        closed; Yes loads it anyway — since VE4-L, INSIDE the app's panel
        (the external open is one click away on the panel)."""
        from PySide6.QtWidgets import QMessageBox
        import gameforge_build
        root = pf_copy(tmp_path)
        b = subprocess.run([PY, "build.py"], cwd=str(root), capture_output=True, text=True)
        assert b.returncode == 0, b.stderr
        import time
        time.sleep(0.05)
        (root / "settings" / "levels.yaml").write_text(
            (root / "settings" / "levels.yaml").read_text(encoding="utf-8") + "\n",
            encoding="utf-8")                       # a save AFTER the build
        win.load(root / "settings"); app.processEvents()
        opened, answers = [], []
        monkeypatch.setattr("gameforge_build.QDesktopServices.openUrl",
                            lambda u: opened.append(u.toString()))
        monkeypatch.setattr("gameforge_build.QMessageBox.question",
                            lambda *a, **k: (answers.append(1), QMessageBox.No)[1])
        win.play(); app.processEvents()
        assert len(answers) == 1 and win.play_view.view is None   # warned, nothing loaded
        monkeypatch.setattr("gameforge_build.QMessageBox.question",
                            lambda *a, **k: QMessageBox.Yes)
        win.play(); app.processEvents()
        assert str(win.play_view.game_path).endswith("index.html")  # loaded in-app
        assert not opened                                            # not externally


def _playwright():
    try:
        import playwright.sync_api as ps
        return ps
    except ImportError:
        return None


PS = _playwright()


def _engines_available(ps):
    out = []
    if ps is None:
        return out
    for engine in ("chromium", "firefox"):
        try:
            with ps.sync_playwright() as p:
                b = getattr(p, engine).launch()
                b.close()
            out.append(engine)
        except Exception:
            pass
    return out


ENGINES = _engines_available(PS)


@pytest.mark.skipif(PS is None or not ENGINES,
                    reason="playwright (or any of its browsers) is not installed — the built level cannot play")
class TestTheNewLevelPlays:
    """VE2's done-when, completed: a whole new level built entirely in
    GameForge (New level…, paint strokes, a P spawn, Make start level —
    zero hand-edits), built, and the PLAYED GAME LOADS IT: the starter's
    game reads the file's first level, and the tab wrote that order."""

    @pytest.fixture(params=ENGINES)
    def page(self, request, tmp_path, monkeypatch):
        serve = pf_copy(tmp_path)
        from PySide6.QtWidgets import QApplication
        from gameforge_window import Main
        app = QApplication.instance() or QApplication([])
        win = Main()
        win.load(serve / "settings"); app.processEvents()
        open_level_tab(win, app)
        # a whole level, built entirely on the tab:
        monkeypatch.setattr("gameforge_level.QInputDialog.getText",
                            lambda *a, **k: ("cave_home", True))
        win.level_new(); app.processEvents()
        stroke(win.level_view.canvas, [(13, c) for c in range(40)], "G")   # the ground
        stroke(win.level_view.canvas, [(2, 2)], "P")                       # the spawn
        win.level_make_start(); app.processEvents()                        # it plays first
        win.save(); app.processEvents()
        b = subprocess.run([PY, "build.py"], cwd=str(serve),
                           capture_output=True, text=True, timeout=60)
        assert b.returncode == 0, b.stderr
        proc = subprocess.Popen([PY, "-m", "http.server", "0"], cwd=str(serve),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        import re as _re
        line = proc.stdout.readline().decode("utf-8", "replace")
        m = _re.search(r"port (\d+)", line, _re.I) or _re.search(r":(\d+)", line)
        assert m, f"the test server did not report its port: {line!r}"
        port = m.group(1)
        url = f"http://127.0.0.1:{port}/"
        with PS.sync_playwright() as p:
            browser = getattr(p, request.param).launch()
            pg = browser.new_page()
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(url)
            pg.wait_for_function("window.STARTER && window.STARTER.knight")
            pg.evaluate("Save.hardReset()")
            pg.evaluate("document.getElementById('again').click()")
            pg._test_errors = errors
            yield pg
            browser.close()
        proc.terminate()
        proc.wait(timeout=10)

    def test_the_built_level_is_the_one_that_plays(self, page):
        errors = page._test_errors

        # the game loaded the tab-built level, not the starter's sample:
        # a 40-column level (New level…'s shape), first in the file
        assert page.evaluate("Object.keys(DATA.levels)[0]") == "cave_home"
        assert page.evaluate("window.STARTER.level.w") == 40 * 32

        # it is playable: the P spawn placed the knight, the painted
        # ground holds him (he fell, he landed, he stayed on the level)
        page.wait_for_timeout(600)
        y = page.evaluate("Math.round(window.STARTER.knight.y)")
        assert 0 < y < 14 * 32, "the knight must be standing on the painted ground"

        assert not errors, errors
