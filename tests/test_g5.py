"""The G5 suite (0.9.11): the editor tools — linked drop-downs with
broken-link flagging, the animation previewer, and the Layout tab. Synthetic
projects cover the generic behavior; Rogue Tyrants' own shape is covered by
the real-data gate (updated for the new tab)."""
import gc
import wave
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox
from PySide6.QtGui import QColor

import gameforge as gf
import gameforge_layout as gl
from gameforge_core import resolve_ref, check_refs
from conftest import CALLS
from util import fresh, make_png, make_game, spin


def make_project(tmp_path, files, build=True):
    root = tmp_path / "game"
    root.mkdir()
    if build:
        (root / "build.py").write_text("print('x')\n", encoding="utf-8")
    s = root / "settings"; s.mkdir()
    for fname, text in files.items():
        (s / fname).write_text(text, encoding="utf-8")
    return s


class TestLinkedDropdowns:
    def test_cross_file_ids_ride_the_dropdown(self, win, app, tmp_path):
        s = make_project(tmp_path, {
            "mobs.yaml": "bat:\n  sprite: 'bat'\n  hp: 10\n",
            "sprites.yaml": ("families:\n  bat:\n    facing: 'west'\n"
                             "  skeleton:\n    facing: 'east'\n")})
        win.load(s); app.processEvents()
        win.tabs.setCurrentIndex(0); app.processEvents()      # Mobs
        win.names.setCurrentItem(win.names.topLevelItem(0)); app.processEvents()
        row = next(r for r in (win.fields.topLevelItem(i) for i in range(win.fields.topLevelItemCount()))
                   if r.text(0) == "sprite")
        box = win.fields.itemWidget(row, 1)
        assert isinstance(box, QComboBox)                      # the choices made one
        items = [box.itemText(i) for i in range(box.count())]
        assert "bat" in items and "skeleton" in items          # sprites.yaml's ids ride along
        assert "bat" in items                                  # the same-file value too

    def test_unlinked_fields_get_no_noise(self, win, app, tmp_path):
        s = make_project(tmp_path, {
            "balance.yaml": "speed:\n  label: 'quick'\n",
            "mobs.yaml": "bat:\n  hp: 10\n"})
        win.load(s); app.processEvents()
        win.tabs.setCurrentIndex(0); app.processEvents()
        win.names.setCurrentItem(win.names.topLevelItem(0)); app.processEvents()
        row = next(r for r in (win.fields.topLevelItem(i) for i in range(win.fields.topLevelItemCount()))
                   if r.text(0) == "label")
        assert not isinstance(win.fields.itemWidget(row, 1), QComboBox)   # no fake choices


class TestBrokenLinks:
    FILES = {
        "balance.yaml": "ok:\n  cd: {mobs.bat.sprite}\nbad:\n  cd: {mobs.nope.sprite}\n",
        "mobs.yaml": "bat:\n  sprite: 'bat'\n",
        "worse.yaml": "x:\n  cd: {nosuchfile.a.b}\n"}

    def test_resolve_ref_units(self, win, app, tmp_path):
        s = make_project(tmp_path, self.FILES)
        win.load(s); app.processEvents()
        assert resolve_ref(win.docs, "mobs.bat.sprite")[0]
        assert not resolve_ref(win.docs, "mobs.nope.sprite")[0]
        assert not resolve_ref(win.docs, "nosuchfile.a.b")[0]

    def test_load_flags_broken_links(self, win, app, tmp_path):
        s = make_project(tmp_path, self.FILES)
        win.load(s); app.processEvents()
        assert len(win.broken_refs) == 2
        assert "broken link" in win.statusBar().currentMessage().lower()
        files = {f for f, p, r in win.broken_refs}
        assert files == {"balance.yaml", "worse.yaml"}

    def test_broken_field_row_is_red(self, win, app, tmp_path):
        s = make_project(tmp_path, self.FILES)
        win.load(s); app.processEvents()
        win.tabs.setCurrentIndex(0); app.processEvents()      # Balance
        win.names.setCurrentItem(win.names.topLevelItem(1)); app.processEvents()   # bad
        row = next(r for r in (win.fields.topLevelItem(i) for i in range(win.fields.topLevelItemCount()))
                   if r.text(0) == "cd")
        assert row.foreground(0).color() == QColor("#c0392b")
        assert "Broken link" in (row.toolTip(1) or "")

    def test_valid_ref_is_not_flagged(self, win, app, tmp_path):
        s = make_project(tmp_path, {
            "balance.yaml": "ok:\n  cd: {mobs.bat.sprite}\n",
            "mobs.yaml": "bat:\n  sprite: 'bat'\n"})
        win.load(s); app.processEvents()
        assert win.broken_refs == set()
        assert "broken" not in win.statusBar().currentMessage().lower()


def anim_project(tmp_path):
    """A GameForge-shaped project with one two-frame animated family."""
    root = tmp_path / "game"; root.mkdir()
    (root / "build.py").write_text("print('x')\n", encoding="utf-8")
    s = root / "settings"; s.mkdir()
    p1 = root / "assets_src/sprites/bat_idle_1.png"
    p2 = root / "assets_src/sprites/bat_idle_2.png"
    p1.parent.mkdir(parents=True)
    p1.write_bytes(make_png()); p2.write_bytes(make_png())
    (s / "graphics.yaml").write_text(
        "sprites:\n"
        f"  bat_idle_1:\n    file: 'assets_src/sprites/bat_idle_1.png'\n    size: {p1.stat().st_size}\n"
        f"  bat_idle_2:\n    file: 'assets_src/sprites/bat_idle_2.png'\n    size: {p2.stat().st_size}\n",
        encoding="utf-8")
    (s / "sprites.yaml").write_text(
        "families:\n  bat:\n    facing: 'west'\n"
        "    idle:\n      frames: 2\n      fps: 10\n      first: 1\n"
        "models:\n  hero:\n    family: 'bat'\nstatics:\n", encoding="utf-8")
    (s / "audio.yaml").write_text("audio:\n", encoding="utf-8")
    return s


class TestAnimPreview:
    def test_family_selection_plays_the_clip(self, win, app, tmp_path):
        win.load(anim_project(tmp_path)); app.processEvents()
        win.tabs.setCurrentIndex(len(win.docs)); app.processEvents()      # Assets
        fams = win.names.topLevelItem(0)
        win.names.setCurrentItem(fams.child(0)); app.processEvents()      # the bat family node
        t = getattr(win, "_anim_clock_timer", None)
        assert t is not None and t.isActive() and t.interval() == 100     # fps 10
        texts = [win.fields.topLevelItem(i).text(0) for i in range(win.fields.topLevelItemCount())]
        assert any("idle (animated)" in x for x in texts)
        win.tabs.setCurrentIndex(0); app.processEvents()                  # leaving stops it
        assert not win._anim_clock_timer.isActive() and win._anim_frames is None


class TestPanelConnections:
    """0.9.11 (G5 regression): panel and editor widgets report through bound
    methods. A lambda capturing the window, connected to a widget the tree's
    clear() deletes at every rebuild, outlives its sender as a zombie
    connection — and the next build's event loop aborted the interpreter (a
    mid-session Bus error). Each test walks the exact toxic sequence — build
    the panel, delete it via a rebuild, destroy the window, collect — then
    builds in a fresh window: the loop that used to die."""

    def build_and_spin(self, app, tmp_path, tag):
        root, s = make_game(tmp_path, tag, "print('done')\n", {"balance.yaml": "a: 1\n"})
        w = gf.Main(); w.show(); app.processEvents()
        w.load(s)
        w.profile.build_cmd = "python build.py"; w.profile.build_dir = str(root)
        w.build(); spin(app, 3000)
        assert "done" in w.out.toPlainText() and w.proc is None
        w.close(); del w

    def test_assets_button_zombie_is_gone(self, app, tmp_path):
        s = anim_project(tmp_path)
        w = gf.Main(); w.show(); app.processEvents()
        w.load(s); app.processEvents()
        w.tabs.setCurrentIndex(len(w.docs)); app.processEvents()          # Assets
        fams = w.names.topLevelItem(0)
        w.names.setCurrentItem(fams.child(0)); app.processEvents()        # the family panel + its button
        w.tabs.setCurrentIndex(0); app.processEvents()                    # the clear that killed the button
        w.close(); del w; gc.collect()                                    # the zombie window
        self.build_and_spin(app, tmp_path, "g_zombie_assets")             # the loop that used to abort

    def test_editor_lambdas_zombie_is_gone(self, app, tmp_path):
        s = make_project(tmp_path, {"mobs.yaml": "bat:\n  hp: 10\n  sprite: 'bat'\n"})
        w = gf.Main(); w.show(); app.processEvents()
        w.load(s); app.processEvents()
        entry = w.names.topLevelItem(0).child(0)
        w.names.setCurrentItem(entry); app.processEvents()                     # the field editors
        w.search.setText("bat"); app.processEvents()                           # a rebuild deletes them
        w.search.setText(""); app.processEvents()
        w.names.setCurrentItem(w.names.topLevelItem(0).child(0)); app.processEvents()   # a fresh panel
        w.close(); del w; gc.collect()
        self.build_and_spin(app, tmp_path, "g_zombie_editors")


class TestLayoutTab:
    LAYOUT = (
        "stage:\n  w: 640\n  h: 360\n"
        "zones:\n  floor_line: 192\n  ground_y: 216\n  roof: 0\n"
        "world:\n  enemy_y: 202\n  spawn_x: 660\n  hero_x_default: 128\n"
        "raid_slots:\n  x: '[266, 224, 182]'\n"
        "hud:\n  banners_top: '20%'\n")

    def load_layout(self, win, app, tmp_path):
        s = make_project(tmp_path, {"layout.yaml": self.LAYOUT,
                                    "theme.yaml": "colors:\n  accent: '#c9a84c'\n"})
        win.load(s); app.processEvents()
        return s

    def test_tab_present_and_canvas_renders(self, win, app, tmp_path):
        self.load_layout(win, app, tmp_path)
        assert win.layout_ok
        assert win.tabs.tabText(win.tabs.count() - 1) == "Layout"
        win.tabs.setCurrentIndex(win.tabs.count() - 1); app.processEvents()
        assert win.layout_view.isVisible() and not win.search.isVisible()
        labels = {m["label"]: m for m in win.layout_view.markers}
        assert labels["zones.floor_line"]["value"] == 192
        assert labels["zones.floor_line"]["orient"] == "h"
        assert labels["world.spawn_x"]["value"] == 660
        assert labels["world.spawn_x"]["orient"] == "v"
        assert "raid_slots.x[0]" in labels and labels["raid_slots.x[0]"]["value"] == 266
        assert "hud.banners_top" not in labels                     # percentages are not positional

    def test_drag_write_lands_in_the_yaml(self, win, app, tmp_path):
        s = self.load_layout(win, app, tmp_path)
        win.tabs.setCurrentIndex(win.tabs.count() - 1); app.processEvents()
        marker = next(m for m in win.layout_view.markers if m["label"] == "zones.floor_line")
        marker["value"] = 240
        win.layout_write(marker)
        d = win.layout_doc()
        assert d.dirty() and d.data["zones"]["floor_line"] == 240
        win.save()
        assert "floor_line: 240" in (s / "layout.yaml").read_text(encoding="utf-8")

    def test_array_element_write_keeps_the_list_form(self, win, app, tmp_path):
        s = self.load_layout(win, app, tmp_path)
        win.tabs.setCurrentIndex(win.tabs.count() - 1); app.processEvents()
        marker = next(m for m in win.layout_view.markers if m["label"] == "raid_slots.x[0]")
        marker["value"] = 270
        win.layout_write(marker)
        win.save()
        text = (s / "layout.yaml").read_text(encoding="utf-8")
        assert "'[270, 224, 182]'" in text                          # same bracket-list style

    def test_undo_reverts_a_drag(self, win, app, tmp_path):
        self.load_layout(win, app, tmp_path)
        win.tabs.setCurrentIndex(win.tabs.count() - 1); app.processEvents()
        marker = next(m for m in win.layout_view.markers if m["label"] == "zones.ground_y")
        marker["value"] = 250
        win.layout_write(marker)
        assert win.layout_doc().data["zones"]["ground_y"] == 250
        win.undo()
        assert win.layout_doc().data["zones"]["ground_y"] == 216

    def test_leaving_restores_the_chrome(self, win, app, tmp_path):
        self.load_layout(win, app, tmp_path)
        win.tabs.setCurrentIndex(win.tabs.count() - 1); app.processEvents()
        assert not win.search.isVisible()
        win.tabs.setCurrentIndex(0); app.processEvents()
        assert win.search.isVisible() and not win.layout_view.isVisible()

    def test_entity_actions_do_not_act(self, win, app, tmp_path):
        self.load_layout(win, app, tmp_path)
        win.tabs.setCurrentIndex(win.tabs.count() - 1); app.processEvents()
        CALLS["mb"].clear()
        win.duplicate(); win.delete(); win.copy()
        app.processEvents()
        assert CALLS["mb"] and all(c[0] == "information" for c in CALLS["mb"])
        assert win.layout_doc() and not win.layout_doc().dirty()


class TestLayoutMarkersUnits:
    def test_parse(self):
        stage, markers = gl.layout_markers({
            "stage": {"w": 320, "h": 180},
            "zones": {"floor": 90, "ceiling": "[40, 30]"},
            "world": {"enemy_y": 100, "hero_x": 30},
            "raid_slots": {"x": "[10, 20]"},
            "hud": {"top": "20%"}})
        assert stage == {"w": 320, "h": 180}
        labels = {m["label"]: (m["value"], m["orient"], m["index"]) for m in markers}
        assert labels["zones.floor"] == (90, "h", None)
        assert labels["zones.ceiling[1]"] == (30, "h", 1)
        assert labels["world.enemy_y"] == (100, "h", None)
        assert labels["world.hero_x"] == (30, "v", None)
        assert labels["raid_slots.x[0]"] == (10, "v", 0)
        assert len([l for l in labels if l.startswith("hud")]) == 0
