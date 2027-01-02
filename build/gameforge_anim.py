"""The Animation tab (VE3, plan v4) — author clips on settings/
sprites.yaml, with a preview that plays exactly what the game will.

One catalog, three consumers (anim.js's own words): the Assets page
previews a clip, this tab authors it, the runtime plays it. The tab
edits the SAME family/clip shape the Assets page manages — a family
block's sub-maps are its clips (scalars like name are not clips), each
clip declares first (default 1), frames (the count) and fps (default
4) — and the frame keys are computed the one way everywhere:
family_clip_N (a clip named 'flick' numbers bare, family_N), through
the Assets page's own helpers (clip_map/frame_keys — one
implementation, three consumers).

The tab:
* a family picker and a clip picker (the preferred clip — idle, else
  walk, else attack, else the first — autoplays on open, the Assets
  previewer's own preference rule);
* a preview that plays the selected clip at its declared fps with the
  Assets page's own cap (no faster than 20 ms a frame) — and a scrub
  slider that pauses and steps frame by frame;
* first / frames / fps spinners — one change is ONE undoable write
  (one Ctrl+Z reverts it), bare whole numbers by construction; first
  written only away from its default (the dialect omits first: 1);
* New clip… — a fresh clip (fps 4, frames 1) under the family, in the
  strict dialect's shape, with the id rules enforced: snake_case,
  unique, and never an existing key of the block (a clip named 'name'
  would overwrite the family's display-name scalar — refused);
* Delete clip — confirmed, and Ctrl+Z restores it.

Guardrails (the editor's own, kept): a clip whose computed frame keys
are missing from the graphics manifest flags red, naming the key —
the build is the gate (a clip naming a missing frame fails with the
KEY named, the RE3 rule); the preview draws a named placeholder for
missing art, never a crash; fps above 50 notes that the preview caps
(the runtime plays the declared rate); and only sprites.yaml is ever
written."""
import re

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QInputDialog,
                               QLabel, QMessageBox, QPushButton, QSlider,
                               QSpinBox, QVBoxLayout, QWidget)
from ruamel.yaml.comments import CommentedMap

from gameforge_assets import clip_map, frame_keys
from gameforge_log import LOG

ID_RX = re.compile(r"[a-z][a-z0-9_]*")
PREVIEW_MS_CAP = 20                 # the Assets page's own cap (no faster than 50 fps)
PREFERRED = ("idle", "walk", "attack")   # the Assets previewer's preference order


# ═════════════════════════ the read path (pure, testable) ═════════════════

def _int_or(v, lo, default):
    """A bare whole number >= lo (the build's own rule), else the default."""
    if isinstance(v, bool) or not isinstance(v, int) or v < lo:
        return default
    return v


def anim_model(data_by_name):
    """The authorable model from the parsed settings docs:
    {families: [{id, name, clips: [{id, first, frames, fps, keys,
    missing}]}]} — clips in file order, the frame keys computed the
    one way (frame_keys), missing = the keys the graphics manifest
    does not carry (the pre-build flag, the RE3 rule restated)."""
    spr = data_by_name.get("sprites.yaml") or {}
    gfx = data_by_name.get("graphics.yaml") or {}
    manifest = gfx.get("sprites") if isinstance(gfx, dict) else None
    manifest = manifest if isinstance(manifest, dict) else {}
    fams = spr.get("families") if isinstance(spr, dict) else None
    families = []
    if isinstance(fams, dict):
        for fid, block in fams.items():
            if not isinstance(block, dict):
                continue
            clips = []
            for cid, meta in clip_map(block).items():
                meta = meta if isinstance(meta, dict) else {}
                first = _int_or(meta.get("first"), 1, 1)
                frames = _int_or(meta.get("frames"), 0, 0)
                fps = _int_or(meta.get("fps"), 1, 4)
                keys = frame_keys(fid, {cid: {"first": first, "frames": frames}})
                clips.append({"id": cid, "first": first, "frames": frames,
                              "fps": fps, "keys": keys,
                              "missing": [k for k in keys if k not in manifest]})
            families.append({"id": fid, "name": str(block.get("name") or fid),
                             "clips": clips})
    return {"families": families}


# ═══════════════════════ the view (the Level tab's pattern) ════════════════

class AnimView(QWidget):
    """The Animation tab's widget: the pickers, the playing/scrub preview,
    the clip spinners, and the missing-art flag. All persistent widgets —
    a refill only resets their values (nothing is C++-deleted mid-signal)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.model, self.pixmaps = None, {}
        self.write = None            # (field, value) -> the mixin's remember-path
        self.on_new = None
        self.on_delete = None
        self._loading = False
        self._i, self._playing = 0, True
        self.setMinimumSize(520, 300)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

        self.fam_pick = QComboBox()
        self.clip_pick = QComboBox()
        self.new_btn = QPushButton("New clip…")
        self.del_btn = QPushButton("Delete clip")
        bar = QWidget()
        bar_box = QHBoxLayout(bar)
        bar_box.setContentsMargins(0, 0, 0, 0)
        for w in (self.fam_pick, self.clip_pick, self.new_btn, self.del_btn):
            bar_box.addWidget(w)
        bar_box.addStretch(1)

        self.preview = QLabel(alignment=Qt.AlignCenter)
        self.preview.setMinimumHeight(220)
        self.play_btn = QPushButton("Pause")
        self.play_btn.setMaximumWidth(90)
        self.slider = QSlider(Qt.Horizontal)
        self.frame_lab = QLabel(alignment=Qt.AlignCenter)
        controls = QWidget()
        controls_box = QHBoxLayout(controls)
        controls_box.setContentsMargins(0, 0, 0, 0)
        for w in (self.play_btn, self.slider):
            controls_box.addWidget(w)

        self.first_spin = QSpinBox(); self.first_spin.setRange(1, 999)
        self.frames_spin = QSpinBox(); self.frames_spin.setRange(0, 999)
        self.fps_spin = QSpinBox(); self.fps_spin.setRange(1, 120)
        spins = QWidget()
        spins_box = QHBoxLayout(spins)
        spins_box.setContentsMargins(0, 0, 0, 0)
        for cap, sp in (("first", self.first_spin), ("frames", self.frames_spin),
                        ("fps", self.fps_spin)):
            spins_box.addWidget(QLabel(cap))
            spins_box.addWidget(sp)
        spins_box.addStretch(1)
        self.missing_lab = QLabel(wordWrap=True)
        self.missing_lab.setStyleSheet("color: #d0563c;")
        self.missing_lab.hide()
        self.note_lab = QLabel(wordWrap=True)
        self.note_lab.setStyleSheet("color: #8a8074;")
        self.note_lab.hide()

        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(bar)
        box.addWidget(self.preview)
        box.addWidget(controls)
        box.addWidget(self.frame_lab)
        box.addWidget(spins)
        box.addWidget(self.missing_lab)
        box.addWidget(self.note_lab)
        box.addStretch(1)

        self.fam_pick.currentIndexChanged.connect(self._fam_picked)
        self.clip_pick.currentIndexChanged.connect(self._clip_picked)
        self.play_btn.clicked.connect(self._toggle_play)
        self.slider.valueChanged.connect(self._scrub)
        self.new_btn.clicked.connect(self._new_clicked)
        self.del_btn.clicked.connect(self._delete_clicked)
        for sp, field in ((self.first_spin, "first"), (self.frames_spin, "frames"),
                          (self.fps_spin, "fps")):
            sp.valueChanged.connect(
                lambda v, f=field: self._spin(f, v))   # captures the VIEW, not the window

    # ── the refill ────────────────────────────────────────────────────────
    def set_data(self, model, pixmaps, write, on_new, on_delete):
        self.model, self.pixmaps = model, pixmaps
        self.write, self.on_new, self.on_delete = write, on_new, on_delete
        if not model or not model["families"]:
            self.stop()
            return
        # a refill keeps the user's selection (a write must never bounce
        # the pickers back to the preferred clip — the edit would land on
        # the wrong one); the preference rule picks only the first open.
        keep_fam = self.fam_pick.currentData()
        keep_clip = self.clip_pick.currentData()
        self._loading = True
        self.fam_pick.blockSignals(True)
        self.fam_pick.clear()
        for fam in model["families"]:
            self.fam_pick.addItem(f"{fam['name']}  ({fam['id']})", fam["id"])
        i = self.fam_pick.findData(keep_fam) if keep_fam is not None else -1
        self.fam_pick.setCurrentIndex(i if i >= 0 else 0)
        self.fam_pick.blockSignals(False)
        self._fill_clips(prefer=(i < 0), keep=keep_clip if i >= 0 else None)
        self._loading = False
        self._load_clip()

    def _fill_clips(self, prefer=True, keep=None):
        fam = self.current_family()
        self.clip_pick.blockSignals(True)
        self.clip_pick.clear()
        if fam:
            for clip in fam["clips"]:
                self.clip_pick.addItem(clip["id"], clip["id"])
            j = self.clip_pick.findData(keep) if keep is not None else -1
            if j >= 0:
                self.clip_pick.setCurrentIndex(j)
            elif prefer:
                want = next((c for c in PREFERRED
                             if c in {x["id"] for x in fam["clips"]}), None)
                if want is not None:
                    self.clip_pick.setCurrentIndex(self.clip_pick.findData(want))
        self.clip_pick.blockSignals(False)

    # ── selection ─────────────────────────────────────────────────────────
    def current_family(self):
        if not self.model:
            return None
        fid = self.fam_pick.currentData()
        return next((f for f in self.model["families"] if f["id"] == fid), None)

    def current_clip(self):
        fam = self.current_family()
        if fam is None:
            return None
        cid = self.clip_pick.currentData()
        return next((c for c in fam["clips"] if c["id"] == cid), None)

    def select_clip(self, fam_id, clip_id):
        """Point the pickers at a family/clip (after New clip…/Delete)."""
        i = self.fam_pick.findData(fam_id)
        if i < 0:
            return
        if self.fam_pick.currentIndex() != i:
            self._loading = True
            self.fam_pick.setCurrentIndex(i)
            self._fill_clips(prefer=False)
            self._loading = False
        j = self.clip_pick.findData(clip_id)
        if j >= 0 and self.clip_pick.currentIndex() != j:
            self._loading = True
            self.clip_pick.setCurrentIndex(j)
            self._loading = False
        self._load_clip()

    def _fam_picked(self, _i):
        if self._loading:
            return
        self._loading = True
        self._fill_clips()
        self._loading = False
        self._load_clip()

    def _clip_picked(self, _i):
        if self._loading:
            return
        self._load_clip()

    # ── the preview ───────────────────────────────────────────────────────
    def _load_clip(self):
        clip = self.current_clip()
        if clip is None:
            self.stop()
            self._i = 0
            self._show()
            return
        self._loading = True
        self.first_spin.setValue(clip["first"])
        self.frames_spin.setValue(clip["frames"])
        self.fps_spin.setValue(clip["fps"])
        self._loading = False
        n = len(clip["keys"])
        self.slider.setRange(0, max(0, n - 1))
        self.slider.setEnabled(n > 1)
        if clip["missing"]:
            self.missing_lab.setText(
                "missing art: " + ", ".join(clip["missing"]) +
                " — a build would refuse this clip naming the key "
                "(declare the frame under sprites: in settings/graphics.yaml).")
            self.missing_lab.show()
        else:
            self.missing_lab.hide()
        if 1000 // clip["fps"] < PREVIEW_MS_CAP:
            self.note_lab.setText(
                f"fps {clip['fps']} plays faster than the preview's {1000 // PREVIEW_MS_CAP} fps "
                "cap (the Assets page's own) — the runtime plays the declared rate.")
            self.note_lab.show()
        else:
            self.note_lab.hide()
        self._i = 0
        if self._playing and n:
            self._timer.start(self.interval())
        else:
            self._timer.stop()
        self._show()

    def interval(self):
        """The preview's tick: the clip's fps at the Assets page's own cap."""
        clip = self.current_clip()
        fps = clip["fps"] if clip else 4
        return max(PREVIEW_MS_CAP, 1000 // max(1, fps))

    def _show(self):
        clip = self.current_clip()
        if clip is None or not clip["keys"]:
            self.preview.setPixmap(QPixmap())
            self.preview.setText("no frames")
            self.frame_lab.clear()
            return
        i = min(self._i, len(clip["keys"]) - 1)
        key = clip["keys"][i]
        pm = self.pixmaps.get(key)
        if pm is not None:
            self.preview.setPixmap(pm.scaled(400, 220, Qt.KeepAspectRatio,
                                             Qt.SmoothTransformation))
        else:                                   # missing art: a named placeholder
            self.preview.setPixmap(QPixmap())
            self.preview.setStyleSheet("color: #d0563c;")
            self.preview.setText(f"missing art: {key}")
        self.frame_lab.setText(
            f"{key} — frame {i + 1} of {len(clip['keys'])} — {clip['fps']} fps"
            + ("  (flick numbers bare)" if clip["id"] == "flick" else ""))

    def _tick(self):
        clip = self.current_clip()
        if clip is None or not clip["keys"]:
            self._timer.stop()
            return
        self._i = (self._i + 1) % len(clip["keys"])
        self.slider.blockSignals(True)
        self.slider.setValue(self._i)
        self.slider.blockSignals(False)
        self._show()

    def _scrub(self, value):
        """Dragging the slider pauses the clip and steps frame by frame."""
        self._pause()
        self._i = value
        self._show()

    def _pause(self):
        self._playing = False
        self.play_btn.setText("Play")
        self._timer.stop()

    def _toggle_play(self, _c=False):
        clip = self.current_clip()
        if clip is not None and clip["keys"] and not self._playing:
            self._playing = True
            self.play_btn.setText("Pause")
            self._timer.start(self.interval())
        else:
            self._pause()

    def stop(self):
        """Leave-the-tab: the clock stops (one animation at a time, G5)."""
        self._timer.stop()
        self._playing = True
        self.play_btn.setText("Pause")

    # ── the authoring hooks ───────────────────────────────────────────────
    def _spin(self, field, value):
        if self._loading or self.write is None:
            return
        self.write(field, value)

    def _new_clicked(self, _c=False):
        if self.on_new is not None:
            self.on_new()

    def _delete_clicked(self, _c=False):
        if self.on_delete is not None:
            self.on_delete()


class AnimMixin:
    """The Animation tab: appears when the project's sprites.yaml carries
    the catalog with at least one family, beside the Level tab. The clip
    spinners write through remember() — undo, dirty, the strict dialect —
    and only sprites.yaml is ever written."""

    def anim_doc(self):
        d = self.doc_by_name("sprites.yaml")
        return d if (d is not None and isinstance(d.data, dict)) else None

    def on_anim(self):
        return bool(getattr(self, "anim_ok", False)) and \
            self.tabs.currentIndex() == len(self.docs) + \
            (1 if self.assets_ok else 0) + (1 if self.layout_ok else 0) + \
            (1 if self.level_ok else 0)

    def fill_anim(self):
        d = self.anim_doc()
        if d is None:
            return
        model = anim_model({x.path.name: x.data for x in self.docs if not x.error})
        if not model["families"]:
            return
        self.search.hide()
        self.split.hide()
        self.anim_view.show()
        self.anim_view.set_data(model, self._anim_pixmaps(model), self.anim_write,
                                self.anim_new, self.anim_delete)
        self.fields.clear()
        self.names.clear()
        self.title()
        miss = [(f["id"], c["id"], k) for f in model["families"]
                for c in f["clips"] for k in c["missing"]]
        if miss:
            fam, clip, key = miss[0]
            self.statusBar().showMessage(
                f"sprites.yaml: {len(miss)} frame key(s) missing from the graphics "
                f"manifest — e.g. {fam}.{clip}: {key} — a build would refuse "
                "naming the key.", 15000)
            LOG.warning("anim", file="sprites.yaml",
                        detail=f"{len(miss)} missing frame key(s) — first: "
                               f"{fam}.{clip}: {key}")

    def leave_anim(self):
        """Restore the YAML-tab chrome when another tab is picked."""
        self.anim_view.stop()
        self.search.show()
        self.split.show()
        self.anim_view.hide()

    def _anim_pixmaps(self, model):
        """One QPixmap per frame key the model names, resolved through the
        graphics manifest — the same files the Assets page swaps. Missing
        art stays None (a named placeholder draws instead)."""
        gfx = self.doc_by_name("graphics.yaml")
        rows = gfx.data.get("sprites") if (gfx is not None and isinstance(gfx.data, dict)) else None
        rows = rows if isinstance(rows, dict) else {}
        wanted = {k for f in model["families"] for c in f["clips"] for k in c["keys"]}
        out = {}
        root = self.folder.parent
        for key in sorted(wanted):
            row = rows.get(key)
            rel = row.get("file") if isinstance(row, dict) else None
            pm = None
            if isinstance(rel, str) and rel:
                pm = QPixmap(str(root / rel))
                if pm.isNull():
                    pm = None
            out[key] = pm
        return out

    def _anim_block(self):
        """(doc, family block) for the view's selected family, or None."""
        d = self.anim_doc()
        fam = self.anim_view.current_family()
        if d is None or fam is None:
            return None
        fams = d.data.get("families")
        block = fams.get(fam["id"]) if isinstance(fams, dict) else None
        if not isinstance(block, dict):
            return None
        return d, block

    def anim_write(self, field, value):
        """One spinner change lands: ONE undoable write (one Ctrl+Z reverts
        it), a bare whole number by construction (a QSpinBox only yields
        ints). first written only away from its default — the dialect
        omits first: 1, the starter's own shape."""
        got = self._anim_block()
        if got is None:
            return
        d, block = got
        fam = self.anim_view.current_family()
        clip = self.anim_view.current_clip()
        meta = block.get(clip["id"]) if clip is not None else None
        if not isinstance(meta, dict):
            return
        value = int(value)
        d.remember()
        if field == "first" and value == 1:
            meta.pop("first", None)            # the default is unwritten (the dialect's shape)
        else:
            meta[field] = value
        self.title()
        LOG.info("anim", file="sprites.yaml",
                 detail=f"{fam['id']}.{clip['id']}.{field} = {value}")
        self.fill_anim()

    def anim_new(self):
        """New clip… (VE3): a fresh clip — fps 4, frames 1 — under the
        selected family, in the strict dialect's shape, then selected and
        authorable immediately. The id rules: snake_case, unique in the
        block, and never an existing key — a clip named 'name' would
        overwrite the family's display-name scalar, so scalars are
        reserved. The new clip's first frame key usually has no art yet:
        the tab flags it red and the build refuses it naming the key
        (authoring may outpace art; the build is the gate)."""
        got = self._anim_block()
        if got is None:
            return
        d, block = got
        fam = self.anim_view.current_family()
        base, n = "clip", 2
        while f"{base}_{n}" in block:
            n += 1
        cid, ok = QInputDialog.getText(
            self, "New clip",
            f"The clip's id in family {fam['id']} (snake_case, permanent):\n"
            "Its frame keys are computed: "
            f"{fam['id']}_<clip>_1, {fam['id']}_<clip>_2, ...",
            text=f"{base}_{n}")
        if not ok:
            return
        cid = cid.strip()
        if not ID_RX.fullmatch(cid):
            self.statusBar().showMessage(
                f"'{cid}' is not a snake_case id (lowercase letters, digits, _).", 8000)
            return
        if cid in block:
            self.statusBar().showMessage(
                f"'{cid}' already exists in {fam['id']} — clips and fields "
                "(name, facing...) share the block; ids are permanent.", 8000)
            return
        d.remember()
        entry = CommentedMap()
        entry["fps"] = 4
        entry["frames"] = 1
        entry.lc.line = entry.lc.col = None     # no file position - a fresh entry
        block[cid] = entry
        self.title()
        LOG.info("anim", file="sprites.yaml",
                 detail=f"created clip {fam['id']}.{cid} (fps 4, frames 1)")
        self.fill_anim()
        self.anim_view.select_clip(fam["id"], cid)

    def anim_delete(self):
        """Delete clip — confirmed, then removed through remember() (one
        Ctrl+Z restores it). A family with no clips left is legal (its
        name-only block stands; the build accepts it)."""
        got = self._anim_block()
        if got is None:
            return
        d, block = got
        fam = self.anim_view.current_family()
        clip = self.anim_view.current_clip()
        if clip is None:
            return
        if QMessageBox.question(
                self, "Delete clip",
                f"Delete clip '{clip['id']}' from family '{fam['id']}'? "
                "Ctrl+Z restores it.") != QMessageBox.Yes:
            return
        d.remember()
        del block[clip["id"]]
        self.title()
        LOG.info("anim", file="sprites.yaml",
                 detail=f"deleted clip {fam['id']}.{clip['id']}")
        self.fill_anim()
