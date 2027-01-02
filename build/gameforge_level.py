"""The Level tab (VE1+VE2, plan v4) — a to-scale view of the world
layer's levels.yaml, with drag-to-place entities (VE1) and tile
painting (VE2: whole levels built without code).

The Layout tab's idea (G5), pointed at the engine's world data: the
level renders to scale with its real tiles (tiles.yaml's sprites,
through the graphics manifest), the entities.yaml rows draw at their
sheet positions with their sprites, and dragging an entity rewrites
its x/y — rounded to the tile grid, written through the editor's own
remember() path (undo, dirty, the strict dialect), so Save all →
Build → Play shows the move in game.

VE2 adds the palette above the canvas:
* **Select** — VE1's entity drag;
* **Erase** and one button per tiles.yaml tile — paint strokes: a
  press-move-release is ONE undoable write (one Ctrl+Z reverts the
  whole stroke), the letter comes from the tile's own claim (stable by
  construction), painting previews live, and a stroke may cross rows;
* one button per entities.yaml id — click the canvas to place that
  entity at the grid position (the VE1 write path);
* **New level…** — a well-formed empty level entry (40×14 of '.'),
  paintable immediately: the zero-hand-edit loop's last piece.

Guardrails (the plan's own, VE1's kept): unknown map letters flag red
before any build (the broken-link machinery's spirit), missing sprite
art draws a named placeholder instead of crashing, IDs never change,
and only levels.yaml (painted rows) and entities.yaml (placed x/y) are
ever written. Multiple levels pick from a combo; the 'P' spawn letter
marks itself gold.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QHBoxLayout,
                               QInputDialog, QLabel, QPushButton,
                               QVBoxLayout, QWidget)
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.scalarstring import SingleQuotedScalarString

from gameforge_log import LOG

import re as _re
_ID_RX = _re.compile(r"[a-z][a-z0-9_]*")


# ═════════════════════════ the read path (pure, testable) ═════════════════

def _num(v, default=None):
    if isinstance(v, bool):
        return default
    if isinstance(v, (int, float)):
        return v
    return default


def level_model(data_by_name):
    """The drawable model from the parsed settings docs:
    {levels, entities, letter_tiles, bad}.

    data_by_name: {'levels.yaml': {...}, 'tiles.yaml': {...},
    'entities.yaml': {...}, 'graphics.yaml': {...}} — parsed doc data
    (whatever is present; every reader guards). levels: [{id, name,
    tile_size, rows, cols, w, h}]; entities: [{id, sprite, x, y, size}];
    letter_tiles: {map letter -> tile id}; bad: [(level id, row, col,
    letter)] — every unknown letter, the pre-build flag."""
    levels_doc = data_by_name.get("levels.yaml") or {}
    tiles_doc = data_by_name.get("tiles.yaml") or {}
    ents_doc = data_by_name.get("entities.yaml") or {}

    letter_tiles = {}
    for tid, t in (tiles_doc.items() if isinstance(tiles_doc, dict) else []):
        if isinstance(t, dict) and isinstance(t.get("letter"), str) and len(t["letter"]) == 1:
            letter_tiles[t["letter"]] = tid

    levels = []
    bad = []
    bad_ids = []                     # keys the build's dialect would refuse
    for lid, lv in (levels_doc.items() if isinstance(levels_doc, dict) else []):
        if not _ID_RX.fullmatch(str(lid)):
            bad_ids.append(str(lid))     # the owner's 'Test_copy' lesson: a
        if not isinstance(lv, dict):     # refused build never writes the
            continue                     # game file - Play shows the old one
        ts = _num(lv.get("tile_size"), 32) or 32
        rows = [str(r) for r in (lv.get("rows") or []) if r is not None]
        if not rows:
            continue
        cols = max(len(r) for r in rows)
        for r, row in enumerate(rows):
            for c, ch in enumerate(row):
                if ch not in (".", "P") and ch not in letter_tiles:
                    bad.append((lid, r, c, ch))
        levels.append({"id": lid, "name": str(lv.get("name") or lid),
                       "tile_size": int(ts), "rows": rows, "cols": cols,
                       "w": cols * int(ts), "h": len(rows) * int(ts)})

    entities = []
    for eid, row in (ents_doc.items() if isinstance(ents_doc, dict) else []):
        if not isinstance(row, dict):
            continue
        x, y = _num(row.get("x")), _num(row.get("y"))
        if x is None or y is None:
            continue                     # the build validates; the tab draws the placeable
        entities.append({"id": eid, "label": str(row.get("name") or eid),
                         "sprite": row.get("sprite") if isinstance(row.get("sprite"), str) else None,
                         "x": int(x), "y": int(y),
                         "size": int(_num(row.get("size"), 32))})

    return {"levels": levels, "entities": entities,
            "letter_tiles": letter_tiles, "bad": bad, "bad_ids": bad_ids}


# ═════════════════════════ the canvas (the StageView pattern) ═════════════

class _Canvas(QWidget):
    """The paint + drag surface: one level to scale, tiles from the
    manifest art, entities draggable on the tile grid."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.level, self.entities, self.tiles = None, [], {}
        self.pixmaps, self.write = {}, None
        self._drag = None
        self.mode = "select"           # VE2: 'select' | 'erase' | 'paint:X' | 'place:<id>'
        self._stroke = None            # VE2: {'letter', 'cells': {(r, c)}} - one undoable write
        self.write_stroke = None       # VE2: the commit hook (the mixin's remember-path)
        self.setMinimumSize(520, 300)
        self.setMouseTracking(True)

    def set_mode(self, mode):
        self.mode = mode
        self._drag = None
        self._stroke = None
        self.update()

    def set_data(self, level, entities, tiles, pixmaps, write, write_stroke=None):
        self.level, self.entities = level, entities
        self.tiles, self.pixmaps, self.write = tiles, pixmaps, write
        self.write_stroke = write_stroke
        self._drag = None
        self._stroke = None            # a refill re-reads the doc - a live stroke is over
        self.update()

    # ── coordinate mapping (the Layout tab's letterboxed fit) ────────────
    def _rect(self):
        lv = self.level or {"w": 1280, "h": 720}
        m = 26.0
        w, h = self.width() - 2 * m, self.height() - 2 * m
        s = min(w / lv["w"], h / lv["h"])
        ox = m + (w - lv["w"] * s) / 2
        oy = m + (h - lv["h"] * s) / 2
        return ox, oy, s

    def _to_px(self, x, y):
        ox, oy, s = self._rect()
        return ox + x * s, oy + y * s

    def _to_world(self, px, py):
        ox, oy, s = self._rect()
        return (px - ox) / s, (py - oy) / s

    # ── painting ──────────────────────────────────────────────────────────
    def paintEvent(self, _):
        if self.level is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        lv = self.level
        ts = lv["tile_size"]
        x0, y0 = self._to_px(0, 0)
        x1, y1 = self._to_px(lv["w"], lv["h"])
        p.setPen(QPen(QColor("#5a5145"), 2))
        p.setBrush(QColor("#141210"))
        p.drawRect(int(x0), int(y0), int(x1 - x0), int(y1 - y0))
        small = QFont(); small.setPointSize(7)
        p.setFont(small)

        for r, row in enumerate(lv["rows"]):
            for c, ch in enumerate(row):
                px, py = self._to_px(c * ts, r * ts)
                pw = (x1 - x0) / lv["w"] * ts
                if ch == ".":
                    continue
                if ch == "P":                                # the spawn marker
                    p.setPen(QPen(QColor("#e0b34c"), 2))
                    cx, cy = px + pw / 2, py + pw / 2
                    p.drawEllipse(int(cx - pw / 3), int(cy - pw / 3), int(pw * 2 / 3), int(pw * 2 / 3))
                    continue
                tile = self.tiles.get(ch)
                pm = self.pixmaps.get(tile) if tile else None
                if pm is not None:
                    p.drawPixmap(int(px), int(py), int(pw) + 1, int(pw) + 1, pm)
                else:                                        # unknown letter or missing art
                    p.setPen(QPen(QColor("#a03a2a"), 1))
                    p.fillRect(int(px), int(py), int(pw) + 1, int(pw) + 1,
                               QColor(160, 58, 42, 120) if tile else QColor(160, 58, 42, 200))
                    p.setPen(QColor("#e0b34c"))
                    p.drawText(int(px) + 3, int(py) + int(pw) - 4, ch)

        for e in self.entities:                              # on top of the tiles
            hot = self._drag is not None and self._drag["e"] is e
            px, py = self._to_px(e["x"], e["y"])
            pw = (x1 - x0) / lv["w"] * e["size"]
            pm = self.pixmaps.get(e["sprite"]) if e["sprite"] else None
            if pm is not None:
                p.drawPixmap(int(px), int(py), int(pw) + 1, int(pw) + 1, pm)
            else:
                p.fillRect(int(px), int(py), int(pw) + 1, int(pw) + 1, QColor(111, 158, 201, 160))
                p.setPen(QColor("#dce6f2")); p.drawText(int(px) + 3, int(py) + 12, e["id"])
            if hot:
                p.setPen(QPen(QColor("#e0b34c"), 2))
                p.drawRect(int(px), int(py), int(pw), int(pw))

        p.setPen(QPen(QColor("#5a5145"), 1))
        note = f"level {lv['name']} — {lv['cols']}×{len(lv['rows'])} tiles — drag an entity; the drop writes its x/y"
        p.drawText(4, 14, note)
        p.end()

    # ── the grid cell under a position (paint + place) ────────────────────
    def _cell_at(self, pos):
        if self.level is None:
            return None
        wx, wy = self._to_world(pos.x(), pos.y())
        ts = self.level["tile_size"]
        c, r = int(wx // ts), int(wy // ts)
        if 0 <= r < len(self.level["rows"]) and 0 <= c < self.level["cols"]:
            return r, c
        return None

    def _paint_cell(self, r, c, letter):
        """One cell onto the MODEL's rows (the live preview); ragged rows
        pad with '.' first so the write is always well-formed."""
        rows = self.level["rows"]
        if len(rows[r]) < self.level["cols"]:
            rows[r] = rows[r].ljust(self.level["cols"], ".")
        if rows[r][c] != letter:
            rows[r] = rows[r][:c] + letter + rows[r][c + 1:]

    # ── dragging: pick an entity, move it on the tile grid, drop to write ─
    def _entity_at(self, pos):
        if self.level is None:
            return None
        lv = self.level
        wx, wy = self._to_world(pos.x(), pos.y())
        best, bestd = None, None
        for e in self.entities:
            s = e["size"]
            if e["x"] - 4 <= wx <= e["x"] + s + 4 and e["y"] - 4 <= wy <= e["y"] + s + 4:
                cx, cy = e["x"] + s / 2, e["y"] + s / 2
                d = abs(wx - cx) + abs(wy - cy)     # a tiebreak between overlapping
                if bestd is None or d < bestd:      # bodies - never a gate: a corner
                    best, bestd = e, d              # press is a press on that entity
        return best

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        pos = e.position().toPoint() if hasattr(e, "position") else e.pos()
        if self.mode == "select":
            ent = self._entity_at(pos)
            if ent is not None:
                self._drag = {"e": ent}
                self.update()
        elif self.mode.startswith("paint:") or self.mode == "erase":
            cell = self._cell_at(pos)
            if cell is not None:
                letter = "." if self.mode == "erase" else self.mode.split(":", 1)[1]
                self._stroke = {"letter": letter, "cells": {cell}}
                self._paint_cell(*cell, letter)      # the live preview
                self.update()
        elif self.mode.startswith("place:"):
            ent_id = self.mode.split(":", 1)[1]
            cell = self._cell_at(pos)
            if cell is not None and self.write is not None:
                ts = self.level["tile_size"]
                self.write({"id": ent_id, "x": cell[1] * ts, "y": cell[0] * ts})

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint() if hasattr(e, "position") else e.pos()
        if self._drag is not None:
            ts = self.level["tile_size"]
            wx, wy = self._to_world(pos.x(), pos.y())
            e_ = self._drag["e"]
            e_["x"] = int(round(wx / ts) * ts)               # the plan's grid rounding
            e_["y"] = int(round(wy / ts) * ts)
            self.update()
        elif self._stroke is not None:
            cell = self._cell_at(pos)
            if cell is not None:
                self._stroke["cells"].add(cell)
                self._paint_cell(*cell, self._stroke["letter"])
                self.update()

    def mouseReleaseEvent(self, _e):
        if self._drag is not None and self.write is not None:
            e_ = self._drag["e"]
            self.write({"id": e_["id"], "x": e_["x"], "y": e_["y"]})
        elif self._stroke is not None and self.write_stroke is not None:
            stroke = {"letter": self._stroke["letter"],
                      "level_id": self.level["id"],
                      "cells": sorted(self._stroke["cells"])}
            self._stroke = None
            self.write_stroke(stroke)         # one commit - one Ctrl+Z reverts the stroke
        self._drag = None
        self._stroke = None
        self.update()


class LevelView(QWidget):
    """The Level tab's widget: the VE2 palette (select / erase / the tiles
    / the entities / New level…), a level picker (only when the project
    has more than one), and the canvas."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.model, self.pixmaps, self.write = None, {}, None
        self.on_new_level = None
        self.pick = QComboBox()
        self.pick.hide()
        self.canvas = _Canvas()
        self.bar = QWidget(); self.bar.hide()
        self._bar_box = QHBoxLayout(self.bar)
        self._bar_box.setContentsMargins(0, 0, 0, 0)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.bar)
        box.addWidget(self.pick)
        box.addWidget(self.canvas)
        self.pick.currentIndexChanged.connect(self._level_picked)   # bound method (the G5 rule)

    def set_data(self, model, pixmaps, write, write_stroke, on_new_level,
                 on_make_start=None):
        self.model, self.pixmaps = model, pixmaps
        self.write, self.write_stroke = write, write_stroke
        self.on_new_level = on_new_level
        self.on_make_start = on_make_start
        # a refill keeps the picked level (the Animation tab's rule: a
        # write must never bounce the picker — painting on the second
        # level used to snap the canvas back to the first)
        keep = self.pick.currentData()
        self.pick.blockSignals(True)
        self.pick.clear()
        for lv in model["levels"]:
            self.pick.addItem(f"{lv['name']}  ({lv['id']})", lv["id"])
        i = self.pick.findData(keep) if keep is not None else -1
        self.pick.setCurrentIndex(i if i >= 0 else 0)
        self.pick.blockSignals(False)
        self.pick.setVisible(len(model["levels"]) > 1)
        self._build_palette()
        self._show()

    def _build_palette(self):
        """The VE2 palette: Select (drag), Erase, one button per tile
        (its letter + name - the letter is the tile's own claim, stable
        by construction), one per entity id, and New level…. Checkable
        and exclusive; the checked button sets the canvas mode."""
        while self._bar_box.count():
            item = self._bar_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for b in self._group.buttons():
            self._group.removeButton(b)

        def add(text, mode, tip, checked=False):
            btn = QPushButton(text)
            btn.setToolTip(tip)
            btn.setCheckable(True)
            btn.setChecked(checked)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, m=mode: self.canvas.set_mode(m))
            self._group.addButton(btn)
            self._bar_box.addWidget(btn)
            return btn

        add("Select", "select", "Drag an entity to move it (VE1)", checked=True)
        add("Erase", "erase", "Paint empty cells ('.')")
        for letter, tid in sorted(self.model["letter_tiles"].items(), key=lambda kv: kv[1]):
            add(f"Paint {letter}", f"paint:{letter}",
                f"Paint '{letter}' tiles ({tid}) - the tile's own map letter, stable by construction")
        if self.model["letter_tiles"] or True:
            self._bar_box.addSpacing(12)
        for e in self.model["entities"]:
            add(f"Place {e['id']}", f"place:{e['id']}",
                f"Click the canvas to place '{e['id']}' at that grid position")
        new_btn = QPushButton("New level…")
        new_btn.setToolTip("Create a fresh 40×14 empty level entry - then paint it (zero hand-edits)")
        new_btn.setCursor(Qt.PointingHandCursor)
        new_btn.clicked.connect(self._new_level)      # bound method (the G5 rule)
        self._bar_box.addWidget(new_btn)
        # the start level: the game loads the FIRST level in levels.yaml
        # (the starter's own game code reads the file's first entry), so
        # a new level plays the moment it is first — this button writes
        # that order (a levels.yaml reorder, one undoable write).
        start_btn = QPushButton("Make start level")
        start_btn.setToolTip("Move this level to the top of levels.yaml — the game "
                             "loads the first level, so this is what Play shows")
        start_btn.setCursor(Qt.PointingHandCursor)
        start_btn.clicked.connect(self._make_start)   # bound method (the G5 rule)
        self._bar_box.addWidget(start_btn)
        if self.model and self.model["levels"]:
            self._start_lab = QLabel(f"★ start: {self.model['levels'][0]['id']}")
            self._start_lab.setStyleSheet("color: #e0b34c;")
            self._bar_box.addWidget(self._start_lab)
        self._bar_box.addStretch(1)
        self.bar.show()

    def _make_start(self, _c=False):
        if self.on_make_start is not None:
            self.on_make_start()

    def _new_level(self, _c=False):
        if self.on_new_level is not None:
            self.on_new_level()

    def _level_picked(self, _i):
        self._show()

    def _show(self):
        if not self.model or not self.model["levels"]:
            return
        lv = self.model["levels"][max(0, self.pick.currentIndex())]
        self.canvas.set_data(lv, self.model["entities"],
                             self.model["letter_tiles"], self.pixmaps,
                             self.write, self.write_stroke)

    def current_level(self):
        if self.model and self.model["levels"]:
            return self.model["levels"][max(0, self.pick.currentIndex())]
        return None


class LevelMixin:
    """The Level tab: appears when the folder's levels.yaml parses with a
    drawable level, beside the Layout tab. Entity actions don't act here
    (like the Assets page); the drag-drop writes go through remember() —
    undo, dirty, the dialect — and only entities.yaml is ever written."""

    def level_doc(self):
        d = self.doc_by_name("levels.yaml")
        return d if (d is not None and isinstance(d.data, dict)) else None

    def on_level(self):
        return bool(getattr(self, "level_ok", False)) and \
            self.tabs.currentIndex() == len(self.docs) + \
            (1 if self.assets_ok else 0) + (1 if self.layout_ok else 0)

    def fill_level(self):
        d = self.level_doc()
        if d is None:
            return
        model = level_model({x.path.name: x.data for x in self.docs if not x.error})
        if not model["levels"]:
            return
        pix = self._level_pixmaps(model)
        self.search.hide()
        self.split.hide()
        self.level_view.show()
        self.level_view.set_data(model, pix, self.level_write,
                                 self.level_stroke_write, self.level_new,
                                 self.level_make_start)
        self.fields.clear()
        self.names.clear()
        self.title()
        if model.get("bad_ids"):
            ids = ", ".join(model["bad_ids"])
            self.statusBar().showMessage(
                f"levels.yaml: {ids} — not a snake_case id; the build refuses the "
                "whole file (so Play keeps the last good build). Rename the key "
                "on the Levels tab.", 15000)
            LOG.warning("level", file="levels.yaml",
                        detail=f"non-snake_case key(s): {ids}")
        if model["bad"]:
            n = len(model["bad"])
            lid, r, c, ch = model["bad"][0]
            self.statusBar().showMessage(
                f"levels.yaml: {n} unknown tile letter(s) flagged red — e.g. "
                f"{lid}: row {r}, column {c}: {ch!r} — a build would refuse them.", 15000)
            LOG.warning("level", file="levels.yaml",
                        detail=f"{n} unknown letter(s) — first: {lid}: row {r}, column {c}: {ch!r}")

    def leave_level(self):
        """Restore the YAML-tab chrome when another tab is picked."""
        self.search.show()
        self.split.show()
        self.level_view.hide()

    def _level_pixmaps(self, model):
        """One QPixmap per sprite the model draws (tiles' art and the
        entities'), resolved through the graphics manifest — the same
        files the Assets page swaps. Missing art stays None (a named
        placeholder draws instead; the tab never crashes on art)."""
        gfx = self.doc_by_name("graphics.yaml")
        rows = gfx.data.get("sprites") if (gfx is not None and isinstance(gfx.data, dict)) else None
        rows = rows if isinstance(rows, dict) else {}
        wanted = {e["sprite"] for e in model["entities"] if e["sprite"]}
        for ch, tid in model["letter_tiles"].items():
            t = self.doc_by_name("tiles.yaml")
            if t is not None and isinstance(t.data, dict) and isinstance(t.data.get(tid), dict):
                spr = t.data[tid].get("sprite")
                if isinstance(spr, str):
                    wanted.add(spr)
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

    def _level_touched(self, doc):
        """The Level tab writes two docs (levels for strokes, entities for
        drags/placements) - undo must revert the one the last edit
        touched, so every write path records it here."""
        self._level_last_doc = doc

    def level_undo_doc(self):
        """The doc Ctrl+Z steps on the Level tab: the last-touched one
        when it still has history, else whichever has any (none ->
        the levels doc, harmlessly empty history)."""
        import gameforge_editor as _ge           # noqa: F401  (doc types only)
        import gameforge_core as _gc
        last = getattr(self, "_level_last_doc", None)
        if last is not None and last.undo:
            return last
        for d in (self.level_doc(), self.doc_by_name("entities.yaml")):
            if d is not None and d.undo:
                return d
        return last or self.level_doc()

    def level_stroke_write(self, stroke):
        """One paint stroke lands (VE2): the press-move-release committed
        as ONE write - one Ctrl+Z reverts the whole stroke. The cells'
        letters are applied to the level's rows in levels.yaml through
        remember() (undo, dirty, the strict dialect), then the view
        re-reads the doc. Ragged rows pad with '.' (a hand-edit the build
        would refuse is repaired to the canvas's width on paint)."""
        d = self.level_doc()
        if d is None:
            return
        lv = d.data.get(stroke["level_id"])
        rows = lv.get("rows") if isinstance(lv, dict) else None
        if not isinstance(rows, list):
            return
        cols = max((len(str(r)) for r in rows), default=0)
        self._level_touched(d)
        d.remember()
        changed = 0
        for r, c in stroke["cells"]:
            row = str(rows[r])
            if len(row) < cols:
                row = row.ljust(cols, ".")
            if c < len(row):
                rows[r] = SingleQuotedScalarString(row[:c] + stroke["letter"] + row[c + 1:])
                changed += 1
        self.title()
        LOG.info("level", file="levels.yaml",
                 detail=f"painted {changed} cell(s) '{stroke['letter']}' in {stroke['level_id']}")
        self.fill_level()

    def level_new(self):
        """New level… (VE2): a well-formed empty entry - name, tile_size,
        40×14 rows of '.' - created through remember(), then selected in
        the picker and paintable immediately. The zero-hand-edit loop's
        last piece: a whole level built entirely on this tab."""
        import re as _re
        d = self.level_doc()
        if d is None or not isinstance(d.data, dict):
            return
        ids = set(d.data)
        base, n = "level", 2
        while f"{base}_{n}" in ids:
            n += 1
        lid, ok = QInputDialog.getText(
            self, "New level",
            "The level's id (snake_case, permanent - a save key):",
            text=f"{base}_{n}")
        if not ok:
            return
        lid = lid.strip()
        if not _re.fullmatch(r"[a-z][a-z0-9_]*", lid):
            self.statusBar().showMessage(
                f"'{lid}' is not a snake_case id (lowercase letters, digits, _).", 8000)
            return
        if lid in ids:
            self.statusBar().showMessage(f"'{lid}' already exists - ids are permanent.", 8000)
            return
        d.remember()
        rows = CommentedSeq(SingleQuotedScalarString("." * 40) for _ in range(14))
        rows.fa.set_flow_style()                # the dialect's list shape: ['...', '...']
        entry = CommentedMap()
        entry["name"] = SingleQuotedScalarString(lid.replace("_", " ").title())
        entry["tile_size"] = 32
        entry["rows"] = rows
        entry.lc.line = entry.lc.col = None     # no file position - a fresh entry
        d.data[lid] = entry
        self.title()
        LOG.info("level", file="levels.yaml", detail=f"created level {lid} (40x14, empty)")
        self.fill_level()                       # re-read + rebuild the palette
        idx = self.level_view.pick.findData(lid)
        if idx >= 0:
            self.level_view.pick.setCurrentIndex(idx)

    def level_make_start(self):
        """Make start level (the VE2 bug's fix): the game loads the FIRST
        level in levels.yaml (the starter's game code reads the file's
        first entry — 'which level plays' is game code's pick, made
        data-addressable), so this moves the selected level to the top
        of the file — ONE undoable write, the header comment and every
        entry preserved (a delete-and-reinsert keeps the map's own
        comments; the suite round-trips the saved text)."""
        d = self.level_doc()
        if d is None or not isinstance(d.data, dict):
            return
        lv = self.level_view.current_level()
        if lv is None:
            return
        sel = lv["id"]
        keys = [k for k in d.data.keys()]
        if sel not in keys:
            return
        if keys[0] == sel:
            self.statusBar().showMessage(
                f"'{sel}' is already the start level — the game loads the first "
                "level in levels.yaml.", 8000)
            return
        entries = [(k, d.data[k]) for k in keys]
        d.remember()
        for k in keys:
            del d.data[k]
        d.data[sel] = next(v for kk, v in entries if kk == sel)
        for k, v in entries:
            if k != sel:
                d.data[k] = v
        self.title()
        LOG.info("level", file="levels.yaml",
                 detail=f"made {sel} the start level (moved to the top of the file)")
        self.statusBar().showMessage(
            f"{sel} is now the start level — Save all, Build, and Play shows it "
            "(the game loads the first level in levels.yaml).", 12000)
        self.fill_level()
        i = self.level_view.pick.findData(sel)
        if i >= 0:
            self.level_view.pick.setCurrentIndex(i)

    def level_write(self, m):
        """One dragged entity lands: write its x/y back into entities.yaml
        through the same semantics as change() (remember for undo, dirty
        tracking, the strict dialect on save), then refresh the view."""
        d = self.doc_by_name("entities.yaml")
        if d is None or not isinstance(d.data, dict):
            return
        row = d.data.get(m["id"])
        if not isinstance(row, dict):
            return
        self._level_touched(d)
        d.remember()
        row["x"] = int(m["x"])
        row["y"] = int(m["y"])
        self.title()
        LOG.info("level", file="entities.yaml",
                 detail=f"{m['id']} -> x {m['x']}, y {m['y']}")
        self.fill_level()
