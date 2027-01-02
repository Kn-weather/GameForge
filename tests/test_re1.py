"""The RE1 suite (0.10.0, plan v4: GameForge 1.0 — the roadmap) — the
scene core, the first phase of the engine's v2 world layer.

RE1 ships: engine/js/scene.js + render.js (opt-in through project.yaml's
`format: 2`), the entities.yaml sheet with build validation, and the
starter-platformer — the reference project (a knight that walks on a
floor). The plan's two named proofs live here as standing checks:

  - the clicker's build is BYTE-IDENTICAL before/after — proven as the
    additive property: deleting scene.js/render.js from a v1 project's
    engine/ changes its built bytes not one bit (so adding them changed
    nothing either), and the world-layer code is excluded from the page;
  - a broken entity ref fails the build naming it.

The browser-gated class runs the built platformer per installed engine
(Chromium/Firefox here — the same honest matrix as the web suite): the
knight walks with the arrow keys, flips to face its walk, the save
round-trips through a reload, and the knight's pixels really land on the
canvas (the palette color is sampled at the knight's center)."""
import os
import re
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


def _engine_builder():
    """The engine's builder as a module (its ENGINE_JS_V2 list is the
    world layer's file set - the tests follow it as it grows). Loaded
    with bytecode writing OFF: an import must never leave a
    __pycache__ inside engine/ (it would ride the web package)."""
    import importlib.util
    was = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location("engine_builder", ENGINE / "build.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    finally:
        sys.dont_write_bytecode = was


def _v2_markers(builder):
    """Each world-layer module's top-level declaration - the string that
    must NEVER appear in a v1 build."""
    markers = {}
    for mod in builder.ENGINE_JS_V2:
        text = (ENGINE / "js" / mod).read_text(encoding="utf-8")
        m = re.search(r"^(?:const|class|function)\s+([A-Za-z_$][\w$]*)", text, re.M)
        assert m, f"{mod}: no top-level declaration found"
        markers[mod] = m.group(1)
    return markers

META = {"date": "2027-01-02", "gf": APP_VERSION}


def run_build(root, *args):
    return subprocess.run([PY, "build.py", *args], cwd=str(root),
                          capture_output=True, text=True, timeout=60)


def make_wizard_clicker(tmp_path, name="RE One"):
    a = {"name": (name, True), "location": (str(tmp_path), True),
         "genre": ("Idle / clicker", True), "loop": ("x", True)}
    return ng.create_project(a, META)


# ══════════════════════ the additive guarantee (v1 untouched) ═══════════════

class TestV1IsByteIdentical:
    def test_v1_build_excludes_and_equals_the_module_free_build(self, tmp_path):
        """The plan's RE1 regression, both halves: the world layer never
        enters a v1 build, and deleting the new modules from the engine
        changes a v1 build's bytes not at all."""
        root = make_wizard_clicker(tmp_path)
        r = run_build(root)
        assert r.returncode == 0, r.stderr
        with_mods = (root / "index.html").read_bytes()

        page = with_mods.decode("utf-8")
        builder = _engine_builder()
        for mod, marker in _v2_markers(builder).items():
            # a DECLARATION-position match, not a substring: 'Anim' must not
            # be declared in a v1 page - but requestAnimationFrame (loop.js)
            # is not a declaration of Anim
            assert not re.search(rf"^(?:const|class|function)\s+{re.escape(marker)}\b",
                                 page, re.M), \
                f"{mod} ({marker}) must not be declared in a v1 build"

        for mod in builder.ENGINE_JS_V2:
            (root / "engine" / "js" / mod).unlink()
        r = run_build(root)
        assert r.returncode == 0, r.stderr
        without_mods = (root / "index.html").read_bytes()
        assert with_mods == without_mods, \
            "a v1 game must build byte-identical with or without the world layer"

    def test_format_marker_is_validated(self, tmp_path):
        root = make_wizard_clicker(tmp_path)
        pj = root / "project.yaml"
        pj.write_text(pj.read_text(encoding="utf-8").replace(
            "play_file: 'index.html'", "play_file: 'index.html'\nformat: 3"),
            encoding="utf-8")
        r = run_build(root, "--check")
        assert r.returncode == 1 and "format must be 1 or 2" in r.stderr

        pj.write_text(pj.read_text(encoding="utf-8").replace("format: 3", "format: '2'"),
                      encoding="utf-8")
        r = run_build(root, "--check")
        assert r.returncode == 1 and "bare number" in r.stderr

    def test_format2_without_the_modules_fails_naming_them(self, tmp_path):
        """format: 2 demands the world layer — a template missing it is a
        broken engine copy, and the build says so naming the file."""
        root = make_wizard_clicker(tmp_path)
        pj = root / "project.yaml"
        pj.write_text(pj.read_text(encoding="utf-8").replace(
            "play_file: 'index.html'", "play_file: 'index.html'\nformat: 2"),
            encoding="utf-8")
        (root / "engine" / "js" / "scene.js").unlink()
        (root / "engine" / "js" / "render.js").unlink()
        r = run_build(root, "--check")
        assert r.returncode == 1 and "engine/js/scene.js" in r.stderr


# ═══════════════════════════ entities.yaml validation ══════════════════════

ENT_GOOD = ("knight:\n  name: 'Knight'\n  sprite: 'knight_idle_1'\n  x: 96\n  y: 608\n"
            "slime:\n  sprite: 'knight_idle_1'\n  x: 0\n  y: 0.5\n")   # floats are numbers too


class TestEntitiesValidated:
    def _project(self, tmp_path, entities, graphics=True):
        root = make_wizard_clicker(tmp_path)
        pj = root / "project.yaml"
        pj.write_text(pj.read_text(encoding="utf-8").replace(
            "play_file: 'index.html'", "play_file: 'index.html'\nformat: 2"),
            encoding="utf-8")
        (root / "settings" / "entities.yaml").write_text(entities, encoding="utf-8")
        if graphics:
            (root / "settings" / "graphics.yaml").write_text(
                "sprites:\n  knight_idle_1:\n    file: 'assets_src/sprites/knight_idle_1.png'\n    size: 217\n",
                encoding="utf-8")
            shutil.copy(STARTER_PF / "assets_src" / "sprites" / "knight_idle_1.png",
                        root / "assets_src" / "sprites" / "knight_idle_1.png")
        return root

    def test_good_entities_check_and_build(self, tmp_path):
        root = self._project(tmp_path, ENT_GOOD)
        c = run_build(root, "--check")
        assert c.returncode == 0, c.stderr
        b = run_build(root)
        assert b.returncode == 0, b.stderr
        page = (root / "index.html").read_text(encoding="utf-8")
        assert "class Ent" in page            # format: 2 pulled the world layer in

    def test_bad_sprite_names_the_entity_and_sprite(self, tmp_path):
        root = self._project(tmp_path, ENT_GOOD.replace("sprite: 'knight_idle_1'\n  x: 96",
                                                        "sprite: 'knigt'\n  x: 96"))
        r = run_build(root, "--check")
        assert r.returncode == 1
        assert "entities.yaml: knight" in r.stderr and "'knigt'" in r.stderr

    def test_text_position_fails(self, tmp_path):
        root = self._project(tmp_path, ENT_GOOD.replace("x: 96", "x: '96'"))
        r = run_build(root, "--check")
        assert r.returncode == 1 and "entities.yaml: knight" in r.stderr \
            and "x must be a bare number" in r.stderr

    def test_scalar_entity_fails(self, tmp_path):
        root = self._project(tmp_path, "knight: 'just a string'\n")
        r = run_build(root, "--check")
        assert r.returncode == 1 and "must be a row" in r.stderr

    def test_entities_without_a_manifest_name_the_manifest(self, tmp_path):
        root = self._project(tmp_path, ENT_GOOD, graphics=False)
        r = run_build(root, "--check")
        assert r.returncode == 1 and "not in the graphics manifest" in r.stderr

    def test_no_entities_file_is_fine(self, tmp_path):
        """entities.yaml is opt-in data: a format-2 project without it
        still builds (the game places its own ents from code)."""
        root = make_wizard_clicker(tmp_path)
        pj = root / "project.yaml"
        pj.write_text(pj.read_text(encoding="utf-8").replace(
            "play_file: 'index.html'", "play_file: 'index.html'\nformat: 2"),
            encoding="utf-8")
        r = run_build(root, "--check")
        assert r.returncode == 0, r.stderr


# ═══════════════════════ the starter-platformer project ════════════════════

class TestStarterPlatformer:
    def test_engine_copy_is_the_repo_engine(self):
        """The project's engine/ is a mirror of the repo's authoritative
        engine/ (the no-drift pattern: create_project's exact copy - the
        builder moved to the root, the wizard's READMEs in place)."""
        repo_files = {p.relative_to(ENGINE).as_posix() for p in ENGINE.rglob("*")
                      if p.is_file() and p.name != "build.py"}
        pf_files = {p.relative_to(STARTER_PF / "engine").as_posix()
                    for p in (STARTER_PF / "engine").rglob("*")
                    if p.is_file() and p.name != "README.md"}   # the wizard's README, checked below
        assert repo_files == pf_files, "the engine mirror drifted - resync it"
        for rel in sorted(repo_files):
            assert (ENGINE / rel).read_bytes() == (STARTER_PF / "engine" / rel).read_bytes(), \
                f"starter-platformer/engine/{rel} differs from the repo engine"
        assert (STARTER_PF / "build.py").read_bytes() == (ENGINE / "build.py").read_bytes(), \
            "the project's build.py must be the repo engine's builder, byte for byte"
        assert not (STARTER_PF / "engine" / "build.py").exists(), \
            "the builder lives at the project root (create_project's move)"
        assert (STARTER_PF / "engine" / "README.md").read_text(encoding="utf-8") \
            == ng.ENGINE_README, "engine/README.md must be the wizard's text"
        assert (STARTER_PF / "assets_src" / "README.md").read_text(encoding="utf-8") \
            == ng.ASSETS_README, "assets_src/README.md must be the wizard's text"

    def test_placeholder_art_regenerates_byte_for_byte(self, tmp_path):
        """The placeholder art (knight, tiles, flag) is generated, never
        hand-edited: a fresh run must reproduce every committed byte
        (0.10.1: one generator - tools/make_platformer_art.py)."""
        import hashlib
        script = (REPO / "tools" / "make_platformer_art.py").read_text(encoding="utf-8")
        ns = {"__file__": str(REPO / "tools" / "make_platformer_art.py"),
              "__name__": "not_main", "OUT": tmp_path}
        exec(compile(script, "make_platformer_art.py", "exec"), ns)
        for fname, (grid, palette) in sorted(ns["pieces"]().items()):
            fresh = tmp_path / fname
            ns["write_png"](fresh, grid, palette)
            committed = (STARTER_PF / "assets_src" / "sprites" / fname).read_bytes()
            assert hashlib.sha256(fresh.read_bytes()).hexdigest() == \
                hashlib.sha256(committed).hexdigest(), \
                f"the committed {fname} must equal a fresh generation"

    def _copy(self, tmp_path):
        """A throwaway copy: the suite must never leave a generated
        index.html in the repo tree (game/index.html - the FRAGMENT -
        always comes along; only the root-level build output is skipped)."""
        serve = tmp_path / "pf"
        shutil.copytree(STARTER_PF, serve)
        if (serve / "index.html").exists():
            (serve / "index.html").unlink()
        return serve

    def test_checks_builds_deterministically_and_carries_the_layer(self, tmp_path):
        root = self._copy(tmp_path)
        c = run_build(root, "--check")
        assert c.returncode == 0, c.stderr
        b = run_build(root)
        assert b.returncode == 0, b.stderr
        h1 = (root / "index.html").read_bytes()
        run_build(root)
        assert (root / "index.html").read_bytes() == h1, "the build must be deterministic"
        page = h1.decode("utf-8")
        assert "class Ent" in page and "const Render" in page   # the world layer rides
        assert "data:image/png;base64," in page                 # the knight embeds
        assert "gameforge_starter_platformer_v1" in page        # its own save key
        assert not (STARTER_PF / "index.html").exists(), \
            "the suite must never generate index.html in the repo tree"

    def test_broken_entity_edit_caught_by_check(self, tmp_path):
        """The owner edits entities.yaml through GameForge; a broken edit
        (a typo'd sprite) must be caught by --check before anything ships."""
        root = self._copy(tmp_path)
        ents = root / "settings" / "entities.yaml"
        ents.write_text(ents.read_text(encoding="utf-8")
                        .replace("sprite: 'knight_idle_1'", "sprite: 'knigt'"),
                        encoding="utf-8")
        r = run_build(root, "--check")
        assert r.returncode == 1 and "'knigt'" in r.stderr

    def test_the_editor_opens_it(self, win, app):
        """RE1's done-when: the project reopens in GameForge - project.yaml
        is detected (0.9.10's Profile.detect), every settings file is a tab
        (friendly labels), entities.yaml included - and because it declares
        graphics.yaml, the Assets page opens too (the knight is swappable
        through Replace file… without code)."""
        win.load(STARTER_PF / "settings"); app.processEvents()
        assert win.profile.game == "Starter Platformer"
        names = {win.tabs.tabText(i) for i in range(win.tabs.count())}
        for tab in ("Theme", "Balance", "Entities", "Graphics", "Assets", "Level"):
            assert tab in names, f"the {tab} tab must open"


# ═════════════ the built platformer, per installed browser engine ══════════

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
                    reason="playwright (or any of its browsers) is not installed — the platformer's live walk cannot run")
class TestTheKnightWalks:
    """The built starter-platformer, once per installed engine: the knight
    walks with the arrow keys, flips to face the walk, the save round-trips
    through a reload, and the knight's palette color really lands on the
    canvas at the knight's position."""

    @pytest.fixture(params=ENGINES)
    def page(self, request, tmp_path):
        # a served, freshly BUILT copy: localStorage needs a real origin,
        # not file:// - and the suite never builds into the repo tree
        # (the game/index.html fragment comes along; the root-level build
        # output does not - it is generated below)
        serve = tmp_path / "served"
        shutil.copytree(STARTER_PF, serve)
        if (serve / "index.html").exists():
            (serve / "index.html").unlink()
        b = run_build(serve)
        assert b.returncode == 0, b.stderr
        proc = subprocess.Popen([PY, "-m", "http.server", "0"], cwd=str(serve),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        port = None
        import time
        for _ in range(50):
            line = proc.stdout.readline().decode("utf-8", "replace")
            if "HTTP server running" in line or "Serving HTTP" in line or "at http" in line.lower():
                import re as _re
                m = _re.search(r"port (\d+)", line, _re.I) or _re.search(r":(\d+)", line)
                if m:
                    port = m.group(1)
                    break
        assert port, "the test server did not report its port"
        url = f"http://127.0.0.1:{port}/"
        with PS.sync_playwright() as p:
            browser = getattr(p, request.param).launch()
            pg = browser.new_page()
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(url)
            # window.STARTER is the game's own test hook (top-level consts
            # like Render are script-scoped, not window properties)
            pg.wait_for_function("window.STARTER")
            pg._test_errors = errors
            yield pg
            browser.close()
        proc.terminate()
        proc.wait(timeout=10)

    def test_walk_flip_save_and_pixels(self, page):
        errors = page._test_errors
        x0 = page.evaluate("Math.round(window.STARTER.x)")
        page.keyboard.down("ArrowRight")
        page.wait_for_timeout(400)
        page.keyboard.up("ArrowRight")
        x1 = page.evaluate("Math.round(window.STARTER.x)")
        assert x1 > x0, f"the knight must walk right (x0={x0}, x1={x1})"
        assert page.evaluate("window.STARTER.face") == 1

        page.keyboard.down("ArrowLeft")
        page.wait_for_timeout(200)
        page.keyboard.up("ArrowLeft")
        assert page.evaluate("window.STARTER.face") == -1, "the knight must flip to face left"

        # the knight's palette color (dark steel 74,83,97) at its center -
        # sized by the balance data (the owner tunes the knight's size)
        px = page.evaluate("""(() => {
            const c = document.getElementById('world');
            const x = c.getContext('2d');
            const s = c.width / Render.VW, sy = c.height / Render.VH;
            const half = DATA.balance.knight.size / 2;
            const k = window.STARTER.knight;
            const d = x.getImageData(Math.floor((k.x + half) * s),
                                     Math.floor((k.y + half) * sy), 1, 1).data;
            return [d[0], d[1], d[2], d[3]];
        })()""")
        assert px[3] == 255, "the knight's pixels must be on the canvas"
        assert (px[0], px[1], px[2]) == (74, 83, 97), \
            f"the sampled pixel must be the knight's steel - got {px}"

        # the save round-trips through a reload (compare against the
        # position at save time - the left walk moved the knight)
        xs = page.evaluate("Math.round(window.STARTER.x)")
        page.evaluate("Save.save()")
        page.reload()
        page.wait_for_function("window.STARTER")
        assert abs(page.evaluate("window.STARTER.x") - xs) < 40, \
            "the saved position must survive the reload"
        assert page.evaluate("window.STARTER.face") == -1, "the facing saves too"

        assert not errors, f"page errors: {errors}"
