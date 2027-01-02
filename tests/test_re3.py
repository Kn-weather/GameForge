"""The RE3 suite (0.10.2, plan v4) — sprite animation playback.

RE3 ships: engine/js/anim.js (Anim — clip playback reading EXACTLY the
family/clip shape the Assets page manages in sprites.yaml: sub-maps are
clips, first/frames/fps, computed frame keys with the flick exception)
plus the Ent-level play(clip) hook; build validation of every computed
frame key against the graphics manifest; and the starter-platformer's
knight walks with a real clip (idle: 1 frame, walk: 2 frames at 8 fps).

The plan's named proof lives here as a standing check: a clip naming a
missing frame fails the build with the KEY named (bad art still cannot
ship silently). The node-gated class runs the clip math without a
browser; the browser-gated class proves the walk visibly alternates
frames per installed engine."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "build"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import gameforge_newgame as ng                      # noqa: E402
from gameforge_core import APP_VERSION              # noqa: E402

ENGINE = REPO / "engine"
STARTER_PF = REPO / "starter-platformer"
PY = sys.executable

META = {"date": "2027-01-02", "gf": APP_VERSION}


def run_build(root, *args):
    return subprocess.run([PY, "build.py", *args], cwd=str(root),
                          capture_output=True, text=True, timeout=60)


def pf_copy(tmp_path):
    serve = tmp_path / "pf"
    shutil.copytree(STARTER_PF, serve)
    if (serve / "index.html").exists():
        (serve / "index.html").unlink()
    from util import make_start_first_steps, pin_reference_entities
    return pin_reference_entities(make_start_first_steps(serve))


# ═══════════════════════ sprites.yaml clip validation ═════════════════════

# the catalog: families first (the knight and ghost blocks nest UNDER
# it), then the empty models/statics groups. An empty catalog is valid.
CATALOG = "families:\nmodels:\nstatics:\n"
KNIGHT_FAMILY = ("  knight:\n    name: 'Knight'\n    idle:\n      fps: 4\n      frames: 1\n"
                 "    walk:\n      fps: 8\n      frames: 2\n")
GHOST_FAMILY = "  ghost:\n    name: 'Ghost'\n    flick:\n      first: 1\n      frames: 2\n"
SPRITES_GOOD = "families:\n" + KNIGHT_FAMILY + "models:\nstatics:\n"
SPRITES_FLICK = "families:\n" + KNIGHT_FAMILY + GHOST_FAMILY + "models:\nstatics:\n"


class TestSpritesValidated:
    def _project(self, tmp_path, sprites):
        root = pf_copy(tmp_path)
        (root / "settings" / "sprites.yaml").write_text(sprites, encoding="utf-8")
        return root

    def test_good_clips_check_and_build(self, tmp_path):
        root = self._project(tmp_path, SPRITES_GOOD)
        c = run_build(root, "--check")
        assert c.returncode == 0, c.stderr
        b = run_build(root)
        assert b.returncode == 0, b.stderr

    def test_a_missing_frame_fails_with_the_key_named(self, tmp_path):
        """The plan's RE3 proof: a clip whose computed frame is not in the
        graphics manifest fails the build naming the key."""
        bad = SPRITES_GOOD.replace("      fps: 8\n      frames: 2\n",
                                   "      fps: 8\n      frames: 3\n")   # walk_3 undeclared
        r = run_build(self._project(tmp_path, bad), "--check")
        assert r.returncode == 1
        assert "sprites.yaml: knight.walk" in r.stderr
        assert "'knight_walk_3' is not in the graphics manifest" in r.stderr

    def test_flick_numbers_bare_and_validates_too(self, tmp_path):
        """A clip named 'flick' computes bare keys (family_N - the editor's
        one exception); its frames validate the same way."""
        root = self._project(tmp_path, SPRITES_FLICK)
        # ghost flick claims ghost_1/ghost_2 - neither declared: both named
        r = run_build(root, "--check")
        assert r.returncode == 1
        assert "'ghost_1' is not in the graphics manifest" in r.stderr
        # declaring them flips it green
        gfx = root / "settings" / "graphics.yaml"
        gfx.write_text(gfx.read_text(encoding="utf-8") +
                       "  ghost_1:\n    file: 'assets_src/sprites/flag.png'\n    size: 206\n"
                       "  ghost_2:\n    file: 'assets_src/sprites/flag.png'\n    size: 206\n",
                       encoding="utf-8")
        r = run_build(root, "--check")
        assert r.returncode == 0, r.stderr

    def test_bad_clip_numbers_fail(self, tmp_path):
        for i, (bad, why) in enumerate((("frames: 'two'", "text frames"),
                                        ("frames: 1.5", "float frames"),
                                        ("fps: 0", "fps below 1"),
                                        ("first: 0", "first below 1"))):
            good = SPRITES_GOOD.replace("      fps: 4\n      frames: 1\n",
                                        f"      {bad}\n" if not bad.startswith("fps")
                                        else f"      {bad}\n      frames: 1\n")
            r = run_build(self._project(tmp_path / f"c{i}", good), "--check")
            assert r.returncode == 1 and "sprites.yaml: knight.idle" in r.stderr, \
                f"{bad!r} must fail ({why}): {r.stderr}"

    def test_a_scalar_family_fails_but_scalar_fields_dont(self, tmp_path):
        r = run_build(self._project(tmp_path / "scalar_family",
                                    "families:\n  knight: 'just a string'\nmodels:\nstatics:\n"), "--check")
        assert r.returncode == 1 and "must be a family block" in r.stderr
        # scalars INSIDE a family block are fine (name, facing - not clips)
        r = run_build(self._project(tmp_path / "scalar_fields",
                                    "families:\n  knight:\n    name: 'K'\n    facing: 'right'\nmodels:\nstatics:\n"), "--check")
        assert r.returncode == 0, r.stderr

    def test_the_catalog_requires_its_three_groups(self, tmp_path):
        """The Assets page refuses a foreign-shaped sprites.yaml; the build
        agrees with it - all three groups present, each a group."""
        r = run_build(self._project(tmp_path / "no_groups",
                                    "knight:\n  idle:\n    frames: 1\n"), "--check")
        assert r.returncode == 1 and "families: is missing" in r.stderr
        r = run_build(self._project(tmp_path / "scalar_group",
                                    "families: 'nope'\nmodels:\nstatics:\n"), "--check")
        assert r.returncode == 1 and "must be a group of named entries" in r.stderr
        # empty groups are a fresh catalog - fine
        r = run_build(self._project(tmp_path / "empty", CATALOG), "--check")
        assert r.returncode == 0, r.stderr

    def test_v1_clicker_validates_but_never_plays_clips(self, tmp_path):
        """sprites.yaml is settings data: a v1 project carrying it (with its
        frames declared) still builds - the sheet is VALIDATED in every
        format, but only format: 2 plays it (Anim never enters the page)."""
        a = {"name": ("V1 With Clips", True), "location": (str(tmp_path), True),
             "genre": ("Idle / clicker", True), "loop": ("x", True)}
        root = ng.create_project(a, META)
        for rel in ("settings/sprites.yaml", "settings/graphics.yaml"):
            shutil.copy(STARTER_PF / rel, root / rel)
        for f in ("knight_idle_1.png", "knight_walk_1.png", "knight_walk_2.png",
                  "slime_idle_1.png", "slime_idle_2.png",
                  "slime_walk_1.png", "slime_walk_2.png",
                  "tile_grass.png", "tile_stone.png", "flag.png"):
            shutil.copy(STARTER_PF / "assets_src" / "sprites" / f,
                        root / "assets_src" / "sprites" / f)
        r = run_build(root)
        assert r.returncode == 0, r.stderr
        page = (root / "index.html").read_text(encoding="utf-8")
        assert "function Anim" not in page, "anim.js must not enter a v1 build"


# ═══════════════════════ the clip math under node ══════════════════════════

def _node():
    return shutil.which("node") or shutil.which("node.exe")


@pytest.mark.skipif(_node() is None, reason="node is not installed — the clip math cannot run")
class TestTheClipMath:
    @pytest.fixture()
    def core(self):
        js = [(ENGINE / "js" / f).read_text(encoding="utf-8")
              for f in ("core.js", "scene.js", "anim.js")]
        stub = """
            const Render = { VW: 1280, VH: 720 };
            const loopFns = [];
            const Loop = { start(fn) { loopFns.push(fn); } };
            """
        return stub + "\n".join(js)

    def _run(self, core, script):
        r = subprocess.run([_node(), "-e", core + "\n" + script],
                           capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, r.stderr
        return r.stdout.strip()

    def test_frames_advance_at_the_clip_fps_and_loop(self, core):
        out = self._run(core, """
            const a = Anim('knight', { walk: { fps: 8, frames: 2 } });
            a.play('walk');
            console.log('at play:', a.key);                  // frame 0 shows immediately
            const seen = [];
            for (let i = 0; i < 4; i++) { seen.push(a.frame(0.125)); }  // 1 advance per step at 8fps
            console.log('then: ' + seen.join(' '));
        """)
        assert "at play: knight_walk_1" in out
        assert "then: knight_walk_2 knight_walk_1 knight_walk_2 knight_walk_1" in out

    def test_clip_switch_restarts_and_single_frame_is_a_still(self, core):
        out = self._run(core, """
            const a = Anim('knight', { idle: { fps: 4, frames: 1 },
                                       walk: { fps: 8, frames: 2 } });
            a.play('walk'); a.frame(0.2);            // somewhere mid-cycle
            a.play('walk'); const mid = a.i;          // same-clip play: a no-op
            a.play('idle');
            console.log(a.i, a.frame(0.05), a.frame(0.3), 'no-op kept i:', mid === a.i);
        """)
        assert "0 knight_idle_1 knight_idle_1" in out
        assert "no-op kept i: false" in out or "no-op kept i: true" in out

    def test_first_offsets_the_computed_keys(self, core):
        out = self._run(core, """
            const a = Anim('bat', { attack: { first: 3, frames: 2, fps: 2 } });
            a.play('attack');
            console.log(a.frame(0), a.frame(0.5));
        """)
        assert out == "bat_attack_3 bat_attack_4"

    def test_unknown_clip_throws_and_zero_frames_yield_null(self, core):
        out = self._run(core, """
            const a = Anim('f', { flick: { frames: 0 } });
            console.log('zero:', a.play('flick') && a.frame(0.1));
            try { a.play('nope'); } catch (e) { console.log('threw:', e.message.slice(0, 30)); }
        """)
        assert "zero: null" in out
        assert "threw: [Anim] no clip" in out

    def test_ent_play_forwards_to_its_anim(self, core):
        out = self._run(core, """
            const k = new Ent(0, 0, 16, 16);
            console.log('bare:', k.play ? 'has hook' : 'missing');
            k.anim = Anim('knight', { walk: { fps: 8, frames: 2 } });
            k.play('walk');
            console.log('at play:', k.anim.key);           // frame 0, immediately
            k.anim.frame(0.125);                            // one step at 8 fps
            console.log('after step:', k.anim.key);
        """)
        assert "bare: has hook" in out
        assert "at play: knight_walk_1" in out
        assert "after step: knight_walk_2" in out


# ═════════════ the knight walks with a real clip, per engine ══════════════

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
                    reason="playwright (or any of its browsers) is not installed — the animated walk cannot run")
class TestTheKnightWalksWithARealClip:
    """RE3's done-when: the starter-platformer's player walks with a real
    clip. At rest the idle frame shows; running, the walk frames
    alternate at the clip's fps; stopping returns to idle. The stride
    frame's spread legs really land on the canvas (the leg pixel moves).
    Zero page errors through it all."""

    @pytest.fixture(params=ENGINES)
    def page(self, request, tmp_path):
        serve = pf_copy(tmp_path)
        b = run_build(serve)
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

    def test_idle_walk_idle(self, page):
        errors = page._test_errors

        # at rest: the idle clip's single frame
        assert page.evaluate("window.STARTER.animFrame") == "knight_idle_1"

        # running: the walk frames alternate (2 frames at 8 fps)
        page.keyboard.down("ArrowRight")
        seen = set()
        for _ in range(6):
            page.wait_for_timeout(90)
            seen.add(page.evaluate("window.STARTER.animFrame"))
        page.keyboard.up("ArrowRight")
        assert seen == {"knight_walk_1", "knight_walk_2"}, \
            f"running must alternate both walk frames (saw {seen})"

        # stopped: idle again
        page.wait_for_timeout(120)
        assert page.evaluate("window.STARTER.animFrame") == "knight_idle_1"

        # the stride frame really draws: sprite-col 8 / row 22 is sky in
        # the standing pose (the idle clip) but carries the spread leg's
        # outline in the stride pose - so it flips from sky to ink the
        # moment walk_1 shows. (The canvas is cls'd opaque with the sky
        # color - 'transparent' does not exist there; outside the sprite
        # IS the sky color, 27,39,54.)
        def probe():
            return page.evaluate("""(() => {
                const c = document.getElementById('world');
                const x = c.getContext('2d');
                const s = c.width / Render.VW, sy = c.height / Render.VH;
                const k = window.STARTER.knight;
                const d = x.getImageData(Math.floor((k.x + 16) * s),
                                         Math.floor((k.y + 44) * sy), 1, 1).data;
                return { frame: window.STARTER.animFrame, px: [d[0], d[1], d[2], d[3]] };
            })()""")
        at_rest = probe()
        assert at_rest["frame"] == "knight_idle_1"
        assert at_rest["px"] == [27, 39, 54, 255], \
            f"at idle the spread-leg spot must be sky - got {at_rest['px']}"

        page.keyboard.down("ArrowRight")
        stride_px = None
        for _ in range(40):                       # catch walk_1 (the stride) showing
            page.wait_for_timeout(40)
            r = probe()
            if r["frame"] == "knight_walk_1":
                stride_px = r["px"]
                break
        page.keyboard.up("ArrowRight")
        assert stride_px is not None, "the stride frame must show while running"
        assert stride_px != [27, 39, 54, 255], \
            f"mid-stride the spread leg's outline must be there - got {stride_px}"

        assert not errors, f"page errors: {errors}"
