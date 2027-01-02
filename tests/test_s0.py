"""The S0 suite.

Part 1 — the baseline: the 58-check headless run from the step-1 report,
ported 1:1 (check IDs in the comments). It pins the behaviour that already
worked, so a fix can never quietly break it.

Part 2 — the regressions: one test per S0 fix, each of which fails on the
0.9 baseline and passes on 0.9.1. The W2 (transactional assets undo) finding
is deferred by owner decision, so its test pins the documented two-undo
recovery instead of the half-reverted middle state.
"""
import os, sys
from pathlib import Path

import pytest
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication, QLineEdit, QMessageBox, QToolBar

import gameforge as gf
from conftest import CALLS, SCRIPT, SAMPLE
import util
from util import fresh, make_game, make_assets_game, make_png, find_top, select, \
    field_widget, edit_field, spin, status

REPO = Path(__file__).resolve().parents[1]


# ═══ Part 1 — the baseline (ported; IDs match the step-1 run record) ═════════

class TestStartup:
    def test_startup_no_folder(self, win, app):                    # B-01
        app.processEvents()
        assert win.windowTitle().startswith("GameForge")

    def test_project_no_folder_is_a_message(self, win, app):       # B-02 -> r_C3b
        win.project()
        app.processEvents()
        assert any(c[0] == "information" and c[1] == "Project" for c in CALLS["mb"])

    def test_load_missing_folder_is_a_message(self, win, app, tmp_path):   # B-03 -> r_C3a
        gone = tmp_path / "definitely_not_here"
        win.load(gone)
        app.processEvents()
        assert any(c[0] == "warning" and c[1] == "Open folder" for c in CALLS["mb"])
        assert win.folder is None            # state intact, no half-loaded mess

    def test_missing_last_folder_stays_closed(self, win, app, tmp_path):   # B-04
        gone = tmp_path / "gone"
        gf.HOME.mkdir(parents=True, exist_ok=True)
        gf.CONFIG.write_text(str(gone), encoding="utf-8")
        last = Path(gf.CONFIG.read_text(encoding="utf-8").strip())
        assert not last.is_dir()             # the is_dir() guard skips the load

    def test_damaged_profile_reported(self, win, app, tmp_path):   # B-05 -> r_W10
        import hashlib
        s1 = fresh(tmp_path, "s1", src=SAMPLE)
        tag = hashlib.sha1(str(s1.resolve()).encode()).hexdigest()[:6]
        gf.PROFILES.mkdir(parents=True, exist_ok=True)
        (gf.PROFILES / f"{s1.name}-{tag}.yaml").write_text("game: [unclosed\n", encoding="utf-8")
        win.load(s1)
        app.processEvents()
        assert win.tabs.count() == 2                 # folder still loads…
        assert win.profile.load_error                # …the damage is known…
        assert "could not be read" in status(win)    # …and said, not silent


class TestLoading:
    def test_sample_tabs(self, win, app, tmp_path):                # C-01
        win.load(fresh(tmp_path, "s", src=SAMPLE))
        app.processEvents()
        assert win.tabs.count() == 2 and win.tabs.tabText(0) == "Characters" and win.tabs.tabText(1) == "Pets"

    def test_empty_folder(self, win, app, tmp_path):               # C-02
        win.load(fresh(tmp_path, "empty"))
        app.processEvents()
        assert win.tabs.count() == 0

    def test_broken_file_error_tab(self, win, app, tmp_path):      # C-03
        bad = fresh(tmp_path, "bad", {"broken.yaml": "wolf: [unclosed\n"})
        win.load(bad)
        app.processEvents()
        d = {x.path.name: x for x in win.docs}["broken.yaml"]
        assert d.error and "unclosed" in bad.joinpath("broken.yaml").read_text()

    def test_wrong_encoding_error_tab(self, win, app, tmp_path):   # C-04
        bad = fresh(tmp_path, "enc")
        (bad / "latin.yaml").write_bytes(b"caf\xe9: 1\n")
        win.load(bad)
        app.processEvents()
        d = {x.path.name: x for x in win.docs}["latin.yaml"]
        assert d.error and (bad / "latin.yaml").read_bytes() == b"caf\xe9: 1\n"

    def test_schema_ignored(self, win, app, tmp_path):             # C-05
        win.load(fresh(tmp_path, "sch", {"schema.yaml": "ignored: true\n", "keep.yaml": "a: 1\n"}))
        app.processEvents()
        assert [d.path.name for d in win.docs] == ["keep.yaml"]

    def test_assets_tab_synthetic(self, win, app, tmp_path):       # C-07 shape
        _, s = make_assets_game(tmp_path)
        win.load(s)
        app.processEvents()
        assert win.assets_ok and win.tabs.count() == 5 and win.tabs.tabText(3) == "Assets" \
            and win.tabs.tabText(4) == "Animation"   # VE3: the catalog's families earn the tab

    def test_wrong_shape_trio_disables_assets(self, win, app, tmp_path):   # C-12 -> r_C1
        shape = fresh(tmp_path, "shapegame/settings",
                      files={"graphics.yaml": "sprites: {}\n", "audio.yaml": "audio: {}\n",
                             "sprites.yaml": "foo: 1\n"})
        (shape.parent / "build.py").write_text("print('x')\n")
        win.load(shape)
        app.processEvents()
        assert not win.assets_ok and win.tabs.count() == 3    # no Assets tab…
        assert "Assets page is off" in status(win)            # …and it says why
        for i in range(win.tabs.count()):                     # switching is safe
            win.tabs.setCurrentIndex(i); app.processEvents()

    def test_bad_manifest_rows_no_crash(self, win, app, tmp_path):          # -> r_C5
        root = fresh(tmp_path, "rowsgame")
        (root / "build.py").write_text("print('x')\n")
        s = root / "settings"; s.mkdir()
        (s / "graphics.yaml").write_text(
            "sprites:\n  bat_1: 'just a string'\n"
            "  bat_2: {file: 'x.png', size: 'big', format: 'png'}\n", encoding="utf-8")
        (s / "audio.yaml").write_text(
            "audio:\n  cue_a: 'not a mapping either'\n"
            "  cue_b: {file: 'x.ogg', size: 4, format: 'ogg', channel: 'effects'}\n", encoding="utf-8")
        (s / "sprites.yaml").write_text(
            "families:\n  bat:\n    flick: {frames: 2}\nmodels: {}\nstatics: []\n", encoding="utf-8")
        win.load(s)
        app.processEvents()
        assert win.assets_ok                      # shape is right…
        win.tabs.setCurrentIndex(len(win.docs)); app.processEvents()
        leaf = None
        top = win.names.topLevelItem(0)
        for j in range(top.childCount()):
            for k in range(top.child(j).childCount()):
                if top.child(j).child(k).text(0) == "bat_1":
                    leaf = top.child(j).child(k)
        assert leaf is not None
        win.names.setCurrentItem(leaf); app.processEvents()      # …rows are guarded
        texts = [win.fields.topLevelItem(i).text(0) for i in range(win.fields.topLevelItemCount())]
        assert "Unreadable" in texts
        sel2 = None
        for j in range(top.childCount()):
            for k in range(top.child(j).childCount()):
                if top.child(j).child(k).text(0) == "bat_2":
                    sel2 = top.child(j).child(k)
        win.names.setCurrentItem(sel2); app.processEvents()
        sizes = " ".join(win.fields.topLevelItem(i).text(1)
                         for i in range(win.fields.topLevelItemCount()))
        assert "0 bytes" in sizes               # a non-numeric size shows as 0, no crash


class TestRefDialect:
    def test_three_part_live_ref(self, tmp_path):                  # D-R1 + D-R6
        f = fresh(tmp_path, "refs", {"refs.yaml": "ok:\n  cd: {balance.cooldowns.battle_fervor_speed}\n"})
        doc = gf.Doc(f / "refs.yaml")
        v = doc.data["ok"]["cd"]
        assert isinstance(v, str) and "balance.cooldowns.battle_fervor_speed" in gf.display(v)
        assert str(gf.convert(None, "{a.b.c}")) == "<<REF:a.b.c>>"
        assert not doc.ref_notes                   # the marked shape warns nothing

    def test_unmarked_shapes_warn_and_are_left_alone(self, win, app, tmp_path):   # D-R2..R5
        # Full dialect handling is an owner decision (deferred with W9/W2-class
        # findings); 0.9.1 is warning-only — the file must load and warn.
        f = fresh(tmp_path, "loose", {"refs.yaml":
            "ok:\n  cd: {balance.cooldowns.battle_fervor_speed}\n"
            "x:\n  cd: {a.b.c.d}\n  lst:\n    - {a.b.c}\n  two: {a.b}\n"})
        doc = gf.Doc(f / "refs.yaml")
        assert [r for _, r in doc.ref_notes] == ["a.b.c.d", "a.b.c", "a.b"]
        win.load(f)
        app.processEvents()
        assert "does not mark" in status(win)
        assert any(r[0] == "WARNING" and "not the marked 3-part" in r[1] for r in gf.LOG.buf)

    def test_typed_non_live_ref_warned(self, win, app, tmp_path):  # D-R7 -> r_ref
        s = fresh(tmp_path, "s", src=SAMPLE)
        win.load(s)
        app.processEvents()
        select(win, "hero", app)
        assert edit_field(win, app, "name", "{a.b.c.d}")
        assert str(win.docs[0].data["hero"]["name"]) == "{a.b.c.d}"   # stored as text…
        assert "only 3-part" in status(win)                          # …and said so


class TestSavingSafety:
    def test_no_edit_save_no_bytes(self, win, app, tmp_path):      # D-01
        s = fresh(tmp_path, "s", src=SAMPLE)
        win.load(s)
        before = {p.name: p.read_bytes() for p in s.glob("*.yaml")}
        win.save(); app.processEvents()
        assert all(p.read_bytes() == before[p.name] for p in s.glob("*.yaml"))

    def test_edit_save_fidelity_undo_redo_reload(self, win, app, tmp_path):   # D-02..D-08
        s = fresh(tmp_path, "s", src=SAMPLE)
        win.load(s)
        app.processEvents()
        orig = (s / "characters.yaml").read_bytes()
        win.tabs.setCurrentIndex(0); app.processEvents()
        select(win, "hero", app)
        assert edit_field(win, app, "hp", "120")
        assert win.docs[0].data["hero"]["hp"] == 120 and win.docs[0].dirty()
        win.save(); app.processEvents()
        disk = (s / "characters.yaml").read_text()
        assert "hp: 120" in disk and (s / "pets.yaml").read_bytes() == \
            fresh(tmp_path, "chk", src=SAMPLE).joinpath("pets.yaml").read_bytes()
        diff = [l for l in disk.splitlines() if l.strip() and l not in orig.decode().splitlines()]
        assert diff == ["  hp: 120"]              # exactly the edited line differs
        win.undo(); app.processEvents()
        assert win.docs[0].data["hero"]["hp"] == 100
        win.redo(); app.processEvents()
        assert win.docs[0].data["hero"]["hp"] == 120
        win.reload(); app.processEvents()
        assert win.docs[0].data["hero"]["hp"] == 120

    def test_duplicate_delete_copy_paste(self, win, app, tmp_path):    # D-09..D-13
        s = fresh(tmp_path, "s", src=SAMPLE)
        win.load(s)
        app.processEvents()
        win.tabs.setCurrentIndex(1); app.processEvents()
        select(win, "wolf", app)
        SCRIPT["getText"].append(("wolf_copy", True))
        win.duplicate(); app.processEvents()
        assert "wolf_copy" in win.docs[1].data
        select(win, "wolf_copy", app)
        win.delete(); app.processEvents()
        assert "wolf_copy" not in win.docs[1].data
        select(win, "wolf", app)
        win.copy(); app.processEvents()
        assert win.clip and win.clip[0] == "entity" and win.clip[1] == "wolf"
        win.tabs.setCurrentIndex(0); app.processEvents()
        SCRIPT["getText"].append(("hero_pet", True))
        win.paste(); app.processEvents()
        assert "hero_pet" in win.docs[0].data
        select(win, "hero_pet", app)
        SCRIPT["getItem"].append(("hp", True))
        win.add_field(); app.processEvents()
        assert "hp" in win.docs[0].data["hero_pet"]

    def test_new_file_add_entity_save(self, win, app, tmp_path):       # D-14..D-16
        s = fresh(tmp_path, "s", src=SAMPLE)
        win.load(s)
        SCRIPT["getText"].append(("new_data.yaml", True))
        win.new_file(); app.processEvents()
        assert win.tabs.count() == 3 and win.docs[2].dirty()
        win.tabs.setCurrentIndex(2); app.processEvents()
        SCRIPT["getText"].append(("first_entry", True))
        win.add(); app.processEvents()
        assert "first_entry" in win.docs[2].data
        win.save(); app.processEvents()
        assert (s / "new_data.yaml").is_file()

    def test_save_as_copy(self, win, app, tmp_path):                   # D-17
        s = fresh(tmp_path, "s", src=SAMPLE)
        win.load(s)
        win.tabs.setCurrentIndex(0); app.processEvents()
        before = (s / "characters.yaml").read_bytes()
        SCRIPT["getText"].append(("characters_copy.yaml", True))
        win.save_as(); app.processEvents()
        assert (s / "characters_copy.yaml").is_file() and (s / "characters.yaml").read_bytes() == before

    def test_backup_and_restore(self, win, app, tmp_path):             # D-18, D-19
        import hashlib
        s = fresh(tmp_path, "s3", src=SAMPLE)
        win.load(s)
        win.tabs.setCurrentIndex(0); app.processEvents()
        select(win, "hero", app)
        edit_field(win, app, "hp", "777")
        win.save(); app.processEvents()
        tag = hashlib.sha1(str(s.resolve()).encode()).hexdigest()[:6]
        stamps = sorted(p for p in (gf.BACKUPS / f"{s.name}-{tag}").iterdir() if p.is_dir())
        assert stamps and all((stamps[-1] / f.name).is_file() for f in s.glob("*.yaml"))
        SCRIPT["getDir"].append(str(stamps[-1]))
        win.restore(); app.processEvents()
        assert win.docs[0].data["hero"]["hp"] == 100

    def test_outside_change_refused(self, win, app, tmp_path):         # D-20
        s = fresh(tmp_path, "s4", src=SAMPLE)
        win.load(s)
        win.tabs.setCurrentIndex(0); app.processEvents()
        select(win, "hero", app)
        edit_field(win, app, "hp", "555")
        (s / "characters.yaml").write_text(
            (s / "characters.yaml").read_text().replace("hp: 100", "hp: 999"), encoding="utf-8")
        win.save(); app.processEvents()
        assert any(c[0] == "critical" and "changed outside" in c[2] for c in CALLS["mb"])
        assert "hp: 999" in (s / "characters.yaml").read_text()

    def test_new_file_external_clash_refused(self, win, app, tmp_path):   # D-21 -> r_newfile
        s = fresh(tmp_path, "s5", src=SAMPLE)
        win.load(s)
        SCRIPT["getText"].append(("clash.yaml", True))
        win.new_file(); app.processEvents()
        win.tabs.setCurrentIndex(2); app.processEvents()
        SCRIPT["getText"].append(("mine", True))
        win.add(); app.processEvents()
        (s / "clash.yaml").write_text("external: 'content'\n", encoding="utf-8")
        win.save(); app.processEvents()
        assert (s / "clash.yaml").read_text() == "external: 'content'\n"
        assert any(c[0] == "critical" and "another program" in c[2] for c in CALLS["mb"])

    def test_pending_edit_survives_undo(self, win, app, tmp_path):     # -> r_D2
        s = fresh(tmp_path, "s6", src=SAMPLE)
        win.load(s)
        win.tabs.setCurrentIndex(0); app.processEvents()
        select(win, "hero", app)
        w = field_widget(win, "hp")
        assert isinstance(w, QLineEdit)
        w.setFocus(); app.processEvents()
        assert QApplication.focusWidget() is w
        w.setText("120")                       # typed, NOT committed (no focus-out)
        assert win.docs[0].data["hero"]["hp"] == 100
        win.undo(); app.processEvents()        # commit() must flush the edit first
        assert win.docs[0].data["hero"]["hp"] == 100
        win.redo(); app.processEvents()        # …so redo can bring it back
        assert win.docs[0].data["hero"]["hp"] == 120

    def test_restore_asks_before_discarding_pending_edit(self, win, app, tmp_path):   # -> r_D2b (0.9.2)
        s = fresh(tmp_path, "s6b", src=SAMPLE)
        win.load(s)
        win.tabs.setCurrentIndex(0); app.processEvents()
        select(win, "hero", app)
        w = field_widget(win, "hp")
        assert isinstance(w, QLineEdit)
        w.setFocus(); app.processEvents()
        assert QApplication.focusWidget() is w
        w.setText("120")                       # typed, NOT committed (no focus-out)
        assert win.docs[0].data["hero"]["hp"] == 100
        b = fresh(tmp_path, "b6b")             # a real backup folder, as Restore would pick
        (b / "characters.yaml").write_text("hero: {name: 'Hero', hp: 90}\n", encoding="utf-8")
        (b / "pets.yaml").write_text("wolf: {name: 'Wolf'}\n", encoding="utf-8")
        SCRIPT["getDir"].append(str(b))
        win.restore(); app.processEvents()     # commit() must flush the edit first…
        assert any(c[:2] == ("question", "Unsaved changes") for c in CALLS["mb"])   # …so the guard can warn
        assert win.docs[0].data["hero"]["hp"] == 90            # the picked backup won, on the record

    def test_save_failure_refused_clean(self, win, app, tmp_path):     # -> r_W1a
        s = fresh(tmp_path, "s7", src=SAMPLE)
        win.load(s)
        win.tabs.setCurrentIndex(0); app.processEvents()
        select(win, "hero", app)
        edit_field(win, app, "hp", "321")
        blocker = s / "characters.tmp"          # a directory squatting on the temp name
        blocker.mkdir()
        try:
            win.save(); app.processEvents()
            assert any(c[0] == "critical" and "Save failed" in c[1] for c in CALLS["mb"])
            assert "hp: 100" in (s / "characters.yaml").read_text()   # untouched
        finally:
            blocker.rmdir()

    def test_stale_tmp_swept_on_load(self, win, app, tmp_path):        # -> r_W1b
        s = fresh(tmp_path, "s8", src=SAMPLE)
        (s / "characters.tmp").write_text("half-written", encoding="utf-8")
        (s / "unrelated.tmp").write_text("someone else's", encoding="utf-8")
        win.load(s)
        app.processEvents()
        assert not (s / "characters.tmp").exists()    # ours: swept
        assert (s / "unrelated.tmp").exists()         # not ours: untouched

    def test_config_stores_absolute_path(self, win, app, tmp_path, monkeypatch):   # -> r_W4
        parent = tmp_path / "parent"
        parent.mkdir()
        s = fresh(parent, "settings", src=SAMPLE)
        monkeypatch.chdir(tmp_path)
        win.load(Path("parent") / "settings")   # a RELATIVE path in
        app.processEvents()
        saved = gf.CONFIG.read_text(encoding="utf-8").strip()
        assert Path(saved).is_absolute() and Path(saved) == s.resolve()


class TestBuildPlay:
    def test_build_runs_and_streams(self, win, app, tmp_path):        # E-01
        root, s = make_game(tmp_path, "g_ok",
            "import time\nprint('step 1')\ntime.sleep(0.2)\nprint('done')\n",
            {"balance.yaml": "a: 1\n"})
        win.load(s)
        win.profile.build_cmd = "python build.py"; win.profile.build_dir = str(root)
        win.build(); spin(app)
        out = win.out.toPlainText()
        assert "step 1" in out and "done" in out and win.proc is None

    def test_build_no_command_explains(self, win, app, tmp_path):     # E-02
        win.load(fresh(tmp_path, "s", src=SAMPLE))
        win.build(); app.processEvents()
        assert any(c[0] == "information" and c[1] == "Build" for c in CALLS["mb"])

    def test_failed_start_leaves_build_usable(self, win, app, tmp_path):   # -> r_C2
        root, s = make_game(tmp_path, "g_dead", "print('x')\n", {"balance.yaml": "a: 1\n"})
        win.load(s)
        win.profile.build_cmd = "definitely_not_a_command_xyz"; win.profile.build_dir = str(root)
        win.build(); spin(app, 1500)                 # FailedToStart is immediate; the status note lives 8 s
        assert win.proc is None                                  # cleaned up…
        assert "could not start" in win.out.toPlainText()        # …explained…
        assert "Build failed to start" in status(win)
        assert any(r[0] == "ERROR" and "build" in r[1] for r in gf.LOG.buf)   # …logged
        root2, s2 = make_game(tmp_path, "g_alive", "print('still works')\n", {"balance.yaml": "a: 1\n"})
        win.load(s2)
        win.profile.build_cmd = "python build.py"; win.profile.build_dir = str(root2)
        win.build(); spin(app)
        assert "still works" in win.out.toPlainText()            # Build is alive again

    def test_failing_build_jumps_to_entity(self, win, app, tmp_path):   # E-03, E-04
        root, s = make_game(tmp_path, "g_fail",
            "print('ValueError in settings/mobs.yaml near line 5: unknown chassis')\nraise SystemExit(1)\n",
            {"mobs.yaml": "bat:\n  name: Bat\n  hp: 3\ngolem:\n  name: Golem\n  hp: 9\n"})
        win.load(s)
        win.profile.build_cmd = "python build.py"; win.profile.build_dir = str(root)
        win.build(); spin(app)
        assert win.tabs.tabText(win.tabs.currentIndex()) == "Mobs"
        sel = win.names.currentItem()
        assert sel is not None and sel.text(0).split("  \u2014")[0].strip() == "golem"
        assert any(r[0] == "ERROR" and "exit 1" in r[1] for r in gf.LOG.buf)  # build failures logged

    def test_manifest_failure_jumps_to_assets_key(self, win, app, tmp_path):   # E-05
        root = fresh(tmp_path, "g_assets_jump")
        (root / "build.py").write_text(
            "print('graphics.yaml: bat_walk_3: bytes are not a PNG (refusing)')\nraise SystemExit(1)\n",
            encoding="utf-8")
        s = root / "settings"; s.mkdir()
        (s / "graphics.yaml").write_text(
            "sprites:\n  bat_1: {file: 'a/b.png', size: 5, format: 'png'}\n", encoding="utf-8")
        (s / "audio.yaml").write_text(
            "audio:\n  cue_a: {file: 'a.ogg', size: 4, format: 'ogg', channel: 'effects'}\n", encoding="utf-8")
        (s / "sprites.yaml").write_text(
            "families:\n  bat:\n    flick: {frames: 1}\n    walk: {frames: 3, fps: 8}\nmodels: {}\nstatics: []\n",
            encoding="utf-8")
        win.load(s)
        win.profile.build_cmd = "python build.py"; win.profile.build_dir = str(root)
        win.build(); spin(app)
        assert win.tabs.currentIndex() == len(win.docs)
        assert win.asset_selection() == ("frame", "bat_walk_3")

    def test_replace_same_file_is_a_message(self, win, app, tmp_path):   # E-06 -> r_C4a
        root, s = make_assets_game(tmp_path)
        win.load(s)
        win.tabs.setCurrentIndex(len(win.docs)); app.processEvents()
        leaf = None
        top = win.names.topLevelItem(0)
        for j in range(top.childCount()):
            for k in range(top.child(j).childCount()):
                if top.child(j).child(k).text(0) == "bat_1":
                    leaf = top.child(j).child(k)
        assert leaf is not None
        win.names.setCurrentItem(leaf); app.processEvents()
        SCRIPT["getOpen"].append(str(root / "assets_src/sprites/bat/bat_1.png"))
        win.replace_file(); app.processEvents()
        assert any(c[0] == "information" and "already the file" in c[2] for c in CALLS["mb"])
        entry = win.doc_by_name("graphics.yaml").data["sprites"]["bat_1"]
        assert entry["size"] == 5                        # row untouched

    def test_replace_unreadable_pick_refused(self, win, app, tmp_path):   # -> r_C4b
        root, s = make_assets_game(tmp_path)
        win.load(s)
        win.tabs.setCurrentIndex(len(win.docs)); app.processEvents()
        leaf = None
        top = win.names.topLevelItem(0)
        for j in range(top.childCount()):
            for k in range(top.child(j).childCount()):
                if top.child(j).child(k).text(0) == "bat_1":
                    leaf = top.child(j).child(k)
        win.names.setCurrentItem(leaf); app.processEvents()
        SCRIPT["getOpen"].append(str(root))             # a directory is not a readable file
        win.replace_file(); app.processEvents()
        assert any(c[0] == "warning" and "could not be read" in c[2] for c in CALLS["mb"])

    def test_add_frame_and_two_step_undo(self, win, app, tmp_path):   # E-07..E-09 (W2 deferred)
        root, s = make_assets_game(tmp_path)
        win.load(s)
        win.tabs.setCurrentIndex(len(win.docs)); app.processEvents()
        SCRIPT["getItem"].append(("walk", True))
        SCRIPT["getOpen"].append(str(root / "assets_src/sprites/bat/bat_1.png"))
        win.add_asset_key("frame", "bat"); app.processEvents()
        gfx = win.doc_by_name("graphics.yaml"); spr = win.doc_by_name("sprites.yaml")
        assert "bat_walk_4" in gfx.data["sprites"]
        assert spr.data["families"]["bat"]["walk"]["frames"] == 4
        # W2 (one-undo-pairing) is deferred by owner decision: two undos revert both halves.
        win.undo(); app.processEvents()
        win.undo(); app.processEvents()
        assert "bat_walk_4" not in gfx.data["sprites"]
        assert spr.data["families"]["bat"]["walk"]["frames"] == 3

    def test_add_frame_collision_refused(self, win, app, tmp_path):    # -> r_D1
        root, s = make_assets_game(tmp_path)
        (s / "graphics.yaml").write_text(
            "sprites:\n"
            "  bat_1: {file: 'assets_src/sprites/bat/bat_1.png', size: 5, format: 'png'}\n"
            "  bat_walk_1: {file: 'assets_src/sprites/bat/bat_walk_1.png', size: 5, format: 'png'}\n"
            "  bat_walk_4: {file: 'assets_src/sprites/bat/bat_walk_4.png', size: 7, format: 'png'}\n",
            encoding="utf-8")
        win.load(s)
        win.tabs.setCurrentIndex(len(win.docs)); app.processEvents()
        SCRIPT["getItem"].append(("walk", True))
        SCRIPT["getOpen"].append(str(root / "assets_src/sprites/bat/bat_1.png"))
        win.add_asset_key("frame", "bat"); app.processEvents()
        assert any(c[0] == "warning" and "bat_walk_4 already exists" in c[2] for c in CALLS["mb"])
        gfx = win.doc_by_name("graphics.yaml"); spr = win.doc_by_name("sprites.yaml")
        assert gfx.data["sprites"]["bat_walk_4"]["size"] == 7       # the row was NOT replaced
        assert spr.data["families"]["bat"]["walk"]["frames"] == 3   # the count was NOT bumped

    def test_build_tail_captured(self, win, app, tmp_path):            # E-10
        root, s = make_game(tmp_path, "g_tail",
            "import sys\n" + "".join(f"print('line {i}')\n" for i in range(60))
            + "sys.stdout.flush()\nprint('TAIL_MARKER_7f3a')\nsys.stdout.flush()\nimport os\nos._exit(0)\n",
            {"balance.yaml": "a: 1\n"})
        win.load(s)
        win.profile.build_cmd = "python build.py"; win.profile.build_dir = str(root)
        win.build(); spin(app, 20000)
        assert "TAIL_MARKER_7f3a" in win.out.toPlainText()

    def test_play(self, win, app, tmp_path):                           # E-11, E-12
        root, s = make_game(tmp_path, "g_play", "print('ok')\n", {"balance.yaml": "a: 1\n"})
        win.load(s)
        win.play(); app.processEvents()
        assert any(c[0] == "information" and c[1] == "Play" for c in CALLS["mb"])
        (root / "index.html").write_text("<html></html>", encoding="utf-8")
        win.profile.play = str(root / "index.html")
        win.play(); app.processEvents()
        assert len(CALLS["urls"]) == 1 and CALLS["urls"][0].endswith("index.html")


class TestHygiene:
    def test_profiles_outside_game_folder(self, win, app, tmp_path):   # F-01
        root, s = make_game(tmp_path, "g_h", "print('ok')\n", {"balance.yaml": "a: 1\n"})
        win.load(s)
        assert not (root / "profiles").exists() and not (root / "config.yaml").exists()
        assert gf.PROFILES.is_dir() and gf.CONFIG.is_file()


# ═══ Part 2 — the new 0.9.1 surfaces: log, debug window, version agreement ═══

class TestLogAndDebug:
    def test_forced_error_is_captured(self, win, app):               # r_C6: unhandled -> log
        gf.install_error_hooks(win)
        sys.excepthook(ValueError, ValueError("forced for the test"), None)
        app.processEvents()
        rec = [r for r in gf.LOG.buf if r[0] == "ERROR" and "unhandled" in r[1]]
        assert rec and "forced for the test" in rec[-1][1]
        assert "Something failed" in status(win)          # short plain message in the app
        assert gf.LOG.path is not None and gf.LOG.path.exists()   # and on disk

    def test_log_rotation_and_pruning(self, monkeypatch):            # r_C6: 5 files x 1 MB
        monkeypatch.setattr(gf.LOG, "max_bytes", 300)
        monkeypatch.setattr(gf.LOG, "dead", False)
        monkeypatch.setattr(gf.LOG, "path", None)
        gf.LOG._open()
        for i in range(18):
            gf.LOG.info("rotate", detail="x" * 120 + f" {i}")
        files = sorted(gf.LOG.folder.glob("gameforge_*.log"))
        assert len(files) <= 5                     # never more than the kept 5
        assert len(files) >= 2                     # and rotation actually happened

    def test_logging_failure_never_kills_the_app(self, monkeypatch, tmp_path):   # r_C6
        wall = tmp_path / "not-a-folder"
        wall.write_text("i am a file", encoding="utf-8")
        monkeypatch.setattr(gf.LOG, "folder", wall)
        monkeypatch.setattr(gf.LOG, "path", None)
        monkeypatch.setattr(gf.LOG, "dead", False)
        gf.LOG._open()                                   # the folder is a file: opening fails…
        assert gf.LOG.dead                               # …it gives up quietly
        gf.LOG.record("ERROR", "any", detail="must not raise")   # and recording never raises
        monkeypatch.setattr(gf.LOG, "dead", False)
        monkeypatch.setattr(gf.LOG, "path", tmp_path)     # a directory, not a file
        gf.LOG.record("ERROR", "any", detail="still must not raise")   # open('a') fails…
        assert gf.LOG.dead                                # …still no exception, just gives up

    def test_debug_window(self, win, app, tmp_path):                # r_debug
        win.load(fresh(tmp_path, "s", src=SAMPLE))
        gf.LOG.error("demo", detail="an error for the filter test")
        win.debug(); app.processEvents()
        dw = win.debug_win
        assert dw is not None and dw.isVisible()
        assert gf.APP_VERSION in dw.head.text() and "GameForge" in dw.folder_lab.text()
        assert "an error for the filter test" in dw.view.toPlainText()
        dw.box_i.setChecked(False); dw.refresh()                    # filters work
        assert "an error for the filter test" in dw.view.toPlainText()   # ERROR stays
        info_line = gf.LOG.info("demo-info", detail="only-info-visible-when-checked")
        dw.refresh()
        assert "only-info-visible" not in dw.view.toPlainText()
        dw.box_i.setChecked(True); dw.refresh()
        assert "only-info-visible" in dw.view.toPlainText()
        dw.copy_report(); app.processEvents()
        assert gf.APP_VERSION in QApplication.clipboard().text()    # Copy report
        assert "only-info-visible" in dw.view.toPlainText()
        dw.clear_view(); dw.refresh()
        assert dw.view.toPlainText() == ""                          # view cleared…
        assert gf.LOG.path is not None                              # …files kept
        dw.open_logs(); app.processEvents()
        assert any(u.endswith("logs") for u in CALLS["urls"])       # Open log folder

    def test_version_agreement(self):                                # r_version
        changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
        readme = (REPO / "README.md").read_text(encoding="utf-8")
        assert f"## {gf.APP_VERSION}" in changelog
        assert gf.APP_VERSION in readme
        assert gf.APP_VERSION in (gf.__doc__ or "")

    def test_w9_documented(self):                                    # W9 stays doc-only
        readme = (REPO / "README.md").read_text(encoding="utf-8")
        assert "BOM" in readme                       # the normalization is documented


# ═══ The 0.9.9 chrome: the menu bar and the slim toolbar ═══════════════════

class TestMenuBar:
    """One regression test per 0.9.9 promise: a real menu bar (File / Edit /
    Assets / Game / View / Help), every action in its logical home, the slim
    toolbar, and every action ONE shared QAction — so the menu and the
    toolbar can never drift apart and no shortcut changed."""
    def menu(self, win, title):
        return next(a.menu() for a in win.menuBar().actions() if a.text() == title)

    def item(self, win, title, text):
        return next(a for a in self.menu(win, title).actions()
                    if not a.isSeparator() and a.text() == text)

    def test_six_menus(self, win, app):                              # r_menu
        assert [a.text() for a in win.menuBar().actions()] == \
            ["&File", "&Edit", "&Assets", "&Game", "&View", "&Help"]

    def test_every_action_in_its_menu_home(self, win, app):          # r_menu
        expect = {"&File": ["New file", "Open folder\u2026", "Save all",
                            "Save a copy\u2026", "Reload", "Restore backup\u2026", "Exit"],
                  "&Edit": ["Undo", "Redo", "Copy", "Paste", "Add entity", "Duplicate",
                            "Delete entity", "Add field", "Delete field"],
                  "&Assets": ["Replace file\u2026", "Add new key\u2026"],
                  "&Game": ["New game\u2026", "AI handoff\u2026", "Project\u2026",
                            "Build", "Play"],
                  "&View": ["Build output", "Debug window"],
                  "&Help": ["About GameForge"]}
        for title, texts in expect.items():
            got = [a.text() for a in self.menu(win, title).actions() if not a.isSeparator()]
            assert got == texts, title

    def test_shortcuts_unchanged(self, win, app):                     # r_menu
        for key, want in [("open", "Ctrl+O"), ("save", "Ctrl+S"), ("save_as", "Ctrl+Shift+S"),
                         ("undo", "Ctrl+Z"), ("redo", "Ctrl+Y"), ("copy", "Ctrl+C"),
                         ("paste", "Ctrl+V"), ("add", "Ctrl+N"), ("duplicate", "Ctrl+D"),
                         ("add_field", "Ctrl+Shift+N"), ("build", "Ctrl+B"),
                         ("play", "Ctrl+P"), ("reload", "F5"), ("debug", "F12")]:
            assert win.acts[key].shortcut() == QKeySequence(want), key

    def test_toolbar_is_the_slim_loop(self, win, app):                # r_menu
        bar = win.findChild(QToolBar)
        acts = [a for a in bar.actions() if not a.isSeparator()]
        assert [a.text() for a in acts] == ["New game\u2026", "Open folder\u2026",
                "Save all", "Undo", "Redo", "Add entity", "Duplicate", "Delete entity",
                "Build", "Play", "AI handoff\u2026"]
        by_text = {a.text(): a for a in win.acts.values()}      # the shared-QAction rule:
        for a in acts:                                          # every toolbar button IS
            assert a is by_text[a.text()]                       # its menu action, one object

    def test_closed_output_panel_reopens_from_view(self, win, app):  # r_menu2 (the one-way gap)
        out = self.item(win, "&View", "Build output")
        assert not out.isChecked() and not win.outd.isVisible()  # starts hidden
        out.trigger(); app.processEvents()
        assert win.outd.isVisible()                              # the fix: it comes back
        win.outd.close(); app.processEvents()
        assert not out.isChecked()                               # and the X syncs back

    def test_about_shows_the_version(self, win, app, monkeypatch):   # r_menu3
        seen = []
        monkeypatch.setattr(QMessageBox, "about",
                            staticmethod(lambda *a, **k: seen.append(a) or QMessageBox.Ok))
        self.item(win, "&Help", "About GameForge").trigger(); app.processEvents()
        assert seen and gf.APP_VERSION in seen[0][2]

    def test_menu_actions_reach_the_editor(self, win, app, tmp_path):   # r_menu4
        CALLS["mb"].clear()                                   # the menu items hit the real slots
        self.item(win, "&File", "New file").trigger(); app.processEvents()
        assert CALLS["mb"] and CALLS["mb"][0][0] == "information"
        CALLS["mb"].clear()
        win.load(fresh(tmp_path, "menu-wired", src=SAMPLE))
        self.item(win, "&Assets", "Replace file\u2026").trigger(); app.processEvents()
        assert any(len(c) > 2 and "Assets tab" in c[2] for c in CALLS["mb"])
        self.item(win, "&Edit", "Add entity").trigger(); app.processEvents()
        assert "new_id" in win.doc().data and win.doc().dirty()

    def test_exit_rides_the_discard_guard(self, win, app, tmp_path): # r_menu5
        win.load(fresh(tmp_path, "menu-exit", src=SAMPLE))
        self.item(win, "&Edit", "Add entity").trigger(); app.processEvents()
        assert win.doc().dirty()                             # a pending edit, so Exit must ask
        CALLS["mb"].clear()
        self.item(win, "&File", "Exit").trigger(); app.processEvents()
        assert CALLS["mb"] and CALLS["mb"][0] == ("question", "Unsaved changes")
        assert not win.isVisible()                          # the scripted Yes closes it
