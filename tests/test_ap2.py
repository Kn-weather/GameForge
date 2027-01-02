"""The AP2 suite (0.10.7, plan v4) — the Packs tab: a creature's brain
authored as behavior phrases, in priority order, with forms instead of
hand-written YAML.

One grammar, three consumers (the AP1 rule): the build validates every
phrase, engine/js/ai.js parses them at runtime, and the tab authors
them — the same closed vocabulary everywhere. The tab carries: the
drag-to-reorder behavior list (list order IS the priority — a
press-drag-release is ONE undoable write), the per-behavior parameter
form (behavior, teams, the number parameters, the condition dropdown —
a live preview, then Write phrase), New behavior… / Delete behavior,
New pack… with the id rules, the used-by reverse lookup, and build
errors that jump to the pack AND the behavior they name. The entity
ai: field's linked drop-down (G5's machinery) is verified here.

The plan's done-when — *the pet is made entirely in GameForge: entity
+ sprite + pack, Build, Play* — is the browser-gated class: a new pack
authored through the tab (a flee interrupt dragged above its follow),
a new entity row written through the editor's own insert(), Build,
and in the built game the creature spawns and follows the player, the
reordered phrases riding DATA. The reorder → YAML round-trip is covered
the same way the Layout tab's line-drag is."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "build"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ruamel.yaml.comments import CommentedMap                    # noqa: E402
from ruamel.yaml.scalarstring import SingleQuotedScalarString    # noqa: E402

STARTER_PF = REPO / "starter-platformer"
PY = sys.executable


def pf_copy(tmp_path):
    serve = tmp_path / "pf"
    shutil.copytree(STARTER_PF, serve)
    if (serve / "index.html").exists():
        (serve / "index.html").unlink()
    from util import make_start_first_steps, pin_reference_entities
    return pin_reference_entities(make_start_first_steps(serve))


def open_packs_tab(win, app):
    names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
    assert "Packs" in names, "the Packs tab must appear for a pack project"
    win.tabs.setCurrentIndex(names.index("Packs"))
    app.processEvents()
    assert win.on_packs()


def qmouse(kind, x, y):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    return QMouseEvent(kind, QPointF(x, y), QPointF(x, y),
                       Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)


def drag_row(rows, frm, to):
    """A real press-drag-release over the behavior list (the Layout
    tab's line-drag pattern): from row frm to row to."""
    from PySide6.QtCore import QEvent
    rows.mousePressEvent(qmouse(QEvent.MouseButtonPress, 40, frm * rows.ROW_H + 22))
    if to != frm:
        rows.mouseMoveEvent(qmouse(QEvent.MouseMove, 40, to * rows.ROW_H + 22))
    rows.mouseReleaseEvent(qmouse(QEvent.MouseButtonRelease, 40, to * rows.ROW_H + 22))


def author_pet_pack(win, app, monkeypatch, pid="loyal_pet2"):
    """A pet pack authored entirely through the tab: New pack… (its
    default 'wander radius 5'), the first row written to a follow, a
    second row added and written to a flee interrupt, then the flee
    DRAGGED above the follow (the priority the runtime will use)."""
    monkeypatch.setattr("gameforge_packs.QInputDialog.getText",
                        lambda *a, **k: (pid, True))
    win.packs_new(); app.processEvents()
    v = win.packs_view
    # row 0 (the default wander) -> follow players, distance 2
    v.beh_spin.setCurrentText("follow")
    v._team_btns["players"].setChecked(True)
    v.param_checks["radius"].setChecked(False)      # the loaded default's param goes
    v.param_checks["distance"].setChecked(True); v.param_spins["distance"].setValue(2)
    v._write_clicked(); app.processEvents()
    # a new row -> flee enemies when health_below 30 (the interrupt)
    win.packs_add_behavior(pid); app.processEvents()
    v.beh_spin.setCurrentText("flee")
    v._team_btns["players"].setChecked(False)
    v._team_btns["enemies"].setChecked(True)
    v.param_checks["distance"].setChecked(False)
    v.param_checks["radius"].setChecked(False)      # the loaded default's param goes
    v.cond_spin.setCurrentText("health_below"); v.cond_num.setValue(30)
    v._write_clicked(); app.processEvents()
    # the interrupt belongs ABOVE the follow — a real drag
    drag_row(v.rows, 1, 0); app.processEvents()
    return v


# ═══════════════════════════ the tab itself ════════════════════════════════

class TestTheTab:
    def test_the_tab_reflects_the_packs(self, win, app, tmp_path):
        """The picker shows the real sheets — one row per pack, the used-by
        reverse lookup names the creatures, the events display read-only."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
        assert names.index("Animation") < names.index("Packs")    # after it
        open_packs_tab(win, app)
        v = win.packs_view
        assert [v.pick.itemData(i) for i in range(v.pick.count())] == \
            ["pet_follow", "wolf_hunter"]
        v.pick.setCurrentIndex(0); app.processEvents()
        assert v.rows.rows == ["flee enemies when health_below 30",
                               "follow players distance 2"]      # file order = priority
        assert "pet_slime" in v.used_lab.text()                  # the reverse lookup
        v.pick.setCurrentIndex(1); app.processEvents()
        assert "wild_slime" in v.used_lab.text()
        assert "on_death" in v.events_lab.text()                 # events, read-only

    def test_a_pack_without_users_says_so(self, win, app, tmp_path, monkeypatch):
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_packs_tab(win, app)
        monkeypatch.setattr("gameforge_packs.QInputDialog.getText",
                            lambda *a, **k: ("lonely_pack", True))
        win.packs_new(); app.processEvents()
        assert "no entity" in win.packs_view.used_lab.text()


# ═══════════════ the reorder: one drag, one write, one undo ════════════════

class TestTheReorder:
    def test_a_drag_reorders_and_one_undo_reverts_it(self, win, app, tmp_path):
        """The plan's 'the suite covers a reorder → YAML round-trip the same
        way it covers the Layout tab's line-drag': a real press-drag-release
        over the list swaps the priority in ai_packs.yaml as ONE write — one
        Ctrl+Z reverts the whole move."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_packs_tab(win, app)
        v = win.packs_view
        d = win.doc_by_name("ai_packs.yaml")
        before = list(d.data["pet_follow"]["behaviors"])
        drag_row(v.rows, 1, 0)                        # the follow becomes top priority
        app.processEvents()
        assert list(d.data["pet_follow"]["behaviors"]) == before[::-1]
        assert len(d.undo) == 1
        win.undo(); app.processEvents()
        assert list(d.data["pet_follow"]["behaviors"]) == before

    def test_the_reordered_pack_round_trips_and_builds(self, win, app, tmp_path):
        """The saved file keeps the dialect's shape (the flow list of
        single-quoted phrases) in the NEW order, and --check accepts it."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_packs_tab(win, app)
        v = win.packs_view
        drag_row(v.rows, 1, 0); app.processEvents()
        win.save(); app.processEvents()
        text = (root / "settings" / "ai_packs.yaml").read_text(encoding="utf-8")
        assert "behaviors: ['follow players distance 2', 'flee enemies when health_below 30']" in text
        c = subprocess.run([PY, "build.py", "--check"], cwd=str(root),
                           capture_output=True, text=True)
        assert c.returncode == 0, c.stderr


# ═══════════════════ the parameter form (the closed grammar) ═══════════════

class TestTheForm:
    def test_the_form_loads_the_phrases_parse(self, win, app, tmp_path):
        """Selecting a row loads its parse: the behavior, the checked teams,
        the number parameters, the condition dropdown and its number —
        the closed vocabularies, exactly the runtime's grammar."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_packs_tab(win, app)
        v = win.packs_view
        v.pick.setCurrentIndex(v.pick.findData("wolf_hunter")); app.processEvents()
        assert v.beh_spin.currentText() == "attack"
        assert [t for t, b in v._team_btns.items() if b.isChecked()] == ["players", "allies"]
        assert v.cond_spin.currentText() == "target_within" and v.cond_num.value() == 20
        assert "preview: 'attack players allies when target_within 20'" in v.preview_lab.text()

    def test_write_phrase_is_one_undoable_write(self, win, app, tmp_path):
        """The form's draft replaces the selected row as ONE write — one
        Ctrl+Z reverts it — and the saved text round-trips the dialect."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_packs_tab(win, app)
        v = win.packs_view
        d = win.doc_by_name("ai_packs.yaml")
        v.pick.setCurrentIndex(v.pick.findData("wolf_hunter")); app.processEvents()
        v.beh_spin.setCurrentText("move_toward")     # attack -> move_toward, rest kept
        v._write_clicked(); app.processEvents()
        assert str(d.data["wolf_hunter"]["behaviors"][0]) == \
            "move_toward players allies when target_within 20"
        win.undo(); app.processEvents()
        assert str(d.data["wolf_hunter"]["behaviors"][0]) == \
            "attack players allies when target_within 20"
        win.save(); app.processEvents()
        text = (root / "settings" / "ai_packs.yaml").read_text(encoding="utf-8")
        assert "behaviors: ['attack players allies when target_within 20'," in text
        c = subprocess.run([PY, "build.py", "--check"], cwd=str(root),
                           capture_output=True, text=True)
        assert c.returncode == 0, c.stderr

    def test_an_invalid_draft_is_refused(self, win, app, tmp_path):
        """The build's own rules, caught before the sheet is touched: a
        teamless follow (and a teamless move_toward) is refused with the
        rule named — nothing written. An undeclared team is UNREACHABLE
        by construction: the form offers only the teams.yaml ids (the
        linked-drop-down idea, so picking can never name a missing id)."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_packs_tab(win, app)
        v = win.packs_view
        d = win.doc_by_name("ai_packs.yaml")
        before = list(d.data["pet_follow"]["behaviors"])
        for beh in ("follow", "move_toward"):
            v.pick.setCurrentIndex(v.pick.findData("pet_follow")); app.processEvents()
            for b in v._team_btns.values():
                b.setChecked(False)
            v.beh_spin.setCurrentText(beh)
            v._write_clicked(); app.processEvents()
            assert v.form_msg.isVisibleTo(v), "the rule must be named"
            assert "needs a team" in v.form_msg.text()
            assert list(d.data["pet_follow"]["behaviors"]) == before
            assert not d.dirty()

    def test_new_and_delete_behavior(self, win, app, tmp_path):
        """New behavior… appends a valid default at the END (the lowest
        priority); Delete behavior is undoable — and refused on the last
        row (the build requires at least one)."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_packs_tab(win, app)
        v = win.packs_view
        d = win.doc_by_name("ai_packs.yaml")
        win.packs_add_behavior("pet_follow"); app.processEvents()
        assert str(d.data["pet_follow"]["behaviors"][-1]) == "wander radius 5"
        assert v.rows.sel == 2                                   # selected to author
        win.packs_delete_behavior("pet_follow", 2); app.processEvents()
        assert len(d.data["pet_follow"]["behaviors"]) == 2
        win.undo(); app.processEvents()
        assert len(d.data["pet_follow"]["behaviors"]) == 3       # Ctrl+Z restores
        for _ in range(2):
            win.packs_delete_behavior("pet_follow", len(d.data["pet_follow"]["behaviors"]) - 1)
            app.processEvents()
        assert len(d.data["pet_follow"]["behaviors"]) == 1
        win.packs_delete_behavior("pet_follow", 0); app.processEvents()
        assert len(d.data["pet_follow"]["behaviors"]) == 1       # the last row stays


# ═══════════════════════════ New pack… ═════════════════════════════════════

class TestNewPack:
    def test_a_new_pack_lands_in_the_dialect_shape(self, win, app, tmp_path, monkeypatch):
        """New pack… writes a well-formed entry — a snake_case id, a
        single-quoted display name, a FLOW list with one single-quoted
        phrase — selected and authorable immediately, and the build
        accepts the project with it."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_packs_tab(win, app)
        monkeypatch.setattr("gameforge_packs.QInputDialog.getText",
                            lambda *a, **k: ("guard_dog", True))
        win.packs_new(); app.processEvents()
        d = win.doc_by_name("ai_packs.yaml")
        assert d.data["guard_dog"]["name"] == "Guard Dog"
        assert list(d.data["guard_dog"]["behaviors"]) == ["wander radius 5"]
        assert win.packs_view.pick.currentData() == "guard_dog"
        assert win.packs_view.rows.rows == ["wander radius 5"]
        win.save(); app.processEvents()
        text = (root / "settings" / "ai_packs.yaml").read_text(encoding="utf-8")
        assert "guard_dog:\n  name: 'Guard Dog'\n  behaviors: ['wander radius 5']" in text
        c = subprocess.run([PY, "build.py", "--check"], cwd=str(root),
                           capture_output=True, text=True)
        assert c.returncode == 0, c.stderr

    def test_rejected_ids_touch_nothing(self, win, app, tmp_path, monkeypatch):
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_packs_tab(win, app)
        d = win.doc_by_name("ai_packs.yaml")
        before = len(d.undo)
        for bad in ("Not-An-Id", "pet_follow"):
            monkeypatch.setattr("gameforge_packs.QInputDialog.getText",
                                lambda *a, _b=bad, **k: (_b, True))
            win.packs_new(); app.processEvents()
            assert "Not-An-Id" not in d.data
        assert len(d.undo) == before


# ═══════════════ the entity ai: drop-down (G5, verified) ═══════════════════

class TestTheLinkedAiDropdown:
    def test_the_ai_field_offers_the_pack_ids(self, win, app, tmp_path):
        """The plan's 'entity ai: linked dropdown' — G5's learned linkage
        already carries it: a field whose values are pack ids offers the
        pack ids, so picking can never name a missing pack."""
        from PySide6.QtWidgets import QComboBox
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
        win.tabs.setCurrentIndex(names.index("Entities")); app.processEvents()
        win.fill_list(select=("pet_slime",)); app.processEvents()
        offered = None
        for cb in win.fields.viewport().findChildren(QComboBox):
            items = [cb.itemText(i) for i in range(cb.count())]
            if "pet_follow" in items:
                offered = items
                break
        assert offered is not None, "the ai: field must offer the pack ids"
        assert "wolf_hunter" in offered


# ═══════════════ build errors jump to the pack and behavior ════════════════

class TestTheBuildErrorJumps:
    def test_a_phrase_error_lands_on_the_pack_and_row(self, win, app, tmp_path):
        """The plan's 'build errors that jump to the pack and behavior they
        name': a failed build's output names ai_packs.yaml: <pack>: '<phrase>'
        — the jump switches to the Packs tab, selects the pack, and the
        broken row."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_packs_tab(win, app)
        win.out.setPlainText(
            "BUILD FAILED - ai_packs.yaml: pet_follow: 'flee enemies when health_below 30': "
            "team 'enemies' is not declared in teams.yaml")
        win.jump("ai_packs.yaml", None); app.processEvents()
        assert win.on_packs()
        v = win.packs_view
        assert v.pick.currentData() == "pet_follow"
        assert v.rows.sel == 0 and \
            str(v.rows.rows[0]) == "flee enemies when health_below 30"

    def test_a_real_phrase_error_routes_the_same_way(self, win, app, tmp_path):
        """The real build's own failure text (not a hand-fed one) routes to
        the tab too: a phrase naming an undeclared team fails --check, and
        the editor's jump parses that output."""
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        open_packs_tab(win, app)
        from gameforge_core import yaml, dump
        p = root / "settings" / "ai_packs.yaml"
        data = yaml.load(p.read_text(encoding="utf-8"))
        data["pet_follow"]["behaviors"][0] = SingleQuotedScalarString(
            "flee barbarians when health_below 30")
        p.write_text(dump(data), encoding="utf-8")
        win.reload(); app.processEvents()                     # discard_ok? no dirty docs
        c = subprocess.run([PY, "build.py", "--check"], cwd=str(root),
                           capture_output=True, text=True)
        assert c.returncode != 0 and "barbarians" in c.stderr
        win.out.setPlainText(c.stderr.strip())
        win.jump("ai_packs.yaml", None); app.processEvents()
        assert win.on_packs()
        assert win.packs_view.pick.currentData() == "pet_follow"
        assert win.packs_view.rows.sel == 0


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
                    reason="playwright (or any of its browsers) is not installed — the pet cannot play")
class TestThePetMadeEntirelyInGameForge:
    """AP2's done-when: the pet is made entirely in GameForge — entity +
    sprite + pack, Build, Play. The fixture authors a NEW pack through the
    tab's own flow (New pack…, the form's writes, a real drag to put the
    flee interrupt above the follow) and a NEW entity row through the
    editor's own insert() (the same writer the Entities tab's Add entity
    runs), saves, builds; the per-engine checks then watch the built game:
    the pack rides DATA in the dragged order, the creature spawns and
    follows the player. Zero page errors through it all."""

    NEW_ENTITY_FIELDS = {
        "name": "Loyal Pet Two",
        "sprite": "slime_idle_1",
        "ai": "loyal_pet2",
        "team": "allies",
        "x": 320,
        "y": 576,
        "size": 32,
        "health": 60,
        "speed": 200,
    }

    @pytest.fixture(params=ENGINES)
    def page(self, request, tmp_path, monkeypatch):
        serve = pf_copy(tmp_path)
        from PySide6.QtWidgets import QApplication
        from gameforge_window import Main
        app = QApplication.instance() or QApplication([])
        win = Main()
        win.load(serve / "settings"); app.processEvents()
        open_packs_tab(win, app)
        author_pet_pack(win, app, monkeypatch)          # the pack, via the tab
        # the entity, via the editor's own writer (the Add-entity path)
        names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
        win.tabs.setCurrentIndex(names.index("Entities")); app.processEvents()
        row = CommentedMap()
        for k, v in self.NEW_ENTITY_FIELDS.items():
            row[k] = SingleQuotedScalarString(v) if isinstance(v, str) else v
        monkeypatch.setattr("gameforge_editor.QInputDialog.getText",
                            lambda *a, **k: ("second_pet2", True))
        monkeypatch.setattr("gameforge_editor.QMessageBox.warning",
                            lambda *a, **k: None)
        win.insert((), row, "second_pet2"); app.processEvents()
        assert "second_pet2" in win.doc_by_name("entities.yaml").data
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
            pg.wait_for_function("window.STARTER && window.STARTER.knight && window.STARTER.second_pet2")
            pg.evaluate("Save.hardReset()")
            pg.evaluate("document.getElementById('again').click()")
            pg._test_errors = errors
            yield pg
            browser.close()
        proc.terminate()
        proc.wait(timeout=10)

    def test_the_pet_spawns_and_follows(self, page):
        errors = page._test_errors

        # the pack rides DATA in the dragged order: the interrupt first
        behaviors = page.evaluate("DATA.ai_packs.loyal_pet2.behaviors")
        assert behaviors == ["flee enemies when health_below 30",
                             "follow players distance 2"], behaviors

        # THE PET: made entirely in GameForge, it exists and follows
        pet = page.evaluate("window.STARTER.second_pet2")
        assert pet, "the editor-made creature must spawn"
        page.wait_for_timeout(400)          # the brain thinks at 8 Hz - let a think fire
        x0 = page.evaluate("Math.round(window.STARTER.second_pet2.x)")
        assert x0 < 320, "it must already be moving toward the player"

        assert not errors, errors
