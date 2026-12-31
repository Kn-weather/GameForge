# How to hand your game project to an AI coding assistant

**The short answer: yes — the AI never needs GameForge.** Your project
folder is self-contained: the instructions, the format spec, a working
starter game, and its own builder (plain Python, nothing to install). The
AI builds and verifies the game on its own; GameForge only comes back in
**afterwards, for you** — the no-code editing loop.

This was verified with your actual "Test Game" project: unzipped, it ran
`python build.py --check` and `python build.py` clean, with no GameForge
anywhere on the machine.

## What the AI receives (pick one)

**Option A — a chat AI (Z.ai, Claude, Copilot in the browser):**
attach `Test Game.zip` itself, plus the prompt below. The AI writes the
files and gives them back to you (or a zip) to drop into the folder.

**Option B — a local AI agent (Claude Code, Cursor, Copilot workspace):**
unzip the project, point the agent at the folder, paste the prompt. This
is the better option — the agent edits the real files and can run the
build itself to verify its own work as it goes.

## The prompt to paste

```
I'm handing you a GameForge game project (the zip / this folder).
GameForge is a desktop YAML editor the game's owner uses LATER — you do
not need it, cannot run it, and must not ask for it. The project is
self-contained.

Read these three files first, in this order:
1. AI_CREATE_GAME.md  — your full instructions: the design brief, the
   mandatory compatibility rules, and the acceptance tests you must
   report against.
2. GAME_DESIGN.md     — the approved design record. Do not contradict
   it without asking me first.
3. engine/FORMAT.md   — the project format spec (the layout, the YAML
   dialect, the {{token}} system, the build's globals).

Then follow AI_CREATE_GAME.md exactly. Work collaboratively: propose a
short plan (files you'll create, settings files, systems) and wait for my
approval before coding. Build the smallest complete playable version
first — the vertical slice the first-five-minutes answer describes.

Verify your own work as you go:
    python build.py --check     (validates everything, writes nothing)
    python build.py             (builds index.html)
Both run on standard Python — nothing to install. The build must pass.
You can open index.html in a browser to play-test.

Red lines:
- Never modify engine/ or build.py (they're the shared engine).
- Never hand-edit index.html — it is generated; rebuild it instead.
- Every tunable value (names, numbers, rosters, colors) goes in
  settings/*.yaml — never hardcoded in game/ code.
- Icons: gi('name') from the engine registry — never emoji.
- Finish with an honest report against the acceptance list in
  AI_CREATE_GAME.md; mark anything you didn't test NOT VERIFIED.
```

## What happens next

1. The AI reads the three files, proposes its plan, you approve.
2. It builds the game in `game/` (code) and `settings/` (data) — replacing
   the starter clicker's gameplay with your design. Placeholder art where
   you have none.
3. It verifies (`build.py --check` + build + a browser play-test) and
   reports against the acceptance list.

## Checking the result yourself (still no GameForge needed)

```
python build.py --check     -> "OK - <game name> <version>: ..."
python build.py             -> builds index.html
open index.html in a browser -> play it
```

## Where GameForge comes back in (your part)

When you're happy with the AI's game:

1. Open GameForge → **Open folder** → the game's `settings/` folder.
2. Every value the AI put in YAML is now yours to tune, no code:
   edit → **Save all (Ctrl+S)** → **Build (Ctrl+B)** → **Play (Ctrl+P)**.
3. Swap art and sound through the **Assets** page once the game declares
   its files in `graphics.yaml` / `audio.yaml` (the format spec shows how).

That's the whole loop: **the AI builds it, GameForge tunes it, and the
two never need to meet.**

## Two small notes

- The zip carries a wrapper folder (`Test Game/`). Unzip it anywhere;
  the project doesn't care where it lives.
- Keep the project in its own folder per game. If you make more games
  through the wizard, each one gets its own save key — they never share
  saves.
