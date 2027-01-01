"""The Assets page (0.9) — the game's art & sound manifest as a no-code
loop. The module-level helpers mirror the game build's own checks (PNG
signature + IHDR dimensions, OGG/WAV signatures, the family classification,
the manifest row shape); AssetsMixin is the Main window's half — the
grouped tree, the per-key panel with the live preview, Replace file… (the
copy into assets_src/ under the key's own path; the key never changes) and
Add new key… (a clip frame, a static or a cue, under the build's name
rules)."""
import re
import shutil
from pathlib import Path
from ruamel.yaml.comments import CommentedMap
from ruamel.yaml.scalarstring import SingleQuotedScalarString
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (QFileDialog, QInputDialog, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QTreeWidgetItem)
from gameforge_core import display
from gameforge_log import LOG

# ── 0.9: the Assets page — the no-code swap over the game's asset manifests ──
PNG_SIG = b"\x89PNG\r\n\x1a\n"
ASSET_KEY_RX = re.compile(r"[a-z0-9_]+")        # pack keys are snake_case

def png_wh(data):
    """(width, height) for real PNG bytes, else None — the same signature +
    IHDR check the game's build runs (a renamed or truncated file refuses)."""
    if len(data) < 24 or not data.startswith(PNG_SIG) or data[12:16] != b"IHDR":
        return None
    w = int.from_bytes(data[16:20], "big")
    h = int.from_bytes(data[20:24], "big")
    return (w, h) if w > 0 and h > 0 else None

def audio_fmt(data):
    """'ogg' or 'wav' for real audio bytes, else None."""
    if data[:4] == b"OggS": return "ogg"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE": return "wav"
    return None

def family_of(key, families):
    """The family a sprite key belongs to (longest prefix wins — the build's
    own classification), or None for a bare static."""
    for fam in sorted(families, key=len, reverse=True):
        if key.startswith(fam + "_"): return fam
    return None

def clip_map(fam_block):
    """A family block's clips (the sub-maps), in file order — 'facing' and
    other scalars are not clips."""
    return {k: v for k, v in fam_block.items() if isinstance(v, dict)}

def frame_keys(fam, clips):
    """The frame keys a family's clips declare, in file order — the flick
    fixture shape numbers its frames bare (flame_1, not flame_flick_1)."""
    out = []
    for clip, meta in clips.items():
        first = int(meta.get("first", 1) or 1)
        n = int(meta.get("frames", 0) or 0)
        out += [f"{fam}_{k}" if clip == "flick" else f"{fam}_{clip}_{k}"
                for k in range(first, first + n)]
    return out

def new_row(fields):
    """A fresh manifest row in the strict dialect (quoted text, bare numbers)
    with no file position — exactly the shape a duplicated entry gets."""
    row = CommentedMap()
    for k, v in fields.items():
        row[k] = v
    row.lc.line = row.lc.col = None
    return row

class AssetsMixin:
    """The Assets-page half of the Main window: fills the grouped tree,
    draws the per-key panel and runs Replace file… / Add new key…."""

    # ── 0.9: the Assets page — the game's art & sound, no code ───────────
    def doc_by_name(self, name):
        return next((d for d in self.docs if d.path.name == name and not d.error), None)
    def asset_docs(self):
        """(graphics, audio, sprites) — the manifests the Assets page reads.
        G1 (0.9.10): the page opens for ANY GameForge-format project —
        graphics.yaml (a sprites: group of rows) and/or audio.yaml (an
        audio: group of rows), at least one present and well-shaped.
        sprites.yaml (families/models/statics) is optional: present, it
        turns on the family/model/static grouping (Rogue Tyrants' shape);
        absent, sprite keys list flat and everything still swaps. A member
        can be None — every reader guards. A broken or foreign-shaped
        manifest still means no page (C1/C5: that is the YAML tabs'
        problem to fix, with the build's error to guide)."""
        g, a, s = (self.doc_by_name("graphics.yaml"), self.doc_by_name("audio.yaml"),
                   self.doc_by_name("sprites.yaml"))
        ok_g = g is not None and isinstance(g.data.get("sprites"), dict)
        ok_a = a is not None and isinstance(a.data.get("audio"), dict)
        if not (ok_g or ok_a):
            return None
        # an EMPTY families/models/statics (`statics:` with no rows) is a
        # fresh catalog; a file whose keys are MISSING (a foreign shape)
        # still refuses — the C1 rule, kept
        ok_s = s is None or all(k in s.data and (s.data[k] is None or isinstance(s.data[k], (dict, list)))
                                for k in ("families", "models", "statics"))
        if not ok_s:
            return None
        return (g if ok_g else None, a if ok_a else None, s)
    def on_assets(self):
        return self.assets_ok and self.tabs.currentIndex() == len(self.docs)
    def repo_root(self):
        """The game root that holds build.py, assets_src/ and index.html —
        the settings folder's parent (the auto-detected layout)."""
        return self.folder.parent
    def asset_selection(self):
        item = self.names.currentItem()
        data = item.data(0, Qt.UserRole) if item else None
        return (data[1], data[2]) if data and data[0] == "asset" else None
    def assets_only(self, what):
        QMessageBox.information(self, what, f"{what} works on the YAML tabs — the Assets page "
                                            f"edits art through its own buttons.")

    def _audio_channels(self, au):
        """The channels the cues declare, music first then the rest sorted
        (RT's music/effects order is preserved; engine games declare
        music/sfx)."""
        found = {str(r.get("channel")).strip() or "sfx"
                 for r in au.values() if isinstance(r, dict)}
        return (["music"] if "music" in found else []) + sorted(found - {"music"})

    def fill_assets(self, select=None):
        """The Assets tree: the manifest grouped like the game's inventory
        docs — sprite families, party models, statics, then audio by
        channel. G1 (0.9.10): without sprites.yaml the families/models/
        statics groups don't appear and sprite keys list flat; without a
        manifest that side is simply absent."""
        self._stop_anim()                              # G5: the panel is rebuilding
        trio = self.asset_docs()
        if not trio: return
        gfx, aud, spr = trio
        if select is None:
            sel = self.asset_selection()
            select = sel[1] if sel else None
        self.fields.clear()
        self.names.blockSignals(True); self.names.clear()
        au = aud.data["audio"] if aud else {}
        sp = dict(spr.data) if spr else None
        if sp is not None:                      # empty catalogs parse as None
            for k in ("families", "models", "statics"):
                sp[k] = sp.get(k) or {}
        text = self.search.text().lower()
        def leaf(parent, kind, key):
            if text and text not in key.lower(): return None
            item = QTreeWidgetItem(parent, [key])
            item.setData(0, Qt.UserRole, ("asset", kind, key))
            self.paint_asset(item, gfx, aud, key)
            return item
        def group(caption, kind, name=None, expanded=False):
            item = QTreeWidgetItem(self.names.invisibleRootItem(), [caption])
            item.setData(0, Qt.UserRole, ("assetgroup", kind, name))
            item.setExpanded(expanded)
            return item
        if sp is not None:
            fams = sp["families"]
            top = group(f"Sprite families ({len(fams)})", "family")
            for fam, block in fams.items():
                clips = clip_map(block)
                fit = QTreeWidgetItem(top, [f"{fam}  —  " + " ".join(
                    f"{c}({clips[c].get('frames')})" for c in clips)])
                fit.setData(0, Qt.UserRole, ("assetgroup", "family", fam))
                for key in frame_keys(fam, clips): leaf(fit, "frame", key)
            models = sp["models"]
            mtop = group(f"Party models ({len(models)})", "models")
            for mid, m in models.items():
                fam = display(m.get("family", ""))
                mit = QTreeWidgetItem(mtop, [f"{mid}  —  {fam}"])
                mit.setData(0, Qt.UserRole, ("assetgroup", "models", mid))
                if fam in fams:
                    for key in frame_keys(fam, clip_map(fams[fam])): leaf(mit, "frame", key)
            stats = sp["statics"]
            stop = group(f"Statics ({len(stats)})", "statics")
            for key in stats: leaf(stop, "static", key)
        elif gfx is not None:
            keys = list(gfx.data["sprites"])
            flat = group(f"Sprites ({len(keys)})", "sprites_flat")
            for key in keys: leaf(flat, "static", key)
        if au:
            for ch in self._audio_channels(au):
                keys = [k for k, row in au.items() if isinstance(row, dict)
                        and (str(row.get("channel")).strip() or "sfx") == ch]
                atop = group(f"Audio · {ch} ({len(keys)})", "audio")
                for key in keys: leaf(atop, "audio", key)
        self.names.blockSignals(False)
        chosen = None
        if select:
            for item in self.names.findItems("*", Qt.MatchWildcard | Qt.MatchRecursive):
                data = item.data(0, Qt.UserRole)
                if data and data[0] == "asset" and data[2] == select:
                    chosen = item; break
        if chosen:
            self.names.setCurrentItem(chosen); self.show_asset()
        else:
            self.show_asset()
        self.title()
    def paint_asset(self, item, gfx, aud, key):
        doc = aud if (aud is not None and key in aud.data["audio"]) else gfx
        if doc is None:
            return
        group_name = "audio" if doc is aud else "sprites"
        try: old = doc.original[group_name][key]
        except (KeyError, TypeError):
            return item.setForeground(0, QColor("#2e9e44"))   # a brand-new key
        if doc.data[group_name][key] != old:
            item.setForeground(0, QColor("#d97706"))          # a swapped row

    # ── G5 (0.9.11): the animation previewer ─────────────────────────────
    # ONE timer per window, created once and never re-created, wired to a
    # bound method. The mid-session abort this guards against turned out to
    # be panel widgets' lambdas capturing the window (see button() below) —
    # per-selection timers were never the culprit, but a single clock whose
    # timeout lands on a bound method is still the shape that cannot dangle.
    def _anim_clock(self):
        t = getattr(self, "_anim_clock_timer", None)
        if t is None:
            t = QTimer(self)
            t.timeout.connect(self._anim_tick)
            self._anim_clock_timer = t
        return t

    def _anim_tick(self):
        lab = getattr(self, "_anim_lab", None)
        frames = getattr(self, "_anim_frames", None)
        if lab is None or not frames:
            return self._anim_clock().stop()
        self._anim_i = (getattr(self, "_anim_i", 0) + 1) % len(frames)
        lab.setPixmap(frames[self._anim_i])

    def _stop_anim(self):
        self._anim_clock().stop()
        self._anim_lab = None
        self._anim_frames = None

    def _anim_preview(self, gfx, fam, clips):
        """Play the family's preferred clip (idle, else the first) at its
        declared fps — the frames flip right in the panel, so the owner sees
        the animation without building. Frames whose PNG is missing are
        skipped; a single frame shows as a static preview."""
        clip = next((c for c in ("idle", "walk", "attack") if c in clips), next(iter(clips), None))
        if clip is None or gfx is None:
            return
        keys = frame_keys(fam, {clip: clips[clip]})
        frames = []
        root = self.repo_root()
        for key in keys:
            e = gfx.data["sprites"].get(key)
            src = root / str(e.get("file", "")) if isinstance(e, dict) else None
            pm = QPixmap(str(src)) if src and src.is_file() else None
            if pm is not None and not pm.isNull():
                frames.append(pm.scaled(220, 220, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        meta = clips[clip]
        row = QTreeWidgetItem(self.fields, [f"{clip} (animated)"])
        lab = QLabel(f"{len(frames)} frame(s) on disk")
        self.fields.setItemWidget(row, 1, lab)
        if len(frames) < 2:
            if frames:
                lab.setPixmap(frames[0])
            return
        fps = max(1, int(meta.get("fps", 4) or 4))
        self._anim_lab = lab
        self._anim_frames = frames
        self._anim_i = 0
        self._anim_clock().start(max(20, 1000 // fps))   # the clip's own speed (capped)

    def show_asset(self):
        """The right panel: a key's file, size, format and preview, with the
        Replace button; a group node explains itself and offers Add new key."""
        self._stop_anim()                             # G5: one animation at a time
        trio = self.asset_docs()
        if not trio: return
        gfx, aud, spr = trio
        item = self.names.currentItem()
        data = item.data(0, Qt.UserRole) if item else None
        if data is None: return
        self.fields.clear()
        def row(label, value=""):
            r = QTreeWidgetItem(self.fields, [label, str(value)])
            return r
        def button(caption, kind, name=None):
            r = QTreeWidgetItem(self.fields, [""])
            b = QPushButton(caption)
            # 0.9.11 (G5): the click goes through a bound method, never a
            # lambda capturing the window. The tree's clear() C++-deletes this
            # button at every tab switch; a lambda connection survives it as
            # a zombie that aborts a later event loop (a mid-session Bus
            # error). A QObject-to-QObject connection Qt cleans up itself.
            b.clicked.connect(self.panel_button)
            b._gf = (kind, name)
            self.fields.setItemWidget(r, 1, b)
        if data[0] == "assetgroup":
            kind, name = data[1], data[2]
            if kind == "sprites_flat":
                row("The sprite keys", f"{len(gfx.data['sprites'])} keys, ungrouped — sprites.yaml "
                                       f"declares the families that group them; every key still swaps. "
                                       f"(Adding keys needs sprites.yaml.)")
            elif kind == "family":
                if spr is None: return
                if name is None:
                    row("The animation families", f"{len(spr.data['families'])} families — pick a frame to replace its art.")
                else:
                    block = spr.data["families"][name]
                    clips = clip_map(block)
                    row("Family", name)
                    row("Facing", display(block.get("facing", "west")) if "facing" in block else "west")
                    row("Clips", ", ".join(f"{c} ×{clips[c].get('frames')} @{clips[c].get('fps')}fps"
                                             for c in clips))
                    self._anim_preview(gfx, name, clips)     # G5: the clip plays right here
                button("Add new key…  (a new frame for a clip)", "frame", name)
            elif kind == "models":
                if spr is None: return
                row("The party models", "the nine runtime ids, each bound to its pack family in sprites.yaml")
                for mid, m in spr.data["models"].items():
                    row(" " + mid, "→ " + display(m.get("family", "")))
                row("", "A new model binding is a sprites.yaml edit — duplicate one there.")
            elif kind == "statics":
                if spr is None: return
                row("The statics", f"{len(spr.data['statics'])} single-image keys — the closed catalog")
                button("Add new key…  (a new static)", "static")
            else:
                if aud is None: return
                au = aud.data["audio"]
                for ch in self._audio_channels(au):
                    row(f"{ch} channel", f"{sum(1 for r in au.values() if isinstance(r, dict) and (str(r.get('channel')).strip() or 'sfx') == ch)} cues")
                button("Add new key…  (a new cue)", "audio")
            self.fields.expandAll()
            return
        kind, key = data[1], data[2]
        if kind == "audio" and aud is None: return
        if kind != "audio" and gfx is None: return
        doc, group_name = (aud, "audio") if kind == "audio" else (gfx, "sprites")
        entry = doc.data[group_name].get(key)
        if entry is None:
            return row("Missing", f"{key} has no manifest row — the build will refuse.")
        if not isinstance(entry, dict):
            return row("Unreadable", f"{key}'s manifest row is not a mapping — the build will refuse it.")
        head = QTreeWidgetItem(self.fields, ["ID"])
        ident = QLineEdit(key); ident.setReadOnly(True)
        self.fields.setItemWidget(head, 1, ident)
        row("File", display(entry.get("file", "")))
        raw_size = entry.get("size", 0)
        size = raw_size if isinstance(raw_size, int) and not isinstance(raw_size, bool) else 0
        src = self.repo_root() / str(entry.get("file", ""))
        disk = src.stat().st_size if src.is_file() else None
        note = f"  —  the file on disk is {disk:,}" if disk is not None and disk != size else ""
        row("Size", f"{size:,} bytes{note}")
        if kind == "audio":
            row("Format · channel", f"{display(entry.get('format', ''))} · {display(entry.get('channel', ''))}")
        else:
            row("Format", display(entry.get("format", "")))
        if src.is_file():
            data_bytes = src.read_bytes()
            if kind != "audio":
                wh = png_wh(data_bytes)
                if wh:
                    pm = QPixmap(str(src))
                    if not pm.isNull():
                        r = QTreeWidgetItem(self.fields, ["Preview"])
                        lab = QLabel()
                        lab.setPixmap(pm.scaled(220, 220, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                        self.fields.setItemWidget(r, 1, lab)
                        row("Dimensions", f"{wh[0]} × {wh[1]} px")
                else:
                    row("Preview", "the file does not decode as a PNG — the build will refuse it")
        else:
            row("File status", "missing — the build will refuse this key")
        button("Replace file…", "replace")
        self.fields.expandAll()

    def panel_button(self):
        """The Assets panel's one click handler — every panel button lands
        here, with its payload riding the button itself (see button() above:
        bound methods only, so no connection outlives its sender)."""
        kind, name = self.sender()._gf
        if kind == "replace":
            self.replace_file()
        else:
            self.add_asset_key(kind, name)
    # ── 0.9: Replace file… / Add new key… — the no-code art & sound swap ───
    def asset_dest(self, kind, key, fmt, spr):
        """Where a swap lands: assets_src/ under the key's own path (the
        owner's tools/ library files are never overwritten — a key that
        pointed at a tools/ source is repointed at its own assets_src copy)."""
        if kind == "audio":
            return f"assets_src/audio/{key}.{fmt}"
        fam = family_of(key, spr.data["families"])
        return f"assets_src/sprites/{fam or 'statics'}/{key}.{fmt}"

    def replace_file(self):
        self.commit()
        if not self.on_assets():
            return QMessageBox.information(self, "Replace file",
                "That one lives on the Assets tab — the art & sound page.")
        sel = self.asset_selection()
        if not sel:
            return QMessageBox.information(self, "Replace file", "Pick a key on the left first.")
        trio = self.asset_docs()
        if not trio: return
        gfx, aud, spr = trio
        kind, key = sel
        if kind == "audio" and aud is None: return
        if kind != "audio" and gfx is None: return
        doc, group_name = (aud, "audio") if kind == "audio" else (gfx, "sprites")
        entry = doc.data[group_name].get(key)
        if entry is None:
            return QMessageBox.warning(self, "Replace file", f"{key} has no manifest row.")
        if not isinstance(entry, dict):
            return QMessageBox.warning(self, "Replace file", f"{key}'s manifest row is not a mapping.")
        fmt = display(entry.get("format", ""))
        root = self.repo_root()
        cur = root / str(entry.get("file", ""))
        flt = ("PNG image (*.png)" if group_name == "sprites"
               else f"{'OGG' if fmt == 'ogg' else 'WAV'} audio (*.{fmt})")
        start = str(cur.parent) if cur.is_file() else str(root)
        path, _ = QFileDialog.getOpenFileName(self, f"Replace {key} — pick the new {fmt.upper()}", start, flt)
        if not path: return
        data = self.read_picked(path, "Not replaced")
        if data is None: return
        if group_name == "sprites":
            wh = png_wh(data)
            if wh is None:
                return QMessageBox.warning(self, "Not replaced",
                    "That file's bytes are not a readable PNG — nothing was changed.")
        else:
            if audio_fmt(data) != fmt:
                return QMessageBox.warning(self, "Not replaced",
                    f"That file's bytes are not a readable .{fmt} — nothing was changed.")
            wh = None
        dest_rel = self.asset_dest(kind, key, fmt, spr)
        dest = root / dest_rel
        if Path(path).resolve() == dest.resolve():   # 0.9.1 (C4): the same-file pick is a no-op, not a crash
            return QMessageBox.information(self, "Replace file",
                f"That is already the file behind {key} — nothing to change.")
        raw_old = entry.get("size", 0)
        old = raw_old if isinstance(raw_old, int) and not isinstance(raw_old, bool) else 0
        new = len(data)
        size_note = f"  ·  {wh[0]}×{wh[1]} px" if wh else ""
        warn = ("\n\nHeads-up: that is a big file for the pack — the game embeds "
                "it as base64." if new > 4 * old or new > 262144 else "")
        if QMessageBox.question(self, "Replace file",
                f"Replace the {fmt.upper()} behind {key}?\n\n"
                f"Now:  {display(entry.get('file', ''))}  ({old:,} bytes)\n"
                f"New:  {dest_rel}  ({new:,} bytes{size_note}){warn}\n\n"
                f"The key never changes — Save all (Ctrl+S), then Build (Ctrl+B)."
                ) != QMessageBox.Yes:
            return
        if self.copy_asset(path, dest) is False: return
        doc.remember(); self.last_asset_doc = doc
        entry["file"] = SingleQuotedScalarString(dest_rel)
        entry["size"] = new
        self.fill_assets(select=key); self.title()
        self.statusBar().showMessage(f"Replaced {key} — Save all (Ctrl+S), then Build (Ctrl+B).", 8000)
        LOG.info("replace", file=key, detail=f"{new:,} bytes -> {dest_rel}")

    def read_picked(self, path, what):
        """0.9.1 (C4): reading the picked file can fail (locked, vanished) —
        a clear refusal instead of an unhandled exception."""
        try:
            return Path(path).read_bytes()
        except OSError as e:
            QMessageBox.warning(self, what, f"The picked file could not be read: {e}")
            LOG.error("read", file=Path(path).name, detail=str(e))
            return None

    def copy_asset(self, src, dest):
        """0.9.1 (C4): the copy behind Replace/Add. Returns True on success,
        None when the pick is already the destination (nothing to copy),
        False on a filesystem error (refused, nothing changed, logged)."""
        dest = Path(dest)
        if Path(src).resolve() == dest.resolve():
            return None
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
        except (OSError, shutil.SameFileError) as e:
            QMessageBox.warning(self, "Not saved",
                f"The file could not be copied: {e}\nNothing was changed.")
            LOG.error("copy", file=dest.name, detail=str(e))
            return False
        return True

    def ok_new_key(self, name, doc, group_name, spr=None):
        """The build's own name rules, checked before anything is written:
        snake_case, no collision, and a static may not look like a family
        frame (the catalog classifies by prefix — a static named bat_x would
        ride the wrong bucket)."""
        if not ASSET_KEY_RX.fullmatch(name):
            QMessageBox.warning(self, "Not added", "Keys are lowercase snake_case (a-z, 0-9, _).")
            return False
        if name in doc.data[group_name]:
            QMessageBox.warning(self, "Not added", f"{name} already exists.")
            return False
        if spr is not None:
            fam = family_of(name, spr.data["families"])
            if fam is not None:
                QMessageBox.warning(self, "Not added",
                    f"{name} looks like a frame of the {fam} family ({fam}_…) — statics use bare names.")
                return False
        return True

    def add_asset_key(self, kind=None, fam=None):
        self.commit()
        if not self.on_assets():
            return QMessageBox.information(self, "Add new key",
                "That one lives on the Assets tab — the art & sound page.")
        trio = self.asset_docs()
        if not trio: return
        gfx, aud, spr = trio
        root = self.repo_root()
        added = None
        # G1 (0.9.10): the shapes degrade to what the manifests support —
        # a new frame needs sprites.yaml's families, a new static needs its
        # closed statics catalog (both also need graphics.yaml); a new cue
        # needs audio.yaml. A flat-sprite project (graphics.yaml without
        # sprites.yaml) offers statics and cues only.
        can = {"frame": spr is not None and gfx is not None,
               "static": spr is not None and gfx is not None,
               "audio": aud is not None}
        labels = {"frame": "Sprite — a new frame for a family's clip",
                  "static": "Sprite — a new static",
                  "audio": "Audio — a new cue"}
        if kind is not None and not can[kind]:
            return QMessageBox.information(self, "Add new key",
                f"That shape needs the manifest this project doesn't declare "
                f"({'sprites.yaml' if kind != 'audio' else 'audio.yaml'}) — nothing was added.")
        if kind is None:
            kinds = [labels[k] for k in ("frame", "static", "audio") if can[k]]
            if not kinds:
                return QMessageBox.information(self, "Add new key",
                    "No manifest supports adding keys here.")
            pick, ok = QInputDialog.getItem(self, "Add new key", "What kind of asset?", kinds, 0, False)
            if not ok: return
            kind = next(k for k, v in labels.items() if v == pick)
        if kind == "frame":
            fams = list(spr.data["families"])
            if fam is None or fam not in fams:
                fam, ok = QInputDialog.getItem(self, "Add new key", "Family:", fams, 0, False)
                if not ok: return
            clips = clip_map(spr.data["families"][fam])
            clip, ok = QInputDialog.getItem(self, "Add new key", f"Which of {fam}'s clips gets the new last frame?",
                                            list(clips), 0, False)
            if not ok: return
            meta = clips[clip]
            first = int(meta.get("first", 1) or 1)
            have = int(meta.get("frames", 0) or 0)
            nxt = first + have
            key = f"{fam}_{nxt}" if clip == "flick" else f"{fam}_{clip}_{nxt}"
            if key in gfx.data["sprites"]:    # 0.9.1 (D1): never silently overwrite a row
                return QMessageBox.warning(self, "Not added",
                    f"{key} already exists in graphics.yaml — the clip's first/frames no longer "
                    f"match its rows. Nothing was added; fix the clip's numbers on the Sprites tab first.")
            path, _ = QFileDialog.getOpenFileName(self, f"Add {key} — pick the PNG", str(root), "PNG image (*.png)")
            if not path: return
            data = self.read_picked(path, "Not added")
            if data is None: return
            wh = png_wh(data)
            if wh is None:
                return QMessageBox.warning(self, "Not added",
                    "That file's bytes are not a readable PNG — nothing was added.")
            dest_rel = f"assets_src/sprites/{fam}/{key}.png"
            if QMessageBox.question(self, "Add new key",
                    f"Add {key} as the last {clip} frame of {fam}?\n\n"
                    f"File:  {dest_rel}  ({len(data):,} bytes  ·  {wh[0]}×{wh[1]} px)\n"
                    f"sprites.yaml: {fam} {clip} frames {have} → {have + 1}\n\n"
                    f"Save all (Ctrl+S), then Build (Ctrl+B)."
                    ) != QMessageBox.Yes: return
            if self.copy_asset(path, root / dest_rel) is False: return
            gfx.remember(); spr.remember(); self.last_asset_doc = gfx
            gfx.data["sprites"][key] = new_row({"file": SingleQuotedScalarString(dest_rel),
                                                "size": len(data), "format": SingleQuotedScalarString("png")})
            meta["frames"] = have + 1
            added = key
        elif kind == "static":
            name, ok = QInputDialog.getText(self, "Add new key", "The new static's key (snake_case):", text="new_static")
            name = name.strip()
            if not ok or not self.ok_new_key(name, gfx, "sprites", spr): return
            path, _ = QFileDialog.getOpenFileName(self, f"Add {name} — pick the PNG", str(root), "PNG image (*.png)")
            if not path: return
            data = self.read_picked(path, "Not added")
            if data is None: return
            wh = png_wh(data)
            if wh is None:
                return QMessageBox.warning(self, "Not added",
                    "That file's bytes are not a readable PNG — nothing was added.")
            dest_rel = f"assets_src/sprites/statics/{name}.png"
            if QMessageBox.question(self, "Add new key",
                    f"Add the static {name}?\n\n"
                    f"File:  {dest_rel}  ({len(data):,} bytes  ·  {wh[0]}×{wh[1]} px)\n"
                    f"graphics.yaml gains the key; sprites.yaml declares the static.\n\n"
                    f"Save all (Ctrl+S), then Build (Ctrl+B)."
                    ) != QMessageBox.Yes: return
            if self.copy_asset(path, root / dest_rel) is False: return
            gfx.remember(); spr.remember(); self.last_asset_doc = gfx
            gfx.data["sprites"][name] = new_row({"file": SingleQuotedScalarString(dest_rel),
                                                 "size": len(data), "format": SingleQuotedScalarString("png")})
            spr.data["statics"][name] = True
            added = name
        else:
            name, ok = QInputDialog.getText(self, "Add new key", "The new cue's key (snake_case):", text="new_cue")
            name = name.strip()
            if not ok or not self.ok_new_key(name, aud, "audio"): return
            channel, ok = QInputDialog.getItem(self, "Add new key", "Channel:", ["effects", "music"], 0, False)
            if not ok: return
            path, _ = QFileDialog.getOpenFileName(self, f"Add {name} — pick the audio", str(root),
                                                  "Audio (*.ogg *.wav)")
            if not path: return
            data = self.read_picked(path, "Not added")
            if data is None: return
            fmt = audio_fmt(data)
            if fmt is None:
                return QMessageBox.warning(self, "Not added",
                    "That file's bytes are not a readable OGG or WAV — nothing was added.")
            dest_rel = f"assets_src/audio/{name}.{fmt}"
            if QMessageBox.question(self, "Add new key",
                    f"Add the cue {name} on the {channel} channel?\n\n"
                    f"File:  {dest_rel}  ({len(data):,} bytes  ·  {fmt})\n\n"
                    f"Save all (Ctrl+S), then Build (Ctrl+B). The game plays a cue\n"
                    f"only where its code asks for it by key — a new die_<chassis>\n"
                    f"cue, for example, needs the matching mobs.yaml chassis."
                    ) != QMessageBox.Yes: return
            if self.copy_asset(path, root / dest_rel) is False: return
            aud.remember(); self.last_asset_doc = aud
            aud.data["audio"][name] = new_row({"file": SingleQuotedScalarString(dest_rel),
                                               "size": len(data),
                                               "format": SingleQuotedScalarString(fmt),
                                               "channel": SingleQuotedScalarString(channel)})
            added = name
        self.fill_assets(select=added)
        self.title()
        self.statusBar().showMessage("Added — Save all (Ctrl+S), then Build (Ctrl+B).", 8000)
