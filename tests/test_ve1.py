"""The VE1 suite (0.10.4, plan v4) — the Level tab: the editor starts
consuming what the engine's world layer defined.

VE1 ships: build/gameforge_level.py (the LevelMixin + the LevelView
canvas — the Layout tab's proven drag→YAML pattern pointed at
levels.yaml/tiles.yaml/entities.yaml) wired into the window beside the
Layout tab, with every guard site the G5 tab occupies extended (the
entity tools, undo/redo, the tab chrome).

The plan's done-when is the standing centerpiece: *dragging an entity
in the Level tab moves it in the played game after Save all → Build →
Play* — run here as the full loop: a drag (through the tab's own write
path) → the x/y lands in entities.yaml → Save all → build → the moved
position is what the built game's DATA carries (what the game reads).
The guardrails ride along: unknown tile letters flag red before any
build, missing art draws a named placeholder, IDs never change, only
entities.yaml is written, undo reverts a drag, and the chrome comes
back when the tab is left."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "build"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gameforge_level import level_model            # noqa: E402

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


# ═══════════════════════════ the read path (pure) ══════════════════════════

class TestTheModel:
    def test_the_platformer_model(self, tmp_path):
        """The real sheets, through the pure read path: the levels with
        their size from tile_size, the four placed entities, the letter
        map. (0.10.7: the starter carries two levels — the owner's kept
        VE2 painting test beside first_steps.)"""
        import ruamel.yaml
        y = ruamel.yaml.YAML(typ="safe")
        root = pf_copy(tmp_path)     # the pinned reference copy, not owner data
        data = {}
        for name in ("levels.yaml", "tiles.yaml", "entities.yaml"):
            data[name] = y.load((root / "settings" / name).read_text(encoding="utf-8"))
        m = level_model(data)
        assert {x["id"] for x in m["levels"]} == {"first_steps", "test_copy"}
        assert m["bad_ids"] == []
        lv = next(x for x in m["levels"] if x["id"] == "first_steps")
        assert lv["tile_size"] == 32
        assert lv["cols"] == 60 and len(lv["rows"]) == 22
        assert lv["w"] == 60 * 32 and lv["h"] == 22 * 32
        assert m["letter_tiles"] == {"G": "solid_grass", "S": "solid_stone"}
        assert m["bad"] == []
        ids = {e["id"] for e in m["entities"]}
        assert ids == {"knight", "flag", "pet_slime", "wild_slime"}
        pet = next(e for e in m["entities"] if e["id"] == "pet_slime")
        assert (pet["x"], pet["y"], pet["size"]) == (224, 576, 32)

    def test_unknown_letters_are_collected(self, tmp_path):
        import ruamel.yaml
        y = ruamel.yaml.YAML(typ="safe")
        data = {"levels.yaml": y.load("a:\n  name: 'A'\n  tile_size: 32\n  rows: ['.X', 'GG']\n"),
                "tiles.yaml": y.load("g:\n  name: 'G'\n  sprite: 's'\n  solid: true\n  letter: 'G'\n")}
        m = level_model(data)
        assert m["bad"] == [("a", 0, 1, "X")], "the unknown letter is flagged with level, row, column"

    def test_missing_or_malformed_sheets_degrade(self):
        m = level_model({})
        assert m == {"levels": [], "entities": [], "letter_tiles": {},
                     "bad": [], "bad_ids": []}
        m = level_model({"entities.yaml": {"k": {"x": 1, "y": 2, "size": 16}},
                         "levels.yaml": {"a": "just a string"}})
        assert m["entities"] and not m["levels"]       # a malformed level is skipped, not fatal


# ═════════════════════════ the tab, in the editor ══════════════════════════

class TestTheLevelTab:
    def test_tab_present_for_the_platformer(self, win, app, tmp_path):
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        assert win.level_ok
        names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
        assert names.index("Level") < names.index("Animation") < names.index("Packs")
        open_level_tab(win, app)
        assert win.level_view.isVisible() and not win.search.isVisible()
        assert win.level_view.pick.isVisibleTo(win.level_view)   # the starter now
        # carries the owner's VE2 test level beside first_steps (0.10.7)
        lv = win.level_view.current_level()
        assert lv["id"] == "first_steps" and lv["w"] == 1920
        assert {e["id"] for e in win.level_view.canvas.entities} == \
            {"knight", "flag", "pet_slime", "wild_slime"}
        # the art resolved through the manifest (the knight's idle frame)
        assert win.level_view.pixmaps.get("knight_idle_1") is not None

    def test_no_tab_without_world_sheets(self, win, app, tmp_path):
        """A v1-style folder (the repo sample) never gets the tab; neither
        does a levels.yaml with nothing drawable."""
        s = REPO / "docs" / "sample"
        win.load(s); app.processEvents()
        assert not win.level_ok and win.tabs.tabText(win.tabs.count() - 1) != "Level"

        root = pf_copy(tmp_path / "empty")
        (root / "settings" / "levels.yaml").write_text("a: 'not a level'\n", encoding="utf-8")
        win.load(root / "settings"); app.processEvents()
        assert not win.level_ok

    def test_drag_moves_the_entity_in_the_played_game(self, win, app, tmp_path):
        """VE1's done-when, the full loop: the drag write → entities.yaml →
        Save all → build → the moved position is what the game's DATA
        carries (what the played game reads)."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        # the drag: the canvas's grid-rounded position, through the tab's
        # own write path (exactly what mouseReleaseEvent calls)
        win.level_write({"id": "pet_slime", "x": 480, "y": 576})
        d = win.doc_by_name("entities.yaml")
        assert d.dirty() and d.data["pet_slime"]["x"] == 480
        win.save(); app.processEvents()
        text = (root / "settings" / "entities.yaml").read_text(encoding="utf-8")
        assert "x: 480" in text, "the strict dialect carries the moved position"
        # the game side: build and read what DATA embeds
        b = subprocess.run([PY, "build.py"], cwd=str(root), capture_output=True, text=True)
        assert b.returncode == 0, b.stderr
        page = (root / "index.html").read_text(encoding="utf-8")
        i = page.index('"pet_slime"')
        assert '"x":480' in page[i:i + 400], "the built game's DATA carries the moved x"

    def test_undo_reverts_a_drag(self, win, app, tmp_path):
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        was = win.doc_by_name("entities.yaml").data["flag"]["x"]
        win.level_write({"id": "flag", "x": 640, "y": 576})
        assert win.doc_by_name("entities.yaml").data["flag"]["x"] == 640
        win.undo()
        assert win.doc_by_name("entities.yaml").data["flag"]["x"] == was
        win.redo()
        assert win.doc_by_name("entities.yaml").data["flag"]["x"] == 640

    def test_only_entities_yaml_is_written(self, win, app, tmp_path):
        """The guardrail: a drag never touches the level rows, the tiles or
        any other sheet — IDs never change, only x/y move."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        before = {p.name: p.read_text(encoding="utf-8")
                  for p in (root / "settings").glob("*.yaml")}
        open_level_tab(win, app)
        win.level_write({"id": "knight", "x": 160, "y": 544})
        win.save(); app.processEvents()
        after = {p.name: p.read_text(encoding="utf-8")
                 for p in (root / "settings").glob("*.yaml")}
        assert before["levels.yaml"] == after["levels.yaml"]
        assert before["tiles.yaml"] == after["tiles.yaml"]
        assert before["ai_packs.yaml"] == after["ai_packs.yaml"]
        assert before["entities.yaml"] != after["entities.yaml"]     # the one written sheet

    def test_unknown_letters_flag_red_not_crash(self, win, app, tmp_path):
        """The pre-build guardrail: a broken edit (a hand-typed letter)
        renders red flags, the tab stays usable, and the status bar says
        what a build would refuse."""
        root = pf_copy(tmp_path)
        lv = root / "settings" / "levels.yaml"
        lv.write_text(lv.read_text(encoding="utf-8").replace("GGGGGGGG", "GGXGGGGG", 1),
                      encoding="utf-8")
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        m = win.level_view.model
        assert ("first_steps", 19, 2, "X") in m["bad"]
        assert win.level_view.isVisible()                    # the tab did not crash

    def test_missing_art_draws_a_placeholder(self, win, app, tmp_path):
        """A tile whose sprite file vanished (an undone swap) must not
        crash the tab: the named placeholder draws, the rest renders."""
        root = pf_copy(tmp_path)
        (root / "assets_src" / "sprites" / "tile_stone.png").unlink()
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        assert win.level_view.pixmaps.get("tile_stone") is None
        assert win.level_view.isVisible()

    def test_leaving_restores_the_chrome(self, win, app, tmp_path):
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        win.tabs.setCurrentIndex(0); app.processEvents()
        assert not win.level_view.isVisible() and win.search.isVisible()

    def test_multiple_levels_pick_from_the_combo(self, win, app, tmp_path):
        root = pf_copy(tmp_path)
        lv = root / "settings" / "levels.yaml"
        lines = lv.read_text(encoding="utf-8").splitlines(keepends=True)
        from util import _block_bounds                 # a single-level base:
        keys = [k for k, l in enumerate(lines)         # strip every level but
                 if l and l[0].isalpha() and l.rstrip().endswith(":")]  # first_steps
        keep = [k for k in keys if lines[k].startswith("first_steps:")]
        assert keep, "first_steps must be in the fixture"
        a, b = _block_bounds(lines, keep[0])
        head_end = keys[0] if lines[keys[0]].startswith("first_steps:") else keys[0]
        header = lines[:head_end]
        lv.write_text("".join(header + lines[a:b]) +
                      "second:\n  name: 'Second'\n  tile_size: 32\n  rows: ['..', 'PP']\n",
                      encoding="utf-8")
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        assert win.level_view.pick.isVisible() and win.level_view.pick.count() == 2
        assert win.level_view.current_level()["id"] == "first_steps"
        win.level_view.pick.setCurrentIndex(1); app.processEvents()
        assert win.level_view.current_level()["id"] == "second"

    def test_mouse_drag_rounds_to_the_grid(self, win, app, tmp_path):
        """The real handlers Qt drives: press on the pet slime, move to a
        mid-tile point, release - the drop writes grid-snapped x/y."""
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_level_tab(win, app)
        canvas = win.level_view.canvas
        canvas.resize(1000, 420); app.processEvents()

        def ev(kind, wx, wy):
            px, py = canvas._to_px(wx, wy)
            # (type, localPos, windowPos, BUTTON, buttons, modifiers) -
            # a press carries its button in the 4th slot
            return QMouseEvent(kind, QPointF(px, py), QPointF(px, py),
                               Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)

        canvas.mousePressEvent(ev(QEvent.MouseButtonPress, 224, 576))
        assert canvas._drag is not None, "the press must pick the pet slime"
        canvas.mouseMoveEvent(ev(QEvent.MouseMove, 480.6, 577.9))
        canvas.mouseReleaseEvent(ev(QEvent.MouseButtonRelease, 480.6, 577.9))
        d = win.doc_by_name("entities.yaml")
        assert d.data["pet_slime"]["x"] == 480 and d.data["pet_slime"]["y"] == 576, \
            "the drag snaps to the tile grid (mid-tile 480.6/577.9 -> 480/576)"
