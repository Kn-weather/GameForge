"""The GFW1 suite (0.9.12, plan: GameForge Web) — the questionnaire mirror.

GFW0's audit found the interview is already data; GFW1 makes that literal:
the Python bank stays the authority, shared/new_game_questions.json is its
generated mirror (never hand-edited), and these checks hold the two
together. The builder-output fixtures (canned answers + the expected
GAME_DESIGN.md / AI_CREATE_GAME.md / HANDOFF.md / project.yaml) are the
parity set the GameForge Web export (GFW2+GFW4) will be tested against —
neither side can drift without a red test."""
import importlib.util
import json
from pathlib import Path

import gameforge_newgame as ng

REPO = Path(__file__).resolve().parents[1]
MIRROR = REPO / "shared" / "new_game_questions.json"
FIX = Path(__file__).resolve().parent / "fixtures" / "gfw1"

_spec = importlib.util.spec_from_file_location(
    "export_questionnaire", REPO / "tools" / "export_questionnaire.py")
eq = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(eq)


class TestQuestionnaireMirror:
    """The committed JSON IS the bank — same bytes a fresh export writes."""

    def test_committed_json_matches_a_fresh_export(self):
        fresh = json.dumps(eq.build_bank(), indent=2, ensure_ascii=False) + "\n"
        committed = MIRROR.read_text(encoding="utf-8")
        assert committed == fresh, \
            "shared/new_game_questions.json differs from a fresh export — " \
            "change the bank in gameforge_newgame.py, then run " \
            "python tools/export_questionnaire.py (never edit the JSON)"

    def test_json_field_for_field_equals_the_bank(self):
        data = json.loads(MIRROR.read_text(encoding="utf-8"))
        assert data["wizard_version"] == ng.WIZARD_VERSION
        assert data["stages"] == [{"id": k, "title": t} for k, t in ng.STAGES]
        assert data["genre_stages"] == [{"id": k, "title": t} for k, t in ng.GENRE_STAGES]
        assert data["genre_to_stage"] == ng.GENRE_TO_STAGE
        assert len(data["questions"]) == len(ng.QUESTIONS)
        for jq, pq in zip(data["questions"], ng.QUESTIONS):
            assert jq == pq, f"question {pq['id']} differs between JSON and bank"

    def test_the_json_is_web_renderable(self):
        """The guarantees a web form needs straight from the file: unique
        ids, real stages, closed choices with their default present."""
        data = json.loads(MIRROR.read_text(encoding="utf-8"))
        ids = [q["id"] for q in data["questions"]]
        assert len(ids) == len(set(ids))
        stages = ({s["id"] for s in data["stages"]} |
                  {s["id"] for s in data["genre_stages"]})
        for q in data["questions"]:
            assert q["type"] in ("choice", "text")
            assert q["stage"] in stages
            if q["type"] == "choice":
                assert q["options"] and q["default"] in q["options"]
        # the genre map resolves: every mapped stage exists, or is null
        for genre, stage in data["genre_to_stage"].items():
            assert stage is None or stage in stages


class TestNameHardening:
    """GFW0 found it: a pasted multi-line game name could reach
    project.yaml (and the save key) unescaped. The desktop's single-line
    field made it unlikely; a web textarea must never be able to."""

    def test_newline_runs_become_one_space(self):
        assert ng.sanitize_name("Deep\nRock") == "Deep Rock"
        assert ng.sanitize_name("Deep\r\n\r\nRock") == "Deep Rock"

    def test_control_characters_are_stripped(self):
        assert ng.sanitize_name("Deep\x00Rock\x7f") == "DeepRock"
        assert ng.clean_name("Rock\x1b[2m") == "Rock[2m"     # escape eaten, text kept

    def test_unicode_line_separators_become_spaces(self):
        assert ng.clean_name("Deep\u2028Rock\u2029Delve") == "Deep Rock Delve"
        assert ng.sanitize_name("Deep\u0085Rock") == "Deep Rock"

    def test_fallback_still_works(self):
        assert ng.sanitize_name("\n\n\t\t") == "my-game"     # never empty
        assert ng.sanitize_name('My Game: Rock "Deluxe"!') == "My Game- Rock -Deluxe-!"
        assert ng.sanitize_name("  spaced  out  ") == "spaced out"   # 0.9.11 behavior kept

    def test_multi_line_name_cannot_reach_project_yaml(self, tmp_path):
        a = {"name": ("Deep\nRock Delve", True), "location": (str(tmp_path), True),
             "genre": ("Idle / clicker", True), "loop": ("x", True)}
        root = ng.create_project(a, {"date": "2027-01-01", "gf": "test"})
        assert root.name == "Deep Rock Delve"                       # the folder is one line
        py = (root / "project.yaml").read_text(encoding="utf-8")
        assert "name: 'Deep Rock Delve'\n" in py                    # one clean name line
        assert "Deep\nRock" not in py                               # no raw newline smuggled in
        key = (root / "game" / "main.js").read_text(encoding="utf-8")
        assert "gameforge_deep_rock_delve_v1" in key                # the save key is one line


class TestBuilderFixtures:
    """The parity set: frozen answers + meta in, exact document bytes
    out. The GameForge Web export (GFW2+GFW4) will be held to these same
    bytes — this class is what makes 'identical answers produce
    equivalent design records' a test, not a hope."""

    def load(self):
        src = json.loads((FIX / "answers.json").read_text(encoding="utf-8"))
        answers = {k: tuple(v) for k, v in src["answers"].items()}
        return answers, src["meta"]

    def test_design_md_fixture(self):
        answers, meta = self.load()
        assert ng.build_design_md(answers, meta) == \
            (FIX / "GAME_DESIGN.md").read_text(encoding="utf-8")

    def test_prompt_md_fixture(self):
        answers, meta = self.load()
        assert ng.build_prompt_md(answers, meta) == \
            (FIX / "AI_CREATE_GAME.md").read_text(encoding="utf-8")

    def test_handoff_md_fixture(self):
        answers, _ = self.load()
        assert ng.build_handoff_md(answers["name"][0]) == \
            (FIX / "HANDOFF.md").read_text(encoding="utf-8")

    def test_project_yaml_fixture(self):
        answers, _ = self.load()
        assert ng.build_project_yaml(answers["name"][0]) == \
            (FIX / "project.yaml").read_text(encoding="utf-8")

    def test_fixture_answers_cover_the_interview(self):
        """Every question this interview asks (the fixed stages + the
        chosen genre's) has an answer recorded, and nothing unknown is
        in the file — a new bank question forces a fixture regen, so the
        parity set can never go quietly stale."""
        answers, _ = self.load()
        genre = answers["genre"][0]
        stages_asked = {k for k, _ in ng.STAGES} | {ng.genre_stage_of(genre)}
        asked = {q["id"] for q in ng.QUESTIONS if q["stage"] in stages_asked}
        assert set(answers) == asked | {"name"}, \
            f"fixture answers drift: missing {asked | {'name'} - set(answers)}, " \
            f"extra {set(answers) - asked - {'name'}}"


class TestExporter:
    def test_export_writes_the_mirror_anywhere(self, tmp_path):
        """The CLI works from any destination and always writes exactly
        the committed mirror's bytes."""
        dest = eq.export(tmp_path / "nested" / "out.json")
        assert dest.is_file()
        assert dest.read_text(encoding="utf-8") == MIRROR.read_text(encoding="utf-8")
