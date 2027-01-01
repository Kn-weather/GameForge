# AI handoff — Kin's Deep Rock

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
