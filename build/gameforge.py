"""GameForge: edit a folder of YAML game data. One file = one tab, one top-level key = one entity.

0.5: the no-code loop — edit, Build (Ctrl+B), Play. Round-trips the strict
YAML dialects (single-quoted text, indented lists, bare {dotted.refs}).
0.6: Browse pickers in Project (folder for the build, file for the game).
0.7: Redo, copy/paste for entities and fields, new files and Save As copies.
0.9: the Assets page (Dev-RPT0.2) — the game's art & sound manifest as a
     browsable tree (families / party models / statics / audio), per-key
     Replace file… and Add new key…, a sprite preview, and a build-error
     jump that lands on the key the build complained about. Swaps copy the
     picked file into assets_src/ under the key's own path — the key never
     changes, so no game code or catalog edit is needed.
0.9.1 (S0 stabilization): an error log (GameForge/logs in the user folder,
     last 5 files at 1 MB each) and a Debug window (F12) showing it live with
     level filters; unhandled exceptions, thread errors, Qt warnings and
     build failures are captured, and errors also show a short plain message
     in the app. Approved S0 bug fixes land with regression tests
     (tests/ — py -m pytest -x): the Assets page shape-guards its manifests,
     a build that fails to start no longer kills the Build button, load()
     and the Project button survive missing folders, Replace/Add survive
     filesystem errors (and refuse a same-file swap or a colliding new
     frame), shortcuts no longer discard uncommitted edits, a failed save
     never leaves a stray .tmp, the remembered folder is stored absolute,
     and a damaged profile says so. Bare {dotted.ref} shapes the editor does
     not mark are detected and warned about — nothing about them changes.
0.9.2 (pre-push hardening): Restore now flushes a typed-but-uncommitted edit
     first — the last destructive shortcut missing the D2 rule — so the
     discard guard can actually warn before a backup overwrites it; and
     requirements.txt pins the tested dependency versions (PySide6,
     ruamel.yaml, pytest, PyInstaller) that build_exe.bat installs from.
0.9.3 (E0, plan v2): the source is split into modules — no features added,
     none changed. gameforge.py stays the entry point (`py gameforge.py
     sample`) and the import surface every test and tool sees; the
     implementation lives in gameforge_core (the YAML dialect, Doc,
     Profile, the user-folder paths), gameforge_log (the error log, the
     hooks, the Debug window), gameforge_assets (the Assets page),
     gameforge_editor (the YAML tabs), gameforge_build (Project / Build /
     Play) and gameforge_window (the Main window that assembles them).
0.9.4 (repo repair): the folder reorganization is made to work — the
     source lives in build/ (`py build\\gameforge.py docs\\sample`), the
     test suite bootstraps from there, build_exe.bat builds from its new
     home with the outputs where the tree map has always put them, and
     every doc follows the new layout. No editor feature changed; saves,
     profiles and backups are untouched.
0.9.5 (C0, plan v3): the close-out of plan v2 — the README's game-repo
     snapshot path is corrected (tools/GameForge/), the E2 section
     classification is updated with the owner's ruling and stands as the
     approved record (08.3 relabels Mixed; the five borderline labels are
     accepted), and the tree map follows the repo's new docs files. No
     editor code changed.
0.9.6 (plan v3, the new-project / AI-flow slice, pulled forward at the
     owner's direction): the New game wizard and the AI Game Maker. The
     wizard interviews the owner (staged, genre-conditional, every question
     defaulted — about two minutes), then creates the plan-v3 project
     layout (settings/, game/, engine/ reserved, assets_src/) and writes
     two generated documents: GAME_DESIGN.md (the interview record — the
     reference for every future update session) and AI_CREATE_GAME.md (the
     exported brief: the design, the mandatory GameForge compatibility
     rules, the universal quality standards, the project structure and the
     acceptance tests — handed to any AI coding assistant to build the
     game). The question bank in gameforge_newgame.py is the single source
     of truth both documents are generated from.
0.9.7 (G2, plan v3): the engine and the starter. engine/ carries the
     shared runtime every game builds on - the builder (build.py, copied
     to each project's root), FORMAT.md (the project-format spec), js/
     (core, icons, audio, save, loop) and css/base.css - copied out of
     Rogue Tyrants' proven code, game vocabulary left behind. starter/ is
     a working clicker (a crystal, clicks, crits, five upgrades, autosave)
     that every New game… project now ships as: the wizard assembles
     engine/ + starter/ into the project, stamps a per-game save key, and
     the project Builds and Plays out of the box - the AI (or the owner)
     then turns the starter into the designed game. Standard library
     only: a game project needs nothing installed.
0.9.8 (the AI handoff): every new project carries HANDOFF.md — the upload
     prompt and working contract for an AI coding assistant, folded in
     from the owner's verified Test Game run — and one click packages the
     project as the AI handoff zip (Export AI handoff zip… after creation,
     AI handoff… on the toolbar for any project, including one an AI built
     and the owner tested). The handoff's delivery-back contract: the AI
     returns the finished game as a zip with the fresh build and an honest
     report. build_exe.bat now bundles engine/ + starter/ into the .exe
     (PyInstaller --add-data), so New game… works from the packaged app.
0.9.9 (the menu bar): the window gets a real menu bar — File / Edit /
     Assets / Game / View / Help — and the toolbar slims down to the
     high-frequency loop (New game · open/save · undo/redo · entity add,
     duplicate, delete · Build/Play · AI handoff). Every action is one
     shared QAction (owned by the window, added to its menu and the
     toolbar), so the two can never drift apart and no shortcut changed.
     New: View -> Build output reopens a closed output panel (it used to
     be one-way), and Help -> About GameForge shows the version and the
     repo. No editor behavior, data format, profile or backup changed.
0.9.10 (G1, plan v3): the decouple - the editor reads the GameForge
     project format. Profile.detect() takes project.yaml (beside the
     settings folder) as the authoritative project source, the build.py
     heuristic remaining the fallback for Rogue Tyrants; the Assets page
     opens for any project declaring the manifests (graphics.yaml
     sprites: and/or audio.yaml audio: - sprites.yaml optional, grouping
     only), audio grouping by the channels the cues declare; each
     manifest stands alone, a misshapen one named on the status bar. The
     recurring cache commits are stopped at the root by .gitignore.
0.9.11 (G5, plan v3): the editor tools. Linked drop-downs: a field's
     choices learn the entry ids of the files it references (a field
     links to a file when any of its values is one of that file's ids),
     so picking from the list can never name a missing id. Broken-link
     flagging: every {a.b.c} ref is resolved against the folder on load
     and the moment it is typed - a broken one is red in the tree,
     counted on the status bar and logged, before any build. The
     animation previewer: picking a sprite family on the Assets page
     plays its preferred clip at the clip's own fps, right in the panel.
     The Layout tab: a to-scale stage view of layout.yaml (zones as
     horizontal bands, _x/_y anchors as lines, bracket lists as one line
     per element) with drag-to-move - the drop writes the number back
     through the editor's own undo/dirty/dialect path, so Save all ->
     Build -> Play shows the move in game.
0.9.12 (GFW1, the GameForge Web series): the questionnaire mirror - the
     New Game wizard's question bank ships as
     shared/new_game_questions.json, generated by
     tools/export_questionnaire.py (the Python bank stays the authority;
     the suite fails if the committed JSON and a fresh export ever
     differ), so the upcoming website renders the identical interview.
     Builder-output fixtures (tests/fixtures/gfw1/) pin the exact
     GAME_DESIGN.md / AI_CREATE_GAME.md / HANDOFF.md / project.yaml a
     canned interview produces - the parity set the web export will be
     held to. Hardening from the GFW0 audit: a pasted multi-line game
     name can no longer reach project.yaml or a save key (clean_name
     strips line breaks and control characters first; every normal name
     is unchanged).
0.9.13 (GFW3, the GameForge Web series): the base-project package -
     tools/make_web_base.py assembles the exact file set the New Game
     wizard copies (the engine without its builder, build.py at the
     root, the starter game and settings, the two READMEs, the empty
     asset folders) into web/assets/base-project.v1.zip - a
     deterministic, manifest-described (SHA-256, versions, date)
     package the upcoming website distributes instead of ever
     regenerating the engine. The suite proves it on every run: the
     committed package regenerates byte-for-byte, its contents equal
     create_project's copies, and the simulated web flow (unpack,
     substitute the per-game save key, add the parameterized files)
     passes the real builder's --check, builds a deterministic
     index.html, and matches the wizard's project file for file.
0.9.14 (GFW2+GFW4, the GameForge Web series): the website - a static
     site under web/ (no framework, no build step) that runs the same
     interview as the desktop wizard and exports the same project zip
     entirely in the browser. The builders are ported to JavaScript
     (web/js/builders.js) and held byte-identical to the Python ones by
     the suite; the site's data files (the question bank, the static
     texts, the icon set) are generated by tools/export_web_assets.py;
     the export zips the GFW3 base package + the per-game save key +
     the parameterized documents with the vendored JSZip 3.10.1 - no
     server, no account, nothing uploaded. Browser end-to-end tests
     (playwright-gated, skip with a reason) prove the page's export
     equals create_project's files byte for byte.
0.9.15 (GFW6): the browser matrix, automated as far as the machine
     allows - the end-to-end web checks now run once per installed
     playwright engine (Chromium AND Firefox here: the export parity,
     the interview semantics, the persistence and the layout at
     desktop + phone widths, on both). Edge, Android Chrome and iPhone
     Safari remain the owner's manual pass, honestly marked NOT
     VERIFIED until run.
0.9.16 (GFW7): the deployment. GitHub's branch deployment only offers
     / (root) or /docs, so the site deploys through a GitHub Actions
     workflow (.github/workflows/deploy-web.yml) that serves exactly
     web/ as the site root at kn-weather.github.io/GameForge/ -
     owner-controlled (a push under web/ or a manual run), least-
     privilege permissions, actions pinned to major versions. The
     public flow was verified live end to end at the interim /web/
     address: the served page's export equals create_project's files
     byte for byte (all 22), the base package SHA-256 verifies over
     HTTPS, a real download produces the correct project zip, no page
     errors.
0.9.17 (GFW5+GFW6, the close-out): the owner's passes - the Windows
     release checklist (launch, open, create, build + play, the handoff
     zip) and the owner browser pass (Edge, Android Chrome, iPhone
     Safari), both reported every step passed on 2027-01-02. The
     compatibility matrix is five for five. The site's desktop-download
     section flips to verified: the record names the checklist and the
     date, and the download pins the verified release tag
     (releases/tag/v0.9.16, never releases/latest). No editor code
     changed - the 0.9.16 exe remains the latest Windows build.
0.10.0 (RE1, plan v4): the engine's v2 world layer begins - opt-in
     through project.yaml's `format: 2`. engine/js/scene.js (Ent, Scene:
     insertion-order update, stable z-order draw, dead sweep) and
     engine/js/render.js (Render: the 1280x720 virtual stage mapped
     DPR-safe onto the game's canvas, cls/rect/drawSprite from ASSETS)
     ride only with format 2 - a v1 game builds BYTE-IDENTICAL (a
     standing suite proof). settings/entities.yaml is the placed-things
     sheet, build-validated (x/y bare numbers, sprite a declared
     graphics key - a bad row fails naming the entity and value), and
     starter-platformer/ is the reference project: a knight that walks
     on a floor with the arrow keys, saves and reloads, reopens in the
     editor with its Assets page. The web base package grows to 21
     entries (scene.js + render.js) - the clicker it ships is unchanged
     bytes. The .exe was rebuilt by the owner at 0.9.17 source but
     remains unverified as a fresh build - the verified Windows release
     is still v0.9.16's exe.
0.10.1 (RE2, plan v4): the world layer plays. Four new format-2 modules:
     input.js (polled actions - Input.left, Input.pressed('jump'),
     Input.set for touch; press edges recorded BY THE EVENT so a
     sub-frame tap still counts), camera.js (follow + deadzone + bounds
     clamp + shake; Render.setCamera offsets world draws, never the DOM
     HUD), collide.js (axis-separated moveAndCollide vs the tilemap:
     onGround, wall stops, hit flags) and tiles.js (levels.yaml +
     tiles.yaml -> the runtime level: grid, P spawn, solid lookups,
     camera-aware draw). levels.yaml rows are map letters - tiles.yaml
     claims the letters (sprite refs into the graphics manifest, solid,
     unique A-Z; '.' and 'P' reserved) - and the build validates every
     letter: an unknown one fails naming LEVEL, ROW and COLUMN (the
     plan's RE2 proof). The starter-platformer becomes a playable
     platformer: run, jump, land on tiles, stop at a wall, jump it,
     fall into a pit and respawn at P, reach the flag and win - proven
     per browser engine in the suite, plus a node-gated math-core class
     (aabb, moveAndCollide, Tiles.load, Camera clamp/shake). The owner's
     0.10.0 tuning rides along (knight size 64, 'Jack', the Mr Bedfort
     fonts); balance.floor.y retired (the tilemap owns the ground now).
     The platformer's placeholder art consolidates into one generator
     (tools/make_platformer_art.py - knight + grass + stone + flag,
     replacing make_knight_png.py) and the web package regenerates at
     25 entries with __pycache__ excluded from the packer (an import
     had leaked a .pyc into it). v1 games still build byte-identical -
     the suite proves it against the whole six-module set now.
0.10.2 (RE3, plan v4): sprite animation playback - engine/js/anim.js,
     format: 2 only. Clips read EXACTLY the family/clip shape the Assets
     page manages (settings/sprites.yaml: the families/models/statics
     catalog, all three groups, empty allowed - the Assets page's own
     rule, now the build's too; a family's sub-maps are its clips;
     first/frames/fps; keys computed family_clip_N, the flick
     exception bare family_N). The build validates every computed key
     against the graphics manifest - a clip naming a missing frame
     fails with the KEY named. At runtime Anim(family) plays clips
     (frame 0 shows at play, advance at fps, loop), ent.play(clip) is
     the Ent-level hook, and the starter's knight walks with a real
     clip: idle (1 frame), walk (2 frames at 8 fps - the stride pose's
     spread legs land on the canvas, proven per browser engine). The
     knight art becomes a family (knight_idle_1/walk_1/walk_2 - the
     bare knight.png key retires; the generator grows the stride pose).
     v1 games still build byte-identical (the exclusion check is
     declaration-position now - 'Anim' inside requestAnimationFrame is
     not a declaration).
0.10.3 (AP1, plan v4): the AI pack runtime - behavior as data, the
     Kenshi FCS idea. engine/js/ai.js (format: 2 only): the closed
     vocabulary (move_toward, follow, flee, attack, wander, guard,
     eat, heal), phrase conditions (health_below/health_above/
     hunger_above N, target_within N, every Ns), events on_death/
     on_touch/on_spawn with effects drop gold N / play_cue / spawn,
     the 8 Hz think tick (priority order - first phrase whose
     condition passes steers; an interrupt is a row above), teams
     (teams.yaml: allies/enemies lists), and entity rows with ai:/
     team:/stats fields. Behaviors are PHRASES - single-quoted flow
     lists (the dialect has no flow maps; the plan's 'conditions are
     phrases' made literal) - and the build validates every one:
     unknown behavior/condition/team/cue/entity fails naming the pack
     and the phrase. THE KENSHI TEST passes: a new creature created in
     the editor (an entities.yaml row + pet_follow) follows the player
     with zero code - proven per browser engine; the starter's pet
     slime follows, the wild slime stalks (target_within 20) and
     hunts, its touch damages the knight, the knight's death respawns
     him, and its on_death drop lands in the game's gold (AI.onDrop -
     presentation is a game concern). Driven creatures walk with
     gravity + moveAndCollide, play their derived family's clips, and
     respawn at their sheet spawn if they fall. The slime placeholder
     art joins the generator (one body, two brains - the Kenshi idea
     in miniature). v1 games still build byte-identical.
0.10.4 (VE1, plan v4): the Level tab - the editor starts consuming the
     world layer. build/gameforge_level.py: levels.yaml renders to
     scale (the Layout tab's proven QWidget+QPainter drag pattern, not
     QGraphicsView - the plan's own risk-table answer: 'exactly how the
     Layout tab grew'), tiles from tiles.yaml through the graphics
     manifest, the entities.yaml rows drawn at their sheet positions,
     and dragging an entity rewrites its x/y - grid-snapped, through
     remember() (undo, dirty, the dialect) - so Save all -> Build ->
     Play shows the move in game (the plan's done-when, a standing
     check: drag -> yaml -> build -> the game's DATA carries the new
     position). Guardrails: unknown tile letters flag red before any
     build (status + log, the broken-link spirit), missing art draws a
     named placeholder, IDs never change, only entities.yaml is ever
     written, multiple levels pick from a combo, and every guard site
     the Layout tab occupies gained the Level tab (the entity tools,
     undo/redo, the tab chrome). The tab appears for any folder whose
     levels.yaml parses with a drawable level - the starter-platformer
     is the reference. Editor-only: no engine, starter or build change
     (the web package is byte-identical but for the manifest's version
     step).
0.10.5 (VE2, plan v4): tile painting + entity placement - whole levels
     built without code. The Level tab gains the palette: Select (VE1's
     drag), Erase, one Paint button per tiles.yaml tile (the letter is
     the tile's own claim - stable by construction), one Place button
     per entities.yaml id (a click writes its grid-snapped x/y through
     the VE1 path), and New level... (a well-formed 40x14 empty entry
     in the dialect's exact shape: a single-quoted name, a FLOW-style
     list of single-quoted rows). Paint strokes are ONE undoable write:
     press-move-release commits through remember(), so one Ctrl+Z
     reverts the whole stroke - and since the tab now writes two docs
     (levels for strokes, entities for drags), undo follows the
     last-touched one. Painting previews live, may cross rows, replaces
     any letter (P included - a level may have no spawn; the game falls
     back to the entity sheet, data rules), and repairs ragged rows to
     the canvas's width. The done-when's machine half is a standing
     check: paint into the live level -> Save all -> build -> the
     game's DATA carries the painted world. The owner's half - a whole
     new level built entirely in GameForge, zero hand-edits, played -
     is the manual pass. Editor-only: no engine or starter change.
0.10.6 (VE3, plan v4): the Animation tab - clips authored on
     sprites.yaml, with a preview that plays what the game will. One
     catalog, three consumers (anim.js's own words): the Assets page
     previews a clip, the Animation tab authors it, the runtime plays
     it - the same family/clip shape everywhere, the frame keys
     computed the one way (frame_keys, the Assets page's own helper).
     The tab (build/gameforge_anim.py, beside the Level tab): a
     family/clip picker (the preferred clip - idle, else walk, else
     attack, else the first - autoplays, the Assets previewer's own
     rule), a preview playing the clip at its declared fps under the
     Assets page's own 20 ms cap with a scrub slider that pauses and
     steps frame by frame, first/frames/fps spinners where ONE change
     is ONE undoable write (bare whole numbers by construction; first
     written only away from its default - the dialect omits first: 1),
     New clip... (a fresh fps-4/frames-1 block in the strict dialect,
     id rules enforced: snake_case, unique, never an existing block
     key - a clip named 'name' would overwrite the family's
     display-name scalar), and a confirmed Delete clip (Ctrl+Z
     restores). A refill keeps the user's selection - a write must
     never bounce the pickers back to the preferred clip (the edit
     would land on the wrong one; the suite caught it). A clip whose
     computed keys are missing from the graphics manifest flags red,
     naming the key - the RE3 rule restated: authoring may outpace
     art, the build is the gate. Only sprites.yaml is ever written.
     Done-when: an animation authored in the tab plays in the game
     after Build (browser-gated, both engines); the Assets-page
     previewer and the runtime play the same clip identically (shared
     keys, shared cap). Editor-only: no engine, starter or build
     change (the web package is byte-identical but for the manifest's
     version step).
0.10.7 (AP2 + the VE2 bug's fix, plan v4): the Packs tab - a
     creature's brain authored as behavior phrases, in priority
     order - plus the fix for the owner's VE2 report ("New level...
     -> paint -> place -> build -> play still showed the sample
     level"). THE BUG had three roots, each fixed: (1) the starter's
     game hardcoded first_steps, so a new level never played even
     from a green build - the game now loads the file's FIRST level
     and the Level tab writes that order (Make start level: a
     levels.yaml reorder, ONE undoable write, the header comment
     preserved); (2) the owner's testing commit left an uppercase
     Test_copy key, the build REFUSED the whole file - so index.html
     was never rebuilt and Play kept the old sample. The build is
     the gate (it held), but the editor now catches the class: a
     format-2 project's insert() gates snake_case ids, and the
     Level tab flags a bad key before any build. The owner's painted
     level is kept as test_copy; their entity drags (a flag in the
     sky, a floating wolf - the reference game's reach-the-flag
     loop broken) are restored to the reference layout; their walk
     fps tweaks (10/12) are kept. (3) Play opened a stale build
     silently - it now warns when a settings file is newer than the
     game file. THE TAB (build/gameforge_packs.py, after
     Animation): the drag-to-reorder behavior list (list order IS
     the priority; a press-drag-release is ONE undoable write), the
     parameter form (behavior - the closed 8; teams - checkable,
     the teams.yaml ids; distance/radius/pause/amount; the
     condition dropdown - the closed 5 - with its number; a live
     preview, then Write phrase as ONE undoable write; an invalid
     draft is refused with the rule named - an undeclared team is
     unreachable by construction), New behavior... (a valid default
     at the list's end) / Delete behavior (refused on the last row
     - the build requires one), New pack... (the id rules:
     snake_case, unique, permanent), the used-by reverse lookup,
     the events displayed read-only, and build errors that jump to
     the pack AND the behavior they name. The entity ai: linked
     drop-down is G5's own machinery (verified). Only ai_packs.yaml
     is ever written. Done-when: the pet made entirely in
     GameForge - entity + sprite + pack, Build, Play - browser-
     gated on both engines; the reorder -> YAML round-trip is
     covered the way the Layout tab's line-drag is. Census: 296
     core + 5 real-data.
0.10.8 (VE4, the L option, plan v4): the play turnaround - the game
     plays INSIDE the app. The owner took the heavyweight option
     deliberately: an embedded QtWebEngine panel (build/
     gameforge_play.py, the tab after Packs, appearing when
     QtWebEngine is installed and a play file is set) loads the built
     game file; Play (Ctrl+P) switches to it, the view takes the
     keyboard, Reload re-loads, Open outside keeps the pre-VE4
     behavior one click away. The panel's browser profile is named
     and persistent with its storage under GameForge's own user
     folder - game saves survive restarts, uninstall is one folder.
     Without QtWebEngine the tab never appears and Play opens
     externally (the app works everywhere). Auto-build on Save all
     (the plan's S baseline, folded in): a per-project opt-in
     (the Project dialog's checkbox, stored in the profile file
     outside the game folder) - Save all spawns the build
     immediately (a busy build is a status note, never a dialog),
     so edit -> Save all -> Play shows the fresh build, one
     keystroke cycle. The stale-build warning still fires before
     anything loads. Honesty split: headless, the panel LOADS,
     BOOTS the game (STARTER, the knight, DATA answer JavaScript)
     and shows the fresh build after the auto-build - machine-
     proven; the ANIMATION is NOT VERIFIED headless (engine Loop
     is rAF-driven; Chromium suspends rAF for unexposed pages - a
     visible desktop window runs at full rate; the owner's pass).
     The exe gains QtWebEngine's Chromium (~100 MB+ - the plan's
     named, measured decision): GameForge.spec names the modules;
     the exe build itself is NOT VERIFIED (the verified Windows
     release remains v0.9.16's exe). The owner's VE2 retried pass
     made test_copy the start level (the done-when, verified) and
     dragged the flag into the sky again - the repo's reference
     game keeps its reach-the-flag loop (the flag restored to the
     ground), and the suite's fixtures now pin BOTH the start
     level and the entity positions in their throwaway copies: no
     test depends on where the owner last dragged something.
     Census: 306 core + 5 real-data.
"""

import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication, QMessageBox

from gameforge_core import (APP_VERSION, BACKUPS, CONFIG, HOME, LOGS, PROFILES,
                            REF_RX, MARK_RX, LOOSE_REF_RX, yaml,
                            ref_note_lines, mark_refs, unmark_refs, display,
                            dump, convert, blank, used, label_of, is_group,
                            lookup, Doc, Profile)
from gameforge_log import Log, LOG, install_error_hooks, DebugWindow
from gameforge_editor import Combo
from gameforge_assets import (ASSET_KEY_RX, PNG_SIG, audio_fmt, clip_map,
                              family_of, frame_keys, new_row, png_wh)
from gameforge_window import Main
from gameforge_newgame import (QUESTIONS, STAGES, GENRE_STAGES, NewGameWizard,
                               build_design_md, build_prompt_md, create_project,
                               build_handoff_md, build_handoff_zip)

__all__ = ["APP_VERSION", "HOME", "BACKUPS", "CONFIG", "PROFILES", "LOGS",
           "Log", "LOG", "install_error_hooks", "REF_RX", "MARK_RX",
           "LOOSE_REF_RX", "ref_note_lines", "mark_refs", "unmark_refs",
           "display", "dump", "convert", "blank", "used", "label_of",
           "PNG_SIG", "ASSET_KEY_RX", "png_wh", "audio_fmt", "family_of",
           "clip_map", "frame_keys", "new_row", "Combo", "is_group", "lookup",
           "Doc", "Profile", "Main", "DebugWindow", "yaml",
           "QUESTIONS", "STAGES", "GENRE_STAGES", "NewGameWizard",
           "build_design_md", "build_prompt_md", "create_project",
           "build_handoff_md", "build_handoff_zip"]


def main():
    """Start GameForge: open the window, install the error hooks, take the
    optional CLI folder (or the remembered last one), then run the loop."""
    app = QApplication(sys.argv); win = Main(); win.show()
    install_error_hooks(win)          # 0.9.1: unhandled errors, thread errors and Qt warnings are captured
    start = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if start is not None and not start.is_dir():   # 0.9.1 (C3): a bad CLI path is a message, not a crash
        QMessageBox.warning(win, "GameForge", f"{sys.argv[1]} is not a folder — opening without one.")
        LOG.warning("open", file=str(start), detail="startup folder missing; opened with none")
        start = None
    if start is None and CONFIG.is_file():
        try:
            last = Path(CONFIG.read_text(encoding="utf-8").strip())
            if last.is_dir(): start = last
        except OSError:
            pass
    if start: win.load(start)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
