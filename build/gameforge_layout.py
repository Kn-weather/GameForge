"""The Layout tab (G5, 0.9.11) — a to-scale stage view of a game's
layout.yaml, with drag-to-edit anchors.

Generic by design: it renders whatever the layout file declares, by two
conventions —

* a group named `zones` holds the screen plan's horizontal bands: every
  numeric leaf is a horizontal line (a list under it is one line per
  element — RT's per-biome ceilings);
* everywhere else, a field whose key ends in `_y`/`y` is a horizontal
  anchor and `_x`/`x` a vertical one (a bracketed list of numbers under an
  x-ish key is one vertical line per element — RT's raid slots).

The stage bounds come from the file's own `stage.w/h` when present
(fallback 640x360, grown to fit the values). Horizontal lines drag
vertically; vertical lines drag horizontally; the drop writes the number
back through the editor's own change() path (undo, dirty, the strict
dialect), so Save all → Build → Play shows the move in game.
"""
import re

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from gameforge_core import is_group
from gameforge_log import LOG

LIST_RX = re.compile(r"^\[\s*(-?\d+(?:\.\d+)?(?:\s*,\s*-?\d+(?:\.\d+)?)*\s*)\]$")
Y_RX = re.compile(r"(?:^|_)y$")
X_RX = re.compile(r"(?:^|_)x$")


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    return None


def layout_markers(data):
    """The drawable anchors in a parsed layout.yaml -> (stage, markers).

    markers: [{box, key, index, value, orient, label}] — box/key locate the
    value in the doc (index for list elements), orient is 'h' or 'v'."""
    stage = {"w": 640, "h": 360}
    st = data.get("stage")
    if isinstance(st, dict):
        w, h = _num(st.get("w")), _num(st.get("h"))
        if w: stage["w"] = w
        if h: stage["h"] = h
    markers = []

    def add(box, key, index, value, orient, label):
        markers.append(dict(box=box, key=key, index=index, value=value,
                            orient=orient, label=label))

    def walk_h(box, key, index, value, label):
        add(box, key, index, value, "h", label)

    for group, block in data.items():
        if not isinstance(block, dict):
            continue
        zones = str(group).lower() == "zones"
        for key, v in block.items():
            label = f"{group}.{key}"
            if zones:
                n = _num(v)
                if n is not None:
                    walk_h(block, key, None, n, label)
                elif isinstance(v, str) and LIST_RX.match(v.strip()):
                    for i, x in enumerate(_parse_list(v)):
                        walk_h(block, key, i, x, f"{label}[{i}]")
                continue
            k = str(key).lower()
            if isinstance(v, str) and LIST_RX.match(v.strip()) and X_RX.search(k):
                for i, x in enumerate(_parse_list(v)):
                    add(block, key, i, x, "v", f"{label}[{i}]")
                continue
            n = _num(v)
            if n is None:
                continue
            if Y_RX.search(k):
                walk_h(block, key, None, n, label)
            elif X_RX.search(k):
                add(block, key, None, n, "v", label)
    return stage, markers


def _parse_list(s):
    inner = s.strip()[1:-1].strip()
    if not inner:
        return []
    return [float(x) if "." in x else int(x) for x in
            (p.strip() for p in inner.split(",")) if x]


class StageView(QWidget):
    """The canvas: the stage to scale, zone bands as horizontal lines,
    x/y anchors as labeled lines; drag one to move it, drop to write."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.stage, self.markers, self.write = {"w": 640, "h": 360}, [], None
        self._drag = None
        self.setMinimumSize(520, 300)
        self.setMouseTracking(True)

    def set_data(self, stage, markers, write):
        self.stage, self.markers, self.write = stage, markers, write
        self._drag = None
        self.update()

    # ── coordinate mapping ────────────────────────────────────────────────
    def _rect(self):
        m = 26.0                                    # the label margin
        w, h = self.width() - 2 * m, self.height() - 2 * m
        sx, sy = w / self.stage["w"], h / self.stage["h"]
        s = min(sx, sy)                             # to scale, never stretched
        ox = m + (w - self.stage["w"] * s) / 2
        oy = m + (h - self.stage["h"] * s) / 2
        return ox, oy, s

    def _to_px(self, x, y):
        ox, oy, s = self._rect()
        return ox + x * s, oy + y * s

    def _to_stage(self, px, py):
        ox, oy, s = self._rect()
        return (px - ox) / s, (py - oy) / s

    # ── painting ──────────────────────────────────────────────────────────
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        ox, oy, s = self._rect()
        x0, y0 = self._to_px(0, 0)
        x1, y1 = self._to_px(self.stage["w"], self.stage["h"])
        p.setPen(QPen(QColor("#5a5145"), 2))
        p.setBrush(QColor("#141210"))
        p.drawRect(QRect(int(x0), int(y0), int(x1 - x0), int(y1 - y0)))
        small = QFont(); small.setPointSize(7)
        p.setFont(small)
        for m in self.markers:
            hot = self._drag is not None and self._drag["m"] is m
            color = QColor("#e0b34c") if hot else (QColor("#8a7f68") if m["orient"] == "h" else QColor("#6f9ec9"))
            p.setPen(QPen(color, 2 if hot else 1))
            if m["orient"] == "h":
                px, py = self._to_px(0, m["value"])
                p.drawLine(int(x0), int(py), int(x1), int(py))
                p.setPen(color)
                p.drawText(int(x0) + 4, int(py) - 3, f"{m['label']}  {m['value']:g}")
            else:
                px, py = self._to_px(m["value"], 0)
                p.drawLine(int(px), int(y0), int(px), int(y1))
                p.setPen(color)
                p.drawText(int(px) + 3, int(y1) - 4, f"{m['label']}  {m['value']:g}")
        p.setPen(QPen(QColor("#5a5145"), 1))
        p.drawText(4, 14, f"stage {self.stage['w']:g}×{self.stage['h']:g} — drag a line; the drop writes the number")
        p.end()

    # ── dragging ──────────────────────────────────────────────────────────
    def _near(self, pos):
        best, bestd = None, 8.0
        for m in self.markers:
            if m["orient"] == "h":
                _x, py = self._to_px(0, m["value"])
                d = abs(pos.y() - py)
            else:
                px, _y = self._to_px(m["value"], 0)
                d = abs(pos.x() - px)
            if d < bestd:
                best, bestd = m, d
        return best

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            m = self._near(e.position().toPoint() if hasattr(e, "position") else e.pos())
            if m is not None:
                self._drag = {"m": m}
                self.update()

    def mouseMoveEvent(self, e):
        if self._drag is None:
            return
        pos = e.position().toPoint() if hasattr(e, "position") else e.pos()
        m = self._drag["m"]
        sx, sy = self._to_stage(pos.x(), pos.y())
        m["value"] = _round(sy if m["orient"] == "h" else sx)
        self.update()

    def mouseReleaseEvent(self, _e):
        if self._drag is not None and self.write is not None:
            self.write(self._drag["m"])
        self._drag = None
        self.update()


def _round(v):
    r = round(v)
    return int(r) if abs(v - r) < 0.01 else round(v, 2)


class LayoutMixin:
    """The Layout tab: appears when the folder's layout.yaml parses, beside
    the Assets tab. Entity actions don't act here (like the Assets page);
    the drag-drop writes go through change() — undo, dirty, the dialect."""

    def layout_doc(self):
        d = self.doc_by_name("layout.yaml")
        return d if (d is not None and isinstance(d.data, dict)) else None

    def on_layout(self):
        return bool(getattr(self, "layout_ok", False)) and \
            self.tabs.currentIndex() == len(self.docs) + (1 if self.assets_ok else 0)

    def fill_layout(self):
        d = self.layout_doc()
        if d is None:
            return
        stage, markers = layout_markers(d.data)
        self.search.hide()
        self.split.hide()
        self.layout_view.show()
        self.layout_view.set_data(stage, markers, self.layout_write)
        self.fields.clear()
        self.names.clear()
        self.title()

    def leave_layout(self):
        """Restore the YAML-tab chrome when another tab is picked."""
        self.search.show()
        self.split.show()
        self.layout_view.hide()

    def layout_write(self, m):
        """One dragged anchor lands: write the number back into layout.yaml
        through the same semantics as change() (remember for undo, dirty
        tracking, the strict dialect on save), then refresh the markers."""
        d = self.layout_doc()
        if d is None:
            return
        box, v = m["box"], m["value"]
        d.remember()
        if m["index"] is None:
            box[m["key"]] = type(_num(box.get(m["key"])) or int)(v)
        else:
            cur = box.get(m["key"])
            if isinstance(cur, str):
                xs = _parse_list(cur)
                xs[m["index"]] = v
                box[m["key"]] = type(cur)("[" + ", ".join(str(x) for x in xs) + "]")
            else:
                cur[m["index"]] = v
        self.title()
        LOG.info("layout", file="layout.yaml",
                 detail=f"{m['label']} -> {v:g}")
        self.fill_layout()
