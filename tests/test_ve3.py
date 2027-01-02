"""The VE3 suite (0.10.6, plan v4) — the Animation tab: clips authored on
sprites.yaml, with a scrub preview that plays what the game will.

VE3 adds the Animation tab (build/gameforge_anim.py, wired beside the
Level tab): a family/clip picker (the preferred clip — idle, else walk,
else attack, else the first — autoplays, the Assets previewer's own
rule), a preview playing the clip at its declared fps under the Assets
page's own cap with a scrub slider, first/frames/fps spinners where one
change is ONE undoable write, New clip… with the id rules enforced
(snake_case, unique, never an existing block key — a clip named 'name'
would overwrite the family's display-name scalar), and a confirmed
Delete clip that Ctrl+Z restores.

The plan's done-when — *an animation authored in the tab plays in the
game after Build; the Assets-page previewer and the runtime play the
same clip identically* — is proven here: the authoring loop (tab →
YAML → build → the game's DATA carries the authored clip), the
browser-gated class plays the authored clip in the built game, and the
previewer agreement is the shared implementation (frame_keys, the one
way keys are computed; the Assets page's own 20 ms cap) plus the
missing-frame rule restated through the tab (a clip naming a frame the
graphics manifest lacks flags red in the tab and fails the build with
the KEY named)."""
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


def open_anim_tab(win, app):
    names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
    assert "Animation" in names, "the Animation tab must appear for a catalog project"
    win.tabs.setCurrentIndex(names.index("Animation"))
    app.processEvents()
    assert win.on_anim()


def add_run_art(serve):
    """Fixture art for a NEW clip: the knight's walk frames copied to
    knight_run_1/2 + manifest rows in the dialect's shape (file quoted,
    size the true byte count — the build validates it). Adding art keys
    is the Assets page's own job; the suite sets the fixture so the
    Animation tab's authoring is what's under test."""
    src = serve / "assets_src" / "sprites"
    for n in (1, 2):
        shutil.copy(src / f"knight_walk_{n}.png", src / f"knight_run_{n}.png")
    gfx = serve / "settings" / "graphics.yaml"
    text = gfx.read_text(encoding="utf-8")
    anchor = "  knight_walk_1:"
    rows = "".join(
        f"  knight_run_{n}:\n"
        f"    file: 'assets_src/sprites/knight_run_{n}.png'\n"
        f"    size: {os.path.getsize(src / f'knight_run_{n}.png')}\n"
        for n in (1, 2))
    gfx.write_text(text.replace(anchor, rows + anchor, 1), encoding="utf-8")


def author_run(win, app, monkeypatch, fps=12, frames=2):
    """Author a fresh 'run' clip on the knight through the tab's own flow
    (New clip… then the spinners), at the given fps/frames."""
    import gameforge_anim
    monkeypatch.setattr("gameforge_anim.QInputDialog.getText",
                        lambda *a, **k: ("run", True))
    win.anim_new(); app.processEvents()
    v = win.anim_view
    v.fps_spin.setValue(fps); app.processEvents()
    v.frames_spin.setValue(frames); app.processEvents()


# ═══════════════════════════ the tab itself ════════════════════════════════

class TestTheTab:
    def test_the_tab_reflects_the_catalog(self, win, app, tmp_path):
        """The pickers show the real sheets — one family per sprites.yaml
        family, one clip per sub-map — and the preferred clip (idle, the
        Assets previewer's own rule) autoplays at its declared fps."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
        assert names.index("Level") < names.index("Animation")   # beside the Level tab
        open_anim_tab(win, app)
        v = win.anim_view
        assert [v.fam_pick.itemData(i) for i in range(v.fam_pick.count())] == ["knight", "slime"]
        v.fam_pick.setCurrentIndex(0); app.processEvents()
        assert [v.clip_pick.itemData(i) for i in range(v.clip_pick.count())] == ["idle", "walk"]
        assert v.current_clip()["id"] == "idle"                  # the preference rule
        assert (v.first_spin.value(), v.frames_spin.value(), v.fps_spin.value()) == (1, 1, 4)
        assert v._timer.isActive() and v.interval() == 250       # 4 fps, playing
        assert v.frame_lab.text().startswith("knight_idle_1")
        assert v.pixmaps["knight_idle_1"] is not None            # art resolves

    def test_the_preview_plays_the_assets_pages_own_cap(self, win, app, tmp_path):
        """The previewer agreement: the tab ticks at exactly the Assets
        page's expression — max(20, 1000 // fps) — and notes (not hides)
        when the declared rate outruns the cap; the keys are frame_keys'
        (the one implementation the runtime's keys are proven against)."""
        from gameforge_anim import PREVIEW_MS_CAP
        from gameforge_assets import frame_keys
        assert PREVIEW_MS_CAP == 20                              # the Assets page's own cap
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_anim_tab(win, app)
        v = win.anim_view
        v.clip_pick.setCurrentIndex(v.clip_pick.findData("walk")); app.processEvents()
        clip = v.current_clip()
        assert clip["keys"] == frame_keys("knight", {"walk": {"first": 1, "frames": 2}})
        for fps, note in ((8, False), (50, False), (60, True)):
            v.fps_spin.setValue(fps); app.processEvents()
            assert v.interval() == max(20, 1000 // fps), fps
            assert v.note_lab.isVisibleTo(v) == note, fps


# ═════════════════════════ the spinners author ═════════════════════════════

class TestAuthoring:
    def test_an_edit_is_one_undoable_write(self, win, app, tmp_path):
        """fps 8 → 16 lands in sprites.yaml as a bare number; ONE Ctrl+Z
        reverts it; the saved text round-trips and the build accepts it
        (the clip's keys didn't move)."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_anim_tab(win, app)
        v = win.anim_view
        d = win.doc_by_name("sprites.yaml")
        v.clip_pick.setCurrentIndex(v.clip_pick.findData("walk")); app.processEvents()
        sheet_fps = d.data["families"]["knight"]["walk"]["fps"]   # the sheet's own
        assert sheet_fps != 16                                    # (the owner tuned it)
        v.fps_spin.setValue(16); app.processEvents()
        assert d.data["families"]["knight"]["walk"]["fps"] == 16 and d.dirty()
        win.save(); app.processEvents()
        text = (root / "settings" / "sprites.yaml").read_text(encoding="utf-8")
        assert "fps: 16" in text
        c = subprocess.run([PY, "build.py", "--check"], cwd=str(root),
                           capture_output=True, text=True)
        assert c.returncode == 0, c.stderr
        win.undo(); app.processEvents()                          # ONE undo
        assert d.data["families"]["knight"]["walk"]["fps"] == sheet_fps

    def test_first_writes_only_away_from_its_default(self, win, app, tmp_path):
        """The dialect omits first: 1 (the starter's own shape): setting
        first away from 1 writes it, setting it back removes the key —
        frames/fps stand untouched either way."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_anim_tab(win, app)
        v = win.anim_view
        d = win.doc_by_name("sprites.yaml")
        walk = d.data["families"]["knight"]["walk"]
        v.clip_pick.setCurrentIndex(v.clip_pick.findData("walk")); app.processEvents()
        fps = walk["fps"]
        v.first_spin.setValue(3); app.processEvents()
        assert walk.get("first") == 3 and walk["frames"] == 2 and walk["fps"] == fps
        v.first_spin.setValue(1); app.processEvents()
        assert "first" not in walk and walk["frames"] == 2 and walk["fps"] == fps

    def test_frames_edits_recompute_keys_and_the_build_names_the_missing(
            self, win, app, tmp_path):
        """frames 2 → 4 recomputes the keys the one way (knight_walk_1..4),
        flags knight_walk_3 red in the tab, and — the RE3 rule restated
        through the tab's own flow — a build of the saved file refuses it
        with the KEY named (authoring may outpace art; the build is the
        gate). One Ctrl+Z reverts the whole edit."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_anim_tab(win, app)
        v = win.anim_view
        d = win.doc_by_name("sprites.yaml")
        v.clip_pick.setCurrentIndex(v.clip_pick.findData("walk")); app.processEvents()
        v.frames_spin.setValue(4); app.processEvents()
        clip = v.current_clip()
        assert clip["keys"] == [f"knight_walk_{n}" for n in (1, 2, 3, 4)]
        assert clip["missing"] == ["knight_walk_3", "knight_walk_4"]
        assert v.missing_lab.isVisibleTo(v) and "knight_walk_3" in v.missing_lab.text()
        win.save(); app.processEvents()
        c = subprocess.run([PY, "build.py", "--check"], cwd=str(root),
                           capture_output=True, text=True)
        assert c.returncode != 0 and "'knight_walk_3'" in c.stderr, c.stderr
        win.undo(); app.processEvents()
        assert d.data["families"]["knight"]["walk"]["frames"] == 2

    def test_missing_art_previews_a_named_placeholder(self, win, app, tmp_path):
        """A frame whose PNG is missing draws a named placeholder in the
        preview — the tab never crashes on art, and names what's absent."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_anim_tab(win, app)
        v = win.anim_view
        v.clip_pick.setCurrentIndex(v.clip_pick.findData("walk")); app.processEvents()
        v.frames_spin.setValue(3); app.processEvents()            # knight_walk_3 has no art
        v._scrub(2)                                              # scrub to the missing frame
        assert "knight_walk_3" in v.preview.text()
        assert not v._timer.isActive()                           # scrubbing pauses


# ═════════════════════════ New clip… / Delete clip ═════════════════════════

class TestNewClip:
    def test_a_new_clip_lands_in_the_dialect_shape(self, win, app, tmp_path, monkeypatch):
        """New clip… 'run' under the knight: a fresh block (fps 4, frames 1,
        bare numbers, at the block's end), selected and authorable
        immediately, its computed key knight_run_1 flagged missing (no art
        yet). The saved text round-trips the dialect; ONE undo removes it."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_anim_tab(win, app)
        monkeypatch.setattr("gameforge_anim.QInputDialog.getText",
                            lambda *a, **k: ("run", True))
        win.anim_new(); app.processEvents()
        v = win.anim_view
        d = win.doc_by_name("sprites.yaml")
        knight = d.data["families"]["knight"]
        assert dict(knight["run"]) == {"fps": 4, "frames": 1}
        assert list(knight.keys())[-1] == "run"                  # appended in file order
        assert v.current_clip()["id"] == "run" and v.current_clip()["keys"] == ["knight_run_1"]
        assert "knight_run_1" in v.missing_lab.text()            # flagged, not blocked
        win.save(); app.processEvents()
        text = (root / "settings" / "sprites.yaml").read_text(encoding="utf-8")
        assert "run:\n      fps: 4\n      frames: 1" in text
        win.undo(); app.processEvents()
        assert "run" not in d.data["families"]["knight"]

    def test_rejected_ids_touch_nothing(self, win, app, tmp_path, monkeypatch):
        """The id rules: not snake_case, an existing clip, or an existing
        FIELD (name — a clip named 'name' would overwrite the family's
        display-name scalar) — each refused, the doc and the undo stack
        untouched."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_anim_tab(win, app)
        d = win.doc_by_name("sprites.yaml")
        before = len(d.undo)
        for bad in ("Not-An-Id", "walk", "name"):
            monkeypatch.setattr("gameforge_anim.QInputDialog.getText",
                                lambda *a, _b=bad, **k: (_b, True))
            win.anim_new(); app.processEvents()
            assert "Not-An-Id" not in d.data["families"]["knight"]
            if bad == "walk":                    # untouched means exactly the sheet's own
                walk_before = d.data["families"]["knight"]["walk"]
                assert walk_before["frames"] == 2 and "first" not in walk_before
            assert d.data["families"]["knight"]["name"] == "Knight"   # the scalar stands
        assert len(d.undo) == before

    def test_a_new_clip_with_art_builds_and_lands_in_the_games_data(
            self, win, app, tmp_path, monkeypatch):
        """The done-when loop, machine half: fixture art keys (the Assets
        page's own job, done by the suite), a 'run' clip authored in the
        tab at fps 12 / frames 2 → Save all → build green → the built
        game's DATA carries the authored clip."""
        root = pf_copy(tmp_path)
        add_run_art(root)
        win.load(root / "settings"); app.processEvents()
        open_anim_tab(win, app)
        author_run(win, app, monkeypatch)
        d = win.doc_by_name("sprites.yaml")
        assert dict(d.data["families"]["knight"]["run"]) == {"fps": 12, "frames": 2}
        assert not win.anim_view.missing_lab.isVisibleTo(win.anim_view)   # art present
        win.save(); app.processEvents()
        b = subprocess.run([PY, "build.py"], cwd=str(root), capture_output=True, text=True)
        assert b.returncode == 0, b.stderr
        page = (root / "index.html").read_text(encoding="utf-8")
        assert '"run":{"fps":12,"frames":2}' in page, "the authored clip rides the game's DATA"

    def test_delete_clip_is_confirmed_and_undoable(self, win, app, tmp_path, monkeypatch):
        """Delete clip asks, removes through remember(), and ONE Ctrl+Z
        restores the clip exactly."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_anim_tab(win, app)
        import gameforge_anim
        monkeypatch.setattr("gameforge_anim.QMessageBox.question",
                            lambda *a, **k: gameforge_anim.QMessageBox.Yes)
        v = win.anim_view
        d = win.doc_by_name("sprites.yaml")
        v.clip_pick.setCurrentIndex(v.clip_pick.findData("walk")); app.processEvents()
        win.anim_delete(); app.processEvents()
        assert "walk" not in d.data["families"]["knight"]
        win.undo(); app.processEvents()
        restored = d.data["families"]["knight"]["walk"]
        assert restored["frames"] == 2 and set(restored) == {"fps", "frames"}


# ═══════════════ the guardrail: one sheet, ever ════════════════════════════

class TestGuardrails:
    def test_an_authoring_session_writes_only_sprites_yaml(
            self, win, app, tmp_path, monkeypatch):
        """The editor's own rule, animation edition: a session of spinner
        edits, a New clip… and a Delete clip touches exactly one sheet —
        sprites.yaml — never the entities, levels, packs, teams or art."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_anim_tab(win, app)
        import gameforge_anim
        monkeypatch.setattr("gameforge_anim.QMessageBox.question",
                            lambda *a, **k: gameforge_anim.QMessageBox.Yes)
        before = {p.name: p.read_text(encoding="utf-8")
                  for p in (root / "settings").glob("*.yaml")}
        author_run(win, app, monkeypatch)                        # New clip… + spinners
        win.anim_view.fps_spin.setValue(10); app.processEvents()
        win.anim_delete(); app.processEvents()                   # delete 'run'
        # a persistent edit too (the create+delete above nets to zero —
        # undoable writes both ways, the file returns to its bytes)
        v = win.anim_view
        v.clip_pick.setCurrentIndex(v.clip_pick.findData("walk")); app.processEvents()
        v.fps_spin.setValue(9); app.processEvents()
        win.save(); app.processEvents()
        after = {p.name: p.read_text(encoding="utf-8")
                 for p in (root / "settings").glob("*.yaml")}
        changed = {k for k in after if before[k] != after[k]}
        assert changed == {"sprites.yaml"}


# ═══════════════ the done-when, browser-gated per engine ═══════════════════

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
                    reason="playwright (or any of its browsers) is not installed — the authored clip cannot play")
class TestTheAuthoredClipPlays:
    """VE3's done-when: an animation authored in the tab plays in the game
    after Build. The fixture authors a 'run' clip (fps 12, frames 2) on the
    knight entirely through the Animation tab, saves, builds, serves; the
    per-engine checks then read the built game: the DATA carries the
    authored clip, the runtime plays it on command (play + one frame step,
    synchronous — the game's own tick chooses its clips, game code's right)
    and the knight still walks with both frames, zero page errors."""

    @pytest.fixture(params=ENGINES)
    def page(self, request, tmp_path, monkeypatch):
        serve = pf_copy(tmp_path)
        add_run_art(serve)
        from gameforge_window import Main
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        win = Main()
        win.load(serve / "settings"); app.processEvents()
        open_anim_tab(win, app)
        author_run(win, app, monkeypatch, fps=12, frames=2)
        win.save(); app.processEvents()
        win.close()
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

    def test_the_authored_clip_plays_in_the_game(self, page):
        errors = page._test_errors

        # the built game's DATA carries the authored clip
        assert page.evaluate("DATA.sprites.families.knight.run.fps") == 12
        assert page.evaluate("DATA.sprites.families.knight.run.frames") == 2

        # the runtime plays it: play() shows frame 0 at once, one frame
        # step at the clip's own fps advances to the second frame
        keys = page.evaluate(
            "const k = window.STARTER.knight;"
            "k.play('run'); [k.anim.key, k.anim.frame(0.1)]")
        assert keys == ["knight_run_1", "knight_run_2"], keys

        # and the game itself still plays (the knight walks with both
        # frames — the authored catalog broke nothing)
        page.keyboard.down("ArrowRight")
        seen = set()
        for _ in range(6):
            page.wait_for_timeout(90)
            seen.add(page.evaluate("window.STARTER.animFrame"))
        page.keyboard.up("ArrowRight")
        assert seen == {"knight_walk_1", "knight_walk_2"}, seen

        assert not errors, errors
