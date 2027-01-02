"""The Packs tab (AP2, plan v4) — a creature's brain authored as behavior
phrases, in priority order, with forms instead of hand-written YAML.

One grammar, three consumers (the AP1 rule): the build validates every
phrase, engine/js/ai.js parses them at runtime, and this tab authors
them — the same closed vocabulary everywhere. A pack is a priority-
ordered list of PHRASES ('flee enemies when health_below 30') plus
event reactions; list order IS the priority (an interrupt is just a row
above), so the tab's whole idea is: see the rows in order, drag them,
and edit the selected one in a form:

* the behavior list — drag a row to re-prioritize (a press-drag-release
  is ONE undoable write; one Ctrl+Z reverts the move), click to select;
* the parameter form — behavior (the closed 8), teams (checkable, the
  teams.yaml ids — learned, the G5 spirit), the number parameters
  (distance / radius / pause / amount), and the condition dropdown (the
  closed 5, or none) with its number; a live preview shows the phrase
  the form assembles, and **Write phrase** commits it as ONE undoable
  write. An invalid draft (a teamless follow, a team the sheet never
  declared) is refused with the rule named — nothing written;
* **New behavior…** (a fresh 'wander radius 5', valid with no team) and
  **Delete behavior** (refused on the last row — the build requires at
  least one);
* **New pack…** — a fresh pack (a single-quoted name, one behavior) in
  the strict dialect's shape, with the id rules enforced (snake_case,
  unique, permanent);
* the used-by reverse lookup — which entities.yaml rows carry this
  pack in their ai: field;
* the events, displayed read-only (authoring them is a YAML edit for
  now; the build validates them).

Guardrails (the editor's own, kept): the entity ai: field's linked
drop-down already offers the pack ids (the G5 machinery — verified by
the suite); build errors naming ai_packs.yaml jump to the pack AND the
behavior they name; and only ai_packs.yaml is ever written."""
import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout,
                               QInputDialog, QLabel, QPushButton, QSpinBox,
                               QVBoxLayout, QWidget)
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.scalarstring import SingleQuotedScalarString

from gameforge_log import LOG

ID_RX = re.compile(r"[a-z][a-z0-9_]*")

# The closed vocabulary (engine/js/ai.js is the authority; the build's
# validator and this tab mirror it — the build is the gate).
BEHAVIORS = ("move_toward", "follow", "flee", "attack", "wander", "guard", "eat", "heal")
TEAM_BEHAVIORS = ("move_toward", "follow", "flee", "eat", "heal")
CONDITIONS = ("health_below", "health_above", "hunger_above", "target_within", "every")
PARAM_KEYS = ("distance", "radius", "pause", "amount")
EVENTS = ("on_death", "on_touch", "on_spawn")
NO_CONDITION = "(no condition)"
DEFAULT_PHRASE = "wander radius 5"      # valid with no team — a safe first row


# ═════════════════════════ the phrase grammar (pure, testable) ═════════════

def parse_phrase(phrase):
    """One phrase -> {behavior, teams, params, cond} — EXACTLY the
    runtime's parse (ai.js's _parsePhrase): tokens before 'when' are
    teams unless they are a parameter keyword (which eats one number);
    the condition is '<id> <n>' (or '<id> <n>s' for every). An unknown
    head behavior yields None (the tab refuses it before any write;
    the build is the gate)."""
    t = str(phrase).split()
    if not t or t[0] not in BEHAVIORS:
        return None
    out = {"behavior": t[0], "teams": [], "params": {}, "cond": None}
    i = 1
    while i < len(t):
        w = t[i]
        if w == "when":
            rest = t[i + 1:]
            if len(rest) >= 2 and rest[0] in CONDITIONS:
                try:
                    if rest[0] == "every" and rest[1].endswith("s"):
                        out["cond"] = ("every", int(rest[1][:-1]))
                    else:
                        out["cond"] = (rest[0], int(rest[1]))
                except ValueError:
                    pass
            break
        if w in PARAM_KEYS:
            if i + 1 < len(t):
                try:
                    out["params"][w] = int(t[i + 1])
                    i += 2
                    continue
                except ValueError:
                    pass
            break
        out["teams"].append(w)
        i += 1
    return out


def build_phrase(behavior, teams, params, cond):
    """The form's draft -> the phrase string, in the grammar's own order:
    behavior, teams, the parameter keywords (distance, radius, pause,
    amount), then 'when <condition> <n>' ('every' carries its s)."""
    t = [behavior] + [x for x in teams if x]
    for k in PARAM_KEYS:
        v = params.get(k)
        if v is not None:
            t += [k, str(v)]
    if cond:
        t += ["when", cond[0], f"{cond[1]}s" if cond[0] == "every" else str(cond[1])]
    return " ".join(t)


def phrase_problem(behavior, teams, known_teams):
    """The rule check before a write: a team-taking behavior needs at
    least one declared team. Returns the problem string or None — the
    same rule the build enforces, caught before the sheet is touched."""
    if behavior in TEAM_BEHAVIORS and not teams:
        return f"{behavior} needs a team — {behavior} <team> (check one)"
    bad = [x for x in teams if x not in known_teams]
    if bad:
        return (f"team '{bad[0]}' is not declared in teams.yaml — the build "
                "would refuse it")
    return None


# ═════════════════════════ the read path (pure, testable) ═════════════════

def pack_model(data_by_name):
    """The authorable model from the parsed settings docs:
    {packs: [{id, name, behaviors, events, used_by}], teams} — packs in
    file order, behaviors in file order (the priority), events as
    (event, effects) pairs in file order, used_by = the entities.yaml
    rows whose ai: names the pack (the reverse lookup), teams = the
    teams.yaml ids (the form's checkable choices)."""
    packs_doc = data_by_name.get("ai_packs.yaml") or {}
    ents_doc = data_by_name.get("entities.yaml") or {}
    teams_doc = data_by_name.get("teams.yaml") or {}

    teams = [str(k) for k in teams_doc.keys()] if isinstance(teams_doc, dict) else []
    users = {}
    if isinstance(ents_doc, dict):
        for eid, row in ents_doc.items():
            if isinstance(row, dict) and isinstance(row.get("ai"), str):
                users.setdefault(row["ai"], []).append(str(eid))

    packs = []
    if isinstance(packs_doc, dict):
        for pid, pk in packs_doc.items():
            if not isinstance(pk, dict):
                continue
            behaviors = [str(x) for x in (pk.get("behaviors") or []) if x is not None]
            events = []
            ev = pk.get("events")
            if isinstance(ev, dict):
                for k, eff in ev.items():
                    events.append((str(k), [str(x) for x in (eff or []) if x is not None]))
            packs.append({"id": pid, "name": str(pk.get("name") or pid),
                          "behaviors": behaviors, "events": events,
                          "used_by": users.get(pid, [])})
    return {"packs": packs, "teams": teams}


# ═══════════════════════ the behavior list (drag to re-prioritize) ═════════

class _Rows(QWidget):
    """The priority list: the pack's phrases, one row each, in order.
    Click selects; a press-drag-release reorders — the live preview
    shows the rows in their dragged order, and the release commits ONE
    write (one Ctrl+Z reverts the move). Row 0 is the highest priority;
    the caption says so."""

    ROW_H = 30

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows, self.sel = [], -1
        self.on_select = None               # (index) -> the form loads
        self.on_reorder = None              # (from, to) -> ONE undoable write
        self._drag = None                   # {'from': i, 'to': i}
        self.setMinimumHeight(140)
        self.setMouseTracking(True)

    def set_rows(self, rows, sel):
        self.rows, self.sel = list(rows), sel
        self._drag = None
        self.setMinimumHeight(max(140, len(self.rows) * self.ROW_H + 14))
        self.update()

    def _order(self):
        """The rows as they should DRAW right now: the live drag order."""
        if not self._drag or self._drag["from"] == self._drag["to"]:
            return list(self.rows)
        out = list(self.rows)
        row = out.pop(self._drag["from"])
        out.insert(min(self._drag["to"], len(out)), row)
        return out

    def _row_at(self, y):
        if not self.rows:
            return None
        return max(0, min(len(self.rows) - 1, int(y // self.ROW_H)))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        small = QFont(); small.setPointSize(8)
        p.setFont(small)
        p.setPen(QColor("#8a8074"))
        p.drawText(4, 12, "row order IS the priority — a row above interrupts (drag to reorder)")
        bold = QFont(); bold.setBold(True)
        for j, phrase in enumerate(self._order()):
            y = j * self.ROW_H + 16
            hot = self._drag is not None and self._drag["to"] == j
            sel = (self.sel == j and self._drag is None) or \
                  (self._drag is not None and self._drag["from"] == j)
            if sel or hot:
                p.setPen(QPen(QColor("#e0b34c"), 1 if sel else 2))
                p.drawRoundedRect(2, y + 2, self.width() - 6, self.ROW_H - 6, 4, 4)
            p.setPen(QColor("#e0b34c"))
            p.drawText(10, y + 20, f"{j + 1}.")
            t = str(phrase).split()
            p.setFont(bold); p.setPen(QColor("#dce6f2"))
            head = t[0] if t else ""
            p.drawText(34, y + 20, head)
            rest = " ".join(t[1:]) if len(t) > 1 else ""
            w = p.fontMetrics().horizontalAdvance(head + " ")
            p.setFont(small); p.setPen(QColor("#b7ac9c"))
            p.drawText(34 + w, y + 20, rest)
        p.end()

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        i = self._row_at(e.position().y())
        if i is None:
            return
        self._drag = {"from": i, "to": i}
        if i != self.sel:
            self.sel = i
            if self.on_select is not None:
                self.on_select(i)
        self.update()

    def mouseMoveEvent(self, e):
        if self._drag is None:
            return
        to = self._row_at(e.position().y())
        if to is not None and to != self._drag["to"]:
            self._drag["to"] = to
            self.update()

    def mouseReleaseEvent(self, _e):
        if self._drag is not None and self._drag["from"] != self._drag["to"] \
                and self.on_reorder is not None:
            self.on_reorder(self._drag["from"], self._drag["to"])
        self._drag = None
        self.update()


# ═══════════════════════════ the view ══════════════════════════════════════

class PackView(QWidget):
    """The Packs tab's widget: the pack picker, the drag-to-reorder
    behavior list, the selected phrase's parameter form, the used-by
    line and the read-only events. All persistent widgets except the
    team buttons (a refill rebuilds those — the palette's deleteLater
    pattern); a refill keeps the pack and row selection (the Animation
    tab's rule: a write must never bounce the pickers)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.model = None
        self.hooks = {}                     # the mixin's write paths
        self._sel = -1
        self._loading = False

        self.pick = QComboBox()
        self.new_btn = QPushButton("New pack…")
        self.used_lab = QLabel(wordWrap=True)
        self.used_lab.setStyleSheet("color: #8a8074;")
        bar = QWidget()
        bar_box = QHBoxLayout(bar)
        bar_box.setContentsMargins(0, 0, 0, 0)
        bar_box.addWidget(self.pick)
        bar_box.addWidget(self.new_btn)
        bar_box.addStretch(1)
        bar_box.addWidget(self.used_lab)

        self.rows = _Rows()
        self.add_btn = QPushButton("New behavior…")
        self.del_btn = QPushButton("Delete behavior")
        list_bar = QWidget()
        list_bar_box = QHBoxLayout(list_bar)
        list_bar_box.setContentsMargins(0, 0, 0, 0)
        list_bar_box.addWidget(self.add_btn)
        list_bar_box.addWidget(self.del_btn)
        list_bar_box.addStretch(1)

        self.beh_spin = QComboBox()
        self.team_box = QWidget()
        self._team_lay = QHBoxLayout(self.team_box)
        self._team_lay.setContentsMargins(0, 0, 0, 0)
        self._team_btns = {}
        self.param_spins = {}
        self.param_checks = {}
        params_w = QWidget()
        params_box = QHBoxLayout(params_w)
        params_box.setContentsMargins(0, 0, 0, 0)
        for k in PARAM_KEYS:
            chk = QCheckBox(k)
            sp = QSpinBox(); sp.setRange(0, 99999)
            self.param_checks[k] = chk
            self.param_spins[k] = sp
            params_box.addWidget(chk); params_box.addWidget(sp)
        params_box.addStretch(1)
        self.cond_spin = QComboBox()
        self.cond_spin.addItems([NO_CONDITION] + list(CONDITIONS))
        self.cond_num = QSpinBox(); self.cond_num.setRange(1, 99999)
        cond_w = QWidget()
        cond_box = QHBoxLayout(cond_w)
        cond_box.setContentsMargins(0, 0, 0, 0)
        cond_box.addWidget(QLabel("When")); cond_box.addWidget(self.cond_spin)
        cond_box.addWidget(self.cond_num)
        cond_box.addStretch(1)

        self.preview_lab = QLabel(wordWrap=True)
        self.preview_lab.setStyleSheet("color: #e0b34c;")
        self.write_btn = QPushButton("Write phrase")
        self.form_msg = QLabel(wordWrap=True)
        self.form_msg.setStyleSheet("color: #d0563c;")
        self.form_msg.hide()
        form = QWidget()
        form_box = QVBoxLayout(form)
        form_box.setContentsMargins(0, 4, 0, 0)
        for w in (self.beh_spin, self.team_box, params_w, cond_w,
                  self.preview_lab, self.write_btn, self.form_msg):
            form_box.addWidget(w)
        self.events_lab = QLabel(wordWrap=True)
        self.events_lab.setStyleSheet("color: #8a8074;")

        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(bar)
        box.addWidget(self.rows)
        box.addWidget(list_bar)
        box.addWidget(form)
        box.addWidget(self.events_lab)
        box.addStretch(1)

        self.beh_spin.addItems(list(BEHAVIORS))
        self.pick.currentIndexChanged.connect(self._pack_picked)
        self.new_btn.clicked.connect(self._new_clicked)      # bound methods
        self.add_btn.clicked.connect(self._add_clicked)      # (the G5 rule)
        self.del_btn.clicked.connect(self._del_clicked)
        self.write_btn.clicked.connect(self._write_clicked)
        for w in (self.beh_spin, self.cond_spin):
            w.currentIndexChanged.connect(self._draft_changed)   # the live preview
        for w in self.param_spins.values():
            w.valueChanged.connect(self._draft_changed)
        for chk in self.param_checks.values():
            chk.toggled.connect(self._draft_changed)
        self.cond_spin.currentIndexChanged.connect(self._draft_changed)

    # ── the refill ────────────────────────────────────────────────────────
    def set_data(self, model, hooks):
        self.model, self.hooks = model, hooks
        if not model or not model["packs"]:
            return
        keep = self.pick.currentData()
        self._loading = True
        self.pick.blockSignals(True)
        self.pick.clear()
        for pk in model["packs"]:
            self.pick.addItem(f"{pk['name']}  ({pk['id']})", pk["id"])
        i = self.pick.findData(keep) if keep is not None else -1
        self.pick.setCurrentIndex(i if i >= 0 else 0)
        self.pick.blockSignals(False)
        self._build_teams()
        self._loading = False
        self._show()

    def _build_teams(self):
        while self._team_lay.count():
            item = self._team_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._team_btns = {}
        for tid in (self.model["teams"] if self.model else []):
            b = QPushButton(tid)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.toggled.connect(self._draft_changed)           # the live preview
            self._team_lay.addWidget(b)
            self._team_btns[tid] = b
        self._team_lay.addStretch(1)

    # ── selection ─────────────────────────────────────────────────────────
    def current_pack(self):
        if not self.model:
            return None
        pid = self.pick.currentData()
        return next((p for p in self.model["packs"] if p["id"] == pid), None)

    def select_pack(self, pid, row=None):
        i = self.pick.findData(pid)
        if i < 0:
            return
        if self.pick.currentIndex() != i:
            self._loading = True
            self.pick.setCurrentIndex(i)
            self._loading = False
        if row is not None:
            self._sel = row
        self._show()

    def open_error(self, pid, phrase):
        """A build error named this pack (and maybe this exact behavior):
        select the pack and the row, so the jump lands on what broke."""
        row = None
        pk = next((p for p in self.model["packs"] if p["id"] == pid), None) \
            if self.model else None
        if pk is not None and phrase is not None:
            for j, ph in enumerate(pk["behaviors"]):
                if str(ph) == phrase:
                    row = j
                    break
        self.select_pack(pid, row)

    def _pack_picked(self, _i):
        if self._loading:
            return
        self._sel = -1
        self._show()

    # ── showing the pack + the selected phrase's form ─────────────────────
    def _show(self):
        pk = self.current_pack()
        if pk is None:
            self.rows.set_rows([], -1)
            return
        if self._sel >= len(pk["behaviors"]):
            self._sel = len(pk["behaviors"]) - 1
        if self._sel < 0 and pk["behaviors"]:
            self._sel = 0
        self.rows.on_select = self._row_selected
        self.rows.on_reorder = self._reordered
        self.rows.set_rows(pk["behaviors"], self._sel)
        if pk["used_by"]:
            self.used_lab.setText("Used by: " + ", ".join(pk["used_by"]))
        else:
            self.used_lab.setText("Used by: — (no entity's ai: names this pack yet)")
        if pk["events"]:
            self.events_lab.setText("events (read-only here): " +
                                    "  ·  ".join(f"{ev}: {', '.join(eff)}"
                                                 for ev, eff in pk["events"]))
        else:
            self.events_lab.setText("events: none")
        self._load_form()

    def _row_selected(self, i):
        self._sel = i
        self._load_form()

    def _load_form(self):
        """The selected phrase -> the form's widgets (a draft until Write)."""
        pk = self.current_pack()
        phrase = pk["behaviors"][self._sel] \
            if pk is not None and 0 <= self._sel < len(pk["behaviors"]) else None
        self._loading = True
        if phrase is None:
            self.write_btn.setEnabled(False)
            self.preview_lab.setText("")
            self.form_msg.hide()
            self._loading = False
            return
        self.write_btn.setEnabled(True)
        parts = parse_phrase(phrase) or {"behavior": BEHAVIORS[0], "teams": [],
                                         "params": {}, "cond": None}
        self.beh_spin.setCurrentText(parts["behavior"])
        for tid, b in self._team_btns.items():
            b.setChecked(tid in parts["teams"])
        for k in PARAM_KEYS:
            v = parts["params"].get(k)
            self.param_checks[k].setChecked(v is not None)
            self.param_spins[k].setValue(v if v is not None else 0)
        if parts["cond"] is None:
            self.cond_spin.setCurrentText(NO_CONDITION)
            self.cond_num.setValue(1)
        else:
            self.cond_spin.setCurrentText(parts["cond"][0])
            self.cond_num.setValue(parts["cond"][1])
        self._loading = False
        self._draft_changed()

    def _draft(self):
        teams = [tid for tid, b in self._team_btns.items() if b.isChecked()]
        params = {k: self.param_spins[k].value()
                  for k in PARAM_KEYS if self.param_checks[k].isChecked()}
        cond = None
        if self.cond_spin.currentText() != NO_CONDITION:
            cond = (self.cond_spin.currentText(), self.cond_num.value())
        return build_phrase(self.beh_spin.currentText(), teams, params, cond), teams

    def _draft_changed(self, *_):
        if self._loading:
            return
        phrase, _ = self._draft()
        self.preview_lab.setText(f"preview: '{phrase}'")
        self.form_msg.hide()

    # ── the write hooks (each ONE undoable write) ─────────────────────────
    def _write_clicked(self, _c=False):
        pk = self.current_pack()
        if pk is None or not (0 <= self._sel < len(pk["behaviors"])):
            return
        phrase, teams = self._draft()
        problem = phrase_problem(self.beh_spin.currentText(), teams,
                                 self.model["teams"])
        if problem:
            self.form_msg.setText(problem + " — nothing written.")
            self.form_msg.show()
            return
        self.hooks["write"](pk["id"], self._sel, phrase)

    def _reordered(self, frm, to):
        pk = self.current_pack()
        if pk is not None:
            self.hooks["reorder"](pk["id"], frm, to)

    def _add_clicked(self, _c=False):
        pk = self.current_pack()
        if pk is not None:
            self.hooks["add"](pk["id"])

    def _del_clicked(self, _c=False):
        pk = self.current_pack()
        if pk is not None and 0 <= self._sel < len(pk["behaviors"]):
            self.hooks["delete"](pk["id"], self._sel)

    def _new_clicked(self, _c=False):
        self.hooks["new"]()


class PackMixin:
    """The Packs tab: appears when ai_packs.yaml parses with at least one
    pack, after the Animation tab. Every authoring action is ONE
    remember()-based write (undo, dirty, the strict dialect), and only
    ai_packs.yaml is ever written."""

    def packs_doc(self):
        d = self.doc_by_name("ai_packs.yaml")
        return d if (d is not None and isinstance(d.data, dict)) else None

    def packs_tab_index(self):
        return len(self.docs) + (1 if self.assets_ok else 0) + \
            (1 if self.layout_ok else 0) + (1 if self.level_ok else 0) + \
            (1 if self.anim_ok else 0)

    def on_packs(self):
        return bool(getattr(self, "packs_ok", False)) and \
            self.tabs.currentIndex() == self.packs_tab_index()

    def fill_packs(self):
        d = self.packs_doc()
        if d is None:
            return
        model = pack_model({x.path.name: x.data for x in self.docs if not x.error})
        if not model["packs"]:
            return
        self.search.hide()
        self.split.hide()
        self.packs_view.show()
        self.packs_view.set_data(model, {"new": self.packs_new,
                                         "add": self.packs_add_behavior,
                                         "delete": self.packs_delete_behavior,
                                         "write": self.packs_write_phrase,
                                         "reorder": self.packs_reorder})
        self.fields.clear()
        self.names.clear()
        self.title()

    def leave_packs(self):
        """Restore the YAML-tab chrome when another tab is picked."""
        self.search.show()
        self.split.show()
        self.packs_view.hide()

    def goto_packs(self, pid=None, phrase=None):
        """A build error named ai_packs.yaml — land on the pack (and the
        behavior) it named, on this tab."""
        self.tabs.setCurrentIndex(self.packs_tab_index())
        self.fill_packs()
        if pid is not None:
            self.packs_view.open_error(pid, phrase)

    # ── the write paths ───────────────────────────────────────────────────
    def _pack_block(self, pid):
        """(doc, the pack's block) or None."""
        d = self.packs_doc()
        if d is None:
            return None
        block = d.data.get(pid)
        if not isinstance(block, dict):
            return None
        return d, block

    @staticmethod
    def _flow_phrases(phrases):
        """A fresh behaviors list in the dialect's own shape: a FLOW list
        of single-quoted phrases."""
        seq = CommentedSeq(SingleQuotedScalarString(str(x)) for x in phrases)
        seq.fa.set_flow_style()
        return seq

    def packs_new(self):
        """New pack… — a fresh pack (a single-quoted display name, one
        'wander radius 5' behavior) in the strict dialect's shape, then
        selected and authorable immediately. Id rules: snake_case,
        unique, permanent (a save key)."""
        d = self.packs_doc()
        if d is None or not isinstance(d.data, dict):
            return
        ids = set(d.data)
        base, n = "pack", 2
        while f"{base}_{n}" in ids:
            n += 1
        pid, ok = QInputDialog.getText(
            self, "New pack",
            "The pack's id (snake_case, permanent - a save key):\n"
            "Entities name it in their ai: field.",
            text=f"{base}_{n}")
        if not ok:
            return
        pid = pid.strip()
        if not ID_RX.fullmatch(pid):
            self.statusBar().showMessage(
                f"'{pid}' is not a snake_case id (lowercase letters, digits, _).", 8000)
            return
        if pid in ids:
            self.statusBar().showMessage(f"'{pid}' already exists - ids are permanent.", 8000)
            return
        d.remember()
        entry = CommentedMap()
        entry["name"] = SingleQuotedScalarString(pid.replace("_", " ").title())
        entry["behaviors"] = self._flow_phrases([DEFAULT_PHRASE])
        entry.lc.line = entry.lc.col = None     # no file position - a fresh entry
        d.data[pid] = entry
        self.title()
        LOG.info("packs", file="ai_packs.yaml",
                 detail=f"created pack {pid} (behaviors: ['{DEFAULT_PHRASE}'])")
        self.fill_packs()
        self.packs_view.select_pack(pid, row=0)

    def packs_add_behavior(self, pid):
        """New behavior… — one fresh phrase appended at the list's END (the
        lowest priority), selected and authorable immediately."""
        got = self._pack_block(pid)
        if got is None:
            return
        d, block = got
        behaviors = [x for x in (block.get("behaviors") or []) if x is not None]
        d.remember()
        block["behaviors"] = self._flow_phrases(behaviors + [DEFAULT_PHRASE])
        self.title()
        LOG.info("packs", file="ai_packs.yaml",
                 detail=f"{pid}: appended behavior '{DEFAULT_PHRASE}'")
        self.fill_packs()
        self.packs_view.select_pack(pid, row=len(behaviors))

    def packs_delete_behavior(self, pid, index):
        """Delete behavior — refused on the last row (the build requires at
        least one), else removed through remember() (Ctrl+Z restores)."""
        got = self._pack_block(pid)
        if got is None:
            return
        d, block = got
        behaviors = [x for x in (block.get("behaviors") or []) if x is not None]
        if not (0 <= index < len(behaviors)):
            return
        if len(behaviors) <= 1:
            self.statusBar().showMessage(
                "A pack keeps at least one behavior — the build requires it "
                "(edit the row instead).", 8000)
            return
        d.remember()
        gone = behaviors.pop(index)
        block["behaviors"] = self._flow_phrases(behaviors)
        self.title()
        LOG.info("packs", file="ai_packs.yaml",
                 detail=f"{pid}: deleted behavior '{gone}'")
        self.fill_packs()
        self.packs_view.select_pack(pid, row=min(index, len(behaviors) - 1))

    def packs_write_phrase(self, pid, index, phrase):
        """Write phrase — the form's draft replaces the selected row, ONE
        undoable write, in the dialect's own shape (a single-quoted
        phrase in the flow list)."""
        got = self._pack_block(pid)
        if got is None:
            return
        d, block = got
        behaviors = [x for x in (block.get("behaviors") or []) if x is not None]
        if not (0 <= index < len(behaviors)):
            return
        d.remember()
        behaviors[index] = phrase
        block["behaviors"] = self._flow_phrases(behaviors)
        self.title()
        LOG.info("packs", file="ai_packs.yaml",
                 detail=f"{pid}: behavior {index + 1} -> '{phrase}'")
        self.fill_packs()
        self.packs_view.select_pack(pid, row=index)

    def packs_reorder(self, pid, frm, to):
        """A drag landed: the row moves from frm to to — the priority
        change committed as ONE undoable write (one Ctrl+Z reverts the
        whole move), the list rebuilt in the dialect's own shape."""
        got = self._pack_block(pid)
        if got is None:
            return
        d, block = got
        behaviors = [x for x in (block.get("behaviors") or []) if x is not None]
        if not (0 <= frm < len(behaviors)) or not (0 <= to < len(behaviors)):
            return
        d.remember()
        row = behaviors.pop(frm)
        behaviors.insert(to, row)
        block["behaviors"] = self._flow_phrases(behaviors)
        self.title()
        LOG.info("packs", file="ai_packs.yaml",
                 detail=f"{pid}: behavior {frm + 1} moved to priority {to + 1}")
        self.fill_packs()
        self.packs_view.select_pack(pid, row=to)
