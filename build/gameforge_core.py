"""GameForge core — the data layer, no Qt: the version, the user-folder
paths, the shared YAML instance, the strict {dotted.ref} dialect that makes
loading and saving round-trip byte-for-byte, and the two storage classes —
Doc (one YAML file with its undo history) and Profile (the per-folder
project settings kept outside the game folder)."""
import copy, hashlib, io, re
from pathlib import Path
from ruamel.yaml import YAML
from ruamel.yaml.scalarstring import SingleQuotedScalarString

yaml = YAML()
yaml.preserve_quotes = True
yaml.width = 4096
yaml.indent(sequence=4, offset=2)      # list dashes sit two under their key

HOME = Path.home() / "GameForge"
BACKUPS = Path.home() / "GameForgeBackups"
CONFIG = HOME / "config.yaml"
PROFILES = HOME / "profiles"
LOGS = HOME / "logs"
APP_VERSION = "0.10.8"

# ── the {dotted.ref} dialect: some games read bare refs as values ───────────
REF_RX = re.compile(r"\{([a-z0-9_]+(?:\.[a-z0-9_]+){2})\}")
MARK_RX = re.compile(r"<<REF:([a-z0-9_]+(?:\.[a-z0-9_]+){2})>>")
LOOSE_REF_RX = re.compile(r"\{([a-z0-9_]+(?:\.[a-z0-9_]+)+)\}")   # any dotted shape

def ref_note_lines(text):
    """Bare-ref shapes the marker does NOT cover (2- or 4+-part refs, list
    positions). Warning-only: the file loads and saves exactly as before —
    the owner is told, nothing is rewritten."""
    out = []
    for i, line in enumerate(mark_refs(text).splitlines(), 1):
        if line.lstrip().startswith("#"): continue
        for m in LOOSE_REF_RX.finditer(line):
            out.append((i, m.group(1)))
    return out

def mark_refs(text):
    """Bare {a.b.c} values become quoted markers so YAML sees plain strings."""
    return re.sub(r"(?m)^(\s*-?\s*[A-Za-z_]\w*:\s+)\{([a-z0-9_]+(?:\.[a-z0-9_]+){2})\}(\s*(?:#.*)?)$",
                  r"\1'<<REF:\2>>'\3", text)

def unmark_refs(text):
    # ruamel always writes the forced single quotes around the marker, and
    # only mark_refs/convert ever create markers, so this form is unambiguous
    return re.sub(r"'<<REF:([a-z0-9_]+(?:\.[a-z0-9_]+){2})>>'", r"{\1}", text)

def display(v):
    """The text the editor shows for a stored value."""
    s = str(v)
    m = MARK_RX.fullmatch(s)
    return "{" + m.group(1) + "}" if m else s

# ── G5 (0.9.11): link checks — a broken {a.b.c} is flagged before build ───
def ref_of(value):
    """The a.b.c inside a stored ref value, or None."""
    m = MARK_RX.fullmatch(str(value))
    return m.group(1) if m else None

def walk_refs(node, path=()):
    """Yield (dotted-path, ref) for every live-ref value in the tree."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield from walk_refs(v, path + (str(k),))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from walk_refs(v, path + (str(i),))
    else:
        r = ref_of(node)
        if r:
            yield ".".join(path), r

def resolve_ref(docs, ref):
    """Does {file.entry.field} resolve against the folder's docs? Returns
    (ok, why-not). The file part matches a doc stem; entry.field walks the
    doc's tree the same way the entry list does (groups included)."""
    parts = ref.split(".")
    if len(parts) != 3:
        return False, "not the 3-part file.entry.field shape"
    stem, rest = parts[0], tuple(parts[1:])
    doc = next((d for d in docs if d.path.stem == stem and not d.error), None)
    if doc is None:
        return False, f"no {stem}.yaml in the folder"
    node = doc.data
    for k in rest:
        if not isinstance(node, dict) or k not in node:
            return False, f"{stem}.yaml has no {'.'.join(rest)} ({'.'.join(rest[:rest.index(k)+1])} missing)"
        node = node[k]
    return True, ""

def check_refs(docs):
    """Every broken live ref in the folder: [(file, dotted-path, ref, why)]."""
    broken = []
    for d in docs:
        if d.error:
            continue
        for path, ref in walk_refs(d.data):
            ok, why = resolve_ref(docs, ref)
            if not ok:
                broken.append((d.path.name, path, ref, why))
    return broken

def dump(data):
    out = io.StringIO(); yaml.dump(data, out); return unmark_refs(out.getvalue())

def convert(old, text):
    """Typed text -> the value to store. Text is stored single-quoted (the
    strict dialect most games read), and {a.b.c} typing becomes a live ref."""
    t = text.strip()
    m = REF_RX.fullmatch(t)
    if m:
        return SingleQuotedScalarString("<<REF:" + m.group(1) + ">>")
    if text == "" and old is None:
        return None
    if isinstance(old, int) and not isinstance(old, bool):
        return int(text)
    if isinstance(old, float):
        return float(text)
    return SingleQuotedScalarString(text)

def blank(v):
    if isinstance(v, dict): return {k: blank(x) for k, x in v.items()}
    if isinstance(v, list): return []
    if isinstance(v, str): return SingleQuotedScalarString("")
    return None if v is None else False if isinstance(v, bool) else 0.0 if isinstance(v, float) else 0

def used(node, found):
    """Every field name in the file, with the values it has."""
    pairs = node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else ()
    for k, v in pairs:
        if isinstance(node, dict): found.setdefault(str(k), []).append(v)
        used(v, found)
    return found

def label_of(value, fields):
    """A short name for the entity list: the id's own name/title field."""
    if isinstance(value, dict):
        for f in fields:
            v = value.get(f)
            if isinstance(v, str) and v.strip() and "\n" not in v:
                return display(v)
    return None

def is_group(v):
    return isinstance(v, dict) and bool(v) and all(isinstance(x, dict) for x in v.values())

def lookup(data, path):
    for k in path: data = data[k]
    return data

class Doc:
    def __init__(self, path):
        self.path, self.error, self.data, self.undo, self.redo = path, "", {}, [], []
        self.ref_notes = []
        try:
            if not path.exists():          # a brand-new file, not written yet
                self.disk = None
                raise StopIteration
            self.disk = path.read_bytes()
            data = yaml.load(mark_refs(self.disk.decode("utf-8-sig")))
            if data is not None and not isinstance(data, dict):
                raise ValueError("The top level must be named entries (key: value).")
            self.data = data if data is not None else {}
        except StopIteration:
            self.clean = ""                # new file: dirty until saved
        except Exception as e:
            self.error = str(e)
        if not self.error and self.disk is not None:
            self.clean = dump(self.data)
            self.ref_notes = ref_note_lines(self.disk.decode("utf-8-sig"))
        self.original = copy.deepcopy(self.data)
    def dirty(self): return not self.error and dump(self.data) != self.clean
    def remember(self):
        self.undo.append(copy.deepcopy(self.data)); self.redo.clear()

class Profile:
    """Per-folder settings, stored OUTSIDE the game folder (a stray file there
    can break a game's repo hygiene). Auto-detects the project: since 0.9.10
    (G1) a project.yaml beside the settings folder is authoritative — the
    GameForge project format every New game… project and every engine-built
    game carries; the old build.py + index.html heuristic remains the
    fallback (Rogue Tyrants has no project.yaml)."""
    def __init__(self, folder):
        self.folder = folder
        self.load_error = ""
        self.tag = hashlib.sha1(str(folder.resolve()).encode()).hexdigest()[:6]
        self.path = PROFILES / f"{folder.name}-{self.tag}.yaml"
        self.game, self.build_cmd, self.build_dir, self.play, self.enums, self.labels = "", "", "", "", {}, {}
        self.auto_build = False              # VE4: opt-in — Save all builds too
        self.detect()
        self.load()
    def detect(self):
        parent = self.folder.parent
        pj = parent / "project.yaml"
        if pj.is_file():
            try:
                d = yaml.load(pj.read_text(encoding="utf-8")) or {}
            except Exception:
                d = {}
            if isinstance(d.get("name"), str) and d["name"]:
                self.game = d["name"]
            if isinstance(d.get("build_command"), str) and d["build_command"]:
                self.build_cmd = d["build_command"]
            if isinstance(d.get("build_folder"), str) and d["build_folder"]:
                self.build_dir = str(parent / d["build_folder"])
            if isinstance(d.get("play_file"), str) and d["play_file"]:
                self.play = str(parent / d["play_file"])
            if not self.build_dir:
                self.build_dir = str(parent)
        elif (parent / "build.py").is_file():
            self.game = parent.name
            self.build_dir = str(parent)
            self.build_cmd = "python build.py"
            if (parent / "index.html").is_file(): self.play = str(parent / "index.html")
    def load(self):
        if not self.path.is_file(): return
        try:
            d = yaml.load(self.path.read_text(encoding="utf-8")) or {}
            for k in ("game", "build_cmd", "build_dir", "play"):
                if d.get(k): setattr(self, k, str(d[k]))
            if isinstance(d.get("enums"), dict): self.enums = d["enums"]
            if isinstance(d.get("labels"), dict): self.labels = d["labels"]
            self.auto_build = bool(d.get("auto_build"))   # VE4
        except Exception as e:
            self.load_error = str(e)      # W10: a damaged profile is reported, not silent
    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        out = io.StringIO(); yaml.dump({"game": self.game, "build_cmd": self.build_cmd,
            "build_dir": self.build_dir, "play": self.play,
            "auto_build": self.auto_build,
            "enums": self.enums or {}, "labels": self.labels or {}}, out)
        self.path.write_text(out.getvalue(), encoding="utf-8")
    def label_fields(self, doc):
        return [str(x) for x in self.labels.get(doc.path.stem, [])] or ["name", "title"]
