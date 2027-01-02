"""The RE2 suite (0.10.1, plan v4) — input, camera, collision, tiles:
the world layer grows from "walks and draws" to "plays".

RE2 ships: engine/js/input.js (polled actions + touch), camera.js
(follow, deadzone, clamp, shake), collide.js (axis-separated
moveAndCollide vs the tilemap), tiles.js (levels.yaml + tiles.yaml ->
the runtime level); the level rows vocabulary ('.', 'P', tile letters)
with build validation; and the starter-platformer becomes a playable
platformer - run, jump, land on tiles, hit a wall, fall off and
respawn, reach the flag.

The plan's named proof lives here as a standing check: a level with an
unknown letter fails the build naming the LEVEL, the ROW and the
COLUMN. The browser-gated class runs the whole journey per installed
engine; a node-gated class exercises the math core (Collide, Tiles,
Camera) without a browser."""
import importlib.util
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
    """A throwaway copy of the starter-platformer (never build in the
    repo tree; the game/index.html FRAGMENT comes along, the root-level
    generated build does not)."""
    serve = tmp_path / "pf"
    shutil.copytree(STARTER_PF, serve)
    if (serve / "index.html").exists():
        (serve / "index.html").unlink()
    from util import make_start_first_steps, pin_reference_entities
    return pin_reference_entities(make_start_first_steps(serve))


# ═════════════════════════ tiles.yaml + levels.yaml ════════════════════════

TILES_GOOD = ("solid_grass:\n  name: 'Grass'\n  sprite: 'tile_grass'\n  solid: true\n  letter: 'G'\n"
              "solid_stone:\n  name: 'Stone'\n  sprite: 'tile_stone'\n  solid: false\n  letter: 'S'\n")


class TestTileVocabularyValidated:
    def _project(self, tmp_path, tiles):
        root = pf_copy(tmp_path)
        (root / "settings" / "tiles.yaml").write_text(tiles, encoding="utf-8")
        return root

    def test_good_tiles_check(self, tmp_path):
        r = run_build(self._project(tmp_path, TILES_GOOD), "--check")
        assert r.returncode == 0, r.stderr

    def test_undeclared_sprite_names_the_tile(self, tmp_path):
        bad = TILES_GOOD.replace("sprite: 'tile_grass'", "sprite: 'tile_gras'")
        r = run_build(self._project(tmp_path, bad), "--check")
        assert r.returncode == 1 and "tiles.yaml: solid_grass" in r.stderr \
            and "'tile_gras' is not in the graphics manifest" in r.stderr

    def test_duplicate_letters_name_both_tiles(self, tmp_path):
        bad = TILES_GOOD.replace("letter: 'S'", "letter: 'G'")
        r = run_build(self._project(tmp_path, bad), "--check")
        assert r.returncode == 1 and "letter 'G' is already claimed by solid_grass" in r.stderr

    def test_reserved_and_bad_letters_fail(self, tmp_path):
        for i, (bad_letter, why) in enumerate((("'P'", "reserved"), ("'g'", "uppercase"), ("'GG'", "one character"))):
            bad = TILES_GOOD.replace("letter: 'G'", f"letter: {bad_letter}")
            r = run_build(self._project(tmp_path / f"case{i}", bad), "--check")
            assert r.returncode == 1 and "tiles.yaml: solid_grass" in r.stderr, \
                f"letter {bad_letter} must fail ({why})"

    def test_solid_must_be_boolean(self, tmp_path):
        bad = TILES_GOOD.replace("solid: true", "solid: 'yes'")
        r = run_build(self._project(tmp_path, bad), "--check")
        assert r.returncode == 1 and "solid must be true or false" in r.stderr


LEVELS_GOOD = ("first_steps:\n  name: 'Test'\n  tile_size: 32\n"
               "  rows: ['....', '..P.', 'GGGG']\n")


class TestLevelsValidated:
    def _project(self, tmp_path, levels, tiles=TILES_GOOD):
        root = pf_copy(tmp_path)
        (root / "settings" / "levels.yaml").write_text(levels, encoding="utf-8")
        (root / "settings" / "tiles.yaml").write_text(tiles, encoding="utf-8")
        return root

    def test_good_level_checks_and_builds(self, tmp_path):
        root = self._project(tmp_path, LEVELS_GOOD)
        c = run_build(root, "--check")
        assert c.returncode == 0, c.stderr
        b = run_build(root)
        assert b.returncode == 0, b.stderr

    def test_unknown_letter_names_level_row_and_column(self, tmp_path):
        """The plan's RE2 proof: an unknown letter fails the build naming
        the level, the row AND the column."""
        bad = LEVELS_GOOD.replace("'GGGG'", "'GGXG'")
        r = run_build(self._project(tmp_path, bad), "--check")
        assert r.returncode == 1
        assert "levels.yaml: first_steps: row 2, column 2" in r.stderr
        assert "unknown letter 'X'" in r.stderr

    def test_ragged_rows_fail_naming_both_widths(self, tmp_path):
        bad = LEVELS_GOOD.replace("'GGGG'", "'GGG'")
        r = run_build(self._project(tmp_path, bad), "--check")
        assert r.returncode == 1 and "row 2 is 3 columns but row 0 has 4" in r.stderr

    def test_levels_without_tiles_fail(self, tmp_path):
        root = pf_copy(tmp_path)
        (root / "settings" / "levels.yaml").write_text(LEVELS_GOOD, encoding="utf-8")
        (root / "settings" / "tiles.yaml").unlink()
        r = run_build(root, "--check")
        assert r.returncode == 1 and "a level needs settings/tiles.yaml" in r.stderr

    def test_bad_tile_size_fails(self, tmp_path):
        bad = LEVELS_GOOD.replace("tile_size: 32", "tile_size: '32'")
        r = run_build(self._project(tmp_path, bad), "--check")
        assert r.returncode == 1 and "tile_size must be a bare number" in r.stderr

    def test_v1_clicker_validates_but_never_draws_level_sheets(self, tmp_path):
        """levels/tiles are settings data: a v1 project carrying them (with
        their art properly declared) still builds - the sheets are
        VALIDATED in every format, but only format: 2 draws them."""
        a = {"name": ("V1 With Sheets", True), "location": (str(tmp_path), True),
             "genre": ("Idle / clicker", True), "loop": ("x", True)}
        root = ng.create_project(a, META)
        for rel in ("settings/levels.yaml", "settings/tiles.yaml", "settings/graphics.yaml"):
            shutil.copy(STARTER_PF / rel, root / rel)
        for f in ("knight_idle_1.png", "knight_walk_1.png", "knight_walk_2.png",
                  "slime_idle_1.png", "slime_idle_2.png",
                  "slime_walk_1.png", "slime_walk_2.png",
                  "tile_grass.png", "tile_stone.png", "flag.png"):
            shutil.copy(STARTER_PF / "assets_src" / "sprites" / f,
                        root / "assets_src" / "sprites" / f)
        r = run_build(root, "--check")
        assert r.returncode == 0, r.stderr
        b = run_build(root)
        assert b.returncode == 0, b.stderr
        page = (root / "index.html").read_text(encoding="utf-8")
        assert "const Tiles" not in page, "the world layer must not enter a v1 build"


# ═════════════ the math core under node (Collide, Tiles, Camera) ═══════════

def _node():
    return shutil.which("node") or shutil.which("node.exe")


@pytest.mark.skipif(_node() is None, reason="node is not installed — the engine math core cannot run")
class TestTheMathCore:
    """The deterministic heart, evaluated under node: the engine's own
    JS (no DOM needed for these three), a stubbed DATA/Render/Loop."""

    @pytest.fixture()
    def core(self):
        js = []
        for f in ("core.js", "camera.js", "collide.js", "tiles.js"):
            js.append((ENGINE / "js" / f).read_text(encoding="utf-8"))
        stub = """
            const DATA = { tiles: { grass: { sprite: 'tile_grass', solid: true, letter: 'G' },
                                    stone: { sprite: 'tile_stone', solid: true, letter: 'S' },
                                    cloud: { sprite: 'tile_cloud', solid: false, letter: 'C' } } };
            const Render = { VW: 1280, VH: 720 };
            const loopFns = [];
            const Loop = { start(fn) { loopFns.push(fn); } };
            function ent(x, y, w, h) { return { x, y, w, h, vx: 0, vy: 0, onGround: false }; }
            """
        return stub + "\n".join(js)

    def _run(self, core, script):
        r = subprocess.run([_node(), "-e", core + "\n" + script],
                           capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, r.stderr
        return r.stdout.strip()

    def test_aabb(self, core):
        out = self._run(core, """
            console.log(Collide.aabb(ent(0,0,10,10), ent(5,5,10,10)));
            console.log(Collide.aabb(ent(0,0,10,10), ent(20,20,10,10)));
        """)
        assert out == "true\nfalse"

    def test_moveandcollide_lands_walks_and_stops(self, core):
        """The game's real pattern: gravity sets vy before every move, so a
        standing entity keeps pressing into the tile below and re-lands
        every frame (onGround stays true). The scenarios below follow it."""
        out = self._run(core, """
            const def = { tile_size: 32, rows: ['....', '..S.', 'GGGG'] };
            const lv = Tiles.load(def);
            const k = ent(0, 0, 16, 16);
            k.vy = 300; Collide.moveAndCollide(k, lv, 0.2);   // falls 60px: bottom crosses row 2's top (64)
            console.log('land', k.y, k.onGround);             // resolves onto the tile: y = 64 - 16
            k.vy = 300; k.vx = 200; Collide.moveAndCollide(k, lv, 0.1);
            console.log('walk', k.x, k.onGround);             // gravity keeps it grounded while it walks
            const wall = ent(50, 48, 16, 16);                 // flush ON the ground, running into the S
            wall.vy = 300; wall.vx = 100; Collide.moveAndCollide(wall, lv, 0.1);
            console.log('wall', Math.round(wall.x));          // clamped to the tile face: 2*32 - 16
        """)
        assert "land 48 true" in out
        assert "walk 20 true" in out
        assert "wall 48" in out

    def test_tiles_load_grid_spawn_and_solidity(self, core):
        out = self._run(core, """
            const def = { tile_size: 32, rows: ['..P.', 'GGGG'] };
            const lv = Tiles.load(def);
            console.log(lv.cols, lv.rowCount, lv.w, lv.h);
            console.log(JSON.stringify(lv.spawn));
            console.log(lv.solidAt(0, 1), lv.solidAt(2, 0), lv.solidAt(9, 9));
            console.log(lv.solidPx(0, 33));
        """)
        assert "4 2 128 64" in out
        assert '"x":64' in out and '"y":0' in out
        assert "true false false" in out
        assert "true" in out

    def test_camera_follows_clamps_and_shakes(self, core):
        out = self._run(core, """
            const t = ent(5000, 0, 32, 32);
            Camera.follow(t, { bounds: { w: 2000, h: 704 } });
            Camera.update(0.016);
            console.log('clamp', Math.round(Camera.x), Math.round(Camera.y));
            Camera.shake(5, 0.25); Camera.update(0.016);
            console.log('shaking', Math.abs(Camera.sx) <= 5);
            Camera._shake = 0.001; Camera.update(0.01);
            console.log('settled', Camera.sx, Camera.sy);
        """)
        assert "clamp 720 0" in out          # 2000-1280: clamped, not 5000-640=4360
        assert "shaking true" in out
        assert "settled 0 0" in out

    def test_unknown_runtime_letter_throws(self, core):
        out = self._run(core, """
            try { Tiles.load({ tile_size: 32, rows: ['Q'] }); console.log('no throw'); }
            catch (e) { console.log('threw:', e.message.slice(0, 60)); }
        """)
        assert "threw:" in out and "unknown letter" in out


# ═════════════ the playable journey, per installed browser engine ══════════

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
                    reason="playwright (or any of its browsers) is not installed — the playable journey cannot run")
class TestThePlatformerPlays:
    """The plan's RE2 done-when, once per installed engine: run, jump,
    land on tiles, hit a wall, fall off and respawn, reach the flag —
    with zero page errors. The teleports place the knight determin-
    istically; the run and jump are real key input."""

    @pytest.fixture(params=ENGINES)
    def page(self, request, tmp_path):
        serve = pf_copy(tmp_path)
        b = run_build(serve)
        assert b.returncode == 0, b.stderr
        proc = subprocess.Popen([PY, "-m", "http.server", "0"], cwd=str(serve),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        import re as _re
        # the startup banner is one line - read it once, match or fail
        # (never loop on a silent stream: readline blocks)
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
            pg.evaluate("Save.hardReset()")          # a clean run, every time
            pg.evaluate("document.getElementById('again').click()")
            pg._test_errors = errors
            yield pg
            browser.close()
        proc.terminate()
        proc.wait(timeout=10)

    def test_run_jump_wall_pit_flag(self, page):
        errors = page._test_errors

        # RUN + JUMP: a real key press lifts the knight and it lands back on the tiles
        x0 = page.evaluate("Math.round(window.STARTER.knight.x)")
        page.keyboard.down("ArrowRight")
        page.wait_for_timeout(250)
        page.keyboard.press("ArrowUp")
        page.wait_for_timeout(150)
        rising = page.evaluate("window.STARTER.knight.y < 544")
        assert rising, "the jump must lift the knight off the ground"
        page.wait_for_timeout(1100)                    # the jump's airtime is ~0.9 s
        landed = page.evaluate("window.STARTER.knight.onGround && Math.round(window.STARTER.knight.y)")
        assert landed == 544, f"the knight must land back on the tiles (got {landed})"
        page.keyboard.up("ArrowRight")
        x1 = page.evaluate("Math.round(window.STARTER.knight.x)")
        assert x1 > x0, "the knight must have run right"

        # THE WALL: running into the stone wall stops at its face (832 - 64)
        page.evaluate("(() => { const k = window.STARTER.knight; k.x = 700; k.y = 544; k.vx = 0; k.vy = 0; })()")
        page.keyboard.down("ArrowRight")
        page.wait_for_timeout(400)
        at_wall = page.evaluate("Math.round(window.STARTER.knight.x)")
        assert at_wall == 768, f"the wall must stop the knight at its face (got {at_wall})"

        # ...and a jump clears it
        page.keyboard.press("ArrowUp")
        page.wait_for_timeout(700)
        past = page.evaluate("window.STARTER.knight.x > 832")
        assert past, "the jump must clear the wall"
        page.keyboard.up("ArrowRight")

        # THE PIT: dropped over a gap, the knight falls and respawns at the P spawn
        page.evaluate("(() => { const k = window.STARTER.knight; k.x = 980; k.y = 300; k.vx = 0; k.vy = 0; })()")
        page.wait_for_timeout(1600)
        respawned = page.evaluate("[Math.round(window.STARTER.knight.x), Math.round(window.STARTER.knight.y)]")
        assert respawned == [64, 544], f"a fall must respawn at the spawn (got {respawned})"

        # THE FLAG: reach it and the win shows once
        page.evaluate("(() => { const k = window.STARTER.knight; k.x = 1650; k.y = 544; k.vx = 0; k.vy = 0; })()")
        page.keyboard.down("ArrowRight")
        page.wait_for_timeout(700)
        page.keyboard.up("ArrowRight")
        won = page.evaluate("window.STARTER.wins === 1 && !document.getElementById('banner').hidden")
        assert won, "reaching the flag must show the win, exactly once"

        assert not errors, f"page errors: {errors}"
