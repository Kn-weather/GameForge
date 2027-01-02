"""The GFW3 suite (0.9.13, plan: GameForge Web) — the base-project package.

GFW0's audit ruled the website never regenerates the engine: it
distributes a versioned package assembled from this repo's own engine/
and starter/ by tools/make_web_base.py. These checks hold that promise
on every run: the committed package regenerates byte-for-byte, its
contents are exactly what create_project() copies, and — the phase's
acceptance — the simulated web flow (unpack the package, apply the
save-key substitution, add the parameterized files) passes the REAL
engine builder's --check and builds a deterministic, playable-shaped
index.html."""
import importlib.util
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import gameforge_newgame as ng

REPO = Path(__file__).resolve().parents[1]
ASSETS = REPO / "web" / "assets"
PKG = ASSETS / "base-project.v1.zip"
MANIFEST = ASSETS / "base-project.manifest.json"
FIX = Path(__file__).resolve().parent / "fixtures" / "gfw1"

_spec = importlib.util.spec_from_file_location(
    "make_web_base", REPO / "tools" / "make_web_base.py")
mwb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mwb)


def fixture_interview():
    src = json.loads((FIX / "answers.json").read_text(encoding="utf-8"))
    return {k: tuple(v) for k, v in src["answers"].items()}, src["meta"]


def package_entries(path=PKG):
    """The package as {name: bytes} + its directory entries."""
    files, dirs = {}, []
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if name.endswith("/"):
                dirs.append(name)
            else:
                files[name] = z.read(name)
    return files, dirs


def simulate_web_build(name):
    """EXACTLY what the GameForge Web export (GFW2+GFW4) will do to the
    package — this helper is that flow's reference: unpack, substitute
    the per-game save key, add the parameterized files (from the same
    builders and the GFW1 parity fixtures). Returns {rel: bytes}."""
    answers, meta = fixture_interview()
    answers = dict(answers, name=(ng.clean_name(name), True))   # the name rides every document
    files, _dirs = package_entries()
    key = "gameforge_" + ng.sanitize_name(name).lower().replace(" ", "_").replace("-", "_") + "_v1"
    files["game/main.js"] = files["game/main.js"].replace(
        mwb.SAVE_KEY_TEMPLATE.encode("utf-8"), key.encode("utf-8"))
    display = ng.clean_name(name)
    files["project.yaml"] = ng.build_project_yaml(display).encode("utf-8")
    files["version.txt"] = b"v0.1.0"      # exactly what create_project writes (no newline)
    files["CHANGELOG.md"] = (
        f"# {display} changelog\n\n## v0.1.0\n- Project created by the GameForge New Game "
        f"wizard, shipping the starter clicker. The designed game replaces it.\n").encode("utf-8")
    files["GAME_DESIGN.md"] = ng.build_design_md(answers, meta).encode("utf-8")
    files["AI_CREATE_GAME.md"] = ng.build_prompt_md(answers, meta).encode("utf-8")
    files["HANDOFF.md"] = ng.build_handoff_md(display).encode("utf-8")
    return files


def write_project(root, files):
    root = Path(root)
    for rel, data in files.items():
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    (root / "assets_src" / "sprites").mkdir(parents=True, exist_ok=True)
    (root / "assets_src" / "audio").mkdir(parents=True, exist_ok=True)
    return root


class TestPackageDeterminism:
    """The committed package IS what the generator produces."""

    def test_regeneration_is_byte_stable(self):
        date = json.loads(MANIFEST.read_text(encoding="utf-8"))["build_date"]
        files = mwb.package_files()
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            pkg = mwb.build_zip(Path(td) / PKG.name, files)
            assert pkg.read_bytes() == PKG.read_bytes(), \
                "web/assets/base-project.v1.zip is not what make_web_base.py " \
                "produces — regenerate it after any engine/starter change"
            man = mwb.build_manifest(pkg, date, files)
            assert man == json.loads(MANIFEST.read_text(encoding="utf-8")), \
                "the manifest drifted from a fresh build — rerun " \
                "tools/make_web_base.py --date " + date

    def test_manifest_describes_the_committed_package(self):
        m = json.loads(MANIFEST.read_text(encoding="utf-8"))
        assert m["package"] == PKG.name
        assert m["package_sha256"] == "sha256:" + mwb.sha256_file(PKG)
        assert m["template_version"] == mwb.TEMPLATE_VERSION
        assert m["gameforge_version"] == __import__("gameforge_core").APP_VERSION
        assert m["format_fingerprint"] == "sha256:" + mwb.sha256_file(REPO / "engine" / "FORMAT.md")
        assert m["save_key_template"] == "gameforge_starter_clicker_v1"
        files, dirs = package_entries()
        assert m["file_count"] == len(files) + len(dirs)


class TestPackageIsTheTemplate:
    """The package's contents are exactly the files create_project()
    copies — nothing more (no caches, no index.html: the builder
    generates that), nothing less."""

    def test_equals_create_projects_copies(self, tmp_path):
        answers, meta = fixture_interview()
        answers = dict(answers, location=(str(tmp_path), True))
        proj = ng.create_project(answers, meta)
        files, dirs = package_entries()
        assert sorted(files) == [
            "assets_src/README.md", "build.py",
            "engine/FORMAT.md", "engine/README.md", "engine/css/base.css",
            "engine/js/ai.js", "engine/js/anim.js", "engine/js/audio.js",
            "engine/js/camera.js", "engine/js/collide.js", "engine/js/core.js",
            "engine/js/icons.js", "engine/js/input.js", "engine/js/loop.js",
            "engine/js/render.js", "engine/js/save.js", "engine/js/scene.js",
            "engine/js/tiles.js",
            "game/index.html", "game/main.js", "game/style.css",
            "settings/balance.yaml", "settings/theme.yaml", "settings/upgrades.yaml"]
        assert sorted(dirs) == ["assets_src/", "assets_src/audio/", "assets_src/sprites/"]
        assert files["build.py"] == (proj / "build.py").read_bytes()
        for rel in files:
            if rel.startswith("engine/") and rel != "engine/README.md":
                assert files[rel] == (proj / rel).read_bytes(), rel
            elif rel.startswith("settings/") or rel.startswith("game/") and rel != "game/main.js" \
                    or rel == "assets_src/README.md":
                assert files[rel] == (proj / rel).read_bytes(), rel
        assert files["engine/README.md"] == (proj / "engine" / "README.md").read_bytes()
        # main.js in the package carries the TEMPLATE save key; the
        # project's carries the per-game one — the substitution is the
        # web's one job, proven in TestWebSimulation
        assert mwb.SAVE_KEY_TEMPLATE.encode() in files["game/main.js"]
        assert mwb.SAVE_KEY_TEMPLATE.encode() not in (proj / "game" / "main.js").read_bytes()

    def test_no_caches_no_generated_output(self):
        files, _dirs = package_entries()
        for name in files:
            assert "__pycache__" not in name and not name.endswith(".pyc")
            assert name != "index.html"      # the builder generates it, never shipped


class TestWebSimulation:
    """THE GFW3 acceptance: the simulated web flow — unpack the package,
    substitute the save key, add the parameterized files — produces a
    project the REAL engine builder accepts (python build.py --check),
    that builds a deterministic index.html, with the per-game save key
    in place. This is the same bar the wizard's own projects are held
    to (tests/test_engine.py::TestStarterTemplate)."""

    def test_simulated_project_checks_builds_and_is_deterministic(self, tmp_path):
        files = simulate_web_build("Deep Rock Delve")
        root = write_project(tmp_path / "Deep Rock Delve", files)
        key = "gameforge_deep_rock_delve_v1"
        assert key.encode() in (root / "game" / "main.js").read_bytes()
        # --check validates without writing
        r = subprocess.run([sys.executable, "build.py", "--check"], cwd=root,
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        # the build assembles index.html
        r = subprocess.run([sys.executable, "build.py"], cwd=root,
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        first = (root / "index.html").read_bytes()
        assert first and b"<html" in first.lower()
        # rebuilding with no changes changes nothing (reproducible)
        r = subprocess.run([sys.executable, "build.py"], cwd=root,
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        assert (root / "index.html").read_bytes() == first

    def test_simulation_matches_the_wizards_project(self, tmp_path):
        """Stronger than 'works': the simulated files equal what the
        desktop wizard writes for the same interview — the no-drift
        guarantee, proven on the byte level (the parity the GFW1
        fixtures set up)."""
        name = "Deep Rock Delve"
        answers, meta = fixture_interview()
        answers = dict(answers, name=(name, True), location=(str(tmp_path), True))
        proj = ng.create_project(answers, meta)
        files = simulate_web_build(name)
        for rel in ("project.yaml", "version.txt", "CHANGELOG.md",
                    "GAME_DESIGN.md", "AI_CREATE_GAME.md", "HANDOFF.md",
                    "game/main.js"):
            assert files[rel] == (proj / rel).read_bytes(), \
                f"web simulation and the wizard disagree on {rel}"
