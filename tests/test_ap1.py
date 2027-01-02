"""The AP1 suite (0.11.0, plan v4) — the AI pack runtime: behavior as
data, the Kenshi FCS idea. A creature's brain is a settings file.

AP1 ships: engine/js/ai.js (format: 2 only) — the closed behavior
vocabulary (move_toward · follow · flee · attack · wander · guard ·
eat · heal), phrase conditions (health_below N · health_above N ·
hunger_above N · target_within N · every Ns), events (on_death /
on_touch / on_spawn → drop gold N · play_cue · spawn), the ~8 Hz think
tick, teams (teams.yaml), the entity ai:/team:/stats fields — and the
build validation of every phrase, team, cue, entity reference and
number, errors naming the pack and the phrase.

The plan's done-when is THE KENSHI TEST: a new creature created in
GameForge's editor (an entities.yaml row + a pack assignment), given
the pet_follow pack, follows the player in the built game with zero
code written — run here per browser engine, the row added as the
editor's writer would. The node-gated class proves the brain math;
the validation class proves the build refuses every surprise."""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "build"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import gameforge_newgame as ng                      # noqa: E402
from gameforge_core import APP_VERSION              # noqa: E402

ENGINE = REPO / "engine"
STARTER_PF = REPO / "starter-platformer"
PY = sys.executable

META = {"date": "2027-01-02", "gf": APP_VERSION}


def run_build(root, *args):
    return subprocess.run([PY, "build.py", *args], cwd=str(root),
                          capture_output=True, text=True, timeout=60)


def pf_copy(tmp_path):
    serve = tmp_path / "pf"
    shutil.copytree(STARTER_PF, serve)
    if (serve / "index.html").exists():
        (serve / "index.html").unlink()
    from util import make_start_first_steps, pin_reference_entities
    return pin_reference_entities(make_start_first_steps(serve))


# ═══════════════════ the pack + team sheets, validated ════════════════════

PACKS_GOOD = ("pet_follow:\n  name: 'Loyal Pet'\n"
              "  behaviors: ['flee enemies when health_below 30', 'follow players distance 2']\n"
              "wolf_hunter:\n  name: 'Wolf Hunter'\n"
              "  behaviors: ['attack players allies when target_within 20', 'wander radius 5 pause 2']\n"
              "  events:\n    on_death: ['drop gold 15']\n")
TEAMS_GOOD = ("players:\n  name: 'The Player'\n  allies: ['allies']\n  enemies: ['enemies']\n"
              "allies:\n  name: 'Friends'\n  allies: ['players']\n  enemies: ['enemies']\n"
              "enemies:\n  name: 'Foes'\n  allies: []\n  enemies: ['players', 'allies']\n")


class TestPacksAndTeamsValidated:
    def _project(self, tmp_path, packs=PACKS_GOOD, teams=TEAMS_GOOD):
        root = pf_copy(tmp_path)
        (root / "settings" / "ai_packs.yaml").write_text(packs, encoding="utf-8")
        if teams is not None:
            (root / "settings" / "teams.yaml").write_text(teams, encoding="utf-8")
        return root

    def test_good_sheets_check_and_build(self, tmp_path):
        root = self._project(tmp_path)
        c = run_build(root, "--check")
        assert c.returncode == 0, c.stderr
        b = run_build(root)
        assert b.returncode == 0, b.stderr

    def test_unknown_behavior_names_pack_phrase_and_vocabulary(self, tmp_path):
        bad = PACKS_GOOD.replace("'follow players distance 2'", "'follows players distance 2'")
        r = run_build(self._project(tmp_path, bad), "--check")
        assert r.returncode == 1
        assert "ai_packs.yaml: pet_follow: 'follows players distance 2'" in r.stderr
        assert "'follows' is not a behavior" in r.stderr
        assert "move_toward, follow, flee, attack, wander, guard, eat, heal" in r.stderr

    def test_unknown_condition_names_the_phrase(self, tmp_path):
        bad = PACKS_GOOD.replace("when health_below 30", "when health_under 30")
        r = run_build(self._project(tmp_path, bad), "--check")
        assert r.returncode == 1 and "condition 'health_under' is not one" in r.stderr \
            and "health_below" in r.stderr

    def test_unknown_team_names_the_phrase(self, tmp_path):
        bad = PACKS_GOOD.replace("'follow players distance 2'", "'follow playrs distance 2'")
        r = run_build(self._project(tmp_path, bad), "--check")
        assert r.returncode == 1 and "team 'playrs' is not declared in teams.yaml" in r.stderr

    def test_teamless_follow_fails(self, tmp_path):
        bad = PACKS_GOOD.replace("'follow players distance 2'", "'follow distance 2'")
        r = run_build(self._project(tmp_path, bad), "--check")
        assert r.returncode == 1 and "follow needs a team" in r.stderr

    def test_bad_numbers_fail(self, tmp_path):
        for i, (bad, why) in enumerate((("'follow players distance two'", "text distance"),
                                        ("['drop gold lots']", "text gold"),
                                        ("'wander radius -5'", "negative"))):
            packs = PACKS_GOOD.replace("'follow players distance 2'", bad) \
                if "gold" not in bad else PACKS_GOOD.replace("['drop gold 15']", bad)
            r = run_build(self._project(tmp_path / f"n{i}", packs), "--check")
            assert r.returncode == 1, f"{bad!r} must fail ({why}): {r.stderr}"
            assert "must be a bare number" in r.stderr

    def test_every_needs_seconds(self, tmp_path):
        bad = PACKS_GOOD.replace("'wander radius 5 pause 2'", "'wander when every 5'")
        r = run_build(self._project(tmp_path, bad), "--check")
        assert r.returncode == 1 and "every needs seconds" in r.stderr

    def test_unknown_event_and_effect_fail(self, tmp_path):
        bad = PACKS_GOOD.replace("on_death:", "on_defeat:")
        r = run_build(self._project(tmp_path, bad), "--check")
        assert r.returncode == 1 and "'on_defeat' is not one" in r.stderr
        bad = PACKS_GOOD.replace("['drop gold 15']", "['explode loudly']")
        r = run_build(self._project(tmp_path / "fx", bad), "--check")
        assert r.returncode == 1 and \
            "effects are drop gold N / play_cue <cue> / spawn <id>" in r.stderr

    def test_spawn_must_name_a_real_entity(self, tmp_path):
        """The plan's proof: a pack pointing at a missing entity id fails
        the build naming it."""
        bad = PACKS_GOOD.replace("['drop gold 15']", "['spawn goblyn']")
        r = run_build(self._project(tmp_path, bad), "--check")
        assert r.returncode == 1
        assert "spawn 'goblyn' - no such entity in entities.yaml" in r.stderr

    def test_play_cue_needs_the_manifest(self, tmp_path):
        bad = PACKS_GOOD.replace("['drop gold 15']", "['play_cue boom']")
        r = run_build(self._project(tmp_path, bad), "--check")
        assert r.returncode == 1 and "cue 'boom' is not in the audio manifest" in r.stderr

    def test_teams_sheet_shape(self, tmp_path):
        bad = TEAMS_GOOD.replace("allies: ['allies']", "allies: ['alies']")
        r = run_build(self._project(tmp_path, teams=bad), "--check")
        assert r.returncode == 1 and "'alies' is not a team in this file" in r.stderr
        bad = TEAMS_GOOD.replace("allies: ['allies']", "allies: 'allies'")
        r = run_build(self._project(tmp_path / "t2", teams=bad), "--check")
        assert r.returncode == 1 and "allies must be a list of team ids" in r.stderr
        bad = TEAMS_GOOD.replace("  name: 'The Player'\n", "")
        r = run_build(self._project(tmp_path / "t3", teams=bad), "--check")
        assert r.returncode == 1 and "name must be a single-quoted display name" in r.stderr

    def test_entity_ai_and_team_must_be_declared(self, tmp_path):
        root = self._project(tmp_path)
        ents = root / "settings" / "entities.yaml"
        was = ents.read_text(encoding="utf-8")
        ents.write_text(was.replace("ai: 'pet_follow'", "ai: 'pet_folow'"), encoding="utf-8")
        r = run_build(root, "--check")
        assert r.returncode == 1 and "ai 'pet_folow' is not declared in ai_packs.yaml" in r.stderr

        root = self._project(tmp_path / "team")
        ents = root / "settings" / "entities.yaml"
        was = ents.read_text(encoding="utf-8")
        ents.write_text(was.replace("team: 'allies'", "team: 'alies'"), encoding="utf-8")
        r = run_build(root, "--check")
        assert r.returncode == 1 and "team 'alies' is not declared in teams.yaml" in r.stderr

    def test_ai_without_a_pack_file_fails(self, tmp_path):
        root = self._project(tmp_path)
        (root / "settings" / "ai_packs.yaml").unlink()
        r = run_build(root, "--check")
        assert r.returncode == 1 and "no settings/ai_packs.yaml" in r.stderr

    def test_bad_entity_stats_fail(self, tmp_path):
        root = self._project(tmp_path)
        ents = root / "settings" / "entities.yaml"
        was = ents.read_text(encoding="utf-8")
        ents.write_text(was.replace("health: 60", "health: 'lots'"), encoding="utf-8")
        r = run_build(root, "--check")
        assert r.returncode == 1 and "health must be a bare number" in r.stderr

    def test_v1_clicker_validates_but_never_thinks(self, tmp_path):
        """ai_packs/teams are settings data: a v1 project carrying them
        (its entities without ai: fields) still builds - the sheets are
        VALIDATED in every format, but only format: 2 thinks (AI never
        enters the page)."""
        a = {"name": ("V1 With Brains", True), "location": (str(tmp_path), True),
             "genre": ("Idle / clicker", True), "loop": ("x", True)}
        root = ng.create_project(a, META)
        for rel in ("settings/ai_packs.yaml", "settings/teams.yaml"):
            shutil.copy(STARTER_PF / rel, root / rel)
        r = run_build(root)
        assert r.returncode == 0, r.stderr
        page = (root / "index.html").read_text(encoding="utf-8")
        assert not re.search(r"^const AI\b", page, re.M), "ai.js must not enter a v1 build"


# ═══════════════════════ the brain math under node ════════════════════════

def _node():
    return shutil.which("node") or shutil.which("node.exe")


@pytest.mark.skipif(_node() is None, reason="node is not installed — the brain math cannot run")
class TestTheBrainMath:
    @pytest.fixture()
    def core(self):
        js = [(ENGINE / "js" / f).read_text(encoding="utf-8")
              for f in ("core.js", "scene.js", "collide.js", "anim.js", "ai.js")]
        stub = """
            const DATA = {
              teams: { players: { name: 'P', allies: ['allies'], enemies: ['enemies'] },
                       allies:  { name: 'A', allies: ['players'], enemies: ['enemies'] },
                       enemies: { name: 'E', allies: [], enemies: ['players', 'allies'] } },
              ai_packs: {
                pet_follow: { behaviors: ['flee enemies when health_below 30',
                                          'follow players distance 2'] },
                wolf_hunter: { behaviors: ['attack players allies'],
                               events: { on_death: ['drop gold 15', 'spawn pet_slime'] } },
                roamer: { behaviors: ['wander radius 5 pause 0'] },
                homing: { behaviors: ['guard'] },
                feeder: { behaviors: ['eat allies'] },
                medic: { behaviors: ['heal allies amount 10'] },
              },
              entities: { pet_slime: { sprite: 's', ai: 'pet_follow', team: 'allies',
                                       x: 0, y: 624, size: 16, health: 60, speed: 100 } },
            };
            const Render = { VW: 1280, VH: 720 };
            const loopFns = [];
            const Loop = { start(fn) { loopFns.push(fn); } };
            const ASSETS = {};
            const cues = [];
            const AudioSys = { play(cue) { cues.push(cue); } };
            /* a floor at row 20 (y=640): driven bodies walk on it and the
               pit-respawn rule never fires mid-test */
            const level = { ts: 32, w: 4000, h: 704,
                            solidAt: (c, r) => r >= 20, solidPx: () => false };
            const FLOOR_Y = 20 * 32 - 16;                   // standing on it
            function ent(team, x, health) {
                const e = new Ent(x, FLOOR_Y, 16, 16);
                e.team = team; e.health = e.max = health; e.speed = 100;
                return e;
            }
            const TS = 32;
            """
        return stub + "\n".join(js)

    def _run(self, core, script):
        r = subprocess.run([_node(), "-e", core + "\n" + script],
                           capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, r.stderr
        return r.stdout.strip()

    def _driven(self, extra=""):
        return f"""
            AI.init();
            const knight = ent('players', 500, 100); Scene.add(knight);
            const pet = AI.drive(ent('allies', 0, 60), level, DATA.entities.pet_slime);
            Scene.add(pet);
            {extra}
        """

    def test_the_kenshi_selection_and_interrupt(self, core):
        """Priority order: at full health the pet follows; hurt below 30
        it flees - the row above wins (an interrupt is just a row above)."""
        out = self._run(core, self._driven("""
            const foe = ent('enemies', 600, 50); Scene.add(foe);
            const think = loopFns[0];
            AI._acc = 99; think(0.01);                      // force a think
            console.log('healthy:', pet._brain.current && pet._brain.current.id);
            pet.health = 20;
            AI._acc = 99; think(0.01);
            console.log('hurt:', pet._brain.current && pet._brain.current.id);
        """) + "\n")
        assert "healthy: follow" in out
        assert "hurt: flee" in out

    def test_follow_holds_its_distance(self, core):
        out = self._run(core, self._driven("""
            AI._acc = 99; loopFns[0](0.01);                 // think -> follow
            for (let i = 0; i < 30; i++) pet.update(1/60);  // chase 0.5 s
            console.log('closing:', Math.round(pet.x));
            for (let i = 0; i < 400; i++) pet.update(1/60); // settle (436px at 100px/s)
            const gap = Math.abs(knight.x - pet.x);
            console.log('settled gap:', Math.round(gap), '(hold = 2 tiles = 64px)');
        """) + "\n")
        m = re.search(r"settled gap: (\d+)", out)
        assert m and 50 <= int(m.group(1)) <= 70, \
            f"the pet must hold ~2 tiles behind the player - got {out!r}"

    def test_attack_damages_on_touch_with_cooldown_and_death_drops(self, core):
        out = self._run(core, self._driven("""
            const wolf = AI.drive(new Ent(500, 624, 16, 16), level,
                { sprite: 's', ai: 'wolf_hunter', team: 'enemies', x: 500, y: 624,
                  size: 16, health: 30, damage: 8, speed: 100 });
            Scene.add(wolf);
            AI._acc = 99; loopFns[0](0.01);                 // think -> attack
            wolf.update(1/60);
            console.log('hit1:', knight.health);
            wolf.update(1/60); wolf.update(1/60);           // inside cooldown: no hit
            console.log('cooldown:', knight.health);
            wolf.hitCd = 0; wolf.update(1/60);
            console.log('hit2:', knight.health);
            AI.kill(wolf);
            console.log('dropped:', AI.drops.gold, 'spawned:', !!Scene.ents.find(e => e.pack === 'pet_follow'));
        """) + "\n")
        assert "hit1: 92" in out
        assert "cooldown: 92" in out
        assert "hit2: 84" in out
        assert "dropped: 15" in out
        assert "spawned: true" in out

    def test_wander_stays_near_home_and_guard_returns(self, core):
        out = self._run(core, """
            AI.init();
            const r = AI.drive(new Ent(1000, 624, 16, 16), level,
                { sprite: 's', ai: 'roamer', team: 'neutral', x: 1000, y: 624,
                  size: 16, health: 10, speed: 100 });
            Scene.add(r);
            AI._acc = 99; loopFns[0](0.01);
            for (let i = 0; i < 600; i++) { r.update(1/60); AI._acc = 99; loopFns[0](0.01); }
            console.log('wander range:', Math.abs(r.x - 1000) <= 5 * 32 + 40);
            const g = AI.drive(new Ent(400, 624, 16, 16), level,
                { sprite: 's', ai: 'homing', team: 'neutral', x: 400, y: 624,
                  size: 16, health: 10, speed: 100 });
            Scene.add(g); g.x = 600;
            AI._acc = 99; loopFns[0](0.01);
            for (let i = 0; i < 400; i++) g.update(1/60);   // 200px at guard's 0.6x speed
            console.log('guarded:', Math.abs(g.x - 400) <= 40);   // the 1-tile window + a step
        """)
        assert "wander range: true" in out
        assert "guarded: true" in out

    def test_eat_heal_and_isEnemy(self, core):
        out = self._run(core, """
            AI.init();
            const medic = AI.drive(new Ent(0, 624, 16, 16), level,
                { sprite: 's', ai: 'medic', team: 'allies', x: 0, y: 624,
                  size: 16, health: 30, speed: 200 });
            Scene.add(medic);
            const pal = ent('allies', 40, 30); pal.health = 5; Scene.add(pal);
            AI._acc = 99; loopFns[0](0.01);
            for (let i = 0; i < 120; i++) { medic.update(1/60); AI._acc = 99; loopFns[0](0.01); }
            console.log('healed:', pal.health, 'of max', pal.max);   // heals until full
            const pet = ent('allies', 0, 60), foe = ent('enemies', 0, 30);
            console.log('enemy both ways:', AI.isEnemy(foe, pet), AI.isEnemy(pet, foe),
                        AI.isEnemy(pet, ent('players', 0, 30)));
            const feeder = AI.drive(new Ent(0, 624, 16, 16), level,
                { sprite: 's', ai: 'feeder', team: 'enemies', x: 0, y: 624,
                  size: 16, health: 10, speed: 200 });
            Scene.add(feeder);
            feeder.hunger = 90; const snack = ent('allies', 30, 30); Scene.add(snack);
            AI._acc = 99; loopFns[0](0.01);
            for (let i = 0; i < 120; i++) { feeder.update(1/60); AI._acc = 99; loopFns[0](0.01); }
            console.log('ate:', feeder.hunger);
        """)
        assert "healed: 30 of max 30" in out, \
            "the medic must heal its wounded ally up to full (capped at max)"
        assert "enemy both ways: true true false" in out
        assert "ate: 0" in out

    def test_play_cue_and_phrase_throws(self, core):
        out = self._run(core, """
            const p = AI._parsePack('pet_follow');
            console.log('behaviors:', p.behaviors.length, p.behaviors[1].teams[0],
                        p.behaviors[1].distance);
            try { AI._parsePhrase('explode players', 'x'); }
            catch (e) { console.log('threw:', e.message.slice(0, 30)); }
            try { AI._parsePhrase('flee enemies when health_under 3', 'x'); }
            catch (e) { console.log('cond threw:', e.message.slice(0, 25)); }
            try { AI._parseEffect('explode', 'x', 'on_death'); }
            catch (e) { console.log('fx threw:', e.message.slice(0, 25)); }
        """)
        assert "behaviors: 2 players 2" in out
        assert "threw: [AI] x: 'explode players'" in out
        assert "cond threw: [AI] x: 'flee enemies" in out
        assert "fx threw: [AI] x.on_death:" in out


# ═════════════ THE KENSHI TEST, per installed browser engine ══════════════

def _playwright():
    try:
        import playwright.sync_api as ps
        return ps
    except ImportError:
        return None


PS = _playwright()


def _engines_available(ps):
    out = []
    if ps is None:
        return out
    for engine in ("chromium", "firefox"):
        try:
            with ps.sync_playwright() as p:
                b = getattr(p, engine).launch()
                b.close()
            out.append(engine)
        except Exception:
            pass
    return out


ENGINES = _engines_available(PS)


@pytest.mark.skipif(PS is None or not ENGINES,
                    reason="playwright (or any of its browsers) is not installed — the Kenshi test cannot run")
class TestTheKenshiTest:
    """The plan's AP1 done-when, once per installed engine: a NEW creature
    created in GameForge's editor — one entities.yaml row, written exactly
    as the editor's writer would, zero game-code change — spawns, thinks,
    and follows the player. Then the hunt: the wild slime stalks (wander
    beyond range, attack within), its touch damages the knight, the
    knight's death respawns him, and the wolf's on-death drop lands in
    the game's gold. Zero page errors through it all."""

    NEW_PET = ("second_pet:\n  name: 'Second Pet'\n  sprite: 'slime_idle_1'\n"
               "  ai: 'pet_follow'\n  team: 'allies'\n  x: 320\n  y: 576\n"
               "  size: 32\n  health: 60\n  speed: 200\n")

    @pytest.fixture(params=ENGINES)
    def page(self, request, tmp_path):
        serve = pf_copy(tmp_path)
        # the editor's act: a new creature row, appended exactly as the
        # editor's writer would - no code anywhere in this test's edits
        with (serve / "settings" / "entities.yaml").open("a", encoding="utf-8") as f:
            f.write(self.NEW_PET)
        b = run_build(serve)
        assert b.returncode == 0, b.stderr
        proc = subprocess.Popen([PY, "-m", "http.server", "0"], cwd=str(serve),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        import re as _re
        line = proc.stdout.readline().decode("utf-8", "replace")
        m = _re.search(r"port (\d+)", line, _re.I) or _re.search(r":(\d+)", line)
        assert m, f"the test server did not report its port: {line!r}"
        port = m.group(1)
        url = f"http://127.0.0.1:{port}/"
        with PS.sync_playwright() as p:
            browser = getattr(p, request.param).launch()
            pg = browser.new_page()
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(url)
            pg.wait_for_function("window.STARTER && window.STARTER.knight && window.STARTER.second_pet")
            pg.evaluate("Save.hardReset()")
            pg.evaluate("document.getElementById('again').click()")
            pg._test_errors = errors
            yield pg
            browser.close()
        proc.terminate()
        proc.wait(timeout=10)

    def test_new_creature_follows_and_the_hunt(self, page):
        errors = page._test_errors

        # THE KENSHI TEST: the editor-made creature exists and follows
        pet = page.evaluate("window.STARTER.second_pet")
        assert pet, "the new creature row must spawn"
        page.wait_for_timeout(400)          # the brain thinks at 8 Hz - let a think fire
        x0 = page.evaluate("Math.round(window.STARTER.second_pet.x)")
        assert x0 < 320, "it must already be moving toward the player"
        # it gives chase: put the player ahead (same side of the pit -
        # v1 creatures walk; they do not jump gaps yet) and watch the gap close
        page.evaluate("(() => { const k = window.STARTER.knight; k.x = 480; k.y = 544; })()")
        gap = lambda: page.evaluate(
            "Math.abs(Math.round(window.STARTER.knight.x - window.STARTER.second_pet.x))")
        g0 = gap()
        page.wait_for_timeout(500)
        g1 = gap()
        assert g1 < g0, f"the pet must close the distance (g0={g0}, g1={g1})"
        page.wait_for_timeout(1200)
        assert gap() < 150, "and settle onto its leash (~2 tiles + travel slack)"

        # THE HUNT: far away the wolf wanders; close in and it attacks
        brain = page.evaluate("window.STARTER.wild_slime._brain.current && window.STARTER.wild_slime._brain.current.id")
        assert brain == "wander", "beyond 20 tiles the wolf wanders"
        page.evaluate("(() => { const k = window.STARTER.knight; k.x = 1120; k.y = 544; })()")
        page.wait_for_timeout(1800)
        brain = page.evaluate("window.STARTER.wild_slime._brain.current && window.STARTER.wild_slime._brain.current.id")
        assert brain == "attack", "within 20 tiles the wolf attacks"
        hp = page.evaluate("window.STARTER.knight.health")
        assert hp < 100, f"the wolf's touch must damage the knight (got {hp})"

        # the knight's death: the game's rule - respawn at P, health restored
        page.evaluate("window.STARTER.knight.health = 0")
        page.wait_for_timeout(150)
        assert page.evaluate("window.STARTER.knight.health") == 100
        assert page.evaluate("Math.round(window.STARTER.knight.x)") == 64

        # the wolf's on-death drop lands in the game's gold (the HUD shows it)
        page.evaluate("AI.kill(window.STARTER.wild_slime)")
        page.wait_for_timeout(150)
        assert page.evaluate("window.STARTER.gold") == 15
        assert page.evaluate("document.getElementById('gold-n').textContent") == "15"

        assert not errors, f"page errors: {errors}"
