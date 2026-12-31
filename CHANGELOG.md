# GameForge changelog

Version numbers were assigned when this log was written. All versions date from December 2026.

## 0.9.6
- Added: **the New game wizard and the AI Game Maker** (plan v3's new-project / AI-flow slice, pulled forward at the owner's direction) — a staged, genre-conditional interview in the editor (every question carries a sensible default; the genre you pick decides which extra questions appear; the last page previews the exact brief). Creating the game writes the plan-v3 project layout (`project.yaml`, `GAME_DESIGN.md`, `AI_CREATE_GAME.md`, `settings/`, `game/`, `assets_src/sprites/` + `audio/`, and `engine/` reserved for the G2 shared engine) into the folder you pick, refusing to overwrite an existing one. New module: `build/gameforge_newgame.py`; the toolbar gains **New game…**; after creation a modeless dialog offers **Copy AI brief to clipboard** and **Open folder**.
- Added: **AI_CREATE_GAME.md — the exported brief** (generated per game): the design, the mandatory GameForge compatibility rules (the strict YAML dialect — single-quoted text, bare numbers, `{a.b.c}` live refs, named entries; stable IDs; data over code; no executable code in YAML; a validating `build.py --check`), the universal quality standards (HTML web app playable on mobile and desktop, game-icons.net icons — never emoji, single self-contained `index.html` build, offline after load, honest NOT VERIFIED reporting, tests never weakened), the project structure with what goes where, and the acceptance tests the AI must mark Executed or NOT VERIFIED. The interview happens once, in GameForge — the AI receives a complete brief instead of re-asking.
- Added: **GAME_DESIGN.md — the interview record** (generated per game): every question with its answer — answers accepted from the wizard's default marked *(default)* — plus the fixed standards. The reference every future update session reads first, so the design survives across AI sessions and tools.
- Design: the question bank in `gameforge_newgame.py` is the single source of truth — both documents are generated from it (8 discovery, 14 gameplay, up to 4 genre-conditional, 5 technical; the core loop is the one required answer). Copilot's 29-question interview design was the starting point; the bank trims it to what changes the build, defaults everything else, and folds the owner's standing quality rules (Project Instructions) into the fixed standards so every generated game ships to the same bar.
- Docs: README gains the New game section; the repo tree map gains the module and its test file. `version.txt` and `APP_VERSION` step to 0.9.6.
- Testing: 16 new checks (`tests/test_newgame.py` — the bank's integrity, both document builders, the project layout + dialect-quoted `project.yaml` + refusal of an existing folder, the wizard's collect/genre-rebuild/required-field gating, the cancelled and full flows, the copy-brief/open-folder dialog) — the full suite runs green headless on Linux (Debian 13, Python 3.12.16, PySide6 6.12.1, ruamel.yaml 0.19.1, pytest 9.0.2): **63 core + 5 real-data** (68 with a Rogue Tyrants `settings/` copy via `GF_RT_SETTINGS`; 63 pass and the 5 skip without one — the plan v3 gate). The `.exe` build and the Windows manual check remain NOT VERIFIED (the owner's machine).

## 0.9.5
- Phase C0 (plan v3 — the close-out of plan v2). No editor feature changed; no editor behavior, data format, profile or backup touched. The two plan-v2 threads close here: the outstanding README fix and the E2 ruling.
- Fixed: the README's two-repo paragraph still pointed the game repo's shipped snapshot at `tools/Docs/GameForge/` — the one path the 0.9.4 repair missed (AI_CODER.md was fixed; the README wasn't). It now reads `tools/GameForge/` (the loose tree) + its `GameForge.zip`, matching the game's DEV-PT0.3 layout.
- Recorded: **the E2 section classification is approved** — the owner's ruling (plan v3, 2026-12-31) is applied to `docs/GameForge_E2_Section_Classification.docx`, which now stands as the approved record: [SEC-08.3] draft-modal relabels **Game → Mixed** (the pick-1-of-3 cards and reroll are reusable; the titles, tier names, boon effects and merchant jump are Rogue Tyrants' own), and the five flagged borderline labels ([SEC-04.3] engine, [SEC-09.3] mixed, [SEC-09.1] mixed, [SEC-02.2] mixed, [SEC-16] mixed) are all **accepted as labeled**, with [SEC-16] ruled the first file to copy in the engine work. Final counts: 5 engine · 14 game · 24 mixed. The ruling also sets plan v3's course: Rogue Tyrants stays as it is (revisit after 1.0), the G2 starter is a clicker, and 1.0 is a small mining clicker.
- Removed (carried from 0.9.4, unapplied on the push): the stray `build/pytest.ini` — the 0.9.4 DELETE.txt asked for its deletion (pytest reads the root `pytest.ini`; the copy inside `build/` is an unmapped leftover). Listed again in this delivery's DELETE.txt.
- Docs: the repo tree map gains the three new docs rows (`Update Plans.doc` — plan v3, the plan v2 archive, the E2 approved record) and the 0.9.5 patch notes row; the README gains the 0.9.5 sentence. `version.txt` and `APP_VERSION` step to 0.9.5.
- Testing: the full suite runs green headless on Linux (Debian 13, Python 3.12.16, PySide6 6.12.1, ruamel.yaml 0.19.1, pytest 9.0.2) — 47 core checks pass on the untouched tree (the 5 real-data checks need a Rogue Tyrants `settings/` copy via `GF_RT_SETTINGS`; all 52 pass with one). The `.exe` build (build_exe.bat) and the Windows manual check remain **NOT VERIFIED** — the C0 owner steps, with the run sheet in `docs/Patch Notes/v0.9.5_PATCH_NOTES.md`.

## 0.9.4
- Fixed (repo repair, no editor feature changed): **the folder reorganization works**. The owner's push moved the source into `build/`, the sample into `docs/` and the release archives into `version/` — but the suite's bootstrap, the .exe builder and the docs still pointed at the old root layout, so the S0/E0 gates failed on the pushed tree: `py -m pytest` from the repo root died on `import gameforge` (conftest put the repo root on `sys.path`; the module now lives in `build/`), would then have died on the missing `sample/` (now `docs/sample/`), and `build_exe.bat` ran `pip install -r requirements.txt` from inside `build/` where there is no requirements.txt. All repaired against the new layout: `tests/conftest.py` puts `build/` on `sys.path` and takes its sample from `docs/sample`, and `pytest.ini` returns to the repo root so the one command (`py -m pytest`, from the root) finds `testpaths` and `-x` again.
- Fixed: **`build_exe.bat` builds from its new home** — it installs from `..\requirements.txt` (the root pins), runs PyInstaller with the outputs where the tree map has always documented them (`build\GameForge` workspace, `dist\` output — not the `build\build` + `build\dist` the defaults would now create), and copies the fresh `dist\GameForge.exe` over the repo-root `GameForge.exe` so the root copy can never go stale.
- Docs: the **repo tree map is rewritten** for the new layout (`build/` = source + PyInstaller workspace, `version/` = the release archives, `docs/sample/`, no `Builds/` — retired with the reorganization), the README's build/run/testing paths follow the new homes, `AI_CODER.md` points the game-repo snapshot at its new location (`tools/GameForge/`, moved there by the game's DEV-PT0.3 push) and notes the new layout, and this entry is the changelog record the reorganization push itself was missing. Patch notes: `docs/Patch Notes/v0.9.4_PATCH_NOTES.md`.
- Version: `version.txt` and `APP_VERSION` step to 0.9.4 — a repo-repair release. No editor behavior, data format, profile or backup changed.
- Testing: the full suite runs green headless on Linux (Debian 13, Python 3.12.16, PySide6 6.12.1, ruamel.yaml 0.19.1, pytest 9.0.2) — 52 checks (47 core + 5 real-data against a copy of the Rogue Tyrants `settings/`), the same census as 0.9.3, re-verified on the reorganized tree: before the repair `py -m pytest` fails at `import gameforge` (ModuleNotFoundError), after it all 52 pass from the repo root. The `.exe` build and the Windows manual check remain NOT VERIFIED (the owner's machine) — the .bat was repaired by inspection and needs one owner run to confirm.

## 0.9.3
- Changed (E0, plan v2): **the source is split into modules** — no features added, none changed. `gameforge.py` stays the entry point (`py gameforge.py sample`) and the import surface every test and tool sees; the implementation moved to six focused modules: `gameforge_core.py` (the version, the user-folder paths, the strict YAML dialect, Doc, Profile), `gameforge_log.py` (the error log, the hooks, the Debug window), `gameforge_assets.py` (the Assets page — its byte-checking helpers and the window half), `gameforge_editor.py` (the YAML tabs: the list and field widgets, add/duplicate/delete, undo/redo, copy/paste, new files, open/reload, backup/save/restore), `gameforge_build.py` (Project, Build with the streamed output and the error jump, Play) and `gameforge_window.py` (the Main window that assembles the three mixins: toolbar, tabs, splitters, the output dock, the discard guard, Debug). `build_exe.bat` and `GameForge.spec` are untouched — the entry script is the same one and PyInstaller follows the new imports.
- Changed: the suite's scripted-dialog fixture now patches the Qt dialog classes themselves instead of the editor module's namespace — the same fakes and the same recorded calls, but every module sees them, so a module the fixture does not know about can no longer raise a real modal dialog inside a headless run. No test body changed; no check weakened or skipped (the split itself is verified line by line: a script proves every one of the 1320 code lines of the 0.9.2 source appears verbatim in the new files).
- Docs: the repo tree map gains the six modules and re-describes `gameforge.py`; the README and AI_CODER note the layout; `version.txt` steps to 0.9.3.
- Testing: the full suite runs green headless on Linux (Debian 13, Python 3.12.16, PySide6 6.12.1, ruamel.yaml 0.19.1, pytest 9.0.2) — 52 checks (47 core + 5 real-data), the same census as 0.9.2. The `.exe` build and the Windows manual check remain NOT VERIFIED (the owner's machine).

## 0.9.2
- Fixed: **Restore** now flushes a typed-but-uncommitted edit before doing anything — the last destructive shortcut still missing the 0.9.1 D2 rule. A pending edit used to be invisible to Restore's discard guard, so restoring a backup overwrote it silently with no warning; now the "Discard unsaved changes?" prompt really appears and the choice is honest. Carries its own regression test (fails on 0.9.1, passes here).
- Added: **`requirements.txt`** — the tested dependency pins: PySide6, ruamel.yaml, pytest (the suite) and PyInstaller (the .exe), so one `py -m pip install -r requirements.txt` sets up both the tests and the build. `build_exe.bat` installs from it instead of unpinned package names.
- Removed: the stale **`gf/` mirror is retired** — listed in `DELETE.txt` for deletion on push. Audit at the base commit: its six source files and its sample data were byte-identical (git blob SHAs) to the root copies, and `gf/build/` + `gf/dist/` were stale PyInstaller outputs (gf/dist carried an older .exe build than the root). Nothing unique is lost. The tree map, the README, this changelog and the delivery itself no longer carry or mention it. `Builds/GameForge.zip` stays the one shipped snapshot for the game repo — it still holds the 0.9.1 sources in this delivery; rebuilding it is pending owner approval.
- Docs: README and AI_CODER point at `requirements.txt` (build steps, Testing, the editor's own gate); the repo tree map drops the gf/ block and maps `requirements.txt`; the suite's header install line follows.
- Testing: the suite runs green headless on Linux (Debian 13, Python 3.12.16, PySide6 6.12.1, ruamel.yaml 0.19.1, pytest 9.0.2) — 52 checks (47 core + 5 real-data) including the new Restore regression test. The `.exe` build and the Windows manual check remain NOT VERIFIED (the owner's machine).

## 0.9.1
- Added: the **error log** (S0) — every record (time, level, version, action, file, full traceback) is written to `GameForge/logs` in the user folder, never inside a game folder. Captures unhandled exceptions (including the ones the windowed .exe used to swallow silently inside Qt slots), thread errors, Qt warnings, build failures and builds that fail to start; keeps the last 5 files at 1 MB each; writes no passwords and no whole file contents; if logging itself fails, the editor keeps running.
- Added: the **Debug window** (F12 or the Debug button) — the log live with Info/Warning/Error filters, the versions and the open folder at the top, and Copy report / Open log folder / Clear view (the display only; the files stay). Errors also show a short plain message in the app, not only in the log. A version constant (`APP_VERSION`) now exists in the source and rides every log record and the debug header.
- Added: the **committed test suite** (S0) — `py -m pytest` runs everything headless (Qt offscreen, throwaway HOME, scripted dialogs) and stops on the first failure: the ported step-1 baseline plus one regression test per fix below — 51 checks in all. Point `GF_RT_SETTINGS` at a Rogue Tyrants `settings/` folder to add the real-data gate (all eleven files parse and round-trip byte-for-byte, the Assets tree groups as documented); without it those five tests skip with a reason.
- Fixed: the Assets page now shape-checks its three manifests before opening — a folder whose graphics/audio/sprites parse but don't carry the game's manifest shape gets no Assets tab and a status-bar explanation instead of a blank tab from an unhandled KeyError (C1); malformed rows (a scalar where a mapping belongs, a non-numeric size) are reported on the key's panel instead of crashing the page (C5).
- Fixed: a build command that cannot start (a bad executable or interpreter) is said in the output panel, cleaned up and logged — the Build button stays usable instead of dying until restart (C2). Build failures are logged with the output tail.
- Fixed: loading a folder that no longer exists (a stale CLI path, a folder deleted outside) is a message and the editor keeps its state (C3); the Project button with no folder open explains itself instead of raising (C3, found by the fresh baseline run).
- Fixed: filesystem errors in Replace file… / Add new key… (an unreadable pick, a failed copy) are clear refusals with nothing changed, and picking the very file a key already points at says so instead of crashing (C4); a new frame whose computed key already exists in graphics.yaml is refused instead of silently overwriting the row (D1).
- Fixed: Undo, Redo, Reload and Delete now flush a typed-but-uncommitted edit first, so a shortcut can no longer silently discard it (D2).
- Fixed: a failed save never leaves a stray `.tmp` in the game folder, and a stale `<name>.tmp` beside its `.yaml` is swept on load (W1). A brand-new file whose name was taken by another program in the meantime is refused like any outside change instead of being overwritten (found by the fresh baseline run). The remembered last folder is stored as an absolute path (W4). A damaged per-folder profile says so on the status bar and in the log instead of silently using defaults (W10). The dead duplicate `setCentralWidget` call is gone (X1).
- Changed: bare `{dotted.ref}` shapes the editor does not mark (2- or 4+-part refs, list positions) are detected on load and warned in the log and on the status bar, and typing one says it was stored as text. Nothing about how they load or save changes — widening the dialect is a separate decision for the owner.
- Deferred (listed per the S0 gate, not judged unimportant): transactional undo for multi-file asset edits (W2 — one Ctrl+Z still reverts one file; two undo a whole Add new key); Windows console decode of build output (W3 — needs the owner's machine); search hiding a matching group when no child matches (W5); paste-cancel clearing the redo stack (W6); per-keystroke multiline undo snapshots (W7); unbounded undo stacks (W8); BOM / `---` / CRLF normalization on the first real save (W9 — now documented in the README); backup pruning (W11); wildcard-import cleanup, app icon (X2); the double list fill on Add entity (X3).
- Docs: README (the log, the debug window, the suite, the dialect and BOM notes), this changelog, `AI_CODER.md` (run the suite before calling editor changes done), and the refreshed repo tree map (now covering `docs/` and `gf/`). `Builds/GameForge.zip` and the `gf/` mirror are resynced so the game repo's snapshot tells the same story.
- Testing: the full S0 suite runs green headless on Linux (Debian 13, Python 3.12.16, PySide6 6.12.1, ruamel.yaml 0.19.1) — 51 checks including the real-data gate against a copy of the Rogue Tyrants settings. The census: 23 of the 46 core checks fail on the 0.9 baseline (every fix surface has its failure) and all 51 pass on 0.9.1. The `.exe` build and the Windows manual check remain NOT VERIFIED (the owner's machine).

## 0.9
- Added: the **Assets page** (Dev-RPT0.2) — the game's art & sound manifest as a tab beside the YAML tabs (it appears when the opened folder holds `graphics.yaml` + `audio.yaml` + `sprites.yaml` and sits inside the game). The tree groups the pack the way the game's inventory docs do: 48 sprite families (717 frames, each family labelled with its clips), 9 party models, 28 statics, and audio by channel. Sprite keys show a live preview with real dimensions.
- Added: **Replace file…** — a native picker per key (PNG for sprites, OGG/WAV for audio), checked against the file's real bytes before anything is written, confirmed with the old→new sizes, size-warned past 4× or 256 KB. The picked file is copied into `assets_src/` under the key's own path and the manifest row follows it — the key never changes, and the owner's `tools/` sources are repointed, never overwritten. Swap, Save all, Build, Play is the whole loop.
- Added: **Add new key…** — three shapes, each under the game build's own name rules: a new last frame for a family's clip (the key is computed and `sprites.yaml`'s frame count grows with it), a new declared static (snake_case, no collisions, no family-prefixed names), and a new audio cue (channel picked, format read from the bytes).
- Added: the build-error jump now lands on the KEY a manifest failure names (on the Assets page), and a manifest-vs-disk size mismatch — an undone swap — says so on the key's panel.
- Changed: Undo/Redo on the Assets tab step back the asset files' edits (the manifest row is the undoable edit; a swapped file stays on disk, unreferenced — the game's build names any mismatch).
- Fixed (repo drift): the repo's loose `gameforge.py` was a stale 0.5-era copy while this log and the README documented 0.7 — resynced from `GameForge.zip` as the 0.9 baseline, so the repo, the zip and the docs tell one story.

## 0.8
- Added: `AI_CODER.md` — the guide for AI coding assistants using GameForge as the game's dev environment (data over code, IDs stable, the edit-save-build-play loop, the game's own gates).

## 0.7
- Added: Redo (Ctrl+Y).
- Added: copy and paste — Ctrl+C copies the selected entry or field (and puts it on the clipboard as YAML text); Ctrl+V pastes it, with a suggested renamed ID for entries and a prompt when a field name clashes. Works across files.
- Added: New file (a new tab) and Save a copy (Ctrl+Shift+S) — a second copy of the current file under a new name.

## 0.6
- Added: Browse pickers in Project — a folder picker for the build folder, a file picker for the play file. Both open where the field already points.
- Added: Open folder starts at the folder you already have open.

## 0.5
- Added: Project, Build (Ctrl+B) and Play (Ctrl+P) — the no-code loop: edit, save, build, play.
- Added: the build runs the game's own command, streams its output into a panel, and on failure jumps to the file — and to the entry when the build reports a line.
- Added: friendly labels in the entry list (`bat  —  Abyssal Creep`).
- Added: the last opened folder is remembered; per-folder profiles (game name, build command, build folder, play file, drop-down lists, label fields) live outside the game folder, so the game's repo checks stay green.
- Added: bare `{dotted.ref}` values display as-is and typing one stores a live ref.
- Changed: saving keeps each file's exact layout — single-quoted text, list indents and bare refs survive a save byte-for-byte (verified on all nine Rogue Tyrants settings files, whose own `build.py` passes on files saved by the editor).
- Fixed: a duplicated entry no longer inherits its source's file position, so a build-error jump lands on the right entry.

## 0.4
- Added: group drop-downs on the left (e.g. `chassis` > `bat`), one entry per ID.
- Added: read-only ID as the first row of the editor.
- Changed: Add entity creates the ID inside the selected group, with blank fields.
- Added: README and this changelog.

## 0.3
- Added: Add field suggests field names already used in the file and copies their layout.
- Added: editable value drop-downs for text fields with two or more known values.
- Added: mouse wheel no longer changes drop-down values.

## 0.2
- Added: Add field (text, whole number, decimal, true/false, group, list) and Delete field.

## 0.1
- First version: open a YAML folder, one tab per file.
- Edit values, search, add, duplicate, delete and undo.
- Backups before saving, restore, and a check for files changed outside the app.
- Broken files are reported and left unchanged.
- `build_exe.bat` to build the Windows `.exe`, plus sample data.

## Testing
0.9 was checked headless on Linux against a copy of the Rogue Tyrants repo —
85 checks: the 0.7 set (redo, copy/paste, new files, Save As, Browse pickers,
tabs, labels, the ref dialect, save byte-fidelity, backups, the full
edit → save → `build.py` → play loop including a deliberately broken build
and recovery) plus the Assets page — the grouped tree, previews, the search
filter, Replace refusals (non-PNG, broken PNG, wrong audio format) and the
tools/ repoint, all three Add-new-key shapes with their refusal paths, the
undo semantics, the build-error jump to the named key, and the game build's
own refusal of a hand-corrupted image and audio file (the key named both
times). A real swap (background + bat death cue) was then built and played
in a live delve before everything was reverted byte-for-byte. The `.exe`
build was not re-tested.
