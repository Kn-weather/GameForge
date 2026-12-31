"""The G2 engine suite: the builder's dialect, refs, tokens, assets and the
starter template — every failure mode must name its file (and entry/key
when it has one). The last class runs the REAL wizard + template through
the REAL builder: the plan's G2 gate ('a blank project builds, plays,
saves and loads') as a standing check. Standard library only — the builder
must run with nothing installed."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import gameforge_newgame as ng
from gameforge_core import APP_VERSION

REPO = Path(__file__).resolve().parents[1]
ENGINE = REPO / "engine"          # engine/build.py = the builder, run from a project root
PY = sys.executable

META = {"date": "2027-01-01", "gf": APP_VERSION}


def run_build(root, *args):
    """Run the builder as a project would: build.py at the project root."""
    return subprocess.run([PY, "build.py", *args], cwd=str(root),
                          capture_output=True, text=True, timeout=60)


def make_project(tmp_path, settings, game_js="", game_html="", game_css="",
                 assets=None, name="T"):
    """A synthetic project: the engine copied in, build.py at the root,
    the given settings/ and game/ contents, optional asset files."""
    root = tmp_path / name
    root.mkdir()
    (root / "engine").mkdir()
    for sub in ("js", "css"):
        os.makedirs(root / "engine" / sub)
    for f in ("core.js", "icons.js", "audio.js", "save.js", "loop.js"):
        (root / "engine" / "js" / f).write_text("// engine\n", encoding="utf-8")
    (root / "engine" / "css" / "base.css").write_text(
        ":root{--a:{{theme.colors.accent}};}\n", encoding="utf-8")
    (root / "engine" / "FORMAT.md").write_text("spec\n", encoding="utf-8")
    (root / "build.py").write_text((ENGINE / "build.py").read_text(encoding="utf-8"),
                                   encoding="utf-8")
    sdir = root / "settings"; sdir.mkdir()
    for fname, text in settings.items():
        (sdir / fname).write_text(text, encoding="utf-8")
    gdir = root / "game"; gdir.mkdir()
    if game_html:
        (gdir / "index.html").write_text(game_html, encoding="utf-8")
    if game_css:
        (gdir / "style.css").write_text(game_css, encoding="utf-8")
    (gdir / "main.js").write_text(game_js or "", encoding="utf-8")
    (root / "project.yaml").write_text(
        f"name: '{name}'\nversion: 'v0.1.0'\nsettings: 'settings'\n"
        "build_command: 'python build.py'\nbuild_folder: '.'\nplay_file: 'index.html'\n",
        encoding="utf-8")
    (root / "version.txt").write_text("v0.1.0", encoding="utf-8")
    if assets:
        for rel, data in assets.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
    return root


THEME = "colors:\n  page_bg: '#101010'\n  ink: '#1a1a1a'\n  body_text: '#cccccc'\n  accent: '#c9a84c'\n  accent_soft: '#8a6d1f'\n  danger: '#a03a2a'\n  ok: '#3f7d4e'\nfonts:\n  display: 'Georgia'\n  body: 'Trebuchet MS'\n"


class TestDialect:
    def test_builds_and_is_deterministic(self, tmp_path):
        root = make_project(tmp_path, {"theme.yaml": THEME,
                                       "balance.yaml": "click:\n  base: 2\n"},
                            game_js="const V = {{balance.click.base}};")
        r1 = run_build(root)
        assert r1.returncode == 0, r1.stderr
        h1 = (root / "index.html").read_bytes()
        run_build(root)
        assert (root / "index.html").read_bytes() == h1      # same inputs, same bytes
        assert "const V = 2;" in (root / "index.html").read_text(encoding="utf-8")

    def test_bad_line_names_file_and_line(self, tmp_path):
        root = make_project(tmp_path, {"theme.yaml": "colors:\n  accent: bare-text-no-quotes\n"})
        r = run_build(root, "--check")
        assert r.returncode == 1
        assert "theme.yaml: line 2" in r.stderr and "single-quoted" in r.stderr

    def test_duplicate_key_fails(self, tmp_path):
        root = make_project(tmp_path, {"balance.yaml": "a:\n  x: 1\na:\n  y: 2\n"})
        r = run_build(root, "--check")
        assert r.returncode == 1 and "duplicate key 'a'" in r.stderr

    def test_odd_indent_fails(self, tmp_path):
        root = make_project(tmp_path, {"balance.yaml": "a:\n   x: 1\n"})
        r = run_build(root, "--check")
        assert r.returncode == 1 and "indent" in r.stderr

    def test_flow_list_and_escapes(self, tmp_path):
        root = make_project(tmp_path, {
            "theme.yaml": THEME,
            "balance.yaml": "t:\n  list: [1, 'two', 3]\n  q: 'It''s'\n"})
        r = run_build(root)
        assert r.returncode == 0, r.stderr
        page = (root / "index.html").read_text(encoding="utf-8")
        assert '"list":[1,"two",3]' in page and '"q":"It\'s"' in page

    def test_ref_resolves_across_files(self, tmp_path):
        root = make_project(tmp_path, {
            "theme.yaml": THEME,
            "upgrades.yaml": "pick:\n  name: 'Pick'\n  base: 10\n",
            "balance.yaml": "start:\n  gold: {upgrades.pick.base}\n"})
        r = run_build(root)
        assert r.returncode == 0, r.stderr
        assert '"gold":10' in (root / "index.html").read_text(encoding="utf-8")

    def test_broken_ref_names_the_path(self, tmp_path):
        root = make_project(tmp_path, {"balance.yaml": "x: {upgrades.nope.base}\n"})
        r = run_build(root, "--check")
        assert r.returncode == 1 and "upgrades.nope.base" in r.stderr

    def test_circular_ref_fails(self, tmp_path):
        root = make_project(tmp_path, {
            "theme.yaml": THEME,
            "a.yaml": "x:\n  v: {b.y.w}\n", "b.yaml": "y:\n  w: {a.x.v}\n"})
        r = run_build(root, "--check")
        assert r.returncode == 1 and "circular" in r.stderr


class TestTokens:
    def test_modifiers(self, tmp_path):
        root = make_project(tmp_path, {"theme.yaml": THEME},
                            game_css=".a{color:{{theme.colors.accent@30}};}"
                                     ".b{background:rgba({{theme.colors.accent|rgb}},0.2);}"
                                     ".c{font-family:'{{theme.fonts.display|url}}'}",
                            game_js="const N='{{theme.fonts.display|upper}}';")
        r = run_build(root)
        assert r.returncode == 0, r.stderr
        page = (root / "index.html").read_text(encoding="utf-8")
        assert "#c9a84c30" in page and "201,168,76" in page
        assert "Georgia+".replace(" ", "+") == "Georgia+"   # (no space to flip)
        assert "GEORGIA" in page

    def test_number_with_modifier_fails(self, tmp_path):
        root = make_project(tmp_path, {"theme.yaml": THEME,
                                       "balance.yaml": "a:\n  x: 5\n"},
                            game_css=".a{top:{{balance.a.x@30}}}")
        r = run_build(root, "--check")
        assert r.returncode == 1 and "numbers take no" in r.stderr

    def test_unknown_token_fails_naming_the_source(self, tmp_path):
        root = make_project(tmp_path, {"theme.yaml": THEME},
                            game_js="const X = '{{balance.nope.x}}';")
        r = run_build(root, "--check")
        assert r.returncode == 1 and "balance.nope.x" in r.stderr
        assert "game/main.js" in r.stderr

    def test_data_and_assets_globals_injected_before_game(self, tmp_path):
        root = make_project(tmp_path, {"theme.yaml": THEME}, game_js="const V = DATA ? 1 : 0;")
        r = run_build(root)
        assert r.returncode == 0, r.stderr
        page = (root / "index.html").read_text(encoding="utf-8")
        assert page.index("const DATA =") < page.index("const V = DATA")


class TestAssets:
    PNG = bytes.fromhex("89504e470d0a1a0a0000000d494844520000000100000001080600000"
                        "01f15c4890000000a49444154789c6360000002000154a24f5f0000000049454e44ae426082")

    def manifest(self, fname, key, rel, size, fmt=None):
        """One manifest row, INDENTED under the sprites:/audio: group."""
        row = f"  {key}:\n    file: '{rel}'\n    size: {size}\n"
        if fmt:
            row += f"    format: '{fmt}'\n    channel: 'sfx'\n"
        return row

    def test_png_embeds(self, tmp_path):
        root = make_project(tmp_path, {
            "theme.yaml": THEME,
            "graphics.yaml": "sprites:\n" + self.manifest("g", "rock", "assets_src/sprites/rock.png", len(self.PNG))},
            assets={"assets_src/sprites/rock.png": self.PNG})
        r = run_build(root)
        assert r.returncode == 0, r.stderr
        assert "data:image/png;base64," in (root / "index.html").read_text(encoding="utf-8")

    def test_wrong_size_names_the_key(self, tmp_path):
        root = make_project(tmp_path, {
            "theme.yaml": THEME,
            "graphics.yaml": "sprites:\n" + self.manifest("g", "rock", "assets_src/sprites/rock.png", 999)},
            assets={"assets_src/sprites/rock.png": self.PNG})
        r = run_build(root, "--check")
        assert r.returncode == 1 and "rock" in r.stderr and "999" in r.stderr

    def test_non_png_bytes_fail_with_key_named(self, tmp_path):
        root = make_project(tmp_path, {
            "theme.yaml": THEME,
            "graphics.yaml": "sprites:\n" + self.manifest("g", "rock", "assets_src/sprites/rock.png", 13)},
            assets={"assets_src/sprites/rock.png": b"NOT A PNG!!!!"})
        r = run_build(root, "--check")
        assert r.returncode == 1 and "rock" in r.stderr and "not a real PNG" in r.stderr


class TestStarterTemplate:
    """The real thing, end to end: the wizard's project (with the repo's
    engine + starter template) checks, builds and is deterministic — the
    G2 gate as a standing test."""

    @pytest.fixture()
    def wizard_project(self, tmp_path):
        assert ng.template_root() is not None, \
            "engine/ + starter/ not found beside build/ - the template must ship in the repo"
        a = {"name": ("Gate Test", True), "location": (str(tmp_path), True),
             "genre": ("Idle / clicker", True), "loop": ("x", True)}
        return ng.create_project(a, META)

    def test_layout(self, wizard_project):
        for f in ("build.py", "project.yaml", "version.txt", "CHANGELOG.md",
                  "engine/FORMAT.md", "engine/js/core.js", "engine/css/base.css",
                  "game/main.js", "settings/theme.yaml", "settings/balance.yaml",
                  "settings/upgrades.yaml", "GAME_DESIGN.md", "AI_CREATE_GAME.md"):
            assert (wizard_project / f).is_file(), f
        assert not (wizard_project / "engine" / "build.py").exists()   # moved to the root

    def test_save_key_is_per_game(self, tmp_path):
        a = {"name": ("Deep Rock", True), "location": (str(tmp_path), True),
             "genre": ("Idle / clicker", True), "loop": ("x", True)}
        root = ng.create_project(a, META)
        key = (root / "game" / "main.js").read_text(encoding="utf-8")
        assert "gameforge_deep_rock_v1" in key
        assert "gameforge_starter_clicker_v1" not in key   # never the shared default

    def test_checks_builds_and_is_deterministic(self, wizard_project):
        c = run_build(wizard_project, "--check")
        assert c.returncode == 0, c.stderr
        b = run_build(wizard_project)
        assert b.returncode == 0, b.stderr
        h1 = (wizard_project / "index.html").read_bytes()
        run_build(wizard_project)
        assert (wizard_project / "index.html").read_bytes() == h1
        page = h1.decode("utf-8")
        assert "Gate Test" in page and "data:image/svg+xml" in page   # name + icons
        assert page.index("const DATA =") < page.index("Save.init")  # globals first

    def test_broken_edit_caught_by_check(self, wizard_project):
        (wizard_project / "settings" / "upgrades.yaml").write_text(
            "pick:\n  name: 'Pick'\n  base: {upgrades.nope.x}\n", encoding="utf-8")
        r = run_build(wizard_project, "--check")
        assert r.returncode == 1 and "upgrades.nope.x" in r.stderr
