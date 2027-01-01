# Kin's Deep Rock — Game Design Record

Created by the GameForge New Game wizard · 2026-12-31 · GameForge 0.9.11 (interview v1)

This record is the reference for every future update. An AI session changing
this game reads it (with `AI_CREATE_GAME.md`) first and does not contradict
it without the owner's approval. Answers marked *(default)* were accepted
from the wizard's suggestion rather than chosen.

## Discovery — the concept

| Question | Answer |
|---|---|
| What type of game is it? | Idle / clicker |
| What is the main thing the player does? | click rocks to mine gold, buy upgrades that mine faster |
| Which games inspire it? (1-3) | Mr. Mine, A Dark Room *(default)* |
| What is the game's perspective? | 2D side view *(default)* |
| Which side comes first? | Mobile-first |
| What is the theme? | Fantasy *(default)* |
| What visual style? | Pixel art *(default)* |
| How big should the first version be? | Small vertical slice (recommended) *(default)* |

## Gameplay design

| Question | Answer |
|---|---|
| How does the player control it? | Mouse / touch *(default)* |
| The core mechanics (a short list) | click, upgrades, boss rock |
| Win condition (if any) | mine the legendary core *(default)* |
| Lose condition (if any) | *(not answered)* |
| How is the world laid out? | Single screen *(default)* |
| Enemies or NPCs? | a boss rock |
| Resources / currency | gold |
| Upgrades / abilities / progression | 5 pickaxe tiers |
| How is progress saved? | Browser localStorage *(default)* |
| Is there a story? | *(not answered)* |
| Sound and music? | Sound effects + music *(default)* |
| Difficulty? | Fixed difficulty curve *(default)* |
| What makes this game different? (the hook) | the rock fights back |
| What should the first five minutes feel like? | first click pays gold, first upgrade within a minute |

## Idle / clicker specifics

| Question | Answer |
|---|---|
| What generates resources? | Clicking + automatic per-second income *(default)* |
| Offline progress? | Yes — capped offline earnings *(default)* |
| Prestige / reset layer? | No prestige (keep it small) *(default)* |
| Upgrade cost curve? | Standard curve (~x1.15 cost per level) *(default)* |

## Technical choices

| Question | Answer |
|---|---|
| What should be editable through GameForge? | Everything stable (recommended) *(default)* |
| What art and sound exists today? | Placeholder art (the AI generates simple assets) *(default)* |
| Offline behaviour? | Fully offline after load *(default)* |
| How much creative control should the AI have? | Collaborative — suggest, wait for approval *(default)* |
| How should the game be tested? | Automated checks + manual play (recommended) *(default)* |

## Fixed standards (every GameForge game — not asked)

- It is an HTML web app: downloadable and playable on mobile **and** desktop
  browsers, responsive, working with touch and mouse.
- The build is a single self-contained `index.html` (inline CSS/JS, embedded
  assets) that runs from `file://` with no server and no network calls.
- Icons come from game-icons.net (inline SVG) — **no emoji anywhere in the UI**.
- Data over code: every stable value the owner might tune lives in
  `settings/*.yaml`; code reads it. IDs are permanent save keys.
- `index.html` is generated — it is never hand-edited, only rebuilt.
- Progress saves per the design (localStorage), and a save survives reload.
- Reporting is honest: anything not actually tested is marked NOT VERIFIED;
  a test is never weakened or skipped to make something pass.
