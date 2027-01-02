# GameForge 1.0 — the roadmap to a real game engine and editor

Revised: 2027-01-02 · Original reference version: v0.9.16 · Current owner-reported phase: AP2 IN PROGRESS · Status: REVISED PLAN
Repository: github.com/Kn-weather/GameForge · Plan of record: this document (plan v5 proposal)

---

## 1. The vision — what 1.0 promises

**The long-term release goal is the version where the name is true: a game engine and editor, not a YAML tuner with an AI pen-pal.**

1. **You can build a 2D game start to finish in GameForge without writing code** — levels, entities, animations, balance, assets **and creature behavior** are all edited visually or as data, and the loop stays **Save all → Build → Play**. Creatures think through configurable **AI packs** (§4.6) — the Kenshi FCS idea: make a new animal, give it the *follow player* pack, and it is a pet.
2. **An AI prompt can produce a working prototype in one sitting** — the handoff round-trip (idea → brief → AI chat → returned build) is tightened to a few clicks with automatic validation, so a fast prototype takes minutes, not an evening.
3. **Everything 1.0 ships is suite-verified and honest** — the same rules as today: deterministic builds, offline `file://` play on mobile and desktop, IDs permanent, anything untested reported NOT VERIFIED.

**The destination this plan serves (the 1.x horizon):** GameForge is a data-driven **YAML tree editor and engine** — the FCS spreadsheet and node tree reborn as YAML — where **one source of truth has three surfaces**: the GameForge tab editor (the FCS role), the AI authoring the same YAML, and — during continued pre-1.0 development — **live in-game editing, the Home Assistant way and Kenshi's**: the game plays, you pause, you take your turn as the editor — open a monster or a card, edit its profile, paint terrain, place a building — and the game plays on. A turn-based editor for a real-time engine. A creature's configuration is the same YAML profile in all three places — tabs, AI chat, in-game panel — never a second format. And Home Assistant's second gift applies too: games grow by **dropping in packages** (§4.8), not by editing one monolith.

### The three owner rulings (recorded 2027-01-02 — the approved record)

| # | Decision | Ruling |
|---|----------|--------|
| 1 | Where the visual editor lives | **The desktop app stays the full editor.** The web site remains the interview + download funnel — no web editor. Every visual-editing feature below lands in the PySide6 app. |
| 2 | AI integration depth | **Tighten the external handoff only.** No in-app AI generation, no API keys, no cost. The round-trip gets faster and error-proofed; the AI stays whatever chat the owner uses that day. |
| 3 | First priority | **Engine + editor first.** The runtime and the visual editor land before the AI work, so games need less AI-written code every release — the AI handoff then starts from a real foundation. |

---

## 2. What stays fixed (the invariants)

Nothing in this plan is allowed to break these — they are what makes a GameForge game a GameForge game:

- **Data over code.** Every tunable value lives in `settings/*.yaml`; the test stays *"could the owner retune it in GameForge without touching code?"*
- **The strict dialect.** Block YAML, 2-space indent, single-quoted strings, snake_case permanent IDs, live `{refs}`, no executable code in YAML.
- **The deterministic single-file build.** `python build.py`, standard library only, same inputs → same bytes. Games run offline from `file://`.
- **The engine is read-only** to games and to the AI. `engine/`, `build.py` and `index.html` are never hand-edited.
- **The test suite holds every promise.** Each phase below names its suite checks; browser-gated checks stay gated with reasons.
- **Web stays wizard-only** (ruling 1) and **no in-app AI** (ruling 2) — both are scope boundaries, not TODOs.

---

## 3. Where we are — and where 1.0 takes each piece

| Component | Today (v0.9.16) | At 1.0 |
|---|---|---|
| Runtime | Utility library: `core`/`icons`/`audio`/`save`/`loop`. Every game writes all its own gameplay JS, DOM-rendered. | A real 2D runtime: scene graph, canvas renderer, entities, sprite animation playback, tilemaps, camera, input state, AABB + tile collision — loaded as new engine modules, DOM kept for HUD/UI — plus **AI packs** (§4.6): priority-ordered behavior lists that make any creature hunt, follow, flee, forage or drop loot from data alone. |
| Editor | YAML tabs, linked dropdowns, broken-link flagging, Assets page (swap art/sound), Layout tab (drag lines). | Adds the **Level tab** (paint tiles, place and drag entities, to scale), the **Animation tab** (author clips and fps), faster play turnaround. |
| Starters | One starter: the clicker. Every genre starts from it. | A small starter **per genre family** (clicker, platformer, top-down), each the reference implementation of its engine features. |
| AI handoff | Export handoff zip → upload to a chat by hand → AI returns zip → open folder and hope. | **Prototype-from-prompt** wizard mode, one-click prompt handoff, and **Import AI build…** — returned zips are validated, diffed and opened automatically. |
| GameForge Web | Live interview + project zip export (byte-identical). | Unchanged in scope; ships the v2 base package so web-made projects get the new engine too. |
| Packaging | `GameForge.exe` (~46 MB, PyInstaller). | Same pipeline; exe growth is a named, measured decision (§6, VE4). |

---

## 4. The engine v2 — architecture

### 4.1 The one big idea: hybrid canvas + DOM

Games today are DOM-rendered and that is the right call for idle/clicker UI. The gap is the *game world* — sprites moving, tiles scrolling, things colliding. The fix is **not** a rewrite; it is a second layer:

```
┌─────────────────────────────────────┐
│  DOM (existing CSS machinery)       │  HUD, menus, shop rows, buttons —
│  {{theme.*}} tokens, base.css       │  everything already built keeps working
├─────────────────────────────────────┤
│  <canvas> — the game world          │  NEW: Scene renders entities, tiles,
│  engine/js/scene.js, render.js …    │  sprites, camera — per-frame drawing
├─────────────────────────────────────┤
│  Loop / Save / AudioSys / DATA /    │  unchanged foundations
│  ASSETS / core / icons               │
└─────────────────────────────────────┘
```

A clicker never touches the canvas and pays nothing for it; a platformer renders its world on canvas and keeps its UI in DOM. **Both are the same project format, same builder, same editor.**

### 4.2 New engine modules (all optional to a game, always present in the engine)

| Module | Provides |
|---|---|
| `engine/js/scene.js` | `Scene` (update order, draw order, add/remove), `Ent` base class (`x y w h vx vy`, update/draw hooks) |
| `engine/js/render.js` | Canvas setup against the existing 16:9 stage, DPR-safe scaling, `drawSprite(key, x, y, opts)` from `ASSETS` |
| `engine/js/input.js` | Polled keyboard + pointer state (`Input.left`, `Input.pressed('jump')`), works with touch |
| `engine/js/camera.js` | Follow-with-deadzone, bounds clamped to level size, shake |
| `engine/js/collide.js` | AABB overlap, `moveAndCollide` vs tilemap (the 90% platformer case), simple triggers |
| `engine/js/anim.js` | Clip playback reading the **same family/clip shape the Assets page already manages** in `sprites.yaml` — one format, three consumers (runtime plays it, editor authors it, build validates it) |
| `engine/js/tiles.js` | Tilemap drawing from `levels.yaml` + `tiles.yaml` (atlas rows in `assets_src/`) |
| `engine/js/ai.js` | The AI pack runtime (§4.6): priority-ordered behaviors, phrase conditions, event reactions — thinks on a slow tick, steers via `moveAndCollide` |

`Loop` stays the one frame loop; `Scene` hooks into it. `Save` is unchanged. The build stays deterministic — canvas is runtime-only and never touches build output bytes.

### 4.3 The level is data — this is what makes the editor possible

```yaml
# settings/tiles.yaml — the vocabulary
solid_grass:
  file: 'assets_src/sprites/tile_grass.png'
  size: 512
  solid: true

# settings/levels.yaml — the world, in the same dialect
forest_01:
  name: 'Forest — First Steps'
  tile_size: 32
  rows: ['................',
         '....P...........',
         'GGGGGGGGGGGGGGGG']   # G = solid_grass, P = player spawn
  entities:
    - { id: slime_green, x: 200, y: 128 }
    - { id: coin, x: 264, y: 128 }
```

Levels as YAML means: the Level tab edits them like any other file (IDs permanent, undoable, Save all), the build validates them (unknown tile letter fails naming the level and row, missing sprite named), and the AI writes YAML instead of level-building code — less code, fewer bugs, more editable.

### 4.4 What a game's code shrinks to

```js
// the whole platformer gameplay, after the engine does the heavy lifting
const player = new PlayerEnt();               // extends Ent: sprite, anim, input
const level  = Tiles.load(DATA.levels.forest_01);
const cam    = new Camera(level); cam.follow(player);
Loop.start(dt => {
  player.update(dt);                          // input + moveAndCollide
  level.update(dt);
  cam.update(dt);
  Scene.draw();                               // tiles → entities → camera
});
```

After the AI pack phase (AP1), a creature needs no code at all — its brain is a row in `ai_packs.yaml` (§4.6).

### 4.5 Migration — engine v1 → v2

- New modules are **additive**: a v1 game that never loads them builds identically. No game is ever forced to migrate.
- `FORMAT.md` grows a "The world layer (v2)" section; `web/assets/base-project.v2.zip` supersedes v1 (the web funnel switches after the suite proves the v2 wizard output; v1 projects keep working forever).
- `project.yaml` stays byte-compatible. The engine gains a `format: 2` marker so the builder can name the engine version in its errors.

### 4.6 AI packs — behavior as data (the Kenshi FCS idea)

The inspiration is Kenshi's Forgotten Construction Set: a creature's brain is an **AI pack** — a priority-ordered list of behaviors plus event reactions — assigned to the body like any other data. Create your own creature, give it the *follow player* pack, and it is a pet. The engine implements the vocabulary; the game configures the brains.

```yaml
# settings/ai_packs.yaml — the brains, in the strict dialect
pet_follow:
  name: 'Loyal Pet'
  behaviors:                        # list order IS the priority: first match wins
    - { id: flee, from: [enemies], when: health_below 30 }
    - { id: follow, target: players, distance: 2 }

wolf_hunter:
  name: 'Wolf Hunter'
  behaviors:
    - { id: attack, targets: [players, allies] }
    - { id: wander, radius: 5, pause: 2 }
  events:
    on_death: [ { id: drop, gold: 15 } ]        # the "drops gold" case

healer_druid:
  name: 'Druid'
  behaviors:
    - { id: eat, item: food, when: hunger_above 50 }
    - { id: move_toward, targets: [allies], when: ally_health_below 50 }
  events:
    on_touch: [ { id: heal, amount: 5, targets: [allies] } ]   # "gives health"

# entities.yaml — a body gets a brain by reference
slime_green:
  sprite: slime
  ai: wolf_hunter                   # a linked dropdown in the editor
  stats: { health: 30, damage: 5, speed: 60 }   # values may {ref} balance.yaml
```

Rules that keep it data, not code:

- **The vocabulary is closed.** `ai.js` implements the behavior set — move_toward · follow · flee · attack · wander · guard · eat · heal, plus event effects drop · play_cue · spawn. A behavior id the engine doesn't know **fails the build naming the pack and line** — the same guarantee every other setting has.
- **Conditions are phrases, not code.** `health_below 30`, `target_within 3`, `hunger_above 50`, `every 5s`, `always`. A condition must be checkable from the entity's state and the world table, or it doesn't exist — "no executable code in YAML" survives its hardest test here.
- **List order is priority.** The runtime thinks on a slow tick (~8 Hz, never per frame): walk the list, and the first behavior whose condition passes steers the entity until it finishes or a higher-priority condition starts passing. An interrupt (flee at low health) is just a row above.
- **Events are the other half.** `on_death`, `on_touch`, `on_spawn` carry the effect reactions — because "drops gold" and "gives health" are reactions, not decisions.
- **Targets are teams, not names.** Every entity declares a `team`; `players`, `allies`, `enemies` resolve through one small `teams.yaml` — Kenshi's factions, sized down for GameForge.
- **One pack per entity in v1.** Layered job/combat packs, schedules and home zones are post-1.0 ideas — each only if a real game needs it.

### 4.7 The turn-based editor — live edit inside the running game (1.x horizon, designed now)

Two inspirations, one mechanic. Home Assistant: the config is **live** — change the YAML, the house responds. Kenshi: the **in-game editor** — the world runs, you pause it, add a building, change the terrain, tweak anything, resume. The GameForge counterpart is that mechanic: **the game plays; you pause; you take your turn as the editor; the game plays on.** A turn-based editor for a real-time engine.

- **The freeze frame is your turn.** A pause key (and an on-screen pause button for touch) stops `Loop`'s updates but keeps rendering — the world stands still, editable. The panels are DOM, the UI layer; the hybrid architecture pays off a third time.
- **Three edit scopes.** Click anything in the frozen world to open it; what you can do depends on what it is:
  1. **The profile** (config): an entity's id (read-only, permanent), sprite, stats, team and AI pack, read straight from `DATA`; edits queue **change intents** — `{ file: entities, id: slime_green, field: stats.health, value: 40 }`.
  2. **The world** (level data): paint a tile, place or move a building, spawn a monster into the level — the Level tab's powers inside the frozen game — as **level intents** on `levels.yaml` (row letters, entity rows).
  3. **The moment** (ephemeral state): heal this wolf, teleport it, spawn three more of it *right now* — debug powers over live state, applied instantly, **never persisted**, marked *state, not config*.
- **Resume is the proof.** Unpause and the profile and world edits are live in the running game; each intent waits to be written home as the same YAML. State powers are gone with the wind by design. v1 intents cover scalar fields, pack/team reassignment, tile painting and entity placement; list surgery stays in the tab editor.
- **Three ways home** — every intent ends as the same YAML:
  1. **Apply live edits… (works everywhere):** the panel exports `live_edits.yaml`; GameForge's Game menu applies each intent through the tab editor's own writer — dialect guaranteed, undoable, ref-checked — then Build & Play.
  2. **Embedded direct write (desktop):** when the game runs inside GameForge (the VE4 embedded option), a QWebChannel bridge hands intents to the editor as they're made — the true Home Assistant feel: edit a monster, the YAML on disk changes, no steps between.
  3. **File System Access (supporting browsers):** the game writes the YAML itself through `engine/js/yamlw.js` — the strict-dialect writer in JS, held to the desktop writer's bytes by the suite, exactly the way `builders.js` was held byte-identical for the web.

Live edits feed the AI surface too: `live_edits.yaml` is a handoff artifact — play a turn, then hand the recorded intents to your AI (*formalize what I changed while playing*), so a playtest becomes the next brief.

The rule that keeps it honest: **the game is never the editor of record.** All three paths end in the same YAML, written or applied by the same dialect machinery and validated by the same build. And the freeze frame is the debugger the engine never had — a creature that misbehaves is a creature you can open, and a level that feels wrong is one you can repaint mid-play.

### 4.8 Drop-in packages (the Home Assistant module)

HA grows by dropping modules into its config; GameForge games grow by dropping a **package** into the project:

```
my-game/
  packages/
    wolves/
      entities.yaml     # same dialect, same shape — IDs namespaced wolves_*
      ai_packs.yaml     # the pack the new creatures use
      graphics.yaml     # manifest rows pointing at the package's own sprites/
      sprites/          # package-local art
```

The builder merges every `packages/*/` entry into the same `DATA` tree — a merged entry is indistinguishable from a home-grown one, so every editor feature works on it unchanged. An ID collision **fails the build naming both sources**; package manifests point at package-relative files and validate exactly like the game's own. In GameForge, entries from a package carry a badge, and **Install package…** (pick a zip, validated, dropped in) makes content acquisition one gesture. The AI handoff shrinks to match: adding creatures? **Return a package, not a whole game** — `Import AI build…` accepts both.

---

## 5. The editor — architecture

The desktop app already has the two ancestors of the Level tab: the **Assets tree** (knows every sprite family, clip and frame) and the **Layout tab** (already drags a line and writes the YAML back, undoable). The Level tab is those two ideas combined and pointed at `levels.yaml`:

- **Read path**: `levels.yaml` + `tiles.yaml` + manifests → `QGraphicsView` scene drawn to scale, tile grid, entity markers with their real sprites.
- **Write path**: paint = swap a letter in `rows`; drag an entity = rewrite `x`/`y` (rounded to the grid); both undoable (Ctrl+Z), both saved by **Save all** — exactly like the Layout tab's line-drag today.
- **Guardrails**: unknown tile letters and missing sprites are flagged before Build (the broken-link machinery extends to levels); IDs never change; only `levels.yaml`/`tiles.yaml` are written.

The **Animation tab** is the same pattern applied to `sprites.yaml` clips: a strip of the family's frames, drag-to-reorder, set fps, scrub-preview (the Assets-page previewer already flips frames — this authors what it previews).

**The AI Pack tab.** Packs are named entries, so the tab editor can already edit them structurally; the Pack tab makes it fluent: the behavior list with drag-to-reorder (the Layout tab's machinery), a parameter form per behavior, conditions as dropdown builders (never free text), and the reverse lookup the FCS is loved for — pick a pack, see every creature using it. Entities get their brain from a linked dropdown (the G5 pool machinery already lists ids across files), so the Kenshi pet recipe is: add entity → pick sprite → pick `pet_follow` → Build → Play.

**Play turnaround.** The default improvement is cheap: *auto-build on Save all when the project says so*, then Play opens the fresh build — the edit→play gap drops to one keystroke cycle. The heavyweight option (embedded QtWebEngine play-inside-the-app) is a separate decision, see VE4.

**The third surface (1.x horizon).** When live edit arrives (§4.7), GameForge stays the **editor of record** (ruling 1 unchanged): it applies the game's change intents through its own writer, badges package entries (§4.8), and keeps every guarantee — the frozen frame edits the same YAML through intents, never a second format. Two editors, one file, one dialect; the tab editor keeps what the frozen frame defers (list surgery, new files, whole-pack authoring).

---

## 6. The tightened AI handoff — architecture

No in-app AI (ruling 2). Three changes make the round-trip fast:

1. **Prototype-from-prompt (wizard mode).** A text box on page 1 of New game…: paste your idea, GameForge deterministically maps it (keyword matching against the question bank) onto pre-filled interview answers with *(default)* markers — you correct anything wrong in one short review page instead of answering twenty questions. The brief, documents and starter are generated exactly as today, from the same bank, so desktop and web stay identical.
2. **One-click handoff.** The handoff dialog grows a per-AI **copy block**: the prompt text, then `HANDOFF.md`'s rule to return a zip + changes digest. (The AI opens the file picker in your browser; the editor can't — and shouldn't — click it for you.)
3. **Import AI build… (Game menu).** The missing half of the loop: point it at the returned zip and it (a) verifies `engine/`, `build.py` unmodified against the base package checksums, (b) runs `build.py --check`, (c) checks the dialect, stable save key, manifest-vs-file sizes, (d) shows the **changes digest** — files added/changed vs the handoff — then opens the project, ready to edit. A red list means bad art or a tampered engine — exactly what the build already names today, now caught before you play.

The **changes digest** becomes a handoff rule: the AI's report must list every file it touched and every rule it consciously bent. `HANDOFF.md` gets one new required section; Import grades it.

One rule grows with the engine instead: from AP1 on, the compatibility rules in `AI_CREATE_GAME.md` say *creature behavior is configuration — anything the pack vocabulary covers must be an `ai_packs.yaml` entry, never behavior code in `game/`.* The AI writes a list, not a brain — and the returned build is graded against exactly that rule.

---

## 7. The series and phases

Five series — **RE** (engine), **VE** (visual editor), **AP** (AI packs), **AH** (AI handoff), **R** (release) — shipping in this order (ruling 3: engine + editor first, AI after). Sizes are your own scale: **S** ≈ a version you ship in a sitting or two, **M** ≈ a few, **L** ≈ split it if it fights back.

| # | Phase | Ships | Size | Version target |
|---|-------|-------|------|----------------|
| RE1 | Scene core + canvas renderer + `entities.yaml` | Starter-platformer skeleton walks and draws | M | 0.10.0 (engine v2 begins) |
| VE1 | Level tab — **viewer + entity drag** | Levels render to scale; dragging an entity moves it in-game | M | 0.10.x |
| RE2 | Input, camera, collision, tilemap drawing | Starter-platformer is a *playable* platformer | M | 0.10.x |
| VE2 | Level tab — **tile painting + entity placement** | Whole levels built without code | M | 0.10.x |
| RE3 | Sprite animation playback (`anim.js`) | Moving things look alive | S–M | 0.10.x |
| AP1 | **AI pack runtime** (`ai.js`) — priority behaviors, phrase conditions, events | The Kenshi test: creature + *follow* pack = a pet, no code | M | 0.10.x |
| VE3 | Animation tab — author clips, fps, order | Animations made in-editor | M | 0.10.x |
| AP2 | **AI Pack tab** + entity↔pack linked dropdowns | Brains authored and assigned in-editor | M | 0.10.x |
| VE4 | *Decision:* auto-build-on-save vs embedded play | Faster play loop | S / L | 0.10.x |
| AP3 | World clock, patrol routes, hunger economy | Routines: day/night, routes, foraging | S–M | 0.10.x |
| AH1 | Prototype-from-prompt wizard mode | Idea → brief in ~1 minute | S | 0.11.0 |
| AH2 | Import AI build… — validate, diff, open | Returned zips round-trip safely | M | 0.11.x |
| AH3 | `tools/verify_game.py` + digest rule in HANDOFF.md | The AI self-checks before returning | S | 0.11.x |
| R0 | **The name** — choose, reserve, and the one-sweep rename (identity, packaging, briefs, site, repo) | v1.0 ships under a name the owner actually owns | M | 0.12.x |
| R1 | Starters per genre family (clicker / platformer / top-down) | Every wizard genre starts from truth | M | 0.12.x |
| R2 | FORMAT v2, README rewrite, web site copy refresh | Docs match reality | S | 0.12.x |
| R3 | Release checklist run, desktop-download UNVERIFIED cleared, tag **v1.0.0** | The 1.0 promise list verified | S | 1.0.0 |

Interleaving rule: **RE before its VE, AP1 before AP2** (the editor consumes what the engine defines), and a phase ships only with its suite checks green — the same bar as E0…GFW7.

### Phase details — goal, scope, done when

**RE1 — the scene core (engine/js/scene.js, render.js).**
Scope: `Scene`/`Ent`, canvas layer behind the existing stage, `drawSprite` from `ASSETS`, `entities.yaml` (positions + sprite refs, the strict dialect), build validation of entity refs. The clicker starter must build identically (regression proof the modules are additive).
*Done when:* a new `starter-platformer/` project — a knight on a floor, walking with arrow keys via raw `keydown` — builds, plays, saves, reopens in GameForge, and the suite proves: the clicker's build is byte-identical before/after, and a broken entity ref fails the build naming it.*

**VE1 — the Level tab, read + drag.**
Scope: QGraphicsView rendering `levels.yaml` to scale with real tiles/sprites; drag rewrites `x`/`y` only; undoable; broken tile letters flagged red like broken refs.
*Done when:* dragging an entity in the Level tab moves it in the played game after Save all → Build → Play; the suite covers a drag → YAML round-trip.*

**RE2 — input, camera, collision, tiles.**
Scope: `input.js`, `camera.js` (follow + clamp), `collide.js` (`moveAndCollide` vs tilemap), `tiles.js`; the level `rows` vocabulary and spawn letters.
*Done when:* the starter-platformer is playable start-to-flag: run, jump, land on tiles, hit a wall, fall off, respawn; suite: a level with an unknown letter fails the build naming level, row, column.*

**VE2 — tile painting and entity placement.**
Scope: paint/erase tiles with the selected tile id (letter allocation automatic and stable), add entities from a palette of known ids, multi-row canvas sizes, same guardrails as VE1.
*Done when:* a whole new level is built entirely in GameForge, zero hand-edits, and plays as built — the owner's manual pass, honestly marked.*

**RE3 — sprite animation playback.**
Scope: `anim.js` reading the family/clip shape the Assets page already manages; `Ent`-level `play(clip)`; audio already in place.
*Done when:* the starter-platformer's player walks with a real clip; a clip naming a missing frame fails the build with the key named (bad art still can't ship silently).*

**AP1 — the AI pack runtime (engine/js/ai.js).**
Scope: the pack format of §4.6; the closed behavior vocabulary (move_toward · follow · flee · attack · wander · guard · eat · heal; events on_death/on_touch/on_spawn → drop · play_cue · spawn); phrase conditions; the ~8 Hz think tick wired into `Loop`; the entity `ai:` field + `stats` (`{ref}`-able); teams (`teams.yaml`) resolving players/allies/enemies; build validation of every behavior, condition, target and pack reference.
*Done when: **the Kenshi test passes** — a new creature created in GameForge's editor, given the `pet_follow` pack, follows the player in the built game with zero code written, and the starter's wolf hunts by pack. Suite: an unknown behavior or condition fails the build naming the pack and line; a pack pointing at a missing entity id fails naming it.*

**VE3 — the Animation tab.**
Scope: author clips (frame order, fps) on `sprites.yaml`; scrub preview; new-clip creation with ID rules.
*Done when:* an animation authored in the tab plays in the game after Build; the Assets-page previewer and the runtime play the same clip identically.*

**AP2 — the AI Pack tab.**
Scope: the behavior list with drag-to-reorder, per-behavior parameter forms, condition dropdowns, the used-by reverse lookup, the entity `ai:` linked dropdown, and build errors that jump to the pack and behavior they name.
*Done when: the pet is made entirely in GameForge — entity + sprite + pack, Build, Play — and the suite covers a reorder → YAML round-trip the same way it covers the Layout tab's line-drag.*

**VE4 — play turnaround (decision).**
Default (S): auto-build on Save all (opt-in per project) + Play opens the fresh build. Optional (L): embedded QtWebEngine panel — play inside the app; costs a ~100 MB+ exe and a harder PyInstaller build. *Decide when you get here; the default does not block anything.*

**AP3 — routines: the clock, the route, the pantry.**
Scope: a world clock (`day`/`night` conditions), patrol and guard routes as waypoints in `levels.yaml`, and the hunger meter `eat` builds on; schedule conditions.
*Done when: a guard patrols its route by day and heads home at night from YAML alone. Scope guard: this is the last vocabulary growth before 1.0.*

**AH1 — prototype-from-prompt.**
Scope: free-text box → deterministic keyword mapping onto the question bank → one review page (everything *(default)*-marked) → the normal generation. No AI calls; the same bank, desktop and web.
*Done when:* a one-paragraph idea reaches the handoff zip in about a minute; suite: the mapping is pure and total (every prompt yields answers; answers carry provenance).*

**AH2 — Import AI build….**
Scope: the Game-menu import (§6.3): engine-integrity check, `--check`, dialect/save-key/manifest checks, changes digest, then open. Tampered engine or failed build → red list, nothing opened.
*Done when:* the owner's Test-Game zip (a real AI-built project) imports green; a deliberately broken zip is refused with the file and reason named.*

**AH3 — the verifier.**
Scope: `tools/verify_game.py` — the acceptance-test list of `AI_CREATE_GAME.md` turned into checks an AI can run before returning; the digest becomes a HANDOFF rule; Import grades the digest against the actual diff.
*Done when:* an AI session that runs the verifier before returning passes Import cleanly on the first try — the fast prototype loop is closed.*

**R0 — the name (the rename, before the release).**
The world already has many GameForges — a major game publisher among them — and a store cannot register a taken name, so **v1.0 ships under a new one.** The decision can happen any day (the earlier the reservation, the safer); the mechanical sweep lands here, once, before the doc rewrite (R2) so nothing is renamed twice. Registering unlocks the Store option — publishing there (MSIX packaging of the .exe) is a separate post-1.0 decision the rename makes possible, not one this plan commits to.

- **Choosing**: short, pronounceable, and *actually free* — checked against the Microsoft Store name search, domain registration, GitHub, a web search, and a trademark search (USPTO/EUIPO); it must not collide with any existing engine, tool or publisher.
- **The sweep**: app identity (window title, About, menus, the profile path in the user folder — with a one-time migration of existing logs/settings), packaging (`GameForge.spec`, `build_exe.bat`, the `GameForge.exe` output name), the generated briefs (`AI_CREATE_GAME.md`, `HANDOFF.md`, `GAME_DESIGN.md`), the web texts and question bank (regenerated by the exporters — never hand-edited, so the no-drift suite checks stay green), `FORMAT.md`, README, and the repo itself (GitHub's rename redirects web and git traffic; the Pages URL changes and the redirect is verified live, honestly reported).
- **What the rename must not touch**: history — the changelog and the `version/` archives keep the old name as the record; old projects — nothing validates on the brand, so a v0.9 project must still open, build and play unchanged; and existing save keys (stamped per project, permanent).

*Done when: the name is reserved (Store + domain) and the repo renamed; the suite proves no stale "GameForge" string in any shipped artifact (the changelog and archives excepted); the site serves under the new URL with the old one redirecting, verified live; and a v0.9-era project still opens, builds and plays.*

**R1–R3 — starters, docs, release.**
Starters: clicker (exists), platformer (from RE1–RE3, hardened into the wizard), top-down (proves `moveAndCollide` in a second genre — and is what the roguelite/RPG genres build on). FORMAT v2 + README rewrite when the shape is final (not before — docs match reality, never predict it). R3 runs the release checklist, clears the desktop-download NOT VERIFIED marker, and tags **v1.0.0** against the promise list in §1.

### The 1.x horizon — live edit and packages (after 1.0, by design)

The destination (§1) is the Kenshi loop with Home Assistant's plumbing: **the game plays, you pause, you take your turn — open a monster, edit its profile, paint terrain, place a building — and the YAML follows.** These features were originally assigned to 1.x; the owner now brings them forward after AP3 and their required foundations. It is designed now (§4.7–4.8) so nothing in 1.0 blocks it.

| # | Phase | Ships | Size | Version target |
|---|-------|-------|------|----------------|
| LE1 | Freeze-frame inspector — pause, click, profile (read-only) + active behavior | The in-game debugger the engine never had | M | 1.1.0 |
| LE2 | Live edits as intents — apply-to-running + **Apply live edits…** | Freeze → edit → resume → YAML round-trip | M | 1.1.x |
| LE3 | **The frozen world** — paint tiles, place/move buildings and monsters in-game | Kenshi's in-game editor: build while paused | M | 1.2.0 |
| GP1 | Drop-in packages — builder merge, badges, Install package…, package-sized AI returns | Content as a gesture | M | 1.2.x |
| LE4 | Direct write — QWebChannel bridge (embedded) and `yamlw.js` (File System Access) | The Home Assistant test | L | 1.3.0 |

- *LE1 done when:* a misbehaving wolf can be paused, opened and diagnosed in-game — profile, stats, active behavior — with zero new formats.
- *LE2 done when:* freeze → change a gold drop → resume shows the new value live, and **Apply live edits…** lands it in the YAML through the editor's writer, undoable.
- *LE3 done when:* a tile painted and a building placed while paused land in `levels.yaml` after Apply — and state powers (heal, teleport, spawn-now) never persist anywhere.
- *GP1 done when:* a package dropped into a project appears in every editor surface, collides loudly, and an AI can return one instead of a whole game.
- *LE4 done when:* **the Home Assistant test passes** — freeze, change a wolf's gold drop, resume, and the YAML beside the game already says so, no steps between.

Revised ruling: GP1 is explicitly scheduled before v1.0.0, after the initial extension and package-validation foundations.

---

## 8. Risks — named, with the answer

| Risk | Answer |
|---|---|
| The renderer becomes a second job (particles, shaders, lighting…). | The module list in §4.2 is the **whole** engine at 1.0. Everything else is post-1.0 and needs its own plan. |
| QGraphicsView complexity in the editor. | Read-only first (VE1), exactly how the Layout tab grew; painting (VE2) only after dragging is boring. |
| exe size / packaging regressions. | VE4's embedded option is opt-in and last; the PyInstaller build is suite-checked either way, and size deltas are reported per phase. |
| v1 games left behind. | Additive modules only; the clicker's byte-identical build is a named regression check in RE1. |
| The AI writes around the new engine anyway. | The brief's rules tighten with each RE phase ("levels are YAML, not code"); Import (AH2) flags engine tampering; the digest makes drift visible. |
| Solo-owner bandwidth. | Every phase is shippable alone and lands behind the series bar (suite green, honest report). If 1.0 takes a year, every version on the way is still complete — the GFW way. |
| The behavior vocabulary grows forever (Kenshi took a decade). | The §4.6 list is closed at 1.0; a new behavior is an engine release with suite checks — a game may *need* one, and then it goes in `engine/`, never `game/`. |
| Live edit tempts the game to become the editor (two writers, two truths). | The game emits intents; the tab editor stays the editor of record — one writer, one truth. The only other writer (`yamlw.js`) is held byte-identical by the suite. |
| The rename breaks old links and old projects. | Repo renames redirect (verified live, honestly reported); nothing validates on the brand — an old project still opening, building and playing is R0's own done-when. |

## 9. What 1.0 deliberately is NOT

No 3D. No in-app AI generation (ruling 2). No web editor (ruling 1). No multiplayer. No simulation-grade AI — Kenshi-scale needs, jobs and faction politics are post-1.0 ideas, each needing its own plan. Live editing is now on the pre-1.0 roadmap (LE1–LE4), subject to its own acceptance tests. No Microsoft Store publishing at 1.0 — the rename (R0) unlocks the option; MSIX packaging is its own decision. No shader/particle systems. An extension API is now explicitly planned (EX1–EX8), with editor and runtime APIs separate. Each of those is a real project with real cost; none is needed to keep the promise list — and naming them now is what keeps the promise list true.

---

## 10. The 1.0 acceptance list (the promise, testable)

1. A new user builds a platformer **from New game… to a finished, playable level set without writing or editing code** — every change through GameForge's tabs, the loop always Save all → Build → Play.
2. A one-paragraph idea reaches a **playable AI prototype in one sitting**: prompt → brief → AI chat → returned zip → **Import AI build…** → Play — validated end to end.
3. A v0.9 clicker project **builds and plays unchanged** on the 1.0 engine.
4. The built game runs offline from `file://` on desktop and mobile; the build is deterministic; every engine promise in FORMAT.md has a suite check.
5. GameForge Web still exports the same project the desktop wizard writes — now on base-package v2.
6. **The Kenshi test:** a new creature created in the editor and given the *follow player* pack is a working pet in the built game — behavior configured, never coded.


---

## 11. Revised pre-1.0 program: extensions, packages and live editing

**Status:** PLANNED, not implemented. The original table's v0.10.x / v0.11.x / v0.12.x / 1.1.x / 1.2.x / 1.3.0 targets are historical and **not current deadlines**. Use the next available v0.x release numbers when phases actually ship; do not downgrade or overwrite existing tags. A phase can span patch/minor releases. A3 in informal conversation is interpreted as **AP3**, the existing phase identifier.

### 11.1 Architecture decision C: three package classes

1. **Editor add-ons (EX-EDITOR):** Installed into the PySide6 desktop application; can register tabs, inspectors, importers, commands, animation-authoring tools, and templates through a versioned host API. They must not directly mutate core files or bypass the editor's validated YAML writer. Their updates need not change GameForge Core if the host API remains compatible.
2. **Runtime modules (EX-RUNTIME):** Explicitly enabled per game project; contribute approved JavaScript behavior, render effects, or additional systems through stable runtime hooks. They are bundled into the deterministic single-file game at build time, not loaded from the network. The build pins exact module versions and hashes. No hand-editing engine/, build.py or index.html.
3. **Content packages (GP1):** Data and assets only: entities, AI packs, animations, tiles, sprites, levels and templates. They merge into the existing DATA tree using the strict YAML dialect. They cannot execute Python or JavaScript merely by being installed. Namespaced permanent IDs and collision errors name both sources.

**Boundary:** An editor add-on does not automatically become game code; a runtime module does not gain desktop-editor privileges. A package may declare a dependency on either type, but installation is explicit and version-checked. All three types have independent identifiers and versions; GameForge Core and its extension API have separate version numbers.

### 11.2 Extension contracts and safety

- **Manifest:** stable snake_case ID, display name, version, type, API compatibility range, dependencies, declared capabilities, checksums, author/source, license, and entry points where applicable. Reject unknown manifest versions, duplicates, unresolved dependencies, cycles, and incompatible versions with actionable errors.
- **Installer:** validate ZIP paths, file sizes, hashes, signatures if later supported, and content before extracting; reject path traversal, symlinks escaping destination, overwrite of protected files, and arbitrary install hooks. Install atomically, with rollback on failure. Disable and uninstall without removing user project data.
- **Trust:** Python editor plugins execute code with the application's privileges unless isolated in a separate process; a permission display is not a sandbox. Start with explicitly trusted/local plugins, disabled by default until approved. Runtime modules are executable JS and must be treated as code, not safe data. No remote auto-execution or silent updates.
- **Determinism:** sort packages and module registration deterministically; lock versions and hashes in project metadata; reject unresolved or ambiguous order; same inputs and pinned dependencies produce identical build bytes. Standard-library-only build.py remains mandatory. Browser/mobile offline file:// support is a release gate for runtime modules.
- **Compatibility:** use an extension API major/minor contract distinct from app version. Compatible add-on updates do not require rebuilding the GameForge executable; changes to the host API may require a core update. A module absent from a project must not alter its output; the legacy clicker byte-identity regression remains required.
- **YAML authority:** the desktop tab editor remains the editor of record. Plugins submit validated change intents, never their own alternate project format or writer. Existing strict dialect, live refs, permanent IDs and undo/redo stay intact.
- **Observability:** startup and build diagnostics identify add-on ID, version, source, phase and failure. A safe-mode launch disables third-party editor add-ons; a failed add-on must not prevent opening an otherwise valid project.

### 11.3 New EX series, after AP3

| Phase | Scope | Done when | Suggested sequence |
|---|---|---|---|
| **EX1** | Manifest specification, host API version, capability registry, package type separation, dependency and compatibility rules | Invalid or incompatible manifests fail with precise diagnostics; no extension code runs during validation | First after AP3 |
| **EX2** | Editor add-on discovery and trusted loader, safe mode, lifecycle and error isolation | A sample PySide6 add-on loads, disables and fails safely without editing core | After EX1 |
| **EX3** | Desktop Add-ons manager: install ZIP, enable/disable, uninstall, versions, diagnostics and rollback | Installation and failed-update rollback are suite-tested; user data survives uninstall | After EX2 |
| **GP1** | Original drop-in content packages, builder merge, source badges, Install package…, AI package-sized return/import | Package appears in editor and built game; collision names both sources; no full-project ZIP needed | After EX1/EX3 |
| **EX4** | Stable editor registration hooks for tabs, asset importers, inspectors, commands and validated YAML intents | A third-party tab edits a project through the core writer with undo and ref checks | After EX2 |
| **EX5** | **Animation Studio**, first independently versioned editor add-on: timeline, presets, preview, frame order and FPS | Add-on-authored clip plays via existing RE3 anim.js; updating add-on leaves core executable unchanged | After EX4 and RE3/VE3 |
| **EX6** | Game-runtime module interface: lifecycle/update/render hooks, dependency graph, deterministic bundling and feature flags | An optional effect module builds offline on desktop/mobile; absent module leaves legacy output identical | After EX1, RE foundations and GP1 |
| **EX7** | Independent add-on updates, local ZIP upgrade first, compatibility checks, migration/rollback | Upgrade an add-on without updating Core; incompatible upgrade is blocked and rollback works | After EX3–EX6 |
| **EX8** | Developer SDK: sample editor add-on, sample runtime module, content-package template, manifest/schema docs, conformance tests | Another developer can create, validate, install and ship all three package types from documented examples | After EX7 |

**Animation split:** `engine/js/anim.js` remains core playback and `sprites.yaml` remains canonical. Animation Studio provides advanced authoring only. New game-runtime animation effects require an EX6 module explicitly included in the project. An animation add-on update alone cannot silently alter already exported games.

### 11.4 Bring former post-v1 phases into the pre-1.0 queue

| Phase | Retained scope | Dependency and acceptance gate |
|---|---|---|
| **LE1** | Freeze-frame inspector: pause, select creature, read profile/stats/active behavior | RE/AP foundations; diagnose a misbehaving wolf without a new data format |
| **LE2** | Live change intents, apply-to-running, export `live_edits.yaml`, desktop **Apply live edits…** | LE1 and core YAML writer; gold-drop change takes effect and is undoably persisted via GameForge |
| **LE3** | Paint tiles and place/move buildings and monsters while paused; distinguish ephemeral heal/teleport/spawn-now | LE2 and VE2; persistent changes reach `levels.yaml`, ephemeral changes never persist |
| **LE4** | Optional QWebChannel direct-write bridge and browser File System Access / `yamlw.js` path | LE2/LE3; guard behind feature/platform support; byte-equivalent dialect tests and explicit browser-gated verification. If unsupported, export/apply remains the fallback |

The **three surfaces remain one YAML truth**: GameForge tabs, external AI authoring, and the paused in-game inspector. Live game edits are change intents; GameForge remains editor of record. No independent game-side schema or unrestricted file writes.

### 11.5 Retain the remaining original phases without forcing v1.0

- **AH1–AH3:** Keep prototype-from-prompt, validated Import AI build…, and `tools/verify_game.py` plus digest requirements. Expand AH2 to accept content-package ZIPs and separately identify executable extensions, which require explicit trust and compatibility checks.
- **R1:** Keep genre starters (clicker/platformer/top-down) and their reference-game tests. Ship when ready in v0.x.
- **R2:** Keep FORMAT v2, README, and web copy aligned with actual capabilities; document the extension manifests and trust model after EX interfaces stabilize. Do not make the final branding rewrite until R0 is chosen.
- **R0 DEFERRED:** No automatic name reservation, app/repo rename or branding sweep. Preserve the original R0 checklist for the eventual decision; old projects, save keys and historical archives must survive it.
- **R3 DEFERRED:** No automatic `v1.0.0` tag. Continue v0.x versions until the owner explicitly approves a major-release gate. Original acceptance tests remain useful, now supplemented by extension and live-edit tests.

### 11.6 Suggested version bands (flexible, not reserved tags)

| Band | Intended focus |
|---|---|
| Current v0.x | Finish AP2, VE4 as needed, then AP3 |
| Next available v0.x minor | EX1–EX3: extension contract, loader, manager |
| Following v0.x minors | GP1, EX4–EX6: packages, editor tools, Animation Studio, runtime modules |
| Later v0.x minors | EX7–EX8, LE1–LE4, remaining AH/R1/R2 phases |
| v1.0.0 | **Unscheduled; owner decision only** |

### 11.7 Cross-series release checklist

Every phase must report PASS / FAIL / NOT VERIFIED, including gated browser checks. Required regression coverage:

1. Existing v0.9 clicker opens, builds and plays unchanged; unused optional modules do not change its bytes.
2. `python build.py` stays standard-library-only and deterministic with a pinned module lock; built games run offline under `file://` on desktop and mobile.
3. YAML remains strict, data-only and canonical; IDs are permanent, refs validate, and bad package IDs/paths/dependencies fail with named sources.
4. Core files are immutable to game content, external AI and extensions; only supported hooks/validated intents can change behavior or data.
5. Desktop/web wizard project exports remain equivalent for the same supported base package; no web editor or in-app AI is introduced.
6. An editor add-on installs, enables, disables, updates and rolls back independently of GameForge Core; safe mode opens projects when an add-on fails.
7. A runtime module is opt-in, pinned, deterministic and bundled offline; compatibility failures block builds rather than silently degrade.
8. Content packages install without executable privileges, merge correctly, and report collisions and missing assets.
9. Animation Studio authors a clip the unchanged core animation runtime plays; its own version can advance independently.
10. LE1–LE4 preserve the distinction between persistent YAML edits and ephemeral runtime state, with browser/bridge features marked NOT VERIFIED until actually tested.

**Scope control:** Do not begin EX implementation before AP3's existing acceptance criteria pass. Do not claim completion based only on a passing unit test when a manual desktop, browser, mobile, or packaging check is still outstanding. Keep the original phase descriptions above as historical design detail; this section is authoritative for revised timing and scope.
