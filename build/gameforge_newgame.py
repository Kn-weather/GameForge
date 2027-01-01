"""The New Game wizard + the AI Game Maker (0.9.6, plan v3's new-project /
AI-flow slice pulled forward at the owner's direction).

Three pieces:

* the QUESTION BANK — the interview as data (staged, genre-conditional,
  every question carrying a sensible default so a whole brief takes about
  two minutes). The bank is the single source of truth: GAME_DESIGN.md and
  AI_CREATE_GAME.md are both generated from it, so the docs can never
  disagree with the questions the wizard asked.
* the pure builders — build_design_md() / build_prompt_md() /
  create_project(): no Qt, fully testable headless. They write the two
  markdown files the AI ecosystem runs on:
      GAME_DESIGN.md      the interview record — the reference for every
                          future update session (answers marked when the
                          default was accepted)
      AI_CREATE_GAME.md   the export — the complete, self-contained brief
                          handed to any AI coding assistant: the design,
                          the mandatory GameForge compatibility rules, the
                          universal quality standards, the project
                          structure and the acceptance tests
* the Qt layer — NewGameWizard (QWizard pages over the bank) and
  NewGameMixin (the toolbar actions: New game… runs the wizard, creates
  the project and offers export-handoff / copy-brief / open-folder; AI
  handoff… re-exports any project). The wizard is drivable without
  exec() so the suite tests it headless.

* the AI handoff (0.9.8) — every project carries HANDOFF.md (the upload
  prompt + the working contract, verified by the owner's real Test Game
  run), and build_handoff_zip() packages a project as the one-file upload
  an AI coding assistant builds from — the delivery-back contract (a zip
  with the fresh build + an honest report) is part of the prompt.
"""
import datetime
import re
import unicodedata
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFileDialog,
                               QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QScrollArea,
                               QTextEdit, QVBoxLayout, QWidget, QWizard,
                               QWizardPage)

from gameforge_core import APP_VERSION
from gameforge_log import LOG

WIZARD_VERSION = "1"

# ═════════════════════════════ the question bank ══════════════════════════
# A question: id, stage, prompt, type (choice|text), options, default,
# placeholder (text), help, editable (choice — user may type their own),
# required (Next waits for an answer). Stages in wizard order; the
# genre-conditional stages appear only when the genre selects them.

STAGES = [
    ("discovery", "Discovery — the concept"),
    ("design", "Gameplay design"),
    ("technical", "Technical choices"),
]
GENRE_STAGES = [
    ("idle", "Idle / clicker specifics"),
    ("roguelite", "Roguelite specifics"),
    ("rpg", "RPG specifics"),
    ("platformer", "Platformer specifics"),
    ("strategy", "Strategy specifics"),
    ("puzzle", "Puzzle specifics"),
    ("sim", "Simulation specifics"),
]
GENRE_TO_STAGE = {
    "Idle / clicker": "idle",
    "Roguelite / roguelike": "roguelite",
    "RPG / adventure": "rpg",
    "Platformer": "platformer",
    "Strategy / tower defense": "strategy",
    "Puzzle / arcade": "puzzle",
    "Simulation / management": "sim",
    "Custom concept": None,
}

QUESTIONS = [
    # ── discovery ──────────────────────────────────────────────────────────
    dict(id="genre", stage="discovery", type="choice", prompt="What type of game is it?",
         options=list(GENRE_TO_STAGE), default="Idle / clicker",
         help="The GameForge engine template (phase G2) is clicker-first. Other genres work — the AI just writes more of the code itself."),
    dict(id="loop", stage="discovery", type="text", prompt="What is the main thing the player does?",
         default="", required=True,
         placeholder="e.g. click rocks to mine gold, buy upgrades that mine faster"),
    dict(id="inspiration", stage="discovery", type="text", prompt="Which games inspire it? (1-3)",
         default="", placeholder="mechanics and feel you want — never their assets"),
    dict(id="perspective", stage="discovery", type="choice", prompt="What is the game's perspective?",
         options=["2D side view", "2D top-down", "Primarily UI-based", "Text-based", "Isometric", "Mixed"],
         default="2D side view",
         help="HTML5 canvas or DOM UI. 3D is out of scope for the GameForge engine."),
    dict(id="platform", stage="discovery", type="choice", prompt="Which side comes first?",
         options=["Mobile and desktop equally", "Mobile-first", "Desktop-first"],
         default="Mobile and desktop equally",
         help="Every GameForge game is an HTML web app playable on both — this is emphasis, not a limitation."),
    dict(id="theme", stage="discovery", type="choice", prompt="What is the theme?",
         options=["Fantasy", "Science fiction", "Horror", "Medieval", "Modern",
                  "Post-apocalyptic", "Cartoon", "Custom"],
         default="Fantasy", editable=True),
    dict(id="style", stage="discovery", type="choice", prompt="What visual style?",
         options=["Pixel art", "Hand-drawn 2D", "Cartoon", "Minimalist", "Stylized fantasy", "Retro terminal"],
         default="Pixel art", editable=True),
    dict(id="scope", stage="discovery", type="choice", prompt="How big should the first version be?",
         options=["Small vertical slice (recommended)", "Simple complete game",
                  "Medium-sized game", "Large expandable project"],
         default="Small vertical slice (recommended)",
         help="A small, polished core loop beats a pile of half-built systems — later phases build on it."),
    # ── gameplay design ────────────────────────────────────────────────────
    dict(id="controls", stage="design", type="choice", prompt="How does the player control it?",
         options=["Mouse / touch", "Keyboard", "Mouse + keyboard", "Mixed"], default="Mouse / touch"),
    dict(id="mechanics", stage="design", type="text", prompt="The core mechanics (a short list)",
         default="", placeholder="e.g. click to mine, upgrades, a boss rock every few minutes"),
    dict(id="win", stage="design", type="text", prompt="Win condition (if any)",
         default="", placeholder="e.g. mine the legendary core — or none (endless)"),
    dict(id="lose", stage="design", type="text", prompt="Lose condition (if any)",
         default="", placeholder="e.g. none, or the boss timer runs out"),
    dict(id="world", stage="design", type="choice", prompt="How is the world laid out?",
         options=["Single screen", "Level-based", "Endless / infinite", "Open exploration"], default="Single screen"),
    dict(id="entities", stage="design", type="text", prompt="Enemies or NPCs?",
         default="", placeholder="a short description — or 'none'"),
    dict(id="economy", stage="design", type="text", prompt="Resources / currency",
         default="", placeholder="e.g. gold + gems"),
    dict(id="progression", stage="design", type="text", prompt="Upgrades / abilities / progression",
         default="", placeholder="e.g. 5 pickaxe tiers, 3 autominers"),
    dict(id="save", stage="design", type="choice", prompt="How is progress saved?",
         options=["Browser localStorage", "No saving", "localStorage + file export/import"],
         default="Browser localStorage"),
    dict(id="story", stage="design", type="text", prompt="Is there a story?",
         default="", placeholder="one sentence — or 'none'"),
    dict(id="audio", stage="design", type="choice", prompt="Sound and music?",
         options=["Sound effects + music", "Sound effects only", "Silent", "Let the AI decide"],
         default="Sound effects + music"),
    dict(id="difficulty", stage="design", type="choice", prompt="Difficulty?",
         options=["Fixed difficulty curve", "Difficulty settings", "Player-adjustable"],
         default="Fixed difficulty curve"),
    dict(id="hook", stage="design", type="text", prompt="What makes this game different? (the hook)",
         default="", placeholder="the one thing a player would tell a friend about"),
    dict(id="first5", stage="design", type="text", prompt="What should the first five minutes feel like?",
         default="", placeholder="the opening interaction, first challenge, first reward, first upgrade",
         help="Arguably the most useful design answer — it sets the pacing the AI builds first."),
    # ── idle / clicker ─────────────────────────────────────────────────────
    dict(id="idle_source", stage="idle", type="choice", prompt="What generates resources?",
         options=["Clicking + automatic per-second income", "Clicking only", "Automatic only"],
         default="Clicking + automatic per-second income"),
    dict(id="idle_offline", stage="idle", type="choice", prompt="Offline progress?",
         options=["Yes — capped offline earnings", "No offline progress"], default="Yes — capped offline earnings"),
    dict(id="idle_prestige", stage="idle", type="choice", prompt="Prestige / reset layer?",
         options=["No prestige (keep it small)", "Prestige reset with a permanent bonus"],
         default="No prestige (keep it small)"),
    dict(id="idle_curves", stage="idle", type="choice", prompt="Upgrade cost curve?",
         options=["Standard curve (~x1.15 cost per level)", "Steep curve (~x1.4)", "Let the AI tune"],
         default="Standard curve (~x1.15 cost per level)"),
    # ── roguelite ──────────────────────────────────────────────────────────
    dict(id="rogue_resets", stage="roguelite", type="text", prompt="What resets between runs?",
         default="", placeholder="e.g. upgrades and currency"),
    dict(id="rogue_persists", stage="roguelite", type="text", prompt="What persists between runs?",
         default="", placeholder="e.g. renown and unlocks"),
    dict(id="rogue_procs", stage="roguelite", type="choice", prompt="Procedural content?",
         options=["Light procedural variety", "Fully procedural", "Handcrafted levels"],
         default="Light procedural variety"),
    dict(id="rogue_upgrades", stage="roguelite", type="choice", prompt="Upgrade style?",
         options=["Fixed upgrade list", "Randomized draft upgrades"], default="Fixed upgrade list"),
    # ── rpg ────────────────────────────────────────────────────────────────
    dict(id="rpg_attrs", stage="rpg", type="text", prompt="Character attributes?",
         default="", placeholder="e.g. STR / DEX / CON / CHA — or 'none'"),
    dict(id="rpg_combat", stage="rpg", type="choice", prompt="Combat style?",
         options=["Real-time", "Turn-based"], default="Real-time"),
    dict(id="rpg_inventory", stage="rpg", type="choice", prompt="Inventory?",
         options=["No inventory", "Simple inventory"], default="No inventory"),
    dict(id="rpg_quests", stage="rpg", type="choice", prompt="Quests?",
         options=["No quests", "Simple quest goals"], default="No quests"),
    # ── platformer ─────────────────────────────────────────────────────────
    dict(id="plat_jump", stage="platformer", type="choice", prompt="How should jumping work?",
         options=["Simple fixed jump", "Physics-based jumping"], default="Simple fixed jump"),
    dict(id="plat_checkpoints", stage="platformer", type="choice", prompt="Checkpoints?",
         options=["Level restart only", "Checkpoints"], default="Level restart only"),
    dict(id="plat_combat", stage="platformer", type="choice", prompt="Combat?",
         options=["No combat — reach the goal", "Stomp / avoid enemies"], default="No combat — reach the goal"),
    # ── strategy / tower defense ───────────────────────────────────────────
    dict(id="str_waves", stage="strategy", type="choice", prompt="Wave structure?",
         options=["Endless waves", "Fixed levels"], default="Endless waves"),
    dict(id="str_place", stage="strategy", type="choice", prompt="Placement?",
         options=["Place units on fixed slots", "Free placement"], default="Place units on fixed slots"),
    dict(id="str_econ", stage="strategy", type="text", prompt="The economy loop, in one sentence",
         default="", placeholder="e.g. kill waves for gold, gold buys towers"),
    # ── puzzle / arcade ────────────────────────────────────────────────────
    dict(id="puz_objective", stage="puzzle", type="text", prompt="The puzzle objective",
         default="", placeholder="e.g. match 3 rocks of the same ore"),
    dict(id="puz_fail", stage="puzzle", type="choice", prompt="Failure mode?",
         options=["Retry freely", "Timed / scored"], default="Retry freely"),
    dict(id="puz_score", stage="puzzle", type="choice", prompt="Score?",
         options=["No score", "Score + saved high score"], default="No score"),
    # ── simulation / management ────────────────────────────────────────────
    dict(id="sim_systems", stage="sim", type="text", prompt="The 2-3 systems the player manages",
         default="", placeholder="e.g. miners, smelters, market prices"),
    dict(id="sim_goal", stage="sim", type="text", prompt="The goal / end state",
         default="", placeholder="e.g. ship 100 units of mithril — or endless"),
    # ── technical ──────────────────────────────────────────────────────────
    dict(id="gf_editable", stage="technical", type="choice", prompt="What should be editable through GameForge?",
         options=["Everything stable (recommended)", "Numbers and balance only", "Minimal — code-first"],
         default="Everything stable (recommended)",
         help="The GameForge doctrine: every value you might tune belongs in settings YAML, not in code."),
    dict(id="assets", stage="technical", type="choice", prompt="What art and sound exists today?",
         options=["Placeholder art (the AI generates simple assets)", "I will add art later",
                  "Mixed — placeholders now, real art later"],
         default="Placeholder art (the AI generates simple assets)"),
    dict(id="offline", stage="technical", type="choice", prompt="Offline behaviour?",
         options=["Fully offline after load", "Online features later", "Online required"],
         default="Fully offline after load"),
    dict(id="creative", stage="technical", type="choice", prompt="How much creative control should the AI have?",
         options=["Collaborative — suggest, wait for approval", "Strict — follow the spec exactly",
                  "Creative autonomy — decide and explain"],
         default="Collaborative — suggest, wait for approval",
         help="Recommended: Collaborative. The AI helps with design but never redesigns without you."),
    dict(id="testing", stage="technical", type="choice", prompt="How should the game be tested?",
         options=["Automated checks + manual play (recommended)", "Manual play only", "Full release validation"],
         default="Automated checks + manual play (recommended)"),
]
BY_ID = {q["id"]: q for q in QUESTIONS}


def questions_of(stage):
    return [q for q in QUESTIONS if q["stage"] == stage]


def genre_stage_of(genre):
    return GENRE_TO_STAGE.get(genre)


# ═══════════════════════════ the pure builders ════════════════════════════

def clean_name(name):
    """The display name as one line — line breaks (incl. the Unicode
    separators) become a space and every other control character is
    removed. GFW1 (0.9.12): a pasted multi-line name can never reach
    project.yaml, the generated documents or a save key; for every
    normal name this is the name unchanged."""
    s = re.sub(r"[\r\n\t\x85\u2028\u2029]+", " ", str(name))
    return "".join(ch for ch in s if unicodedata.category(ch) != "Cc")


def sanitize_name(name):
    """A Windows-and-git-safe folder name from the game name. GFW1
    (0.9.12): control characters are stripped first (via clean_name) —
    a web form can never smuggle a line break into a path or a save
    key; the rest of the behavior is unchanged."""
    bad = '<>:"/\\|?*'
    out = "".join(("-" if c in bad else c) for c in clean_name(name).strip())
    while "  " in out:
        out = out.replace("  ", " ")
    return out.strip(" .") or "my-game"


def _sq(text):
    """One value in the strict dialect: single-quoted, '' for a quote."""
    return "'" + str(text).replace("'", "''") + "'"


def _val(answers, qid):
    v = answers.get(qid)
    return (v[0] if isinstance(v, tuple) else v) or ""


def _touched(answers, qid):
    v = answers.get(qid)
    return bool(v[1]) if isinstance(v, tuple) else False


def _answer_cell(answers, q):
    v = _val(answers, q["id"]).strip()
    if not v:
        return "*(not answered)*"
    return v + (" *(default)*" if not _touched(answers, q["id"]) else "")


def _meta_line(meta):
    return (f"Created by the GameForge New Game wizard · {meta.get('date', '')} · "
            f"GameForge {meta.get('gf', APP_VERSION)} (interview v{WIZARD_VERSION})")


FIXED_STANDARDS = """- It is an HTML web app: downloadable and playable on mobile **and** desktop
  browsers, responsive, working with touch and mouse.
- The build is a single self-contained `index.html` (inline CSS/JS, embedded
  assets) that runs from `file://` with no server and no network calls.
- Icons come from game-icons.net (inline SVG) — **no emoji anywhere in the UI**.
- Data over code: every stable value the owner might tune lives in
  `settings/*.yaml`; code reads it. IDs are permanent save keys.
- `index.html` is generated — it is never hand-edited, only rebuilt.
- Progress saves per the design (localStorage), and a save survives reload.
- Reporting is honest: anything not actually tested is marked NOT VERIFIED;
  a test is never weakened or skipped to make something pass."""


def build_design_md(answers, meta):
    """GAME_DESIGN.md — the interview record: every question and answer, the
    accepted defaults marked, the fixed standards listed. The reference every
    future update session reads first."""
    name = clean_name(_val(answers, "name")) or "Untitled game"
    genre = _val(answers, "genre")
    lines = [f"# {name} — Game Design Record", "",
             _meta_line(meta), "",
             "This record is the reference for every future update. An AI session changing",
             "this game reads it (with `AI_CREATE_GAME.md`) first and does not contradict",
             "it without the owner's approval. Answers marked *(default)* were accepted",
             "from the wizard's suggestion rather than chosen.", ""]
    stage_list = list(STAGES)
    gs = genre_stage_of(genre)
    if gs:
        stage_list.insert(2, (gs, dict(GENRE_STAGES).get(gs, gs)))
    for key, title in stage_list:
        qs = questions_of(key)
        if not qs:
            continue
        lines += [f"## {title}", "", "| Question | Answer |", "|---|---|"]
        lines += [f"| {q['prompt']} | {_answer_cell(answers, q)} |" for q in qs]
        lines.append("")
    lines += ["## Fixed standards (every GameForge game — not asked)", "",
              FIXED_STANDARDS, ""]
    return "\n".join(lines)


PROJECT_TREE = """```
<game folder>/
  project.yaml       the GameForge project file (name + build/play paths)
  GAME_DESIGN.md     the interview record — this game's design reference
  AI_CREATE_GAME.md  this brief
  version.txt        the game's version stamp
  CHANGELOG.md       the game's own changelog (one entry per change you ship)
  build.py           the builder (engine code — never edited by the game)
  engine/            the shared engine (read-only): js/ + css/ + FORMAT.md
                      FORMAT.md is the full project-format spec — read it
  game/              THIS game's code: index.html fragment, *.css, *.js
  settings/          the YAML data surface GameForge edits
  assets_src/sprites/  sprite sources (PNG, snake_case names)
  assets_src/audio/    audio sources (OGG/WAV)
  index.html         GENERATED by build.py — never hand-edited
```

The project ships as a WORKING starter clicker (a crystal you click for
gold, upgrades you buy). Run `python build.py` and open index.html to see
it play before you change anything. Your job is to turn it into the
designed game: replace game/ and settings/ with the game's own; keep the
three patterns the starter demonstrates — read DATA, save via Save.init,
run on Loop.start. engine/ and build.py stay untouched."""


def build_prompt_md(answers, meta):
    """AI_CREATE_GAME.md — the exported prompt: a complete, self-contained
    brief for any AI coding assistant, generated from the interview."""
    name = clean_name(_val(answers, "name")) or "Untitled game"
    a = lambda qid: (_val(answers, qid).strip() or "*(not answered)*")
    genre = _val(answers, "genre")
    gs = genre_stage_of(genre)
    lines = [f"# AI Game Maker brief — {name}", "",
             _meta_line(meta), "",
             "Hand this file to an AI coding assistant (Z.ai, Claude, Cursor, Copilot —",
             "any of them). It contains everything the AI needs: the design brief, the",
             "mandatory GameForge compatibility rules, the universal quality standards,",
             "the project structure and the acceptance tests. The full interview record",
             "lives beside this file in `GAME_DESIGN.md`.", "",
             "## How the AI must work", "",
             "1. Read this file and `GAME_DESIGN.md` completely, first.",
             f"2. Creative control: **{a('creative')}**. In collaborative mode, propose a",
             "   short plan (files to create, settings files, systems) and wait for the",
             "   owner's approval before coding. In strict mode, follow this spec and ask",
             "   only about gaps. In autonomous mode, decide and document every choice.",
             "3. Build the smallest complete playable version first — the vertical slice",
             "   the first-five-minutes answer describes. The working starter that ships",
             "   in the project is your reference implementation: keep its patterns",
             "   (DATA, Save.init, Loop.start), replace its gameplay with the design.",
             "4. Use placeholder art where the design has none (simple PNGs or code-drawn",
             "   shapes). Real art lands later through GameForge's Assets page.",
             "5. Work the acceptance list at the end; write an honest report marking",
             "   anything untested as NOT VERIFIED.",
             "6. Never modify `engine/`, never modify GameForge itself, never hand-edit",
             "   `index.html`.", "",
             "## The design brief", "",
             "### Concept", "",
             f"- Genre: {a('genre')}",
             f"- Core loop: {a('loop')}",
             f"- Inspirations: {a('inspiration')}",
             f"- Theme: {a('theme')} · Visual style: {a('style')}",
             f"- Perspective: {a('perspective')} · Platform emphasis: {a('platform')}",
             f"- First-version scope: {a('scope')}",
             f"- The hook: {a('hook')}", "",
             "### Gameplay", "",
             f"- Controls: {a('controls')}",
             f"- Core mechanics: {a('mechanics')}",
             f"- World layout: {a('world')}",
             f"- Enemies / NPCs: {a('entities')}",
             f"- Resources / currency: {a('economy')}",
             f"- Progression: {a('progression')}",
             f"- Win condition: {a('win')} · Lose condition: {a('lose')}",
             f"- Difficulty: {a('difficulty')}",
             f"- Story: {a('story')}",
             f"- Audio: {a('audio')}",
             f"- The first five minutes: {a('first5')}", ""]
    if gs:
        lines += [f"### {dict(GENRE_STAGES).get(gs, gs)}", ""]
        lines += [f"- {q['prompt']} {a(q['id'])}" for q in questions_of(gs)]
        lines.append("")
    lines += ["### Technical", "",
              f"- Editable through GameForge: {a('gf_editable')}",
              f"- Art and sound today: {a('assets')}",
              f"- Offline behaviour: {a('offline')}",
              f"- Saving: {a('save')}",
              f"- Testing level: {a('testing')}", "",
              "## Mandatory rules — GameForge compatibility", "",
              "The generated game MUST be structured so GameForge can edit it:", "",
              "1. **Data over code.** Names, numbers, rosters, curves, layout, theme —",
              "   every stable value the owner might tune lives in `settings/*.yaml`;",
              "   the game's code reads it at build time or runtime. If you catch",
              "   yourself hardcoding a name, a number or a color, stop: it belongs in",
              "   a YAML file.",
              "2. **The YAML dialect** (GameForge's strict format, keep it exactly):",
              "   block style; each file is named entries — the top-level keys are entity",
              "   IDs; text values single-quoted (`'It''s'` for an apostrophe); numbers",
              "   and booleans bare (`42`, `1.5`, `true`); a bare `{a.b.c}` value is a",
              "   live cross-file reference (file `a`, entry `b`, field `c`).",
              "3. **IDs are permanent save keys**: snake_case, chosen once, never",
              "   renamed. Display names change freely.",
              "4. **No executable code in YAML** — data only; the game interprets it.",
              "5. **The build validates.** `python build.py --check` parses every YAML",
              "   file, resolves every `{a.b.c}` reference and every asset path, and",
              "   fails naming the file, entry and key. A broken reference must never",
              "   ship silently.",
              "6. **`python build.py`** assembles `game/` + `settings/` + `assets_src/`",
              "   into one self-contained `index.html`. `index.html` is generated",
              "   output — the source of truth is `game/` + `settings/`.",
              "7. Suggested settings files (adapt to the design): `theme.yaml` (colors,",
              "   fonts), `balance.yaml` (the numbers and curves), plus domain files as",
              "   needed (`characters.yaml`, `enemies.yaml`, `levels.yaml`, …).", "",
              "## Universal quality standards (every GameForge game)", "",
              FIXED_STANDARDS, "",
              "## The project structure (already created — build into it)", "",
              PROJECT_TREE, "",
              "## Acceptance tests", "",
              "Work the list; mark each item **Executed** or **NOT VERIFIED** in the",
              "final report, and never claim a test you did not run:", "",
              "- [ ] `python build.py` builds `index.html`; rebuilding with no changes",
              "      changes nothing (the build is reproducible)",
              "- [ ] `python build.py --check` passes — and it catches a deliberately",
              "      broken `{ref}` and a missing asset file, naming them",
              "- [ ] Every `settings/*.yaml` follows the dialect and opens in GameForge",
              "      0.9.6+; an edit + Save all round-trips",
              "- [ ] The core loop plays: the first-five-minutes flow works with a mouse",
              "      and at a mobile width with touch",
              "- [ ] Progress survives a page reload (per the save answer)",
              "- [ ] No emoji in the UI; game-icons.net SVGs used",
              "- [ ] `index.html` runs offline from `file://` (no network calls)",
              "- [ ] `version.txt` + a first `CHANGELOG.md` entry exist",
              "- [ ] The final report lists what was verified and marks the rest NOT",
              "      VERIFIED", "",
              "## Fixed decisions (not asked — standard for every GameForge game)", "",
              "- The game is an HTML web app playable on mobile and desktop (the",
              "  platform answer above sets emphasis only).",
              "- Icons: game-icons.net inline SVG, never emoji.",
              "- One-file build output; no CDNs, no runtime network.",
              "- `engine/` and `build.py` are the shared engine — read-only for the",
              "  game; the full contract is `engine/FORMAT.md`.",
              "- The owner edits through GameForge and pushes via GitHub Desktop —",
              "  the project must work in that loop with no special steps.", ""]
    return "\n".join(lines)


ENGINE_README = """# engine/ — the shared GameForge engine (read-only)

The engine every GameForge game runs on: js/ (core, icons, audio, save,
loop), css/base.css (the stage machinery + theme variables) and FORMAT.md
(the project format spec). Games never edit this folder — the game's own
code lives in `game/`, its data in `settings/`. An engine update replaces
this folder wholesale.
"""

ASSETS_README = """# assets_src/ — art and sound sources

sprites/   PNG sprite sources (snake_case file names)
audio/     OGG / WAV sound sources

The game's build embeds these files into index.html. When the game declares
them in settings manifests (graphics.yaml / audio.yaml), GameForge's Assets
page can swap them without touching code.
"""


# ── the AI handoff (0.9.8) ────────────────────────────────────────────────
# HANDOFF.md travels inside every project; the handoff zip is the one-file
# upload for an AI coding assistant. The text below is the prompt the
# owner's real Test Game run verified (docs/Ai Handoff.txt in the repo) —
# folded in-product with the delivery-back contract added.

HANDOFF_TEMPLATE = """# AI handoff — __NAME__

This zip is a complete GameForge game project. Upload it to an AI coding
assistant (Z.ai, Claude, Cursor, Copilot — any of them) with this prompt:

> This zip is a GameForge game project. Read HANDOFF.md and build the game.

GameForge itself is NOT needed: it is the desktop YAML editor the owner
uses afterwards, to tune the game without code. Do not ask for it, do not
try to run it.

## Read first, in order

1. `AI_CREATE_GAME.md` — the full brief: the design, the mandatory
   compatibility rules, the acceptance tests.
2. `GAME_DESIGN.md` — the approved design record. Do not contradict it
   without the owner's approval.
3. `engine/FORMAT.md` — the project format spec: the layout, the YAML
   dialect, the token system, the build's globals.

## How to work

- Collaboratively: propose a short plan (files to create, settings files,
  systems) and wait for the owner's approval before coding.
- Build the smallest complete playable version first — the vertical slice
  the first-five-minutes answer in GAME_DESIGN.md describes. The working
  starter in `game/` is the reference implementation: keep its three
  patterns (read DATA, `Save.init`, `Loop.start`) and replace its gameplay
  with the design.
- Verify your own work as you go — both commands run on standard Python,
  nothing to install:

      python build.py --check     validates everything, writes nothing
      python build.py             builds index.html

  The build must pass. Open index.html in a browser to play-test.

## Red lines

- Never modify `engine/` or `build.py` (the shared engine).
- Never hand-edit `index.html` — it is generated; rebuild it instead.
- Every tunable value (names, numbers, rosters, colors) lives in
  `settings/*.yaml` — never hardcoded in `game/` code.
- Icons: `gi('name')` from the engine registry — never emoji.
- Placeholder art where the design has none; the owner swaps real art in
  later through GameForge's Assets page.

## Deliver back

When the game is built and verified:

1. Run `python build.py` one final time — the shipped index.html must be
   the fresh build.
2. Package the whole project folder as a zip (include index.html,
   project.yaml, version.txt, CHANGELOG.md, the three .md docs, build.py,
   engine/, game/, settings/, assets_src/; exclude caches and .git).
3. Deliver the zip with an honest report against the acceptance list in
   AI_CREATE_GAME.md — mark anything you did not actually test
   NOT VERIFIED.

The owner then tests the game, opens its `settings/` folder in GameForge,
and takes over the edit → Build → Play loop.
"""


def build_handoff_md(name):
    """HANDOFF.md for one project — the upload prompt + the working
    contract, addressed to the AI. GFW1 (0.9.12): the name is cleaned to
    one line — a multi-line name can never break the document."""
    return HANDOFF_TEMPLATE.replace("__NAME__", clean_name(name))


def _project_name(root):
    """The game's display name from its project.yaml (None if unreadable)."""
    from gameforge_core import Doc
    doc = Doc(Path(root) / "project.yaml")
    if doc.error:
        return None
    name = doc.data.get("name")
    return name if isinstance(name, str) and name else None


def build_handoff_zip(project_root, dest):
    """Zip a GameForge project for an AI handoff upload: every project
    file except caches, backups and git internals. HANDOFF.md is written
    first if the project predates it. Returns (zip path, file count).
    Raises FileNotFoundError when the folder isn't a project."""
    import zipfile
    root = Path(project_root)
    if not (root / "project.yaml").is_file():
        raise FileNotFoundError(f"{root} is not a GameForge project — no project.yaml")
    if not (root / "HANDOFF.md").is_file():
        (root / "HANDOFF.md").write_text(
            build_handoff_md(_project_name(root) or root.name), encoding="utf-8")
    skip_dirs = {"__pycache__", ".git", "GameForgeBackups", ".pytest_cache", "logs"}
    count = 0
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(root.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(root)
            if set(rel.parts) & skip_dirs or p.suffix == ".pyc":
                continue
            z.write(p, rel.as_posix())
            count += 1
    return Path(dest), count


def template_root():
    """The folder that ships engine/ + starter/ (G2): the repo root beside
    build/ in a source run, or the PyInstaller bundle at runtime (the .exe
    carries them as datas since 0.9.8)."""
    import sys
    here = Path(__file__).resolve().parent
    for cand in (here.parent, Path(getattr(sys, "_MEIPASS", here))):
        if (cand / "engine" / "FORMAT.md").is_file() and (cand / "starter" / "game").is_dir():
            return cand
    return None


def _copy_tree(src, dst):
    """Copy a folder tree (files only, small - the engine and starter)."""
    import shutil
    shutil.copytree(src, dst, dirs_exist_ok=True)


def build_project_yaml(name):
    """project.yaml for one new project — the text create_project writes.
    GFW1 (0.9.12): extracted from create_project so the web-parity
    fixtures can pin it; the text itself is unchanged (the caller passes
    a clean_name — one line, no control characters)."""
    return ("# GameForge project file — created by the New Game wizard.\n"
            "# The format is specified in engine/FORMAT.md (the GameForge project format).\n"
            f"name: {_sq(name)}\n"
            "version: 'v0.1.0'\n"
            "settings: 'settings'\n"
            "build_command: 'python build.py'\n"
            "build_folder: '.'\n"
            "play_file: 'index.html'\n")


def create_project(answers, meta, template=None):
    """Create the plan-v3 project layout under answers['location']/name and
    write the generated files. With the G2 template available (the repo's
    engine/ + starter/), the project is a WORKING starter game out of the
    box: build.py, the engine, the starter clicker and its settings —
    Build (Ctrl+B) plays it immediately, and the AI (or the owner) turns
    it into the designed game. Returns the project path. Raises OSError
    (incl. FileExistsError) — the caller shows the message."""
    location = Path(_val(answers, "location"))
    name = clean_name(_val(answers, "name"))    # GFW1: one line, always
    root = location / sanitize_name(name)
    root.mkdir(parents=True, exist_ok=False)
    tpl = template if template is not None else template_root()
    for sub in ("settings", "game", "engine", "assets_src/sprites", "assets_src/audio"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    (root / "assets_src" / "README.md").write_text(ASSETS_README, encoding="utf-8")
    if tpl is not False and tpl is not None:
        src = Path(tpl)
        # the builder lands at the project root; the engine folder ships as-is
        _copy_tree(src / "engine", root / "engine")
        if (src / "engine" / "build.py").is_file():
            (root / "build.py").write_text(
                (src / "engine" / "build.py").read_text(encoding="utf-8"), encoding="utf-8")
            (root / "engine" / "build.py").unlink()
        else:
            LOG.warning("new_game", file="engine/build.py", detail="builder missing from the template")
        _copy_tree(src / "starter" / "game", root / "game")
        _copy_tree(src / "starter" / "settings", root / "settings")
        # the starter's save key is per-game: two wizard-made games never
        # share a localStorage slot on the same origin
        main_js = root / "game" / "main.js"
        if main_js.is_file():
            key = "gameforge_" + sanitize_name(name).lower().replace(" ", "_").replace("-", "_") + "_v1"
            main_js.write_text(
                main_js.read_text(encoding="utf-8").replace(
                    "gameforge_starter_clicker_v1", key), encoding="utf-8")
        (root / "engine" / "README.md").write_text(ENGINE_README, encoding="utf-8")
        (root / "version.txt").write_text("v0.1.0", encoding="utf-8")
        (root / "CHANGELOG.md").write_text(
            f"# {name} changelog\n\n## v0.1.0\n- Project created by the GameForge New Game "
            f"wizard, shipping the starter clicker. The designed game replaces it.\n",
            encoding="utf-8")
    else:
        # the bare layout (pre-G2 behavior): engine/ reserved, no builder yet
        (root / "engine" / "README.md").write_text(ENGINE_README, encoding="utf-8")
        LOG.warning("new_game", detail="engine template not found - the project has the bare "
                                      "layout (no build.py); run from the repo, or copy engine/ "
                                      "+ starter/ in by hand")
    (root / "project.yaml").write_text(build_project_yaml(name), encoding="utf-8")
    (root / "GAME_DESIGN.md").write_text(build_design_md(answers, meta), encoding="utf-8")
    (root / "AI_CREATE_GAME.md").write_text(build_prompt_md(answers, meta), encoding="utf-8")
    (root / "HANDOFF.md").write_text(build_handoff_md(name), encoding="utf-8")
    return root


# ═════════════════════════════ the Qt layer ═══════════════════════════════

class _FormWidget(QWidget):
    """One question list as a form. Tracks which answers the user actually
    changed (a default accepted untouched is marked in the record)."""

    def __init__(self, questions, on_change=None, parent=None):
        super().__init__(parent)
        self.widgets, self.touched = {}, {}
        self._on_change = on_change
        form = QFormLayout(self)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        for q in questions:
            w = self._make(q)
            self.widgets[q["id"]] = w
            if q.get("help"):
                form.addRow(QLabel(q["prompt"]), w)
                form.addRow("", QLabel("<small><i>" + q["help"] + "</i></small>"))
            else:
                form.addRow(QLabel(q["prompt"]), w)

    def _changed(self, qid):
        self.touched[qid] = True
        if self._on_change:
            self._on_change()

    def _make(self, q):
        if q["type"] == "choice":
            w = QComboBox()
            if q.get("editable"):
                w.setEditable(True)
            w.addItems(q["options"])
            if q.get("editable"):
                w.setCurrentText(q["default"])
            else:
                w.setCurrentIndex(q["options"].index(q["default"]))
            # user-only signals, wired after the default is in place. Bound
            # methods only (0.9.11 G5): a lambda capturing the form outlives
            # these widgets as a zombie connection once the wizard closes.
            w.currentIndexChanged.connect(self.user_touched)
            w._gf = q["id"]
            if q.get("editable"):
                w.lineEdit().textEdited.connect(self.user_touched)
                w.lineEdit()._gf = q["id"]
            return w
        w = QLineEdit()
        w.setPlaceholderText(q.get("placeholder", ""))
        w.textEdited.connect(self.user_touched)
        w._gf = q["id"]
        return w

    def user_touched(self, _):
        self._changed(self.sender()._gf)

    def values(self):
        out = {}
        for qid, w in self.widgets.items():
            v = w.currentText() if isinstance(w, QComboBox) else w.text()
            out[qid] = (v, bool(self.touched.get(qid)))
        return out


class _QuestionPage(QWizardPage):
    def __init__(self, title, questions, required_ids=(), parent=None):
        super().__init__(parent)
        self.setTitle(title)
        self._questions, self._required = questions, set(required_ids)
        self._form = _FormWidget(questions, on_change=self.completeChanged.emit)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(self._form)
        lay = QVBoxLayout(self); lay.addWidget(scroll)

    def isComplete(self):
        vals = self._form.values()
        return all(vals[r][0].strip() for r in self._required if r in vals)


class _GenrePage(QWizardPage):
    """Rebuilt on entry — the questions for whichever genre was picked."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTitle("Genre specifics")
        self.setSubTitle("These follow from the genre you chose.")
        self._inner = None
        self._lay = QVBoxLayout(self)

    def initializePage(self):
        genre = self.wizard().collect().get("genre", ("", False))[0]
        stage = genre_stage_of(genre)
        if self._inner is not None:
            self._lay.removeWidget(self._inner)
            self._inner.deleteLater()
        qs = questions_of(stage) if stage else []
        if qs:
            title = dict(GENRE_STAGES).get(stage, stage)
            self.setTitle(title)
            self._inner = _FormWidget(qs)
        else:
            self.setTitle("Genre specifics")
            self._inner = QLabel("No extra questions for this genre — the gameplay page covered it.")
        self._lay.addWidget(self._inner)


class _ProjectPage(QWizardPage):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTitle("The project")
        self.setSubTitle("The folder is created inside the location you pick.")
        self._name = QLineEdit()
        self._name.setPlaceholderText("e.g. Deep Rock Delve")
        self._loc = QLineEdit()
        self._loc.setPlaceholderText("Pick a location…")
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._pick)
        row = QHBoxLayout(); row.addWidget(self._loc); row.addWidget(browse)
        form = QFormLayout(self)
        form.addRow("Game name", self._name)
        form.addRow("Create inside", row)
        self._preview = QLabel("")
        form.addRow("", self._preview)
        # 0.9.11 (G5): signal-to-signal relays — plain Qt, no Python callable
        # in the connection to outlive the page's widgets.
        for w in (self._name,):
            w.textChanged.connect(self.completeChanged)
        self._loc.textChanged.connect(self.completeChanged)

    def _pick(self):
        d = QFileDialog.getExistingDirectory(self, "Create the game inside…", self._loc.text() or "")
        if d:
            self._loc.setText(d)

    def isComplete(self):
        return bool(self._name.text().strip()) and bool(self._loc.text().strip())

    def values(self):
        return {"name": (self._name.text().strip(), True),
                "location": (self._loc.text().strip(), True)}


class NewGameWizard(QWizard):
    """The AI Game Maker interview. Collect without exec() in tests:
    wizard.pages_by_stage / .collect() read the widgets directly."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("New game — the AI Game Maker")
        self.setOption(QWizard.NoBackButtonOnStartPage, False)
        self._project = _ProjectPage()
        self.addPage(self._project)
        self._pages = {}
        for key, title in STAGES:
            qs = questions_of(key)
            req = tuple(q["id"] for q in qs if q.get("required"))
            page = _QuestionPage(title, qs, req)
            self._pages[key] = page
            self.addPage(page)
        self._genre = _GenrePage()
        self.addPage(self._genre)
        self._summary = QWizardPage()
        self._summary.setTitle("Review and create")
        self._summary.setSubTitle("This is the brief your AI will receive. Create writes the folder, project.yaml, GAME_DESIGN.md and AI_CREATE_GAME.md.")
        self._view = QTextEdit(readOnly=True)
        lay = QVBoxLayout(self._summary); lay.addWidget(self._view)
        self.addPage(self._summary)

    def collect(self):
        answers = dict(self._project.values())
        for page in self._pages.values():
            answers.update(page._form.values())
        if isinstance(self._genre._inner, _FormWidget):
            answers.update(self._genre._inner.values())
        return answers

    def initializePage(self, page_id):
        if self.page(page_id) is self._summary:
            meta = {"date": datetime.date.today().isoformat(), "gf": APP_VERSION}
            self._view.setPlainText(build_prompt_md(self.collect(), meta))


class _CreatedDialog(QDialog):
    """Modeless: export the AI handoff zip, copy the AI brief, open the
    folder, or close."""

    def __init__(self, parent, root):
        super().__init__(parent)
        self._root = Path(root)
        self.setWindowTitle("Game folder created")
        self.setLayout(QVBoxLayout(self))
        self.layout().addWidget(QLabel(f"Created: {self._root}"))
        self.layout().addWidget(QLabel("Upload the AI handoff zip to an AI coding assistant — it builds the game from the package."))
        row = QHBoxLayout()
        for label, fn in (("Export AI handoff zip…", self._export),
                          ("Copy AI brief to clipboard", self._copy),
                          ("Open folder", self._open), ("Close", self.close)):
            b = QPushButton(label); b.clicked.connect(fn); row.addWidget(b)
        self.layout().addLayout(row)

    def _export(self):
        name = _project_name(self._root) or self._root.name
        default = str(self._root.parent / f"{sanitize_name(name)} AI handoff.zip")
        dest, _f = QFileDialog.getSaveFileName(self, "Save the AI handoff zip…", default, "Zip (*.zip)")
        if not dest:
            return
        try:
            path, count = build_handoff_zip(self._root, dest)
        except OSError as e:
            QMessageBox.critical(self, "AI handoff", f"The zip could not be written:\n{e}")
            return
        LOG.info("handoff", file=str(path), detail=f"{count} files")
        if self.parent() is not None:
            self.parent().statusBar().showMessage(
                f"AI handoff zip: {path} ({count} files) — upload it with 'read HANDOFF.md and build the game'", 15000)

    def _copy(self):
        try:
            text = (self._root / "AI_CREATE_GAME.md").read_text(encoding="utf-8")
        except OSError as e:
            QMessageBox.warning(self, "Copy", f"The brief could not be read:\n{e}")
            return
        QApplication.clipboard().setText(text)

    def _open(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._root)))


class NewGameMixin:
    """The toolbar side: New game… runs the wizard, creates the project,
    logs it and offers export-handoff / copy-brief / open-folder. AI
    handoff… re-exports any project (the wizard's or one an AI built)."""

    def new_game(self):
        wizard = NewGameWizard(self)
        if wizard.exec() != QDialog.Accepted:
            return
        answers = wizard.collect()
        meta = {"date": datetime.date.today().isoformat(), "gf": APP_VERSION}
        try:
            root = create_project(answers, meta)
        except OSError as e:
            QMessageBox.critical(self, "New game", f"The game folder could not be created:\n{e}")
            LOG.error("new_game", detail=str(e))
            return
        LOG.info("new_game", file=str(root), detail=_val(answers, "name"))
        self.statusBar().showMessage(f"Game folder created: {root}  —  upload its AI handoff zip to your AI", 15000)
        dlg = _CreatedDialog(self, root)
        dlg.show()

    def export_handoff(self):
        """AI handoff… — zip any GameForge project (the wizard's own, or one
        an AI built and you tested) for upload to an AI coding assistant:
        the whole project + HANDOFF.md, caches and .git excluded."""
        folder = QFileDialog.getExistingDirectory(self, "Pick the game project folder…")
        if not folder:
            return
        root = Path(folder)
        if not (root / "project.yaml").is_file():
            QMessageBox.warning(self, "AI handoff",
                                f"{folder}\nis not a GameForge project — no project.yaml.")
            return
        name = _project_name(root) or root.name
        default = str(root.parent / f"{sanitize_name(name)} AI handoff.zip")
        dest, _f = QFileDialog.getSaveFileName(self, "Save the AI handoff zip…", default, "Zip (*.zip)")
        if not dest:
            return
        try:
            path, count = build_handoff_zip(root, dest)
        except OSError as e:
            QMessageBox.critical(self, "AI handoff", f"The zip could not be written:\n{e}")
            LOG.error("handoff", detail=str(e))
            return
        LOG.info("handoff", file=str(path), detail=f"{count} files")
        self.statusBar().showMessage(
            f"AI handoff zip: {path} ({count} files) — upload it with 'read HANDOFF.md and build the game'", 15000)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
