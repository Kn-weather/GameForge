"""The New Game wizard + AI Game Maker suite (0.9.6).

The interview bank is data, the document builders and create_project() are
pure, and the wizard is drivable without exec() — so everything here runs
headless like the rest of the suite. No Rogue Tyrants files are touched."""
import pytest

import gameforge_newgame as ng
from gameforge_core import APP_VERSION

META = {"date": "2027-01-01", "gf": APP_VERSION}


def canned(location, **over):
    """A full, realistic answer set (a small mining clicker) for builders."""
    a = {"name": ("Kin's Deep Rock", True), "location": (str(location), True),
         "genre": ("Idle / clicker", True),
         "loop": ("click rocks to mine gold, buy upgrades that mine faster", True),
         "inspiration": ("Mr. Mine, A Dark Room", False),
         "perspective": ("2D side view", False), "platform": ("Mobile-first", True),
         "theme": ("Fantasy", False), "style": ("Pixel art", False),
         "scope": ("Small vertical slice (recommended)", False),
         "controls": ("Mouse / touch", False), "mechanics": ("click, upgrades, boss rock", True),
         "win": ("mine the legendary core", False), "lose": ("", False),
         "world": ("Single screen", False), "entities": ("a boss rock", True),
         "economy": ("gold", True), "progression": ("5 pickaxe tiers", True),
         "save": ("Browser localStorage", False), "story": ("", False),
         "audio": ("Sound effects + music", False),
         "difficulty": ("Fixed difficulty curve", False),
         "hook": ("the rock fights back", True),
         "first5": ("first click pays gold, first upgrade within a minute", True),
         "idle_source": ("Clicking + automatic per-second income", False),
         "idle_offline": ("Yes — capped offline earnings", False),
         "idle_prestige": ("No prestige (keep it small)", False),
         "idle_curves": ("Standard curve (~x1.15 cost per level)", False),
         "gf_editable": ("Everything stable (recommended)", False),
         "assets": ("Placeholder art (the AI generates simple assets)", False),
         "offline": ("Fully offline after load", False),
         "creative": ("Collaborative — suggest, wait for approval", False),
         "testing": ("Automated checks + manual play (recommended)", False)}
    a.update(over)
    return a


class TestBank:
    def test_bank_integrity(self):
        ids = [q["id"] for q in ng.QUESTIONS]
        assert len(ids) == len(set(ids))                       # unique ids
        for q in ng.QUESTIONS:
            assert q["prompt"] and q["type"] in ("choice", "text")
            if q["type"] == "choice":
                assert q["options"] and q["default"] in q["options"]
        for q in ng.QUESTIONS:                                  # stages are real
            assert q["stage"] in [k for k, _ in ng.STAGES] or \
                   q["stage"] in [k for k, _ in ng.GENRE_STAGES]

    def test_every_genre_has_its_questions(self):
        for genre, stage in ng.GENRE_TO_STAGE.items():
            if stage:
                assert ng.questions_of(stage), f"{genre} has no questions"
            else:
                assert genre == "Custom concept"

    def test_no_emoji_in_the_bank(self):
        # the house standard applies to the wizard itself
        for q in ng.QUESTIONS:
            for s in (q["prompt"], q.get("placeholder", ""), q.get("help", ""),
                      q.get("default", ""), *q.get("options", [])):
                assert all(ord(c) < 0x2190 for c in s), f"emoji/symbol in {q['id']}: {s}"


class TestBuilders:
    def test_design_md_is_the_full_record(self, tmp_path):
        a = canned(tmp_path)
        md = ng.build_design_md(a, META)
        for q in ng.QUESTIONS:
            if q["stage"] == "idle":        # the canned genre
                assert q["prompt"] in md
        assert "Kin's Deep Rock" in md
        assert "*(default)*" in md          # untouched answers marked
        assert "Mr. Mine, A Dark Room *(default)*" in md
        assert "not answered" in md         # empty answers shown, not hidden
        assert "game-icons.net" in md       # fixed standards listed

    def test_prompt_md_carries_the_contract(self, tmp_path):
        md = ng.build_prompt_md(canned(tmp_path), META)
        assert "AI Game Maker brief" in md
        assert "Mandatory rules" in md and "YAML dialect" in md
        assert "single-quoted" in md and "{a.b.c}" in md
        assert "Universal quality standards" in md and "game-icons.net" in md
        assert "Acceptance tests" in md and "NOT VERIFIED" in md
        assert "engine/" in md and "read-only" in md
        assert "FORMAT.md" in md                       # the format spec is named
        assert "WORKING starter clicker" in md         # G2: the project starts playable
        assert "collaborative" in md.lower()
        assert "click rocks to mine gold" in md       # the design rides in
        assert "the rock fights back" in md
        assert "first five minutes" in md

    def test_prompt_follows_the_genre(self, tmp_path):
        idle = ng.build_prompt_md(canned(tmp_path), META)
        assert "Idle / clicker specifics" in idle and "offline earnings" in idle
        puzzle = ng.build_prompt_md(canned(tmp_path, genre=("Puzzle / arcade", True)), META)
        assert "Puzzle specifics" in puzzle
        assert "offline earnings" not in puzzle        # no idle leakage

    def test_sanitize_name(self):
        # the reserved set <>:"/\|?* becomes -, legal punctuation stays
        assert ng.sanitize_name('My Game: Rock "Deluxe"!') == "My Game- Rock -Deluxe-!"
        assert ng.sanitize_name("  spaced  out  ") == "spaced out"
        assert ng.sanitize_name("...") == "my-game"     # never empty


class TestCreateProject:
    def test_layout_and_files(self, tmp_path):
        root = ng.create_project(canned(tmp_path), META)
        assert root.name == "Kin's Deep Rock"              # apostrophe is legal, kept
        for sub in ("settings", "game", "engine", "assets_src/sprites", "assets_src/audio"):
            assert (root / sub).is_dir(), sub
        for f in ("project.yaml", "GAME_DESIGN.md", "AI_CREATE_GAME.md", "HANDOFF.md",
                  "engine/README.md", "assets_src/README.md"):
            assert (root / f).is_file(), f

    def test_project_yaml_dialect(self, tmp_path):
        root = ng.create_project(canned(tmp_path), META)   # name carries an apostrophe
        text = (root / "project.yaml").read_text(encoding="utf-8")
        assert "name: 'Kin''s Deep Rock'" in text          # '' escaped, single-quoted
        assert "build_command: 'python build.py'" in text

    def test_refuses_existing_folder(self, tmp_path):
        (tmp_path / "Kin's Deep Rock").mkdir()
        with pytest.raises(OSError):
            ng.create_project(canned(tmp_path), META)


class TestWizard:
    def test_collect_reads_every_page(self, app):
        w = ng.NewGameWizard()
        w._project._name.setText("Test Game")
        w._project._loc.setText("/tmp")
        answers = w.collect()
        assert answers["name"] == ("Test Game", True)
        assert answers["genre"] == ("Idle / clicker", False)   # default, untouched
        assert "loop" in answers and "creative" in answers

    def test_genre_page_rebuilds(self, app):
        w = ng.NewGameWizard()
        w._pages["discovery"]._form.widgets["genre"].setCurrentText("Puzzle / arcade")
        w._genre.initializePage()
        assert isinstance(w._genre._inner, ng._FormWidget)
        assert "puz_objective" in w.collect()

    def test_required_loop_blocks_next(self, app):
        w = ng.NewGameWizard()
        page = w._pages["discovery"]
        page._form.widgets["loop"].setText("mine rocks")
        assert page.isComplete()
        page._form.widgets["loop"].clear()
        assert not page.isComplete()


class TestFlow:
    def test_new_game_cancelled_creates_nothing(self, win, monkeypatch, tmp_path):
        class FakeWiz:
            def __init__(self, parent): pass
            def exec(self): return 0    # rejected
        monkeypatch.setattr(ng, "NewGameWizard", FakeWiz)
        monkeypatch.setattr("gameforge_newgame.NewGameWizard", FakeWiz)
        win.new_game()
        assert list(tmp_path.iterdir()) == []

    def test_full_flow_creates_project(self, win, app, monkeypatch, tmp_path):
        answers = canned(tmp_path)
        class FakeWiz:
            def __init__(self, parent): pass
            def exec(self): return 1    # accepted
            def collect(self): return answers
        monkeypatch.setattr("gameforge_newgame.NewGameWizard", FakeWiz)
        monkeypatch.setattr(ng, "_CreatedDialog", lambda *a: type("D", (), {"show": staticmethod(lambda: None)})())
        win.new_game()
        root = tmp_path / "Kin's Deep Rock"
        assert (root / "AI_CREATE_GAME.md").is_file()
        assert "AI Game Maker brief" in (root / "AI_CREATE_GAME.md").read_text(encoding="utf-8")

    def test_created_dialog_copy_and_open(self, win, app, tmp_path):
        root = ng.create_project(canned(tmp_path), META)
        dlg = ng._CreatedDialog(win, root)
        dlg._copy()
        assert "AI Game Maker brief" in QApplication_cb()
        dlg._open()
        assert any(str(root) in u for u in CALLS()["urls"])


class TestHandoff:
    """The AI handoff (0.9.8): HANDOFF.md in every project + the one-file
    upload zip with the delivery-back contract."""

    def test_handoff_md_written_and_carries_the_contract(self, tmp_path):
        root = ng.create_project(canned(tmp_path), META)
        md = (root / "HANDOFF.md").read_text(encoding="utf-8")
        assert "Kin's Deep Rock" in md
        for marker in ("AI_CREATE_GAME.md", "GAME_DESIGN.md", "engine/FORMAT.md",
                       "python build.py --check", "Never modify `engine/`",
                       "never emoji", "NOT VERIFIED", "Package the whole project folder as a zip",
                       "GameForge itself is NOT needed"):
            assert marker in md, marker

    def test_handoff_zip_packages_the_project(self, tmp_path):
        import zipfile
        root = ng.create_project(canned(tmp_path), META)
        (root / "game" / "__pycache__").mkdir()
        (root / "game" / "__pycache__" / "junk.pyc").write_bytes(b"\x00")
        dest = tmp_path / "handoff.zip"
        path, count = ng.build_handoff_zip(root, dest)
        names = zipfile.ZipFile(path).namelist()
        for must in ("project.yaml", "HANDOFF.md", "GAME_DESIGN.md",
                     "AI_CREATE_GAME.md", "engine/FORMAT.md", "game/main.js",
                     "settings/theme.yaml", "build.py"):
            assert must in names, must
        assert not any("__pycache__" in n or n.endswith(".pyc") for n in names)
        assert count == len(names)

    def test_handoff_zip_writes_missing_handoff_for_old_projects(self, tmp_path):
        root = ng.create_project(canned(tmp_path), META)
        (root / "HANDOFF.md").unlink()          # a 0.9.7-era project
        ng.build_handoff_zip(root, tmp_path / "h.zip")
        assert (root / "HANDOFF.md").is_file()  # written for it

    def test_handoff_zip_refuses_non_project(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            ng.build_handoff_zip(tmp_path, tmp_path / "h.zip")

    def test_created_dialog_exports_the_zip(self, win, app, monkeypatch, tmp_path):
        from PySide6.QtWidgets import QFileDialog
        root = ng.create_project(canned(tmp_path), META)
        dest = tmp_path / "exported.zip"
        monkeypatch.setattr(QFileDialog, "getSaveFileName",
                            staticmethod(lambda *a, **k: (str(dest), "*.zip")))
        dlg = ng._CreatedDialog(win, root)
        dlg._export()
        import zipfile
        names = zipfile.ZipFile(dest).namelist()
        assert "HANDOFF.md" in names and "project.yaml" in names

    def test_toolbar_export_handoff_flow(self, win, app, monkeypatch, tmp_path):
        from PySide6.QtWidgets import QFileDialog
        root = ng.create_project(canned(tmp_path), META)
        dest = tmp_path / "toolbar.zip"
        monkeypatch.setattr(QFileDialog, "getExistingDirectory",
                            staticmethod(lambda *a, **k: str(root)))
        monkeypatch.setattr(QFileDialog, "getSaveFileName",
                            staticmethod(lambda *a, **k: (str(dest), "*.zip")))
        win.export_handoff()
        import zipfile
        assert "HANDOFF.md" in zipfile.ZipFile(dest).namelist()
        assert any(u.endswith(str(tmp_path)) or str(tmp_path) in u for u in CALLS()["urls"])


def QApplication_cb():
    from PySide6.QtWidgets import QApplication
    return QApplication.clipboard().text()


def CALLS():
    from conftest import CALLS as C
    return C
