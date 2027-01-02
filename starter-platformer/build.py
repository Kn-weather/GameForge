#!/usr/bin/env python3
"""GameForge engine builder (G2, plan v3) — assembles a game project into
one self-contained index.html. Copied into every game project as build.py;
games never edit it (engine updates replace it wholesale).

    python build.py           build index.html
    python build.py --check   validate everything, write nothing

The format it enforces is specified in engine/FORMAT.md (the GameForge
project format): project.yaml + version.txt + settings/*.yaml (the strict
block-YAML dialect GameForge edits) + engine/ (shared, read-only) + game/
(this game's code) + assets_src/ (art and sound sources). The builder is
standard-library only — a game project needs nothing installed.

The patterns are copied out of Rogue Tyrants' proven build.py and made
generic: the strict-dialect parser, the {{token}} system with @aa / |rgb /
|url / |upper modifiers, {a.b.c} live refs with the circular guard, base64
asset embedding with size + magic-byte validation, and the fail-loudly rule
— every error names its file (and entry/line when it has one).
"""
import base64
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

PROJECT_FILE = "project.yaml"
VERSION_FILE = "version.txt"
SETTINGS_DIR = "settings"
ENGINE_DIR = "engine"
GAME_DIR = "game"
OUT_FILE = "index.html"

ENGINE_JS = ("core.js", "icons.js", "audio.js", "save.js", "loop.js")
ENGINE_JS_V2 = ("scene.js", "render.js", "input.js", "camera.js",
                "collide.js", "tiles.js", "anim.js", "ai.js")   # the world layer (RE1-AP1) - format: 2 only
ENGINE_CSS = ("base.css",)

# ── the strict dialect, as regular expressions (RT's exact rules) ─────────
KEY_RX = re.compile(r"^([a-z][a-z0-9_]*)$")
NUM_RX = re.compile(r"^-?\d+(\.\d+)?$")
REF_RX = re.compile(r"^\{([a-z0-9_]+(?:\.[a-z0-9_]+){2})\}$")      # whole-value ref
REF_ANY_RX = re.compile(r"\{([a-z0-9_]+(?:\.[a-z0-9_]+){2})\}")    # ref inside text
TOKEN_RX = re.compile(r"\{\{([a-z0-9_]+(?:\.[a-z0-9_]+){2,})"
                      r"(?:@([0-9a-fA-F]{2})|\|(rgb|url|upper))?\}\}")
HEX_RX = re.compile(r"^#[0-9a-f]{6}$")

PNG_SIG = b"\x89PNG\r\n\x1a\n"
MAGIC = {  # audio magic bytes + the format each decodes as
    (b"OggS",): "ogg",
    (b"RIFF",): "wav",
}
AUDIO_EXT = {".ogg": "ogg", ".oga": "ogg", ".wav": "wav"}


def fail(where, msg):
    print(f"BUILD FAILED - {where}: {msg}", file=sys.stderr)
    sys.exit(1)


# ═══════════════════════════ the strict-dialect parser ════════════════════

class Node(dict):
    """A parsed mapping. Leaves are raw Python values (str/int/float/bool/
    list); nesting is child Nodes."""


def _scalar(raw, path, n):
    """One dialect value: 'text', 42, 1.5, true/false, [a, b], {a.b.c}."""
    raw = raw.strip()
    if raw.startswith("'") and raw.endswith("'") and len(raw) >= 2:
        body = raw[1:-1]
        if "'" in body.replace("''", ""):
            fail(f"{path}: line {n}", f"a lone quote inside {raw!r} - escape it as ''")
        return body.replace("''", "'")
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        if not inner:
            return []
        return [_scalar(x.strip(), path, n) for x in _split_flow(inner)]
    if raw in ("true", "false"):
        return raw == "true"
    if REF_RX.match(raw):
        return raw                                  # resolved after all files load
    if NUM_RX.match(raw):
        return float(raw) if "." in raw else int(raw)
    fail(f"{path}: line {n}",
         f"{raw!r} is not a dialect value - single-quoted text, a bare number, "
         f"true/false, [a, b] or a {{a.b.c}} ref (the shape GameForge writes)")


def _split_flow(inner):
    """Split a flow list on commas that are outside single quotes."""
    out, buf, i = [], "", 0
    while i < len(inner):
        c = inner[i]
        if c == "'":
            j = i + 1
            while j < len(inner):
                if inner[j] == "'":
                    if j + 1 < len(inner) and inner[j + 1] == "'":
                        j += 2
                        continue
                    break
                j += 1
            buf += inner[i:j + 1]
            i = j + 1
        elif c == ",":
            out.append(buf)
            buf = ""
            i += 1
        else:
            buf += c
            i += 1
    if buf.strip():
        out.append(buf)
    return out


def _strip_comment(raw):
    """Drop a trailing # comment - but only outside single-quoted values
    (a '#0d0b08' color is not a comment). Quotes escape as ''."""
    out, i, n = [], 0, len(raw)
    while i < n:
        c = raw[i]
        if c == "'":
            j = i + 1
            while j < n:
                if raw[j] == "'":
                    if j + 1 < n and raw[j + 1] == "'":
                        j += 2
                        continue
                    break
                j += 1
            out.append(raw[i:j + 1])
            i = j + 1
        elif c == "#" and (not out or out[-1].endswith((" ", "\t")) or "".join(out).strip() == ""):
            break                       # a comment: rest of the line goes
        else:
            out.append(c)
            i += 1
    return "".join(out)


def parse_yaml(path):
    """Parse one strict block-YAML file: named entries at column 0, fields
    indented 2 spaces per level, single-quoted text, bare numbers/bools,
    flow lists, {a.b.c} refs. Comments (#) and blank lines are skipped.
    Anything else fails with the file and line."""
    if not os.path.isfile(path):
        fail(os.path.basename(path), "missing")
    root, stack, last_key = Node(), [(-1, None)], None
    for n, raw in enumerate(open(path, encoding="utf-8").read().split("\n"), 1):
        line = _strip_comment(raw).rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent % 2:
            fail(f"{os.path.basename(path)}: line {n}",
                 f"indent of {indent} spaces - the dialect indents 2 per level")
        key, _, rest = line.strip().partition(":")
        if not KEY_RX.match(key):
            fail(f"{os.path.basename(path)}: line {n}",
                 f"{key!r} is not a snake_case key (lowercase letters, digits, _)")
        while stack and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1] if stack[-1][1] is not None else root
        if key in parent:
            fail(f"{os.path.basename(path)}: line {n}", f"duplicate key {key!r}")
        rest = rest.strip()
        if rest:
            parent[key] = _scalar(rest, os.path.basename(path), n)
        else:
            parent[key] = Node()
            stack.append((indent, parent[key]))
    return root


# ═══════════════════════════ refs, tokens, assets ═════════════════════════

def _lookup(tree, ref, where, stack=()):
    """Resolve {file.id.field} against the parsed settings; numbers and
    bools keep their type, text may embed further refs (circular guard)."""
    parts = ref.split(".")
    node = tree
    for p in parts:
        if not isinstance(node, dict) or p not in node:
            fail(where, f"{ref} does not resolve - misspelled, or the entry/field "
                        f"was removed? (the path is file.id.field)")
        node = node[p]
    if isinstance(node, dict):
        fail(where, f"{ref} points at a group, not a value")
    if isinstance(node, str) and REF_RX.match(node):
        inner = node[1:-1]
        if inner in stack or inner == ref:
            fail(where, f"circular reference: {' -> '.join(stack + (ref, inner))}")
        return _lookup(tree, inner, where, stack + (ref,))
    return node


def resolve_refs(tree):
    """Walk every string value; whole-value refs adopt the target's value,
    refs inside text substitute. Runs after all files are parsed."""
    def walk(node, where):
        for k, v in list(node.items()):
            w = f"{where}.{k}" if where else k
            if isinstance(v, Node):
                walk(v, w)
            elif isinstance(v, str) and REF_RX.match(v):
                node[k] = _lookup(tree, v[1:-1], w)
            elif isinstance(v, str) and REF_ANY_RX.search(v):
                node[k] = REF_ANY_RX.sub(
                    lambda m: str(_lookup(tree, m.group(1), w)), v)
    walk(tree, "")
    return tree


def token_value(tree, path, alpha, mod, where):
    """Resolve one {{path}} (+ optional @aa / |rgb / |url / |upper modifier).
    Colors validate as #rrggbb; numbers take no modifier (RT's rules)."""
    parts = path.split(".")
    node = tree
    for p in parts:
        if not isinstance(node, dict) or p not in node:
            fail(where, f"{path} is not defined in the settings files - "
                        f"misspelled, or the setting was removed?")
        node = node[p]
    if isinstance(node, dict):
        fail(where, f"{path} points at a group, not a value")
    if isinstance(node, (int, float)):
        if alpha or mod:
            fail(where, f"{path}: numbers take no @aa / |modifier")
        return str(node)
    if isinstance(node, bool):
        return "true" if node else "false"
    if alpha:
        if not HEX_RX.match(node):
            fail(where, f"{path}: @{alpha} is a color modifier - the value must be #rrggbb")
        return node + alpha.lower()
    if mod == "rgb":
        if not HEX_RX.match(node):
            fail(where, f"{path}: |rgb is a color modifier - the value must be #rrggbb")
        return "%d,%d,%d" % (int(node[1:3], 16), int(node[3:5], 16), int(node[5:7], 16))
    if mod == "url":
        return node.replace(" ", "+")
    if mod == "upper":
        return node.upper()
    return node


def apply_tokens(text, tree, where):
    """Substitute every {{token}} in one source text; unknown paths fail
    naming where they came from."""
    def repl(m):
        return token_value(tree, m.group(1), m.group(2), m.group(3), where)
    return TOKEN_RX.sub(repl, text)


def _b64(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def load_assets(settings, tree):
    """Embed the art + sound pack from the manifests (the GameForge Assets
    format): graphics.yaml's sprites: rows and audio.yaml's audio: rows -
    {key: {file, size}}. Every file must exist at its recorded size and its
    bytes must really decode as the declared format (a renamed or broken
    file fails the build with the key named)."""
    assets = {"sprites": {}, "audio": {}}
    for fname, file_key, group, kind in (("graphics.yaml", "graphics", "sprites", "image"),
                                         ("audio.yaml", "audio", "audio", "audio")):
        manifest = settings.get(file_key)
        if manifest is None:
            continue                                  # no manifest: no pack
        node = manifest.get(group) if isinstance(manifest, Node) else None
        if node is None:
            continue
        if not isinstance(node, Node):
            fail(fname, f"the {group}: block must be a group of key rows")
        for key, row in node.items():
            if not isinstance(row, Node):
                fail(fname, f"{key} must be a row (file, size), not a bare value")
            src, size = row.get("file"), row.get("size")
            if not isinstance(src, str) or not src:
                fail(fname, f"{key}.file must be a single-quoted path")
            if not isinstance(size, int):
                fail(fname, f"{key}.size must be a bare whole number of bytes")
            path = os.path.join(HERE, src)
            if not os.path.isfile(path):
                fail(fname, f"{key}: {src} does not exist")
            real = os.path.getsize(path)
            if real != size:
                fail(fname, f"{key}: {src} is {real:,} bytes but the manifest says "
                            f"{size:,} - re-swap the file in GameForge's Assets page "
                            f"to settle the row")
            with open(path, "rb") as f:
                head = f.read(12)
            if kind == "image":
                if not head.startswith(PNG_SIG):
                    fail(fname, f"{key}: {src} is not a real PNG (the bytes do not "
                                f"decode) - bad art cannot ship silently")
                assets["sprites"][key] = "data:image/png;base64," + _b64(path)
            else:
                fmt = next((f for sig, f in MAGIC.items() if head.startswith(sig)), None)
                if fmt is None:
                    fail(fname, f"{key}: {src} is neither an OGG nor a WAV - the "
                                f"bytes do not decode as audio")
                declared = row.get("format")
                if isinstance(declared, str) and declared and declared != fmt:
                    fail(fname, f"{key}: {src} is a real {fmt} but the manifest "
                                f"declares {declared}")
                assets["audio"][key] = f"data:audio/{fmt};base64," + _b64(path)
    return assets


def validate_entities(settings, assets):
    """settings/entities.yaml (RE1, the world layer): each entry places one
    entity in the world - x and y bare numbers, sprite a key declared in
    the graphics manifest (the same pack drawSprite draws from). Validated
    in every format - it is settings data; drawing it is what needs
    format: 2. Extra fields pass through as data (the game's own
    vocabulary). Errors name the file, the entity and the bad value."""
    fname = "entities.yaml"
    ents = settings["entities"]
    if not isinstance(ents, Node):
        fail(fname, "the file must be a group of named entities")
    for eid, ent in ents.items():
        if not isinstance(ent, Node):
            fail(f"{fname}: {eid}", "must be a row (x, y, sprite), not a bare value")
        for k in ("x", "y"):
            v = ent.get(k)
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                fail(f"{fname}: {eid}", f"{k} must be a bare number (the world position)")
        spr = ent.get("sprite")
        if not isinstance(spr, str) or not spr:
            fail(f"{fname}: {eid}", "sprite must be a single-quoted graphics key")
        if spr not in assets["sprites"]:
            fail(f"{fname}: {eid}",
                 f"sprite '{spr}' is not in the graphics manifest - declare it under "
                 f"sprites: in settings/graphics.yaml (or pick a declared key)")
        # AP1: the body may carry a brain and a team; stats are bare numbers
        for k in ("health", "damage", "speed", "size", "hunger"):
            v = ent.get(k)
            if v is None:
                continue
            if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0:
                fail(f"{fname}: {eid}", f"{k} must be a bare number (>= 0)")
        ai = ent.get("ai")
        if ai is not None:
            if not isinstance(ai, str) or not ai:
                fail(f"{fname}: {eid}", "ai must be a single-quoted ai_packs.yaml id")
            packs = settings.get("ai_packs")
            if not isinstance(packs, Node):
                fail(f"{fname}: {eid}",
                     f"ai '{ai}' - no settings/ai_packs.yaml (a pack file must declare it)")
            if ai not in packs:
                fail(f"{fname}: {eid}",
                     f"ai '{ai}' is not declared in ai_packs.yaml - add the pack "
                     f"(or pick a declared one)")
        team = ent.get("team")
        if team is not None:
            if not isinstance(team, str) or not team:
                fail(f"{fname}: {eid}", "team must be a single-quoted teams.yaml id")
            teams = settings.get("teams")
            if not isinstance(teams, Node):
                fail(f"{fname}: {eid}",
                     f"team '{team}' - no settings/teams.yaml (a teams file must declare it)")
            if team not in teams:
                fail(f"{fname}: {eid}",
                     f"team '{team}' is not declared in teams.yaml - add the team "
                     f"(or pick a declared one)")


def validate_tiles(settings, assets):
    """settings/tiles.yaml (RE2, the world layer): the tile vocabulary.
    Each tile names a graphics-manifest sprite (swappable through the
    Assets page), carries solid true/false, and claims one map letter
    (A-Z) for levels.yaml rows. Letters are unique; '.' and 'P' are
    reserved (empty and player spawn). Errors name the tile and value."""
    fname = "tiles.yaml"
    tiles = settings["tiles"]
    if not isinstance(tiles, Node):
        fail(fname, "the file must be a group of named tiles")
    letters = {}
    for tid, t in tiles.items():
        if not isinstance(t, Node):
            fail(f"{fname}: {tid}", "must be a row (sprite, solid, letter), not a bare value")
        spr = t.get("sprite")
        if not isinstance(spr, str) or not spr:
            fail(f"{fname}: {tid}", "sprite must be a single-quoted graphics key")
        if spr not in assets["sprites"]:
            fail(f"{fname}: {tid}",
                 f"sprite '{spr}' is not in the graphics manifest - declare it under "
                 f"sprites: in settings/graphics.yaml (or pick a declared key)")
        solid = t.get("solid")
        if not isinstance(solid, bool):
            fail(f"{fname}: {tid}", "solid must be true or false (a bare boolean)")
        letter = t.get("letter")
        if not isinstance(letter, str) or len(letter) != 1 or not "A" <= letter <= "Z":
            fail(f"{fname}: {tid}", "letter must be one uppercase A-Z character "
                                    "(the level rows' map symbol)")
        if letter in ("P",):
            fail(f"{fname}: {tid}", "letter 'P' is reserved (the player spawn in levels.yaml)")
        if letter in letters:
            fail(f"{fname}: {tid}", f"letter '{letter}' is already claimed by "
                                    f"{letters[letter]} - one letter per tile")
        letters[letter] = tid


def validate_levels(settings):
    """settings/levels.yaml (RE2, the world layer): the world as rows of
    map letters. Every row the same length; every letter a declared tile
    letter, '.' (empty) or 'P' (player spawn). An unknown letter fails
    naming the level, the row and the column - the exact promise."""
    fname = "levels.yaml"
    levels = settings["levels"]
    if not isinstance(levels, Node):
        fail(fname, "the file must be a group of named levels")
    tiles = settings.get("tiles")
    if not isinstance(tiles, Node):
        fail(fname, "a level needs settings/tiles.yaml (the tile vocabulary) "
                    "beside it - letters mean tiles")
    letters = {t.get("letter") for t in tiles.values()
               if isinstance(t, Node) and isinstance(t.get("letter"), str)}
    for lid, lv in levels.items():
        if not isinstance(lv, Node):
            fail(f"{fname}: {lid}", "must be a row (name, tile_size, rows), not a bare value")
        if not isinstance(lv.get("name"), str) or not lv["name"]:
            fail(f"{fname}: {lid}", "name must be a single-quoted display name")
        ts = lv.get("tile_size")
        if isinstance(ts, bool) or not isinstance(ts, (int, float)) or ts <= 0:
            fail(f"{fname}: {lid}", "tile_size must be a bare number of pixels (> 0)")
        rows = lv.get("rows")
        if not isinstance(rows, list) or not rows:
            fail(f"{fname}: {lid}", "rows must be a list of single-quoted map rows")
        width = None
        for r, row in enumerate(rows):
            if not isinstance(row, str) or not row:
                fail(f"{fname}: {lid}", f"row {r} must be a single-quoted map row")
            if width is None:
                width = len(row)
            elif len(row) != width:
                fail(f"{fname}: {lid}",
                     f"row {r} is {len(row)} columns but row 0 has {width} - "
                     f"every row must be the same width")
            for c, ch in enumerate(row):
                if ch in (".", "P"):
                    continue
                if ch not in letters:
                    fail(f"{fname}: {lid}: row {r}, column {c}",
                         f"unknown letter {ch!r} - declare its tile in settings/tiles.yaml "
                         f"(or use '.' for empty / 'P' for the player spawn)")


def validate_teams(settings):
    """settings/teams.yaml (AP1): the factions - each team declares its
    allies and enemies (flow lists of team ids). Sized down from Kenshi's
    factions to exactly what a pack phrase can name. Errors name the team."""
    fname = "teams.yaml"
    teams = settings["teams"]
    if not isinstance(teams, Node):
        fail(fname, "the file must be a group of named teams")
    ids = set(teams)
    for tid, t in teams.items():
        if not isinstance(t, Node):
            fail(f"{fname}: {tid}", "must be a row (name, allies, enemies), not a bare value")
        if not isinstance(t.get("name"), str) or not t["name"]:
            fail(f"{fname}: {tid}", "name must be a single-quoted display name")
        for k in ("allies", "enemies"):
            v = t.get(k)
            if not isinstance(v, list):
                fail(f"{fname}: {tid}", f"{k} must be a list of team ids - [allies] or []")
            for ref in v:
                if not isinstance(ref, str):
                    fail(f"{fname}: {tid}", f"{k} entries must be single-quoted team ids")
                if ref not in ids:
                    fail(f"{fname}: {tid}", f"{k}: '{ref}' is not a team in this file")
    return ids


# the closed AI vocabularies (AP1) - the runtime's exact sets
AI_BEHAVIORS = ("move_toward", "follow", "flee", "attack", "wander",
                "guard", "eat", "heal")
AI_CONDITIONS = ("health_below", "health_above", "hunger_above",
                 "target_within", "every")
AI_EVENTS = ("on_death", "on_touch", "on_spawn")
AI_TEAM_BEHAVIORS = ("move_toward", "follow", "flee", "eat", "heal")


def _ai_num(tokens, i, pack, phrase, what):
    """One bare number from a phrase at token i; returns (value, next_i)."""
    if i >= len(tokens):
        fail("ai_packs.yaml: " + pack, f"'{phrase}' - {what} needs a bare number")
    v = tokens[i]
    if not re.fullmatch(r"\d+(?:\.\d+)?", str(v)):
        fail(f"ai_packs.yaml: {pack}: '{phrase}'",
             f"{what} must be a bare number - got {v!r}")
    return (int(v) if "." not in str(v) else float(v)), i + 1


def _ai_cond(tokens, i, pack, phrase):
    """The 'when <condition>' tail of a phrase (starts at the condition id)."""
    if i >= len(tokens):
        fail(f"ai_packs.yaml: {pack}: '{phrase}'", "when needs a condition after it")
    cid = tokens[i]
    if cid not in AI_CONDITIONS:
        fail(f"ai_packs.yaml: {pack}: '{phrase}'",
             f"condition '{cid}' is not one - {', '.join(AI_CONDITIONS)} "
             f"(health_below 30, every 5s, ...)")
    if cid == "every":
        if i + 1 >= len(tokens) or not re.fullmatch(r"\d+s", str(tokens[i + 1])):
            fail(f"ai_packs.yaml: {pack}: '{phrase}'", "every needs seconds - every 5s")
        return
    _ai_num(tokens, i + 1, pack, phrase, f"condition {cid}")


def validate_ai_packs(settings, team_ids, entity_ids, assets):
    """settings/ai_packs.yaml (AP1): the brains - a pack is a priority-
    ordered list of behavior PHRASES plus event reactions, in the strict
    dialect (flow lists of single-quoted strings - the plan's 'conditions
    are phrases' made literal). The vocabulary is CLOSED; every team,
    cue, entity reference and number is validated, errors naming the
    pack and the phrase."""
    fname = "ai_packs.yaml"
    packs = settings["ai_packs"]
    if not isinstance(packs, Node):
        fail(fname, "the file must be a group of named packs")
    for pid, pk in packs.items():
        if not isinstance(pk, Node):
            fail(f"{fname}: {pid}", "must be a pack (name, behaviors, events), not a bare value")
        if not isinstance(pk.get("name"), str) or not pk["name"]:
            fail(f"{fname}: {pid}", "name must be a single-quoted display name")
        behaviors = pk.get("behaviors")
        if not isinstance(behaviors, list) or not behaviors:
            fail(f"{fname}: {pid}",
                 "behaviors must be a list of phrases - ['follow players distance 2'] "
                 "(list order IS the priority)")
        for phrase in behaviors:
            if not isinstance(phrase, str) or not phrase.strip():
                fail(f"{fname}: {pid}", "each behavior must be a single-quoted phrase")
            t = phrase.split()
            if t[0] not in AI_BEHAVIORS:
                fail(f"{fname}: {pid}: '{phrase}'",
                     f"'{t[0]}' is not a behavior - {', '.join(AI_BEHAVIORS)}")
            teams, i = [], 1
            while i < len(t):
                w = t[i]
                if w == "when":
                    _ai_cond(t, i + 1, pid, phrase)
                    i = len(t)
                    break
                if w in ("distance", "radius", "pause", "amount"):
                    _, i = _ai_num(t, i + 1, pid, phrase, w)
                    continue
                teams.append(w)
                i += 1
            for ref in teams:
                if ref not in team_ids:
                    fail(f"{fname}: {pid}: '{phrase}'",
                         f"team '{ref}' is not declared in teams.yaml")
            if t[0] in AI_TEAM_BEHAVIORS and not teams:
                fail(f"{fname}: {pid}: '{phrase}'",
                     f"{t[0]} needs a team - {t[0]} <team>")
        events = pk.get("events")
        if events is not None and not isinstance(events, Node):
            fail(f"{fname}: {pid}", "events must be a group - on_death / on_touch / on_spawn")
        if isinstance(events, Node):
            for ev, effects in events.items():
                if ev not in AI_EVENTS:
                    fail(f"{fname}: {pid}",
                         f"events: '{ev}' is not one - {', '.join(AI_EVENTS)}")
                if not isinstance(effects, list):
                    fail(f"{fname}: {pid}",
                         f"events.{ev} must be a list of effect phrases - ['drop gold 15']")
                for phrase in effects:
                    if not isinstance(phrase, str):
                        fail(f"{fname}: {pid}",
                             f"events.{ev} entries must be single-quoted phrases")
                    t = phrase.split()
                    if t[0] == "drop" and len(t) > 2 and t[1] == "gold":
                        _ai_num(t, 2, pid, phrase, "gold")
                    elif t[0] == "play_cue" and len(t) == 2:
                        cue = t[1]
                        if cue not in assets["audio"]:
                            fail(f"{fname}: {pid}: events.{ev}: '{phrase}'",
                                 f"cue '{cue}' is not in the audio manifest - declare it "
                                 f"under audio: in settings/audio.yaml")
                    elif t[0] == "spawn" and len(t) == 2:
                        if t[1] not in entity_ids:
                            fail(f"{fname}: {pid}: events.{ev}: '{phrase}'",
                                 f"spawn '{t[1]}' - no such entity in entities.yaml")
                    else:
                        fail(f"{fname}: {pid}: events.{ev}: '{phrase}'",
                             "effects are drop gold N / play_cue <cue> / spawn <id>")


def validate_sprites(settings, assets):
    """settings/sprites.yaml (RE3, the world layer): the sprite catalog -
    EXACTLY the shape the GameForge Assets page manages, so the editor
    authors what the runtime plays. The catalog carries three groups -
    families, models, statics - all three present, each a group (empty
    allowed; the Assets page refuses the file otherwise, and the build
    agrees with it). A family block's sub-maps are its clips (scalars
    like name are not clips); each clip declares first (default 1),
    frames (the count) and fps (default 4); the frame keys are computed
    the editor's way - family_clip_N (a clip named 'flick' numbers bare,
    family_N). Every computed key must exist in the graphics manifest -
    a clip naming a missing frame fails the build with the key named
    (bad art still cannot ship silently)."""
    fname = "sprites.yaml"
    tree = settings["sprites"]
    if not isinstance(tree, Node):
        fail(fname, "the file must be the sprite catalog (families, models, statics)")
    for group in ("families", "models", "statics"):
        if group not in tree:
            fail(fname, f"the catalog carries all three groups - {group}: is missing "
                        f"(empty allowed; the Assets page's own shape)")
        if not isinstance(tree[group], Node):
            fail(fname, f"{group}: must be a group of named entries (empty allowed)")
    fams = tree["families"]
    for fam, block in fams.items():
        if not isinstance(block, Node):
            fail(f"{fname}: {fam}", "must be a family block (its clips), not a bare value")
        for clip, meta in block.items():
            if not isinstance(meta, Node):
                continue                     # scalars (name, facing...) are not clips
            for k in ("first", "frames", "fps"):
                v = meta.get(k)
                if v is None:
                    continue
                if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                    fail(f"{fname}: {fam}.{clip}", f"{k} must be a bare whole number (>= 0)")
            first = meta.get("first", 1)
            if not isinstance(first, int) or first < 1:
                fail(f"{fname}: {fam}.{clip}", "first must be a bare whole number >= 1")
            n = meta.get("frames", 0)
            if not isinstance(n, int) or n < 0:
                fail(f"{fname}: {fam}.{clip}", "frames must be a bare whole number >= 0")
            fps = meta.get("fps", 4)
            if not isinstance(fps, int) or fps < 1:
                fail(f"{fname}: {fam}.{clip}", "fps must be a bare whole number >= 1")
            for num in range(first, first + n):
                key = f"{fam}_{num}" if clip == "flick" else f"{fam}_{clip}_{num}"
                if key not in assets["sprites"]:
                    fail(f"{fname}: {fam}.{clip}",
                         f"frame '{key}' is not in the graphics manifest - declare it under "
                         f"sprites: in settings/graphics.yaml (or fix the clip's frames)")


# ═══════════════════════════════ the build ════════════════════════════════

def _js(v):
    return json.dumps(v, ensure_ascii=False)


def read_engine(rel):
    path = os.path.join(HERE, ENGINE_DIR, rel)
    if not os.path.isfile(path):
        fail(f"engine/{rel}", "missing - the engine folder ships with the project; "
                             "it is never edited or removed")
    with open(path, encoding="utf-8") as f:
        return f.read()


def main(argv):
    check_only = "--check" in argv
    where = os.path.basename(PROJECT_FILE)

    # 1. project.yaml + version.txt
    project = parse_yaml(os.path.join(HERE, PROJECT_FILE))
    for k in ("name",):
        if not isinstance(project.get(k), str) or not project[k]:
            fail(where, f"{k} must be a single-quoted game name")
    settings_dir = project.get("settings", SETTINGS_DIR)
    if not isinstance(settings_dir, str):
        fail(where, "settings must be a single-quoted folder name")
    out_file = project.get("play_file", OUT_FILE)
    if not isinstance(out_file, str):
        fail(where, "play_file must be a single-quoted file name")
    fmt = project.get("format", 1)
    if fmt == "1" or fmt == "2":
        fail(where, "format must be a bare number (1 or 2), not single-quoted text")
    if fmt not in (1, 2):
        fail(where, f"format must be 1 or 2 - got {fmt!r}")
    if not os.path.isfile(os.path.join(HERE, VERSION_FILE)):
        fail(VERSION_FILE, "missing - the version stamp is required")
    version = open(os.path.join(HERE, VERSION_FILE), encoding="utf-8").read().strip()
    if not version:
        fail(VERSION_FILE, "empty")

    # 2. settings/*.yaml -> the tree, refs resolved
    sdir = os.path.join(HERE, settings_dir)
    if not os.path.isdir(sdir):
        fail(where, f"the settings folder {settings_dir!r} does not exist")
    settings = Node()
    for fname in sorted(os.listdir(sdir)):
        if not fname.endswith((".yaml", ".yml")) or fname.startswith("schema."):
            continue
        stem = fname.rsplit(".", 1)[0]
        if stem in settings:
            fail(fname, f"both {stem}.yaml and {stem}.yml exist - keep one")
        settings[stem] = parse_yaml(os.path.join(sdir, fname))
    if not settings:
        fail(settings_dir, "no .yaml files found")
    resolve_refs(settings)

    # 3. assets (the GameForge manifest format - optional)
    assets = load_assets(settings, settings)

    # 3b. the world layer's data sheets, when the project declares them
    if "entities" in settings:
        validate_entities(settings, assets)
    if "tiles" in settings:
        validate_tiles(settings, assets)
    if "levels" in settings:
        validate_levels(settings)
    if "sprites" in settings:
        validate_sprites(settings, assets)
    team_ids = validate_teams(settings) if "teams" in settings else set()
    if "ai_packs" in settings:
        entity_ids = set(settings.get("entities", Node()).keys()) \
            if isinstance(settings.get("entities"), Node) else set()
        validate_ai_packs(settings, team_ids, entity_ids, assets)

    # 4. engine sources (tokens resolve in css; js is engine-neutral).
    #    The world layer (scene, render) rides only with format: 2 -
    #    a v1 game's build stays byte-identical (the RE1 guarantee).
    css = [apply_tokens(read_engine(os.path.join("css", c)), settings, f"engine/css/{c}")
           for c in ENGINE_CSS]
    js = [read_engine(os.path.join("js", j)) for j in ENGINE_JS]
    if fmt == 2:
        js += [read_engine(os.path.join("js", j)) for j in ENGINE_JS_V2]

    # 5. game sources: index.html fragment + css + js, name-sorted, all tokenized
    gdir = os.path.join(HERE, GAME_DIR)
    if not os.path.isdir(gdir):
        fail(GAME_DIR, "missing - this game's code lives here")
    fragment = ""
    frag_path = os.path.join(gdir, "index.html")
    if os.path.isfile(frag_path):
        fragment = apply_tokens(open(frag_path, encoding="utf-8").read(),
                                settings, "game/index.html").strip()
    for fname in sorted(os.listdir(gdir)):
        if fname.endswith(".css"):
            css.append(apply_tokens(open(os.path.join(gdir, fname), encoding="utf-8").read(),
                                    settings, f"game/{fname}"))
    for fname in sorted(os.listdir(gdir)):
        if fname.endswith(".js"):
            js.append(apply_tokens(open(os.path.join(gdir, fname), encoding="utf-8").read(),
                                   settings, f"game/{fname}"))

    # 6. assemble one self-contained page (deterministic: same inputs, same bytes)
    page = "\n".join([
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="UTF-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">',
        f"<title>{project['name']}</title>",
        "<style>",
        *((c.rstrip() + "\n") for c in css),
        "</style>",
        "</head>",
        "<body>",
        '<div id="stage"><div id="frame">',
        fragment,
        f'<footer id="gf-footer">{project["name"]} \u00b7 {version}</footer>',
        "</div></div>",
        "<script>",
        f"const GAME = {_js({'name': project['name'], 'version': version})};",
        f"const DATA = {json.dumps(settings, ensure_ascii=False, separators=(',', ':'))};",
        f"const ASSETS = {json.dumps(assets, separators=(',', ':'))};",
        *js,
        "</script>",
        "</body>",
        "</html>",
        "",
    ])

    # 7. no token may survive the build unresolved
    left = TOKEN_RX.search(page)
    if left:
        fail("build", f"an unresolved token survived: {left.group(0)!r}")

    if check_only:
        print(f"OK - {project['name']} {version}: settings, refs, tokens and assets all check out "
              f"({len(settings)} settings files, {len(assets['sprites'])} sprites, "
              f"{len(assets['audio'])} cues)")
        return 0
    with open(os.path.join(HERE, out_file), "w", encoding="utf-8") as f:
        f.write(page)
    print(f"Built {out_file} - {project['name']} {version} "
          f"({os.path.getsize(os.path.join(HERE, out_file)):,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
