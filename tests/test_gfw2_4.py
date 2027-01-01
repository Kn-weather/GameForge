"""The GFW2+GFW4 suite (0.9.14, plan: GameForge Web) — the site and the
browser export.

Three layers, per the approved GFW0 plan:

* ALWAYS-RUN static checks — the generated site files regenerate
  byte-for-byte, the inlined bank equals shared/new_game_questions.json,
  every local asset reference resolves, JSZip is the pinned vendored
  build, the version stamp agrees with the app, and the house standard
  holds (no emoji anywhere in the site's own files).
* NODE-GATED builder parity (skips with a reason when node is absent) —
  web/js/builders.js runs on the frozen GFW1 fixture interview and must
  produce the exact bytes of the four committed expected documents.
* BROWSER-GATED end-to-end parity, one run per available engine
  (GFW6, 0.9.15 — Chromium and Firefox where installed; skips with a
  reason when an engine or playwright itself is absent) — the real
  page, served over HTTP: the interview's export produces, file for
  file and byte for byte, what the desktop wizard's create_project
  writes for the same answers — the no-drift guarantee running
  against the actual shipped site, on every engine the machine can
  launch."""
import importlib.util
import json
import re
import shutil
import socket
import subprocess
import sys
import threading
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

import pytest

import gameforge_newgame as ng
from gameforge_core import APP_VERSION

REPO = Path(__file__).resolve().parents[1]
WEB = REPO / "web"
FIX = Path(__file__).resolve().parent / "fixtures" / "gfw1"

_spec = importlib.util.spec_from_file_location(
    "export_web_assets", REPO / "tools" / "export_web_assets.py")
ewa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ewa)

_spec3 = importlib.util.spec_from_file_location(
    "test_gfw3", Path(__file__).resolve().parent / "test_gfw3.py")
gfw3 = importlib.util.module_from_spec(_spec3)
sys.modules["test_gfw3"] = gfw3          # its imports resolve normally
_spec3.loader.exec_module(gfw3)


def fixture_interview():
    src = json.loads((FIX / "answers.json").read_text(encoding="utf-8"))
    return {k: tuple(v) for k, v in src["answers"].items()}, src["meta"]


def build_changelog_bytes(name):
    """create_project's CHANGELOG.md text for one name (the parity target)."""
    return (f"# {name} changelog\n\n## v0.1.0\n- Project created by the GameForge New Game "
            f"wizard, shipping the starter clicker. The designed game replaces it.\n").encode("utf-8")


# ═════════════════════════ the always-run checks ══════════════════════════

class TestSiteFiles:
    def test_generated_site_files_regenerate(self):
        """questions.js / texts.js / site-icons.js are generated — the
        committed copies must equal a fresh build (change the bank or the
        texts, then run tools/export_web_assets.py)."""
        assert (WEB / "js" / "questions.js").read_text(encoding="utf-8") == \
            ewa.build_questions_js(), "web/js/questions.js is stale"
        assert (WEB / "js" / "texts.js").read_text(encoding="utf-8") == \
            ewa.build_texts_js(), "web/js/texts.js is stale"
        assert (WEB / "js" / "site-icons.js").read_text(encoding="utf-8") == \
            ewa.build_site_icons_js(), "web/js/site-icons.js is stale"

    def test_inlined_bank_equals_the_shared_mirror(self):
        qjs = (WEB / "js" / "questions.js").read_text(encoding="utf-8")
        payload = qjs[qjs.index("window.GFW_QUESTIONS = ") +
                      len("window.GFW_QUESTIONS = "):].rstrip().rstrip(";")
        assert json.loads(payload) == json.loads(
            (REPO / "shared" / "new_game_questions.json").read_text(encoding="utf-8"))

    def test_every_local_reference_resolves(self):
        """The page must work served from a subfolder (GitHub Pages
        main / web): every local src/href in index.html exists under
        web/, and every fetch target the app uses exists too."""
        html = (WEB / "index.html").read_text(encoding="utf-8")
        refs = re.findall(r'(?:src|href)="(?!https?:|#|data:)([^"]+)"', html)
        assert refs, "no local references found — the parse is wrong"
        for r in refs:
            assert (WEB / r).is_file(), f"index.html references missing file: {r}"
        for fetched in ("assets/base-project.v1.zip",
                        "assets/base-project.manifest.json"):
            assert (WEB / fetched).is_file(), f"the app fetches missing file: {fetched}"
        # all paths the app builds are relative (no leading /, no http)
        appjs = (WEB / "js" / "app.js").read_text(encoding="utf-8")
        for m in re.findall(r'fetch\("([^"]+)"\)', appjs):
            assert not m.startswith("/") and "://" not in m, f"non-relative fetch: {m}"

    def test_jszip_is_the_pinned_vendored_build(self):
        """GFW4's rule: bundled and version-pinned, never a CDN."""
        js = (WEB / "assets" / "js" / "jszip.min.js").read_text(encoding="utf-8")
        assert "JSZip v3.10.1" in js, "the vendored JSZip is not 3.10.1"
        assert (WEB / "assets" / "js" / "jszip.LICENSE.markdown").is_file()
        html = (WEB / "index.html").read_text(encoding="utf-8")
        assert "jszip.min.js" in html and "cdn" not in html.lower()

    def test_site_version_agrees_with_the_app(self):
        appjs = (WEB / "js" / "app.js").read_text(encoding="utf-8")
        m = re.search(r'GF_VERSION = "([0-9.]+)"', appjs)
        assert m and m.group(1) == APP_VERSION, \
            f"app.js GF_VERSION {m and m.group(1)} != APP_VERSION {APP_VERSION}"

    def test_no_emoji_in_the_site(self):
        """The house standard applies to the site itself: game-icons.net
        SVGs, never emoji — in the page, the styles and the hand-written
        scripts (the generated data files are covered by the bank test).
        Box-drawing separators (the codebase's own comment style) and the
        typography marks the copy uses are not emoji."""
        allowed = set(range(0x2500, 0x2580)) | set(range(0x2190, 0x2194)) | \
            {0x2014, 0x2019, 0x00b7, 0x00d7}
        for f in ("web/index.html", "web/css/style.css", "web/js/app.js",
                  "web/js/builders.js"):
            text = (REPO / f).read_text(encoding="utf-8")
            for ch in text:
                assert ord(ch) < 0x2190 or ord(ch) in allowed, \
                    f"emoji/symbol in {f}: {ch!r}"

    def test_the_four_scripts_load_in_order(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        order = re.findall(r'<script src="js/([^"]+)"></script>', html)
        assert order == ["questions.js", "texts.js", "site-icons.js",
                         "builders.js", "app.js"]


# ═════════════════════════ the node-gated builder parity ══════════════════

NODE = shutil.which("node")

@pytest.mark.skipif(NODE is None, reason="node is not installed — the JS builder parity cannot run")
class TestBuildersUnderNode:
    """web/js/builders.js on the frozen fixture interview must produce the
    exact bytes of the committed expected documents (the same parity set
    that pins the desktop builders)."""

    RUNNER = r"""
const fs = require("fs"), vm = require("vm");
const ctx = { window: {} }; vm.createContext(ctx);
for (const f of ["web/js/questions.js", "web/js/texts.js", "web/js/builders.js"])
  vm.runInContext(fs.readFileSync(f, "utf-8"), ctx, { filename: f });
const GFW = ctx.window.GFW;
const src = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
const answers = src.answers, meta = src.meta;
const name = answers.name[0];
const out = {
  design: GFW.buildDesignMd(answers, meta),
  prompt: GFW.buildPromptMd(answers, meta),
  handoff: GFW.buildHandoffMd(name),
  project: GFW.buildProjectYaml(name),
  changelog: GFW.buildChangelogMd(GFW.cleanName(name)),
  savekey: GFW.saveKeyOf(name),
  clean_multi: GFW.cleanName("Deep\nRock\u2028Delve\x1b"),
  sanitize_multi: GFW.sanitizeName("Deep\nRock Delve"),
};
process.stdout.write(JSON.stringify(out));
"""

    def test_byte_parity_with_the_fixtures(self, tmp_path):
        runner = tmp_path / "runner.js"
        runner.write_text(self.RUNNER, encoding="utf-8")
        r = subprocess.run([NODE, str(runner), str(FIX / "answers.json")],
                           cwd=REPO, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
        out = json.loads(r.stdout)
        for key, fname in [("design", "GAME_DESIGN.md"), ("prompt", "AI_CREATE_GAME.md"),
                           ("handoff", "HANDOFF.md"), ("project", "project.yaml")]:
            expected = (FIX / fname).read_text(encoding="utf-8")
            assert out[key] == expected, f"{fname}: the JS and Python builders disagree"
        name = json.loads((FIX / "answers.json").read_text(encoding="utf-8"))["answers"]["name"][0]
        # the changelog + save key against the Python originals
        assert out["changelog"].encode("utf-8") == build_changelog_bytes(ng.clean_name(name))
        assert out["savekey"] == "gameforge_" + ng.sanitize_name(name).lower() \
            .replace(" ", "_").replace("-", "_") + "_v1"
        # the GFW1 hardening ports exactly
        assert out["clean_multi"] == "Deep Rock Delve"         # lines fold, ESC eaten
        assert ng.clean_name("Deep\nRock\u2028Delve\x1b") == "Deep Rock Delve"
        assert out["sanitize_multi"] == "Deep Rock Delve"


# ═════════════════════════ the browser-gated end-to-end ═══════════════════

def _playwright():
    try:
        import playwright.sync_api as ps
        return ps
    except ImportError:
        return None


PS = _playwright()


def _engines_available(ps):
    """The installed playwright engines this machine can actually launch.
    GFW6 (0.9.15): the compatibility matrix is automated as far as the
    machine allows — Chromium and Firefox here; Edge (Chromium's engine),
    Android Chrome and iPhone Safari remain the owner's manual pass,
    honestly marked NOT VERIFIED until run."""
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
                    reason="playwright (or any of its browsers) is not installed — the browser end-to-end cannot run")
class TestSiteEndToEnd:
    """The real page over HTTP, once per available browser engine (GFW6's
    automated matrix): the export produces, file for file and byte for
    byte, what the desktop wizard writes for the same answers — plus the
    interview's own semantics (defaults marked, required gated, answers
    persist) and the layout (no horizontal overflow at desktop and phone
    widths)."""

    @pytest.fixture(scope="class")
    def site(self):
        from functools import partial
        handler = partial(SimpleHTTPRequestHandler, directory=str(REPO))
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        httpd = HTTPServer(("127.0.0.1", port), handler)
        th = threading.Thread(target=httpd.serve_forever, daemon=True)
        th.start()
        try:
            yield f"http://127.0.0.1:{port}"
        finally:
            httpd.shutdown()

    @pytest.fixture(scope="class", params=ENGINES)
    def page(self, site, request):
        with PS.sync_playwright() as p:
            browser = getattr(p, request.param).launch()
            pg = browser.new_page()
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(site + "/web/", wait_until="networkidle")
            assert not errors, f"the page threw on {request.param}: {errors}"
            yield pg
            assert not errors, f"the page threw during the test on {request.param}: {errors}"
            browser.close()

    def _load_fixture_answers(self, pg):
        """Set the fixture interview into the app's state exactly as the
        wizard would have collected it: the name field plus every
        answer's (value, touched) pair."""
        src = json.loads((FIX / "answers.json").read_text(encoding="utf-8"))
        pg.evaluate("""([name, answers]) => {
            GFW_APP.state.name = name;
            for (const [k, v] of Object.entries(answers)) GFW_APP.state.answers[k] = v;
        }""", [src["answers"]["name"][0], src["answers"]])
        return src

    def test_export_parity_with_the_wizard(self, page):
        """THE GFW2+GFW4 acceptance: identical answers produce an
        identical project — the browser export equals create_project's
        files, byte for byte, including the save-key substitution."""
        src = self._load_fixture_answers(page)
        name = src["answers"]["name"][0]
        got = page.evaluate("""async () => {
            const meta = GFW_APP.meta();
            const proj = await GFW_APP.buildProjectFiles();
            const files = {};
            for (const [k, v] of Object.entries(proj.files))
                files[k] = Array.from(v).map(b => b.toString(16).padStart(2, "0")).join("");
            return { meta, files, dirs: proj.dirs, zipName: proj.zipName,
                     verification: proj.verification };
        }""")
        assert got["verification"] == "sha256-ok", got["verification"]
        # the expected side: the package + the save key + the Python
        # builders with the SAME meta the page stamped
        pkg_files, pkg_dirs = gfw3.package_entries()
        display = ng.clean_name(name)
        key = "gameforge_" + ng.sanitize_name(name).lower().replace(" ", "_").replace("-", "_") + "_v1"
        expected = dict(pkg_files)
        expected["game/main.js"] = pkg_files["game/main.js"].replace(
            gfw3.mwb.SAVE_KEY_TEMPLATE.encode("utf-8"), key.encode("utf-8"))
        answers, _ = fixture_interview()
        expected["project.yaml"] = ng.build_project_yaml(display).encode("utf-8")
        expected["version.txt"] = b"v0.1.0"
        expected["CHANGELOG.md"] = build_changelog_bytes(display)
        expected["GAME_DESIGN.md"] = ng.build_design_md(answers, got["meta"]).encode("utf-8")
        expected["AI_CREATE_GAME.md"] = ng.build_prompt_md(answers, got["meta"]).encode("utf-8")
        expected["HANDOFF.md"] = ng.build_handoff_md(display).encode("utf-8")
        # every parameterized + package file, byte for byte
        assert set(got["files"]) == set(expected), \
            f"file sets differ: {set(got['files']) ^ set(expected)}"
        for rel, want in expected.items():
            hexbytes = got["files"][rel]
            actual = bytes.fromhex(hexbytes)
            assert actual == want, f"{rel} differs between the web export and the wizard"
        assert sorted(got["dirs"]) == sorted(pkg_dirs)
        assert got["zipName"] == ng.sanitize_name(display) + "_GameForge_Handoff.zip"

    def test_interview_semantics(self, page):
        """The interview's own behavior, through the real UI: required
        questions gate Next; defaults are pre-filled and an accepted
        default shows (default) in the review; the genre pick swaps the
        genre stage."""
        # a clean slate: defaults everywhere, no name
        page.evaluate("""() => {
            GFW_APP.state.name = ''; GFW_APP.state.answers = {};
            GFW_APP.state.stageId = 'project';
            for (const q of GFW_QUESTIONS.questions)
                GFW_APP.state.answers[q.id] = [q.default !== undefined ? q.default : '', false];
        }""")
        page.click("nav .nav[data-view='interview']")
        # required gating: no name -> Next refuses
        assert not page.is_enabled("#btn-next")
        page.fill("#field-name", "Deep Rock Delve")
        assert page.is_enabled("#btn-next")
        page.click("#btn-next")                       # -> discovery
        assert not page.is_enabled("#btn-next")       # loop (required) still empty
        page.fill("#field-loop", "click rocks, buy upgrades")
        assert page.is_enabled("#btn-next")
        # the genre pick drives the stage list (idle by default)
        stages = page.evaluate("() => GFW_APP.stageList().map(s => s.id)")
        assert stages == ["project", "discovery", "design", "idle", "technical"]
        page.evaluate("() => GFW_APP.setAnswer('genre', 'Roguelite / roguelike')")
        stages = page.evaluate("() => GFW_APP.stageList().map(s => s.id)")
        assert stages == ["project", "discovery", "design", "roguelite", "technical"]
        page.evaluate("() => GFW_APP.setAnswer('genre', 'Idle / clicker')")
        # walk to the review on defaults
        for _ in range(4):
            page.click("#btn-next")
            page.wait_for_timeout(40)
        assert page.is_visible("#view-review")
        marker = page.evaluate("""() => {
            const rows = document.querySelectorAll('#view-review table.review tr');
            for (const r of rows) {
                const th = r.querySelector('th').textContent;
                if (th.includes('What is the theme')) return r.querySelector('td').textContent;
            }
            return null;
        }""")
        assert marker is not None and marker.endswith("(default)"), marker

    def test_answers_persist_in_the_browser(self, page):
        page.evaluate("() => { GFW_APP.setName('Persisted Rock'); GFW_APP.setAnswer('loop', 'x y z'); }")
        page.reload(wait_until="networkidle")
        back = page.evaluate("() => GFW_APP.state")
        assert back["name"] == "Persisted Rock"
        assert back["answers"]["loop"][0] == "x y z"
        assert back["answers"]["loop"][1] is True

    def test_layout_holds_at_desktop_and_phone_widths(self, page):
        """GFW6: no horizontal overflow and every navigable view renders,
        at a desktop and a phone viewport, on this engine."""
        for width, height in ((1280, 800), (375, 700)):
            page.set_viewport_size({"width": width, "height": height})
            for view in ("home", "interview", "desktop", "help"):
                page.click(f".nav[data-view='{view}']")
                page.wait_for_timeout(40)
                overflow = page.evaluate(
                    "() => document.scrollingElement.scrollWidth"
                    " - document.documentElement.clientWidth")
                assert overflow <= 0, f"{view} overflows horizontally at {width}px"
        page.set_viewport_size({"width": 1280, "height": 800})
