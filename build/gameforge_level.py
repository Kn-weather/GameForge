"""The Level tab (VE1, plan v4) — a to-scale view of the world layer's
levels.yaml, with drag-to-place entities.

The Layout tab's idea (G5), pointed at the engine's world data: the level
renders to scale with its real tiles (tiles.yaml's sprites, through the
graphics manifest), the entities.yaml rows draw at their sheet positions
with their sprites, and dragging an entity rewrites its x/y — rounded to
the tile grid, written through the editor's own remember() path (undo,
dirty, the strict dialect), so Save all → Build → Play shows the move in
game. That is the whole write surface of VE1: tile PAINTING arrives with
VE2; here the editor only places things.

Guardrails (the plan's own): unknown map letters flag red before any
build (the broken-link machinery's spirit), missing sprite art draws a
named placeholder instead of crashing, IDs never change, and only
entities.yaml is ever written. Multiple levels pick from a combo; the
'P' spawn letter marks itself gold.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QComboBox, QVBoxLayout, QWidget

from gameforge_log import LOG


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
    for lid, lv in (levels_doc.items() if isinstance(levels_doc, dict) else []):
        if not isinstance(lv, dict):
            continue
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
            "letter_tiles": letter_tiles, "bad": bad}


# ═════════════════════════ the canvas (the StageView pattern) ═════════════

class _Canvas(QWidget):
    """The paint + drag surface: one level to scale, tiles from the
    manifest art, entities draggable on the tile grid."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.level, self.entities, self.tiles = None, [], {}
        self.pixmaps, self.write = {}, None
        self._drag = None
        self.setMinimumSize(520, 300)
        self.setMouseTracking(True)

    def set_data(self, level, entities, tiles, pixmaps, write):
        self.level, self.entities = level, entities
        self.tiles, self.pixmaps, self.write = tiles, pixmaps, write
        self._drag = None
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
        if e.button() == Qt.LeftButton:
            pos = e.position().toPoint() if hasattr(e, "position") else e.pos()
            ent = self._entity_at(pos)
            if ent is not None:
                self._drag = {"e": ent}
                self.update()

    def mouseMoveEvent(self, e):
        if self._drag is None:
            return
        pos = e.position().toPoint() if hasattr(e, "position") else e.pos()
        ts = self.level["tile_size"]
        wx, wy = self._to_world(pos.x(), pos.y())
        e_ = self._drag["e"]
        e_["x"] = int(round(wx / ts) * ts)                   # the plan's grid rounding
        e_["y"] = int(round(wy / ts) * ts)
        self.update()

    def mouseReleaseEvent(self, _e):
        if self._drag is not None and self.write is not None:
            e_ = self._drag["e"]
            self.write({"id": e_["id"], "x": e_["x"], "y": e_["y"]})
        self._drag = None
        self.update()


class LevelView(QWidget):
    """The Level tab's widget: a level picker (only when the project has
    more than one) above the canvas."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.model, self.pixmaps, self.write = None, {}, None
        self.pick = QComboBox()
        self.pick.hide()
        self.canvas = _Canvas()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.pick)
        box.addWidget(self.canvas)
        self.pick.currentIndexChanged.connect(self._level_picked)   # bound method (the G5 rule)

    def set_data(self, model, pixmaps, write):
        self.model, self.pixmaps, self.write = model, pixmaps, write
        self.pick.blockSignals(True)
        self.pick.clear()
        for lv in model["levels"]:
            self.pick.addItem(f"{lv['name']}  ({lv['id']})", lv["id"])
        self.pick.setCurrentIndex(0)
        self.pick.blockSignals(False)
        self.pick.setVisible(len(model["levels"]) > 1)
        self._show()

    def _level_picked(self, _i):
        self._show()

    def _show(self):
        if not self.model or not self.model["levels"]:
            return
        lv = self.model["levels"][max(0, self.pick.currentIndex())]
        self.canvas.set_data(lv, self.model["entities"],
                             self.model["letter_tiles"], self.pixmaps, self.write)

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
        self.level_view.set_data(model, pix, self.level_write)
        self.fields.clear()
        self.names.clear()
        self.title()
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
        d.remember()
        row["x"] = int(m["x"])
        row["y"] = int(m["y"])
        self.title()
        LOG.info("level", file="entities.yaml",
                 detail=f"{m['id']} -> x {m['x']}, y {m['y']}")
        self.fill_level()
