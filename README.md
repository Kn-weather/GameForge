# GameForge

A no-code editor for game data stored in YAML files. Point it at a folder: each file becomes a tab, each top-level entry appears in the list, and you edit its fields on the right. The Build and Play buttons close the loop — edit, save, build, play, without writing code or hand-editing YAML. And since 0.9, when the folder is the **Rogue Tyrants** `settings/` folder, an **Assets** tab turns the game's art & sound manifest into the same no-code loop: pick a key, replace its file, build, play. Since 0.9.1, an error log and a Debug window (F12) make failures visible instead of silent — and a committed test suite (`py -m pytest`) keeps every promise re-checkable. 0.9.2 hardens that set before it ships: Restore can no longer silently discard a pending edit, and `requirements.txt` pins the tested dependency versions for the suite and the .exe build. 0.9.3 (E0) splits the source into focused modules — `gameforge.py` stays the entry point and the import surface; nothing user-facing changed. 0.9.4 repairs the repo's folder reorganization (the source now lives in `build/`, the sample in `docs/`, the release archives in `version/`) so the one-command suite, the one-click .exe build and every doc point at the new layout again. 0.9.5 (C0, plan v3) closes plan v2: the README's game-repo snapshot path is corrected and the E2 section classification carries the owner's ruling as the approved record. 0.9.6 adds the **New game wizard and the AI Game Maker**: an in-editor interview that creates a game project folder and writes the two documents an AI coding assistant builds the game from. 0.9.7 (G2) adds **the engine and the starter**: every New game… project now ships a working clicker built by GameForge's own engine — and the whole loop runs with nothing installed. 0.9.8 makes **the AI handoff one click**: every project carries HANDOFF.md and exports as the single-zip upload an AI builds from — proven end to end by the owner's Test Game (an AI-built game that checks, builds, plays, saves and edits in GameForge). 0.9.9 organizes the window: a real **menu bar** (File / Edit / Assets / Game / View / Help) and a slim toolbar carrying the loop — every action one shared QAction, so no shortcut changed. 0.9.10 (G1) decouples the editor from Rogue Tyrants: it reads the GameForge project format (`project.yaml`) and the Assets page opens for any project declaring the manifests. 0.9.11 (G5) adds the editor tools: drop-downs that learn the ids across your files, broken-link flagging before the build, an animation previewer on the Assets page, and a Layout tab where dragging a line moves it in the game. 0.9.12 (GFW1) begins the GameForge Web series: the interview's question bank now ships as a shared JSON mirror (`shared/new_game_questions.json`) that the upcoming website and this editor both derive from — same questions, same defaults, by construction. 0.9.13 (GFW3) packages the web's starter template: `web/assets/base-project.v1.zip` — the exact engine + starter set the wizard copies, manifest-described and suite-verified. 0.9.14 (GFW2+GFW4) is the website itself: a static site under `web/` that runs the same interview in the browser and exports the same project zip — byte-identical to the desktop's, proven by browser-gated tests. 0.9.16 (GFW7) deploys it: the site is live at kn-weather.github.io/GameForge through a GitHub Actions workflow that serves `web/` as the site root. 0.9.17 closes the web series (GFW5+GFW6): the owner's Windows release checklist passed and the owner's browser pass — Edge, Android Chrome, iPhone Safari — completed the compatibility matrix, so the site's desktop download now points at the verified release. 0.10.0 (RE1) begins the engine's v2 world layer: the format: 2 opt-in, scene + render, a validated entities.yaml, and the starter-platformer reference project — with every v1 game still building byte-identical. 0.10.1 (RE2) makes it play: input, camera, collision and tilemaps — levels as map-letter rows (validated to the row and column), and the starter-platformer a real platformer: run, jump, walls, pits, respawn, the flag. 0.10.2 (RE3) makes it alive: sprite animation playback — clips in the same sprites.yaml shape the Assets page manages, and the starter's knight walks with a real clip. 0.10.3 (AP1) makes it think: the AI pack runtime — a creature's brain is a settings file (ai_packs.yaml phrases + teams.yaml factions), the build validates every phrase, and the Kenshi test passes: a new creature created in the editor follows the player with zero code. 0.10.4 (VE1) starts the visual editor: the Level tab renders levels.yaml to scale with its real tiles, and dragging an entity moves it in the played game — Save all → Build → Play shows the move. 0.10.5 (VE2) completes the no-code level loop: a palette paints and erases tiles (the tile's own map letter, one Ctrl+Z per stroke), places entities by click, and New level… creates a paintable empty level — whole levels built without touching YAML. 0.10.6 (VE3) adds the Animation tab: clips authored on sprites.yaml with a scrub preview that plays what the game will — the same catalog the Assets page previews and the runtime plays, one edit one undo. 0.10.7 (AP2) adds the Packs tab: a creature's brain authored as behavior phrases in priority order — drag to re-prioritize, edit the selected phrase in a form, and the pet is made entirely in GameForge. It also fixes the VE2 report: the game loads the file's first level, the Level tab's Make start level writes that order, id creation gates what the build would refuse, and Play warns on a stale build. 0.10.8 (VE4, the L option) plays the game INSIDE the app: an embedded panel loads the built game (Play, Reload, Open outside), with auto-build on Save all as a per-project opt-in — edit → Save all → Play is one keystroke cycle.

It was built for Rogue Tyrants (`settings/` folder), but works on any folder of block-style YAML data — and since 0.9.10 (G1) it reads the **GameForge project format** (`project.yaml`, the file every New game… project and every engine-built game carries) natively: the project fills itself in from the file, and the Assets page opens for any project that declares the manifests. The old auto-detection (`build.py` beside the folder) still covers Rogue Tyrants.

GameForge develops in its own repository — github.com/Kn-weather/GameForge (this source, the packaged
.exe and its own repo tree map); the game repository carries the shipped snapshot:
`tools/GameForge/` (the loose source tree) + its `GameForge.zip` (moved there from
`tools/Docs/` by the game's DEV-PT0.3 push).

## Build and run (Windows)

1. Install [Python](https://www.python.org/downloads/).
2. Unzip the folder and double-click `build\build_exe.bat`. It installs the pinned, tested versions from `requirements.txt` (PySide6, ruamel.yaml, PyInstaller; needs internet once) and then builds.
3. Run `dist\GameForge.exe` (the repo-root `GameForge.exe` is the same build — the .bat refreshes it).
4. Click **Open folder** and pick `docs\sample` to try it out.

To run it without building an `.exe`, open a terminal in the GameForge folder:

```
py -m pip install -r requirements.txt
py build\gameforge.py docs\sample
```

(`requirements.txt` also carries `pytest` for the test suite and `PyInstaller` for the .exe — one install sets up everything.)

## New game… and the AI Game Maker (0.9.6)

**New game…** on the toolbar starts a short interview — staged, with a sensible default on every question, so a whole brief takes about two minutes. Genre-conditional questions follow the genre you pick (idle/clicker, roguelite, RPG, platformer, strategy, puzzle, simulation), and the last page previews the exact brief your AI will receive.

Creating the game writes the plan-v3 project layout into the folder you pick:

```
my-game/
  project.yaml       the GameForge project file (name + build/play paths)
  GAME_DESIGN.md     the interview record — the reference for every future update
  AI_CREATE_GAME.md  the exported brief — hand this to your AI coding assistant
  engine/            reserved for the GameForge shared engine (phase G2 — nothing writes here yet)
  game/  settings/  assets_src/sprites/  assets_src/audio/
```

- **AI_CREATE_GAME.md** is self-contained: the design brief, the mandatory GameForge compatibility rules (the strict YAML dialect, stable IDs, data over code, a validating build), the universal quality standards (HTML web app for mobile + desktop, game-icons.net icons — never emoji, single-file build, honest NOT VERIFIED reporting), the project structure and the acceptance tests. Upload it to any AI (Z.ai, Claude, Cursor, Copilot) and it has everything it needs — the interview happens once, in GameForge, not in the AI's chat.
- **GAME_DESIGN.md** is the permanent record: every question with its answer, answers accepted from a default marked *(default)*. Future update sessions read it first, so the design survives across AI sessions and tools.
- **Since 0.9.7 the project is a working game out of the box.** The wizard assembles the GameForge engine (`engine/` + `build.py`) and the starter clicker into the project, and stamps a per-game save key: **Build (Ctrl+B) → Play (Ctrl+P)** plays it immediately. The AI (or you) then turns the starter into the designed game — `engine/FORMAT.md` is the full project-format contract, and the starter itself is the reference implementation.
- **Since 0.9.8 the handoff is one click.** Every project carries `HANDOFF.md` — the upload prompt and working contract for an AI coding assistant, including the delivery-back rule (the AI returns the finished game as a zip with the fresh build and an honest report). **Export AI handoff zip…** (in the created-project dialog) or **AI handoff…** (the toolbar — works on any project, including one an AI built and you tested) packages the whole project as the one-file upload. Upload it to your AI with: *“This zip is a GameForge game project. Read HANDOFF.md and build the game.”*
- After creation: **Copy AI brief to clipboard** pastes the brief straight into a chat, and **Open folder** reveals the project. Then you open the game's `settings/` folder in GameForge and the edit → Build → Play loop takes over.
- **Since 0.9.12 (GFW1) the interview is a shared format.** The question bank ships as `shared/new_game_questions.json` — a mirror generated from this app's own bank by `tools/export_questionnaire.py`, held identical by a suite check. It exists for **GameForge Web**, the upcoming browser version of this interview on GitHub Pages: the website will render the same questions, with the same defaults, and export the same project zip. The bank in the app stays the single source of truth — change it, run the exporter, and the mirror follows. A related hardening from the same audit: a pasted multi-line game name is cleaned to one line before it reaches `project.yaml`, the documents or a save key.
- **Since 0.9.13 (GFW3) the web's starter template is a packaged artifact.** `tools/make_web_base.py` assembles the exact file set the wizard copies (engine, builder, starter game and settings) into `web/assets/base-project.v1.zip`, described by a manifest with its SHA-256, versions and build date. The upcoming website distributes this package — it never regenerates the engine — and the suite proves on every run that the package plus the web's one substitution (the per-game save key) equals what the desktop wizard writes, and that it passes the real builder's `--check`.

## The engine and the starter (0.9.7 — G2)

Every game made through **New game…** builds on the same shared runtime, carried in this repo:

| Path | What it is |
|---|---|
| `engine/build.py` | The builder — copied to each project's root as `build.py`. Assembles `game/` + `settings/` + `assets_src/` into one self-contained `index.html`. **Standard library only** — a game project needs nothing installed. `python build.py --check` validates everything without writing. |
| `engine/FORMAT.md` | The project-format spec: the layout, the strict YAML dialect, the `{{token}}` system, the manifests, the build's globals (`GAME`, `DATA`, `ASSETS`) and the rules that keep a game editable. |
| `engine/js/` | `core` (fmt/rng/pick/clamp), `icons` (the game-icons.net registry + `gi()`), `audio` (the WebAudio engine), `save` (the safe save system: failed-load lock, validate-first import, backup/restore), `loop` (the once-ever frame loop that survives a throwing update). Copied out of Rogue Tyrants' proven code — the game vocabulary stayed behind. |
| `engine/css/base.css` | The 16:9 stage/frame machinery and the theme variables — every color and font rides `{{theme.*}}` tokens, so a game reskins via `settings/theme.yaml` in GameForge. |
| `starter/` | A working clicker — a crystal to click, crits, five upgrades, autosave — with its settings (`theme.yaml`, `balance.yaml`, `upgrades.yaml`). The reference implementation the AI builds on. |

The build validates the way Rogue Tyrants' does: a bad dialect line fails with the file and line, a broken `{ref}` names the path, a manifest row whose file is missing, the wrong size, or not really a PNG/OGG/WAV fails with the **key named** — bad art can't ship silently. And the build is deterministic: same inputs, same bytes.

## The world layer (0.10.3 — RE1–AP1, the engine v2)

The engine grows a 2D world layer, **opt-in per project**: declare `format: 2` in `project.yaml` and the build gains the world modules — `scene.js` (`Ent` bodies + `Scene`: insertion-order update, z-order draw), `render.js` (`Render`: the fixed 16:9 virtual stage mapped DPR-safe onto the game's canvas; `cls`/`rect`/`drawSprite`), **`input.js`** (actions, not raw keys: `Input.left`, `Input.pressed('jump')`, `Input.set` for touch buttons — press edges recorded by the event, so a sub-frame tap still counts), **`camera.js`** (`Camera.follow` with bounds clamp + shake; `Render.setCamera` offsets world draws, never the DOM HUD), **`collide.js`** (`Collide.moveAndCollide` — axis-separated tilemap collision: `onGround`, wall stops) and **`tiles.js`** (`Tiles.load` — the level as a runtime grid). **0.10.2 adds `anim.js`**: `Anim(family)` plays the clips a `sprites.yaml` family declares (frame 0 shows at play, advance at the clip's fps, loop) and `ent.play(clip)` is the Ent-level hook. **0.10.3 adds `ai.js` — the AI pack runtime** (below). DOM stays the UI layer — the hybrid architecture, so a clicker never touches the canvas. **A v1 game builds byte-identical** — the modules sit in `engine/` but never enter a v1 build, and the suite proves it both ways on every run.

The layer's data is settings, born validated: **`entities.yaml`** (the placed things — `x`/`y` bare numbers, `sprite` a graphics key), **`tiles.yaml`** (the vocabulary — `sprite` a graphics key so the Assets page swaps tile art, `solid` a boolean, `letter` one uppercase A–Z, unique) and **`levels.yaml`** (the world — same-width rows of map letters, `.` empty, `P` the player spawn). **An unknown letter fails the build naming the level, the row and the column.** **`sprites.yaml`** (0.10.2) is the sprite catalog — exactly the shape the Assets page manages (`families`/`models`/`statics`, all three groups; a family's sub-maps are its clips: `first`/`frames`/`fps`; frame keys computed `family_clip_N`) — and **a clip naming a missing frame fails the build with the key named**. `starter-platformer/` in this repo is the reference project — a real, playable platformer: run, jump, land on tiles, stop at walls, fall into pits and respawn at the P spawn, reach the flag and win — and the knight **walks with a real clip** (idle: 1 frame; walk: 2 frames at 8 fps, the stride pose's spread legs verified on the canvas), with touch buttons and a camera that pans a world wider than the screen. Its placeholder art is deterministic pixel art (`tools/make_platformer_art.py` — the knight family's three frames, the slime's bounce, grass, stone, flag). **`ai_packs.yaml` + `teams.yaml`** (0.10.3) are the brains — below.

### The brains — settings/ai_packs.yaml + teams.yaml (0.10.3 — AP1)

A creature's brain is data, never code — the Kenshi FCS idea: make a new
animal, give it the *follow player* pack, and it is a pet. A pack is a
**priority-ordered list of behavior phrases** (single-quoted strings in
flow lists — the plan's "conditions are phrases" made literal) plus
event reactions; list order IS the priority, and an interrupt (flee at
low health) is just a row above:

```yaml
pet_follow:
  name: 'Loyal Pet'
  behaviors: ['flee enemies when health_below 30',
              'follow players distance 2']
wolf_hunter:
  name: 'Wolf Hunter'
  behaviors: ['attack players allies when target_within 20',
              'wander radius 5 pause 2']
  events:
    on_death: ['drop gold 15']
```

The vocabulary is **closed** — 8 behaviors (`move_toward · follow ·
flee · attack · wander · guard · eat · heal`), 5 conditions
(`health_below/health_above/hunger_above N · target_within N · every
Ns`), 3 events → 3 effects (`drop gold N · play_cue · spawn`) — and the
build validates every phrase: an unknown behavior, condition, team, cue
or entity fails **naming the pack and the phrase**. Teams
(`teams.yaml`) declare allies/enemies; an entity row with `ai:` and
`team:` is a creature — **a new creature created in GameForge's editor
appears and thinks, zero code** (the game spawns every such row through
`AI.drive`). The starter-platformer carries the reference demo: a pet
slime that follows, a wild slime that stalks and hunts, drops that land
in the game's gold through `AI.onDrop` — and the knight's health,
death and respawn, which are the game's own rules.

Since 0.10.0 the plan of record is **plan v4** — `docs/GameForge-1.0-Roadmap.md`, the roadmap to 1.0 (five series: RE the engine, VE the visual editor, AP the AI packs, AH the handoff, R the release).

## The window (0.9.9 — the menu bar and the slim toolbar)

Every action in the editor lives in the menu bar, organized by what it touches:

| Menu | What it holds |
|---|---|
| **File** | New file · Open folder… (Ctrl+O) · Save all (Ctrl+S) · Save a copy… (Ctrl+Shift+S) · Reload (F5) · Restore backup… · Exit |
| **Edit** | Undo (Ctrl+Z) · Redo (Ctrl+Y) · Copy (Ctrl+C) · Paste (Ctrl+V) · Add entity (Ctrl+N) · Duplicate (Ctrl+D) · Delete entity · Add field (Ctrl+Shift+N) · Delete field |
| **Assets** | Replace file… · Add new key… — the art & sound swaps (they say so when you're on a YAML tab) |
| **Game** | New game… · AI handoff… · Project… · Build (Ctrl+B) · Play (Ctrl+P) |
| **View** | Build output (bring the panel back after closing it) · Debug window (F12) |
| **Help** | About GameForge |

The toolbar keeps the high-frequency loop one click away — **New game… · Open folder · Save all · Undo · Redo · Add entity · Duplicate · Delete entity · Build · Play · AI handoff…** — and every toolbar button is the same action object as its menu item, so the two can never drift apart. Menus open with Alt+F, Alt+E, Alt+A, Alt+G, Alt+V, Alt+H; every shortcut is unchanged.

Closing the Build output panel used to be one-way — only a new build brought it back. **View → Build output** toggles it, and the menu stays in sync with the panel.

## The no-code loop

| Action | Shortcut | Where | What it does |
|---|---|---|---|
| Project | | Game menu | Set the game name, build command, build folder, play file and drop-down lists — both path fields have a **Browse** picker |
| Build | Ctrl+B | Game menu + toolbar | Save if asked, then run the game's own build command |
| Play | Ctrl+P | Game menu + toolbar | Open the built game file |

- Open a `settings` folder whose parent holds `build.py` and `index.html`, and the project fills itself in: build command `python build.py`, play file `index.html`. If your machine needs `py build.py` instead, change it once in Project.
- The Browse pickers open where the field already points: the build folder picker at the build folder, the play file picker at the game file (offering `*.html` first, then anything).
- Build output streams into the panel at the bottom. If the build fails, GameForge jumps to the file it complained about — and to the entry, when the build names a line.
- Profile files live in `GameForge` in your user folder, never inside the game folder, so the game's repo checks stay green.
- The last folder you opened is remembered for next time.

## GameForge Web (0.9.14 — the browser builder)

The New Game interview runs in a browser too: a static site under `web/` — no framework, no build step, no backend — ready for GitHub Pages. Answer the same questions (the same bank, the same defaults, from `shared/new_game_questions.json`), review the design with its *(default)* markers, and download your project as a zip built **entirely in your browser**: the base package (`web/assets/base-project.v1.zip`, SHA-256-verified against its manifest) plus your per-game save key plus the generated documents — assembled by `web/js/builders.js`, the JavaScript port of the desktop builders, with the vendored JSZip 3.10.1. The suite holds the port byte-identical to the Python builders and the browser export byte-identical to `create_project()`'s files; node/playwright-gated checks skip with a reason where those tools are absent — and the browser checks run once per installed engine. The compatibility matrix is five for five (0.9.17): Chromium and Firefox verified in the suite, and Edge, Android Chrome and iPhone Safari verified by the owner's manual pass on 2027-01-02. Nothing is uploaded anywhere — no server, no account; answers persist only in your browser's local storage until you clear them.

- **Try it locally**: the interview works from `file://`; the download step needs a server (browsers block package fetches from `file://`) — `py -m http.server` in the repo root, then open `http://localhost:8000/web/`.
- **The site regenerates its data**: `tools/export_web_assets.py` writes `web/js/questions.js` (the bank), `texts.js` (the builders' static texts) and `site-icons.js` (the icon subset from the engine's registry) — never hand-edit them; the suite fails on drift.
- **Where it's hosted (0.9.16, GFW7):** the site is live at **https://kn-weather.github.io/GameForge/**. GitHub's branch deployment only offers `/ (root)` or `/docs`, so the site deploys through **GitHub Actions** — `.github/workflows/deploy-web.yml` serves exactly `web/` as the site root (no Jekyll, no repo content beside it). Publishing is owner-controlled: a deploy runs when you push a change under `web/`, or manually from the repo's Actions tab (Settings → Pages → Source: **GitHub Actions**, once). The public flow was verified live end to end: the served page's export equals `create_project()`'s files byte for byte, the base package SHA-256 verifies over HTTPS, and a real download produces the correct project zip.
- The desktop-download section is verified (0.9.17, GFW5): the Windows release checklist — launch, open a project, create a new game, build and play the starter, export the AI handoff zip — passed on Windows (the owner's run, 2027-01-02). The site's download button pins the verified **v0.9.16 release** (the tested exe), never a drifting "latest" link.

## The Assets page (0.9 — art & sound, no code)

Open the Rogue Tyrants `settings/` folder and the last tab is **Assets**: the whole embedded pack — 745 sprite keys and 16 audio cues — grouped the way the game's own inventory docs group them.

Since 0.9.10 the page opens for **any GameForge-format project**: the manifests are `graphics.yaml` (a `sprites:` group) and/or `audio.yaml` (an `audio:` group) — at least one; `sprites.yaml` (families/models/statics) is optional and only turns on the family grouping (without it, sprite keys list flat and every key still swaps). Audio groups by the channels the cues declare — RT's `music`/`effects`, an engine game's `music`/`sfx` — music first. A manifest that is present but wrongly shaped is called out by name on the status bar; each side stands alone. `Add new key…` offers the shapes the manifests support.

- **The tree**: 48 sprite families (each labelled with its clips and frame counts, every frame a leaf), 9 party models (each bound family's frames), 28 statics, and audio split into music and effects. The search box filters it like any tab; a new key lists green and a swapped row orange.
- **The panel**: pick a key and see its read-only ID, the file its bytes come from, the size, the format (+ channel for cues) and a live sprite preview with real dimensions. Group nodes explain themselves and carry the Add button.

| Button | What it does |
|---|---|
| Replace file… | Pick the new PNG/OGG/WAV. GameForge checks the file's real bytes (a renamed or broken file is refused before anything is written), shows the old → new sizes — warning when the new file is over 4× the old or 256 KB — then copies it into `assets_src/` under the key's own path and moves the manifest row with it. **The key never changes**; keys that pointed at the game's `tools/` sources are repointed at their own `assets_src/` copy, so the library files are never overwritten. |
| Add new key… | Three shapes, each under the game build's own name rules: a new last frame for a family's clip (the key is computed, and the sprite catalog's frame count grows with it), a new static (snake_case, no collisions, no family-prefixed names), or a new audio cue (channel picked, format read from the bytes). |

- The loop is the same one: Replace → **Save all (Ctrl+S)** → **Build (Ctrl+B)** → **Play (Ctrl+P)**. The game's build embeds the new bytes and regenerates the pack; a failed build that names a manifest key jumps straight to that key on the Assets page.
- Undo (Ctrl+Z) on the Assets tab steps back the manifest edits. A swapped file stays on disk (unreferenced, harmless) — if the row and the file disagree, the key's panel says so and the game's build names the key. Replace again to settle it.
- The game's build is the authority: every file must exist at the manifest's recorded size **and** its bytes must really decode as the declared format — a broken image fails the build with the key named, so bad art can't ship silently.

## The editor tools (0.9.11 — G5; the Level tab 0.10.4 — VE1; the Animation tab 0.10.6 — VE3; the Packs tab 0.10.7 — AP2; the play turnaround 0.10.8 — VE4)

Four additions that make the editing loop check itself, plan v3's G5 (done when: *a broken link is flagged before the build and a layout change shows in the game* — both covered in the suite) — plus the **Level tab** (0.10.4 VE1 / 0.10.5 VE2, plan v4): the world layer's `levels.yaml` renders **to scale** with its real tiles, the `entities.yaml` rows draw at their sheet positions, and the palette above the canvas holds the whole no-code level loop — **Select** (drag an entity; it moves in the played game after Save all → Build → Play), **Erase** and one **Paint** button per tile (the tile's own map letter; a press-move-release stroke is ONE undoable write), one **Place** button per entity (a click writes its grid position), and **New level…** (a fresh 40×14 empty level, immediately paintable — whole levels built without touching YAML). Unknown tile letters flag red before any build, missing art draws a named placeholder, IDs never change, and only levels.yaml (painted rows) and entities.yaml (positions) are ever written. The tab appears beside the Layout tab for any folder whose `levels.yaml` holds a drawable level.

The **Animation tab** (0.10.6 VE3, plan v4) points the same idea at the sprite catalog: pick a family and a clip, watch it play at its declared fps (a scrub slider steps frame by frame), and author it — **first / frames / fps spinners** where one change is one undoable write, **New clip…** (snake_case, unique, never an existing block key), and a confirmed Delete clip. The frame keys are computed the one way everywhere (`family_clip_N`, the Assets page's own helper), a clip whose art is missing flags red naming the key (the build refuses it naming the same), and only sprites.yaml is ever written. Done when: an animation authored in the tab plays in the game after Build — a browser-gated standing check on both engines.

The **Packs tab** (0.10.7 AP2, plan v4) points the same idea at the brains: a pack is a priority-ordered list of behavior phrases, so the tab shows the rows in order — **drag a row to re-prioritize** (one press-drag-release is one undoable write; an interrupt is just a row above) — and edits the selected one in a **form**: behavior (the closed 8), teams (checkable, the teams.yaml ids), the number parameters, and the condition dropdown, with a live preview and **Write phrase** as one undoable write. **New behavior… / Delete behavior / New pack…** with the id rules enforced, the **used-by** reverse lookup (which creatures carry this pack), the events read-only, and build errors that jump to the pack and the behavior they name. Only ai_packs.yaml is ever written. Done when: the pet is made entirely in GameForge — entity + sprite + pack, Build, Play — browser-gated on both engines.

**The start level** (0.10.7, the VE2 fix): the game loads the file's **first** level, and the Level tab's **Make start level** writes that order — so a level built in GameForge plays the moment it is first. Id creation now gates snake_case (what a format-2 build refuses), the Level tab flags a bad key before any build, and **Play warns when the build is stale**.

**The play turnaround** (0.10.8 VE4, plan v4, the L option): the game plays **inside the app** — a **Play** tab (after Packs, when QtWebEngine is installed and a play file is set) loads the built game file; the Play button switches to it, the view takes the keyboard, **Reload** re-loads after a rebuild, and **Open outside** keeps the old behavior one click away. The panel's browser profile persists under GameForge's own user folder, so game saves survive restarts. **Auto-build on Save all** is a per-project opt-in (the Project dialog's checkbox): Save all builds immediately, so edit → Save all → Play shows the fresh build, one keystroke cycle. The stale-build warning still fires before anything loads. Without QtWebEngine the tab never appears and Play opens externally.

- **Linked drop-downs.** A string field's dropdown now offers the ids your other files declare, not just the values its own file already uses: a `sprite:` field lists every family in `sprites.yaml`, a `family:` field the same, and so on — any key whose values already match another file's ids picks that pool up. The same-file values and the Project enums still come first; a field nothing links to gets no noise.
- **Broken-link flagging.** Every live `{a.b.c}` ref is checked the moment the folder loads (and the moment you commit one): a ref that doesn't resolve — no such file, no such entry, no such field — turns its row **red** with the reason on it, joins the count on the status bar, and lands in the log. Nothing is blocked or changed; you see it before Build does.
- **The animation previewer.** Pick a sprite family on the Assets page and its preferred clip (idle, else walk, else attack, else the first) **plays right in the panel** at the clip's declared fps — the frames flip on disk, no build needed. One frame shows as a still; missing frames are skipped; leaving the page stops it.
- **The Layout tab.** A new last tab (any project with a `layout.yaml`) draws the stage **to scale** with every positional marker as a labeled line: a `zones:` group's numbers as horizontal bands, `_y` keys as horizontal lines, `_x` keys as vertical ones, and bracket lists (like `raid_slots.x: '[266, 224, 182]'`) as one line per element. **Drag a line and the number moves** — in the YAML, in the bracket list's own format, undoable (Ctrl+Z), and on disk with Save all. The entity tools don't act there; percentages are left alone (they're not absolute positions).

## The error log and the Debug window (0.9.1)

Failures used to be silent: the windowed .exe has no console, so an error inside a button or a slot just vanished. Now everything is captured.

- The **log** lives in `GameForge/logs` in your user folder, never inside a game folder — the last 5 files at 1 MB each. Each record carries the time, level, editor version, action, file and the full traceback; no passwords and no whole file contents are ever written. Captured: unhandled exceptions (including inside Qt slots), thread errors, Qt warnings, build failures, and builds that fail to start.
- The **Debug window** (F12 or View → Debug window) shows the log live with Info/Warning/Error filters, the versions and the open folder at the top. **Copy report** puts a paste-anywhere report on the clipboard; **Open log folder** reveals the files; **Clear view** empties the display only — the files stay.
- Errors also show a short plain message in the app (the status bar), not only in the log. And if logging itself fails, the editor keeps running — logging can never take the app down.

## Your data files

- GameForge reads the `.yaml` and `.yml` files directly inside the folder you open, not in subfolders.
- A file named `schema.yaml` or `schema.yml` is ignored.
- Each file must be a set of named entries. The name is the entry's ID:

```yaml
wolf:
  name: Dire Wolf
  cost: 40
  unlocked: false
golem:
  name: Stone Golem
  cost: 90
  tags: [tank, front]
```

- In the list, group children show a friendly label — `bat  —  Abyssal Creep` — built from the `name` or `title` field (per file, if you set it in Project's Drop-down lists / labels).
- A file that can't be read gets a tab marked **(error)** and is left unchanged.

## The `{dotted.ref}` dialect

Some games read bare reference values, like `cd_speed: {balance.cooldowns.battle_fervor_speed}`. GameForge shows them as-is in the editor, and typing `{balance.anything.value}` into a text field stores it as a live ref — not as quoted text.

## Using it

| Action | Shortcut | What it does |
|---|---|---|
| New file | | Create a new YAML file in the folder (a new tab) |
| Open folder | Ctrl+O | Choose the folder to edit |
| Save all | Ctrl+S | Back up the data files, then save every changed file |
| Save a copy | Ctrl+Shift+S | Write a second copy of this file under a new name |
| Undo | Ctrl+Z | Undo the last change in the current tab |
| Redo | Ctrl+Y | Redo the last undone change in the current tab |
| Copy | Ctrl+C | Copy the selected entry or field (also as YAML text to the clipboard) |
| Paste | Ctrl+V | Paste what was copied — entries get a suggested renamed ID, a clashing field name is asked for |
| Add | Ctrl+N | Create an entry with a new ID (blank fields; in a group, the first entry's layout) — on the Assets tab it opens Add new key… instead |
| Duplicate | Ctrl+D | Copy the selected entry under a new ID |
| Delete | | Remove the selected entry, after asking |
| Add field | Ctrl+Shift+N | Add to the entry, or inside the selected group or list |
| Delete field | | Remove the selected field, after asking |
| Restore backup | | Copy a backup's files over the ones in your folder |
| Reload | F5 | Read the folder from disk again |

- Copy and paste work across files: copy an entry in one tab, paste it in another.
- Ctrl+C inside a text box copies selected text, as usual — the entry clipboard is untouched.
- The search box filters the current tab by ID, label or field value.
- The editor opens with the read-only ID as the first row; the fields follow.
- New entries are shown in green and changed ones in orange, until you reload.
- A `*` in the window title and tab means unsaved changes.
- A number field only accepts numbers. A whole-number field doesn't accept decimals.
- Text is always saved single-quoted, exactly as the game's strict YAML dialects expect.
- If a file was changed by another program since you opened it, nothing is saved. Reload first, which discards your unsaved changes.

## Backups

Saved to `GameForgeBackups` in your user folder, one dated folder per save or restore, per data folder. Each holds all the YAML files as they were on disk just before. Files a restore doesn't include are left as they are.

## Limits

- No schema checks. Value dropdowns offer the values already in the file, the ids a linked file declares (0.9.11), plus any you list in Project.
- Comments attached to edited or removed rows may move or disappear; everything else keeps its place — all eleven Rogue Tyrants settings files round-trip byte-for-byte.
- Deleting an ID doesn't update anything that refers to it.
- A new entry only works if the game's build accepts it: duplicate a working entry and change its values, rather than adding from blank.
- Rogue Tyrants declares its settings files: a new file or a saved copy in its `settings/` folder will fail the game's repo check. Keep copies elsewhere, or move one in deliberately when you mean it.
- On the Assets page, the entity tools (Duplicate, Delete, Add field, Copy, Paste) don't act — the page edits art through its own buttons. A brand-new animation family is still a catalog edit: duplicate a family on the Sprites tab, then add its frames with Add new key….
- A file with a UTF-8 BOM, a `---` document marker, or CRLF line endings loads faithfully; those bytes are normalized away by the first save that follows a real edit.
- Only key-position 3-part refs (`{a.b.c}`) are live. Other bare dotted-ref shapes load and save exactly as they are — the editor warns about them in the log and on the status bar, and typing one stores it as text and says so.
- The Layout tab reads the conventions (`zones:` numbers, `_x`/`_y` keys, bracket lists) — it doesn't guess semantics. A number with a meaning the game reads differently still moves when you drag it; the game stays the authority.

## The AI coder's guide

`AI_CODER.md` (beside this file) is written for AI coding assistants that work
on the game: use GameForge as the dev environment, put every change you can
into the YAML settings, keep IDs stable, and run the game's own gates before
calling anything done. Hand it to any AI you enlist.

## Testing

The committed suite (0.10.8) runs headless on any machine — Qt offscreen, a throwaway HOME, scripted dialogs — and stops on the first failure. Run it from the repo root (where `pytest.ini` lives):

```
py -m pip install -r requirements.txt
py -m pytest
```

It carries the S0 baseline (the 58-check step-1 run) plus one regression test per fix — the 0.9.1 set fails on the 0.9 code, and the 0.9.2 Restore guard fails on 0.9.1; all pass on the current version. Since the 0.9.3 module split, the scripted dialogs are patched on the Qt classes themselves, so every module sees them in a headless run. Point `GF_RT_SETTINGS` at a Rogue Tyrants `settings/` folder to add the real-data gate — all eleven settings files parse and round-trip byte-for-byte, and the Assets tree groups exactly as documented; without it, those five tests skip with the reason.

Historical — version 0.9 was checked headless on Linux against a copy of the Rogue Tyrants repo: 85 checks — the 0.7 set (redo, copy/paste, new files, Save As, the Browse pickers, tabs, labels, the ref dialect, save byte-fidelity, backups, and the full edit → save → `build.py` → play loop including a deliberately broken build and recovery) plus the Assets page: the grouped tree and its counts, previews, the search filter, Replace refusals (non-PNG, broken PNG, wrong audio format) and the tools/ repoint, all three Add-new-key shapes with their refusal paths, the undo semantics, the build-error jump to the named key, and the game build's own refusal of a hand-corrupted image and audio file. A real swap (the level background + the bat death cue) was built and played in a live delve, then reverted byte-for-byte. The `.exe` build was not re-tested.
