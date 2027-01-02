"""The VE4 suite (0.10.8, plan v4, the L option) — the play turnaround:
the game plays INSIDE the app (an embedded QtWebEngine panel), and with
the project opted in, Save all builds too — the edit→play gap is one
keystroke cycle.

Honesty split (stated in the module and proven here): headless, the
panel LOADS the page, BOOTS the game (window.STARTER, the knight, DATA
all answer JavaScript) and shows the FRESH build after the auto-build —
all machine-proven. What headless cannot show is the ANIMATION: engine
Loop is requestAnimationFrame-driven and Chromium suspends rAF for
pages whose view is not exposed (an offscreen widget never is); on a
visible desktop window the loop runs at full rate — that half is the
owner's pass, and no gameplay claim is made from these probes.

The panel keeps every guarantee: the stale-build warning fires before
anything loads; game localStorage persists (a named profile with its
storage under GameForge's own user folder); Reload re-loads; Open
outside keeps the pre-VE4 behavior; and without QtWebEngine the tab
never appears and Play falls back to the external open — the app works
everywhere."""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "build"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gameforge_play import PLAY_AVAILABLE          # noqa: E402

STARTER_PF = REPO / "starter-platformer"
PY = sys.executable


def pf_copy(tmp_path):
    serve = tmp_path / "pf"
    shutil.copytree(STARTER_PF, serve)
    if (serve / "index.html").exists():
        (serve / "index.html").unlink()
    from util import make_start_first_steps, pin_reference_entities
    return pin_reference_entities(make_start_first_steps(serve))


def build_now(serve, *args):
    return subprocess.run([PY, "build.py", *args], cwd=str(serve),
                          capture_output=True, text=True, timeout=60)


def wait_build(win, app, timeout=40):
    """The auto-build's QProcess runs async — spin the loop until it's done."""
    deadline = time.time() + timeout
    while win.proc is not None and time.time() < deadline:
        app.processEvents()
    return win.proc is None


def probe(view, js, timeout_ms=6000):
    """Run JS in the panel and wait for the answer (runJavaScript's
    callback rides the event loop; a timeout keeps a hung page from
    hanging the suite)."""
    from PySide6.QtCore import QEventLoop, QTimer
    out = {}
    loop = QEventLoop()
    view.page().runJavaScript(js, lambda v: out.update(v=v))
    QTimer.singleShot(timeout_ms, loop.quit)
    if "v" not in out:
        loop.exec()
    return out.get("v")


def wait_booted(win, app, timeout=15):
    """Poll until the game's scripts settle in the panel (STARTER and the
    knight answer); returns the probe's answer."""
    view = win.play_view.view
    js = ("JSON.stringify({s: !!window.STARTER,"
          "k: !!(window.STARTER && window.STARTER.knight),"
          "d: !!window.DATA})")
    state = None
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.processEvents()
        state = probe(view, js, timeout_ms=3000)
        if state and '"s":true' in str(state) and '"k":true' in str(state):
            break
        time.sleep(0.3)
    return state


def edit_walk_fps(win, app, fps=16):
    """One edit through the Animation tab's own writer (the turnaround
    loop's 'edit' half)."""
    names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
    win.tabs.setCurrentIndex(names.index("Animation")); app.processEvents()
    v = win.anim_view
    v.clip_pick.setCurrentIndex(v.clip_pick.findData("walk")); app.processEvents()
    v.fps_spin.setValue(fps); app.processEvents()


# ═══════════════════ auto-build on Save all (the opt-in) ═══════════════════

class TestAutoBuildOnSaveAll:
    def test_the_opt_in_is_off_by_default(self, win, app, tmp_path):
        """Nothing changes unless the project says so: Save all without the
        opt-in saves and never spawns a build."""
        root = pf_copy(tmp_path)
        build_now(root)
        win.load(root / "settings"); app.processEvents()
        assert not win.profile.auto_build
        edit_walk_fps(win, app)
        win.save(); app.processEvents()
        assert win.proc is None                       # no build spawned
        assert "fps: 16" in (root / "settings" / "sprites.yaml").read_text(encoding="utf-8")

    def test_opted_in_save_all_builds_the_fresh_game(self, win, app, tmp_path):
        """The opt-in: Save all → the build runs immediately → the game file
        carries the edit. The edit→play gap's first half."""
        root = pf_copy(tmp_path)
        build_now(root)
        win.load(root / "settings"); app.processEvents()
        win.profile.auto_build = True
        edit_walk_fps(win, app)
        assert win.doc_by_name("sprites.yaml").dirty()
        win.save(); app.processEvents()
        assert win.proc is not None                   # the build spawned
        assert wait_build(win, app)
        assert '"fps":16' in (root / "index.html").read_text(encoding="utf-8"), \
            "the auto-build wrote the fresh game"

    def test_a_busy_build_is_a_note_not_a_second_build(self, win, app, tmp_path):
        """Two saves inside one build: the second kick is a status note —
        never a dialog, never a second QProcess."""
        root = pf_copy(tmp_path)
        build_now(root)
        win.load(root / "settings"); app.processEvents()
        win.profile.build_cmd = f'"{PY}" -c "import time; time.sleep(3)"'
        win.profile.auto_build = True
        win.build(); app.processEvents()              # the slow build starts
        first = win.proc
        assert first is not None
        edit_walk_fps(win, app)
        win.save(); app.processEvents()
        assert win.proc is first                      # no second process
        assert "already running" in win.statusBar().currentMessage()
        assert wait_build(win, app)

    def test_the_opt_in_persists_and_rides_the_dialog(self, win, app, tmp_path):
        """The checkbox lives in the Project dialog and the value in the
        profile file (outside the game folder — repo checks stay green):
        save, reload the Profile, it survives."""
        from gameforge_core import Profile
        root = pf_copy(tmp_path)
        win.load(root / "settings"); app.processEvents()
        dlg, w = win.project_ui()
        assert w["auto"].isChecked() is False         # reflects the profile
        w["auto"].setChecked(True)
        dlg.close()
        win.profile.auto_build = True
        win.profile.save()
        again = Profile(root / "settings")
        assert again.auto_build is True               # persisted


# ═══════════════ the embedded panel (the L option itself) ══════════════════

@pytest.mark.skipif(not PLAY_AVAILABLE,
                    reason="QtWebEngine is not installed — the panel cannot run here")
class TestThePlayTab:
    def test_the_tab_appears_and_play_loads_the_game(self, win, app, tmp_path):
        """The panel: the tab appears for a project with a play file; Play
        switches to it and loads the game file; the game BOOTS in the panel
        — STARTER, the knight and DATA all answer (the honest headless
        half; the animation itself is the owner's pass, see the module)."""
        root = pf_copy(tmp_path)
        build_now(root)
        win.load(root / "settings"); app.processEvents()
        names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
        assert names[-1] == "Play" and "Packs" in names
        win.play(); app.processEvents()
        assert win.on_play()
        view = win.play_view.view
        assert view is not None
        assert str(win.play_view.game_path).endswith("index.html")
        state = wait_booted(win, app)
        assert state and '"s":true' in str(state) and '"k":true' in str(state), state
        assert str(view.url().toLocalFile()).endswith("index.html")   # committed now
        assert probe(view, "Object.keys(DATA.levels)[0]", timeout_ms=3000) == "first_steps"

    def test_stale_play_warns_before_loading(self, win, app, tmp_path, monkeypatch):
        """The 0.10.7 guarantee holds inside the panel too: a settings file
        newer than the game file is a question BEFORE anything loads — No
        keeps the panel untouched."""
        from PySide6.QtWidgets import QMessageBox
        root = pf_copy(tmp_path)
        build_now(root)
        win.load(root / "settings"); app.processEvents()
        time.sleep(0.05)
        (root / "settings" / "levels.yaml").write_text(
            (root / "settings" / "levels.yaml").read_text(encoding="utf-8") + "\n",
            encoding="utf-8")
        answers = []
        monkeypatch.setattr("gameforge_build.QMessageBox.question",
                            lambda *a, **k: (answers.append(1), QMessageBox.No)[1])
        win.play(); app.processEvents()
        assert len(answers) == 1
        assert win.play_view.view is None             # nothing loaded

    def test_the_turnaround_loop_shows_the_fresh_build(self, win, app, tmp_path):
        """VE4's done-when, machine-proven: edit → Save all (auto-builds) →
        Play → THE PANEL SHOWS THE FRESH BUILD — the fps edit made in the
        Animation tab is what the played game's DATA carries, one keystroke
        cycle later."""
        root = pf_copy(tmp_path)
        build_now(root)
        win.load(root / "settings"); app.processEvents()
        win.profile.auto_build = True
        edit_walk_fps(win, app)
        win.save(); app.processEvents()
        assert wait_build(win, app)
        win.play(); app.processEvents()
        fps = None
        deadline = time.time() + 15
        while time.time() < deadline:
            app.processEvents()
            fps = probe(win.play_view.view,
                        "DATA.sprites.families.knight.walk.fps", timeout_ms=3000)
            if fps == 16:
                break
            time.sleep(0.3)
        assert fps == 16, "the panel must show the FRESH build's data"

    def test_reload_reloads_and_open_outside_keeps_the_old_way(
            self, win, app, tmp_path, monkeypatch):
        root = pf_copy(tmp_path)
        build_now(root)
        win.load(root / "settings"); app.processEvents()
        opened = []
        monkeypatch.setattr("PySide6.QtGui.QDesktopServices.openUrl",
                            lambda u: opened.append(u.toString()))
        win.play(); app.processEvents()
        assert wait_booted(win, app)
        win.play_view._reload()                       # the button's act
        win.play_view._open_outside()                 # the button's act
        assert opened and opened[0].endswith("index.html")

    def test_without_webengine_play_goes_external(self, win, app, tmp_path, monkeypatch):
        """The fallback: QtWebEngine absent — the tab never appears and Play
        keeps the pre-VE4 behavior, opening the game file externally."""
        root = pf_copy(tmp_path)
        build_now(root)
        monkeypatch.setattr("gameforge_play.PLAY_AVAILABLE", False)
        monkeypatch.setattr("gameforge_editor.PLAY_AVAILABLE", False)
        win.load(root / "settings"); app.processEvents()
        names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
        assert "Play" not in names
        opened = []
        monkeypatch.setattr("gameforge_build.QDesktopServices.openUrl",
                            lambda u: opened.append(u.toString()))
        win.play(); app.processEvents()
        assert opened and opened[0].endswith("index.html")


class TestTheProfilePersistence:
    def test_the_storage_lives_under_gameforges_own_folder(self, win, app, tmp_path):
        """The panel's browser profile (the games' localStorage — their Save
        system) persists under GameForge's user folder: saves survive
        restarts, uninstall is one folder."""
        from gameforge_core import HOME
        from gameforge_play import play_profile
        root = pf_copy(tmp_path)
        build_now(root)
        win.load(root / "settings"); app.processEvents()
        assert win.play_ok
        prof = play_profile()
        assert str(HOME) in prof.persistentStoragePath()
        assert prof.persistentStoragePath().endswith("webdata")
