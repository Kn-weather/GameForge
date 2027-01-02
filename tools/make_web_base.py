#!/usr/bin/env python3
"""Build the GameForge Web base-project package (GFW3, 0.9.13).

The website (GFW2+GFW4) never regenerates the engine — it distributes
this package: the exact file set create_project() copies, assembled from
the repo's own engine/ + starter/ by this one tool. The package plus the
per-game substitutions (the save key) plus the parameterized files
(project.yaml, the three documents, version.txt, CHANGELOG.md) IS a
complete GameForge project — the parity the GFW1 fixtures pin and the
suite enforces here on every run.

Run from the repo root after any engine/starter change:

    python tools/make_web_base.py

Writes web/assets/base-project.v<t>.zip (deterministic: sorted entries,
fixed timestamps — regenerating with the same date reproduces the same
bytes) and web/assets/base-project.manifest.json (the package's name,
template version, GameForge version, the FORMAT.md fingerprint, the
build date, the SHA-256 and the file count). Bump TEMPLATE_VERSION when
the template's contents change meaningfully — the manifest's template
version is how the site knows which package it ships.
"""
import argparse
import datetime
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "build"))

import gameforge_newgame as ng   # noqa: E402  (path set above)
from gameforge_core import APP_VERSION   # noqa: E402

TEMPLATE_VERSION = 1
SAVE_KEY_TEMPLATE = "gameforge_starter_clicker_v1"   # what the web replaces
ZIP_EPOCH = (1980, 1, 1, 0, 0, 0)                    # fixed: byte-stable zips
MANIFEST_NAME = "base-project.manifest.json"


def package_files():
    """The package as {archive path: bytes}, sorted — exactly the files
    create_project() copies from the template (engine/, starter/) plus
    the two READMEs it writes, with the builder moved to the root and
    the empty asset folders kept as explicit directory entries."""
    out = {}

    def add_file(rel, src):
        out[rel] = Path(src).read_bytes()

    # the builder lands at the project root (create_project moves it
    # out of engine/ — the package ships it already moved)
    add_file("build.py", ROOT / "engine" / "build.py")
    # the engine folder without its build.py (and never a cache: a
    # __pycache__ created by an import must not ride the package)
    for p in sorted((ROOT / "engine").rglob("*")):
        rel = p.relative_to(ROOT / "engine").as_posix()
        if p.is_file() and rel != "build.py" and "__pycache__" not in rel:
            add_file("engine/" + rel, p)
    # the README create_project writes into engine/
    out["engine/README.md"] = ng.ENGINE_README.encode("utf-8")
    # the starter game and its settings (main.js carries the TEMPLATE
    # save key — the web substitutes the per-game key into it)
    for sub in ("game", "settings"):
        for p in sorted((ROOT / "starter" / sub).rglob("*")):
            if p.is_file():
                add_file(f"{sub}/" + p.relative_to(ROOT / "starter" / sub).as_posix(), p)
    # assets_src: the README create_project writes + the two empty
    # folders it creates (kept as directory entries so every unzip
    # reproduces them)
    out["assets_src/README.md"] = ng.ASSETS_README.encode("utf-8")
    return out


def package_dirs():
    """The explicit directory entries (the empty asset folders)."""
    return ["assets_src/", "assets_src/sprites/", "assets_src/audio/"]


def build_zip(dest, files=None, dirs=None):
    """Write the package deterministically: entries in sorted order,
    every timestamp fixed at the zip epoch, deflate compression."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    files = package_files() if files is None else files
    dirs = package_dirs() if dirs is None else dirs
    names = sorted(list(files) + list(dirs))
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for name in names:
            info = zipfile.ZipInfo(name, date_time=ZIP_EPOCH)
            if name in dirs:
                info.external_attr = 0o40755 << 16          # drwxr-xr-x
                info.compress_type = zipfile.ZIP_STORED     # a dir has no bytes
                z.writestr(info, b"")
            else:
                info.external_attr = 0o644 << 16            # -rw-r--r--
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, files[name])
    return dest


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build_manifest(package_path, date, files=None):
    """The manifest beside the package — everything the site (and the
    suite) checks before trusting the package."""
    files = package_files() if files is None else files
    return {
        "package": Path(package_path).name,
        "template_version": TEMPLATE_VERSION,
        "gameforge_version": APP_VERSION,
        "format_fingerprint": "sha256:" + sha256_file(ROOT / "engine" / "FORMAT.md"),
        "save_key_template": SAVE_KEY_TEMPLATE,
        "build_date": date,
        "package_sha256": "sha256:" + sha256_file(package_path),
        "file_count": len(files) + len(package_dirs()),
    }


def main():
    ap = argparse.ArgumentParser(description="Build the GameForge Web base-project package")
    ap.add_argument("--date", default=datetime.date.today().isoformat(),
                    help="the build date recorded in the manifest (override for "
                         "reproducible regeneration: pass the committed manifest's date)")
    ap.add_argument("--out", default=str(ROOT / "web" / "assets"),
                    help="the output folder (default: web/assets)")
    args = ap.parse_args()
    out = Path(args.out)
    files = package_files()
    pkg = build_zip(out / f"base-project.v{TEMPLATE_VERSION}.zip", files)
    manifest = build_manifest(pkg, args.date, files)
    (out / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {pkg} ({manifest['file_count']} entries)")
    print(f"wrote {out / MANIFEST_NAME}")
    print(f"  sha256 {manifest['package_sha256']}")


if __name__ == "__main__":
    main()
