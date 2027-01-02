"""The YAML editor half of the Main window — tabs are files, the left list
is entries, the right panel is fields. Everything about editing data:
search and the entry list, the field widgets (with the value drop-downs),
add / duplicate / delete, add / delete field, undo and redo, copy and
paste, new files and Save As copies, Open folder and Reload — and the
file-safety trio: back up before every save, save byte-faithfully (never a
stray .tmp), restore a backup."""
import copy, hashlib, re, shutil
from datetime import datetime
from pathlib import Path
from ruamel.yaml.scalarstring import SingleQuotedScalarString
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog,
                               QInputDialog, QLineEdit, QMessageBox,
                               QPlainTextEdit, QTextEdit, QTreeWidgetItem)
from gameforge_core import (BACKUPS, CONFIG, HOME, REF_RX, LOOSE_REF_RX, Doc,
                            Profile, blank, convert, display, dump, is_group, yaml,
                            label_of, lookup, ref_of, resolve_ref, check_refs,
                            used)
from gameforge_level import level_model
from gameforge_anim import anim_model
from gameforge_packs import pack_model
from gameforge_play import PLAY_AVAILABLE
from gameforge_log import LOG

class Combo(QComboBox):
    def wheelEvent(self, e): e.ignore()  # scrolling the page must not change values

class EditorMixin:
    """The YAML-tab half of the Main window (fill_assets and friends live in
    AssetsMixin; the window chrome itself lives in gameforge_window)."""

    def open(self):
        if not self.discard_ok(): return
        path = QFileDialog.getExistingDirectory(self, "Choose your YAML folder",
                                                str(self.folder) if self.folder else "")
        if path: self.load(Path(path))
    def reload(self):
        self.commit()                      # 0.9.1 (D2): never drop a typed-but-uncommitted edit
        if self.folder and self.discard_ok(): self.load(self.folder)
    def files(self):
        return sorted(p for p in self.folder.iterdir() if p.suffix.lower() in (".yaml", ".yml") and p.stem.lower() != "schema")
    def load(self, folder):
        if not folder.is_dir():             # 0.9.1 (C3): a missing folder is a message, not a crash
            QMessageBox.warning(self, "Open folder", f"{folder} does not exist or is not a folder.")
            LOG.warning("open", file=str(folder), detail="folder not found; nothing loaded")
            return
        self.folder = folder; self.docs = [Doc(p) for p in self.files()]
        self.sweep_tmp()
        self.profile = Profile(folder)
        # AP2 (the VE2 bug's lesson): a format-2 project's build refuses
        # any non-snake_case key - the editor gates the ids it creates
        # (insert) so a refused build can never surprise Play again.
        self.format2 = False
        try:
            pf = yaml.load((folder.parent / "project.yaml").read_text(encoding="utf-8"))
            self.format2 = isinstance(pf, dict) and pf.get("format") == 2
        except (OSError, AttributeError):
            pass
        if self.profile.load_error:         # 0.9.1 (W10): a damaged profile is no longer silent
            self.statusBar().showMessage("The saved Project settings could not be read — defaults are in use (Debug, F12, has the details).", 10000)
            LOG.warning("profile", file=self.profile.path.name, detail=self.profile.load_error)
        for d in self.docs:
            if d.error:
                LOG.warning("load", file=d.path.name, detail=d.error.replace("\n", " ")[:300])
            for ln, ref in d.ref_notes:     # 0.9.1: warn about unmarked bare-ref shapes — change nothing
                LOG.warning("ref", file=d.path.name,
                            detail=f"line {ln}: {{{ref}}} is not the marked 3-part key shape — left exactly as-is")
        notes = []
        if any(d.ref_notes for d in self.docs):
            notes.append("A bare {dotted.ref} shape the editor does not mark was left untouched")
        self.build_links()                          # G5: the learned cross-file id pools
        broken = check_refs(self.docs)              # G5: flag broken links before build
        self.broken_refs = {(f, p, r) for f, p, r, _ in broken}
        for f, p, r, why in broken:
            LOG.warning("link", file=f, detail=f"{p}: {{{r}}} — {why}")
        if broken:
            notes.append(f"{len(broken)} broken link(s) flagged — a build would refuse them")
        if notes:
            self.statusBar().showMessage(" · ".join(notes) + " — see Debug (F12).", 15000)
        self.assets_ok = False; self.last_asset_doc = None
        self.tabs.blockSignals(True)
        while self.tabs.count(): self.tabs.removeTab(0)
        for d in self.docs: self.tabs.addTab(d.path.stem.replace("_", " ").title() + (" (error)" if d.error else ""))
        # 0.9: the Assets page rides on the game's asset manifests and needs
        # the game root beside them. G1 (0.9.10): the root marker is the
        # GameForge project format — project.yaml OR build.py (the RT layout)
        # and the manifests are graphics.yaml and/or audio.yaml (sprites.yaml
        # optional: it groups, it doesn't gate).
        parent = folder.parent
        is_project = (parent / "project.yaml").is_file() or (parent / "build.py").is_file()
        if self.asset_docs() and is_project:
            self.assets_ok = True
            self.tabs.addTab("Assets")
            # G1: each manifest stands alone — a present-but-misshapen one is
            # called out by name, never silently skipped
            for fname, group in (("graphics.yaml", "sprites"), ("audio.yaml", "audio")):
                d = self.doc_by_name(fname)
                if d is not None and not isinstance(d.data.get(group), dict):
                    self.statusBar().showMessage(
                        f"{fname} is present but not the manifest shape (a {group}: group of rows) — "
                        f"its side of the Assets page is off.", 10000)
                    LOG.warning("assets", file=fname,
                                detail="wrong manifest shape — this side of the Assets page is off")
        elif is_project and \
             {d.path.name for d in self.docs if not d.error} & {"graphics.yaml", "audio.yaml"}:
            self.statusBar().showMessage("The Assets page is off: graphics/audio are present but not the manifest shape (a sprites:/audio: group of rows).", 10000)
            LOG.warning("assets", detail="Assets page disabled — the manifest shape check failed")
        # G5 (0.9.11): the Layout tab — a to-scale stage view of layout.yaml
        self.layout_ok = self.layout_doc() is not None
        if self.layout_ok:
            self.tabs.addTab("Layout")
        # VE1 (plan v4): the Level tab — the world layer's levels.yaml to
        # scale, entities draggable to their grid position
        lv_model = level_model({x.path.name: x.data for x in self.docs if not x.error})
        self.level_ok = self.level_doc() is not None and bool(lv_model["levels"])
        if self.level_ok:
            self.tabs.addTab("Level")
        # VE3 (plan v4): the Animation tab — the sprite catalog's clips,
        # authored with a scrub preview that plays what the game will
        an_model = anim_model({x.path.name: x.data for x in self.docs if not x.error})
        self.anim_ok = self.anim_doc() is not None and bool(an_model["families"])
        if self.anim_ok:
            self.tabs.addTab("Animation")
        # AP2 (plan v4): the Packs tab - a creature's brain authored as
        # behavior phrases, in priority order
        pk_model = pack_model({x.path.name: x.data for x in self.docs if not x.error})
        self.packs_ok = self.packs_doc() is not None and bool(pk_model["packs"])
        if self.packs_ok:
            self.tabs.addTab("Packs")
        # VE4-L (plan v4): the embedded play panel — the game plays inside
        # the app (needs QtWebEngine AND a play file)
        self.play_ok = PLAY_AVAILABLE and bool((self.profile.play or "").strip())
        if self.play_ok:
            self.tabs.addTab("Play")
        self.tabs.blockSignals(False); self.fill_list()
        try:
            HOME.mkdir(exist_ok=True); CONFIG.write_text(str(folder.resolve()), encoding="utf-8")
        except OSError:
            pass

    def sweep_tmp(self):
        """0.9.1 (W1): remove our own stale <name>.tmp from a save that died
        mid-write — only when the same-named .yaml/.yml sits beside it."""
        for p in self.folder.glob("*.tmp"):
            if p.with_suffix(".yaml").exists() or p.with_suffix(".yml").exists():
                try:
                    p.unlink(); LOG.info("save", file=p.name, detail="stale .tmp removed on load")
                except OSError:
                    pass
    # ── G5 (0.9.11): the learned cross-file id pools (linked drop-downs) ──
    def id_pool(self, d):
        """A doc's entry ids: its top-level keys plus the children of its
        top-level groups (characters.yaml's roster, sprites.yaml's families).
        Group keys themselves are excluded — they are structure, not ids."""
        ids = set()
        for k, v in d.data.items():
            if is_group(v):
                ids.update(str(c) for c in v.keys())
            else:
                ids.add(str(k))
        return ids

    def build_links(self):
        """Learn which fields link to which files, from the data itself: a
        field links to a file when any of its values (folder-wide) is one of
        that file's entry ids. Those ids then ride the field's drop-down, so
        picking from the list can never name a missing id."""
        self.broken_refs = set()
        pools = {d.path.stem: self.id_pool(d) for d in self.docs if not d.error}
        values = {}
        for d in self.docs:
            if d.error:
                continue
            for k, vs in used(d.data, {}).items():
                values.setdefault(k, set()).update(
                    str(v) for v in vs if isinstance(v, str) and v and "\n" not in v)
        self.links = {}
        for k, vals in values.items():
            hit = {stem: ids for stem, ids in pools.items() if vals & ids}
            if hit:
                self.links[k] = hit

    def linked_choices(self, k, current):
        """The cross-file id choices for field k: the linked files' ids, plus
        any file whose pool contains the current value (a first link, before
        the field name has history)."""
        out = []
        pools = dict(self.links.get(k, {}))
        if current:
            for d in self.docs:
                if not d.error and current in self.id_pool(d):
                    pools.setdefault(d.path.stem, self.id_pool(d))
        for stem in sorted(pools):
            out += sorted(pools[stem])
        return out

    def fill_list(self, *_, select=None):
        self._stop_anim()                            # G5: leaving the Assets panel stops the clip
        if self.layout_view.isVisible() and not self.on_layout():
            self.leave_layout()                      # G5: restore the YAML chrome
        if self.level_view.isVisible() and not self.on_level():
            self.leave_level()                       # VE1: restore the YAML chrome
        if self.anim_view.isVisible() and not self.on_anim():
            self.leave_anim()                        # VE3: restore the YAML chrome
        if self.packs_view.isVisible() and not self.on_packs():
            self.leave_packs()                       # AP2: restore the YAML chrome
        if self.play_view.isVisible() and not self.on_play():
            self.leave_play()                        # VE4: restore the YAML chrome
        if self.on_layout(): return self.fill_layout()
        if self.on_level(): return self.fill_level()
        if self.on_anim(): return self.fill_anim()
        if self.on_packs(): return self.fill_packs()
        if self.on_play(): return self.fill_play()
        if self.on_assets(): return self.fill_assets(select=select)
        select = select if select is not None else self.key()
        d = self.doc(); self.fields.clear()
        self.names.blockSignals(True); self.names.clear()
        chosen, text = None, self.search.text().lower()
        def node(parent, path, caption):
            item = QTreeWidgetItem(parent, [caption]); item.setData(0, Qt.UserRole, list(path))
            self.paint(item, d, path); return item
        if d and d.error:
            self.fields.addTopLevelItem(QTreeWidgetItem(["File not loaded (left unchanged)", d.error.replace("\n", " ")]))
        elif d:
            fields = self.profile.label_fields(d)
            for k, v in d.data.items():
                children = list(v.items()) if is_group(v) else []
                found = [(c, x) for c, x in children if text in f"{k} {c} {label_of(x, fields) if isinstance(x, dict) else x} {x}".lower()]
                if (not found) if children else (text not in f"{k} {v}".lower()): continue
                top = node(self.names.invisibleRootItem(), (k,), str(k))
                for item, path in [(top, (k,))] + [
                        (node(top, (k, c), f"{c}  \u2014  {lab}" if (lab := label_of(x, fields)) else str(c)), (k, c))
                        for c, x in found]:
                    if path == select: chosen = item
                top.setExpanded(True)
        self.names.blockSignals(False)
        if chosen: self.names.setCurrentItem(chosen); self.show_entity()
        self.title()
    def paint(self, item, d, path):
        try: old = lookup(d.original, path)
        except (KeyError, TypeError): return item.setForeground(0, QColor("#2e9e44"))
        changed = lookup(d.data, path) != old
        item.setData(0, Qt.ForegroundRole, QColor("#d97706") if changed else None)

    def show_entity(self, *_):
        self.fields.clear(); self.refs = []
        if self.on_layout() or self.on_level() or self.on_anim() or self.on_packs() or self.on_play(): return   # G5/VE1/VE3/AP2/VE4: a canvas owns its tab
        if self.on_assets(): return self.show_asset()
        d, path = self.doc(), self.key()
        if d is None or path is None: return
        self.known = used(d.data, {})
        value = lookup(d.data, path)
        head = QTreeWidgetItem(self.fields, ["ID"])
        ident = QLineEdit(str(path[-1])); ident.setReadOnly(True)
        self.fields.setItemWidget(head, 1, ident)
        if is_group(value) and len(path) == 1:
            QTreeWidgetItem(self.fields, ["", "Group: pick an entry under it on the left."])
        elif isinstance(value, (dict, list)): self.branch(self.fields.invisibleRootItem(), value)
        else: self.field(self.fields.invisibleRootItem(), lookup(d.data, path[:-1]), path[-1])
        self.fields.expandAll()
        for i, (box, name) in enumerate(self.refs):
            if self.goto and box is self.goto[0] and name == self.goto[1]:
                for row in self.fields.findItems("*", Qt.MatchWildcard | Qt.MatchRecursive):
                    if row.data(0, Qt.UserRole) == i:
                        self.fields.setCurrentItem(row); self.fields.scrollToItem(row)
                        w = self.fields.itemWidget(row, 1)
                        if w: w.setFocus()
                self.goto = None
    def branch(self, parent, box):
        for k in (box.keys() if isinstance(box, dict) else range(len(box))):
            self.field(parent, box, k)
    def field(self, parent, box, k):
        value = box[k]; row = QTreeWidgetItem(parent, [str(k)])
        row.setData(0, Qt.UserRole, len(self.refs)); self.refs.append((box, k))
        if isinstance(value, (dict, list)): return self.branch(row, value)
        flag = type(value).__name__ == "ScalarBoolean"
        if isinstance(value, bool) or flag:
            w = QCheckBox(); w.setChecked(bool(value))
            w._gf = (box, k)
            w.toggled.connect(self.check_flipped)
        elif isinstance(value, str) and "\n" in str(value):
            w = QPlainTextEdit(display(value)); w.setFixedHeight(80)
            w._gf = (box, k)
            w.textChanged.connect(self.text_typed)
        else:
            shown = "" if value is None else display(value)
            choices = sorted({display(x) for x in self.known.get(str(k), []) if isinstance(x, str) and str(x) and "\n" not in str(x)})
            choices += [x for x in self.profile.enums.get(str(k), []) if x not in choices]
            choices += [x for x in self.linked_choices(str(k), shown) if x not in choices]   # G5
            if ref_of(value):                     # G5: a broken link is red before build
                ok, why = resolve_ref(self.docs, ref_of(value))
                if not ok:
                    row.setForeground(0, QColor("#c0392b")); row.setForeground(1, QColor("#c0392b"))
                    row.setToolTip(1, f"Broken link — {why}. A build would refuse it.")
            if isinstance(value, str) and len(choices) > 1:
                combo = Combo(); combo.setEditable(True); combo.setInsertPolicy(QComboBox.NoInsert)
                combo.addItems(choices); combo.setCurrentText(shown)
                w, holder = combo.lineEdit(), combo
                w._gf = combo._gf = (box, k)
                combo.textActivated.connect(self.combo_picked)
            else:
                w = holder = QLineEdit(shown)
                w._gf = (box, k)
            w.editingFinished.connect(self.edit_done)
            w = holder
        self.fields.setItemWidget(row, 1, w)

    # ── 0.9.11 (G5): the field editors report through bound methods only. A
    # lambda capturing the window, on a widget the tree's clear() deletes at
    # every rebuild, outlives its button as a zombie connection that aborts a
    # later event loop (a mid-session Bus error); a QObject-to-QObject
    # connection Qt cleans up itself, so the (box, key) payload rides the
    # widget and the slot reads it back off its sender.
    def check_flipped(self, on):
        box, k = self.sender()._gf
        self.change(box, k, on)
    def text_typed(self):
        w = self.sender(); box, k = w._gf
        self.change(box, k, SingleQuotedScalarString(w.toPlainText()))
    def edit_done(self):
        self.commit_edit(self.sender())
    def combo_picked(self, _):
        self.commit_edit(self.sender().lineEdit())
    def commit_edit(self, w):
        box, k = w._gf
        if w.text() == ("" if box[k] is None else display(box[k])): return
        try:
            self.change(box, k, convert(box[k], w.text()))
        except ValueError:
            w.setText(display(box[k])); self.statusBar().showMessage(f"{k} needs a number", 5000)
            return
        t = w.text().strip()          # 0.9.1: a typed ref that is not live is said, not silent
        if REF_RX.fullmatch(t) is None and LOOSE_REF_RX.fullmatch(t):
            self.statusBar().showMessage(f"Stored as text — only 3-part {{a.b.c}} refs are live.", 6000)
            LOG.info("ref", detail=f"typed {t} stored as text — not a live-ref shape")
        r = ref_of(box[k])            # G5: a live ref is checked the moment it lands
        if r:
            ok, why = resolve_ref(self.docs, r)
            if ok:
                self.broken_refs.discard((self.doc().path.name, ".".join(map(str, self.key() or ())) + f".{k}", r))
                self.statusBar().showMessage(f"{{{r}}} resolves.", 4000)
            else:
                self.statusBar().showMessage(f"Broken link: {{{r}}} — {why}. A build would refuse it.", 10000)
                LOG.warning("link", file=self.doc().path.name if self.doc() else "?",
                            detail=f"{k}: {{{r}}} — {why}")
    def change(self, box, k, value):
        d = self.doc()
        d.remember(); box[k] = value
        self.repaint_names(); self.title()

    def selected(self):
        row = self.fields.currentItem()
        index = row.data(0, Qt.UserRole) if row else None
        return None if index is None else self.refs[index]
    def repaint_names(self):
        item = self.names.currentItem()
        while item:
            self.paint(item, self.doc(), tuple(item.data(0, Qt.UserRole))); item = item.parent()
    def refresh(self):
        self.repaint_names()
        QTimer.singleShot(0, self.show_entity); self.title()
    def add_field(self):
        self.commit()
        if self.on_assets() or self.on_layout() or self.on_level() or self.on_anim() or self.on_packs() or self.on_play(): return self.assets_only("Add field")
        if self.key() is None or (self.key() == self.group()):
            return QMessageBox.information(self, "Add field", "Pick an entry on the left first.")
        target = lookup(self.doc().data, self.key())
        if self.selected():
            box, k = self.selected()
            target = box[k] if isinstance(box[k], (dict, list)) else box
        if not isinstance(target, (dict, list)):
            return QMessageBox.information(self, "Add field", "This entry is a single value, so it can't hold fields.")
        types = {"Text": "", "Whole number": 0, "Decimal": 0.0, "True/False": False, "Group": {}, "List": []}
        name, sample = None, None
        if isinstance(target, dict):
            known = used(self.doc().data, {})
            options = sorted(n for n in known if n not in target)
            name, ok = QInputDialog.getItem(self, "Add field", "Pick a field or type a new name:", options, 0, True)
            name = name.strip()
            if not ok or not name: return
            if name in target: return QMessageBox.warning(self, "Add field", "That field already exists.")
            if name in known: sample = known[name][0]
        if sample is None:
            kind, ok = QInputDialog.getItem(self, "Add field", "Type:", list(types), 0, False)
            if not ok: return
            sample = types[kind]
        self.doc().remember()
        if name is None: target.append(blank(sample)); name = len(target) - 1
        else: target[name] = blank(sample)
        self.goto = (target, name)
        self.refresh()
    def delete_field(self):
        self.commit()                      # 0.9.1 (D2)
        if self.on_assets() or self.on_layout() or self.on_level() or self.on_anim() or self.on_packs() or self.on_play(): return self.assets_only("Delete field")
        ref = self.selected()
        if not ref: return
        box, k = ref
        if QMessageBox.question(self, "Delete field", f"Delete {k}?") != QMessageBox.Yes: return
        self.doc().remember(); del box[k]; self.refresh()

    def commit(self):
        w = QApplication.focusWidget()
        if isinstance(w, QLineEdit): w.editingFinished.emit()
    def group(self):
        """Path of the group that new entries go into."""
        path, d = self.key(), self.doc()
        return path[:1] if path and is_group(d.data[path[0]]) else ()
    def insert(self, group, value, suggest=None):
        d = self.doc(); box = lookup(d.data, group)
        name, ok = QInputDialog.getText(self, "Entity ID", "New permanent ID:", text=suggest or "new_id")
        name = name.strip()
        if not ok: return
        if not name or name in box: return QMessageBox.warning(self, "Not added", "The ID is empty or already used.")
        if getattr(self, "format2", False) and not re.fullmatch(r"[a-z][a-z0-9_]*", name):
            return QMessageBox.warning(self, "Not added",
                f"'{name}' is not a snake_case id (lowercase letters, digits, _) — "
                "this project's build refuses any other key, so the whole build "
                "would fail and Play would keep showing the last good one.")
        d.remember()
        if isinstance(value, dict):
            try: value.lc.line = value.lc.col = None   # a copied entry has no file position yet
            except AttributeError: pass
        box[name] = value
        self.search.clear(); self.fill_list(select=group + (name,))
    def add(self):
        self.commit()
        if self.on_assets(): return self.add_asset_key()
        if self.on_layout() or self.on_level() or self.on_anim() or self.on_packs() or self.on_play(): return self.assets_only("Add entity")
        d = self.doc()
        if not d or d.error: return
        group = self.group()
        self.insert(group, blank(next(iter(d.data[group[0]].values()))) if group else {"name": ""})
    def duplicate(self):
        self.commit()
        if self.on_assets() or self.on_layout() or self.on_level() or self.on_anim() or self.on_packs() or self.on_play(): return self.assets_only("Duplicate")
        if self.key():
            suggest = self.key()[-1] + "_copy"; n = 2
            box = lookup(self.doc().data, self.key()[:-1])
            while suggest in box: suggest = self.key()[-1] + "_copy" + str(n); n += 1
            self.insert(self.key()[:-1], copy.deepcopy(lookup(self.doc().data, self.key())), suggest)
    def delete(self):
        self.commit()                      # 0.9.1 (D2)
        if self.on_assets() or self.on_layout() or self.on_level() or self.on_anim() or self.on_packs() or self.on_play(): return self.assets_only("Delete")
        path = self.key()
        if not path or QMessageBox.question(self, "Delete", f"Delete {path[-1]} and everything in it? Other entries that use this ID are not updated.") != QMessageBox.Yes: return
        d = self.doc(); d.remember(); del lookup(d.data, path[:-1])[path[-1]]; self.fill_list()
    def undo(self):
        self.commit()                      # 0.9.1 (D2): flush a pending edit first
        if self.on_layout():
            d = self.layout_doc()
            if d and d.undo:
                d.redo.append(copy.deepcopy(d.data)); d.data = d.undo.pop()
                self.fill_layout()
            return
        if self.on_level():
            d = self.level_undo_doc()                 # VE2: strokes write levels,
            if d and d.undo:                          # drags write entities - undo
                d.redo.append(copy.deepcopy(d.data)); d.data = d.undo.pop()  # steps the one
                self.fill_level()                     # the last edit touched
            return
        if self.on_anim():                            # VE3: one doc - sprites.yaml
            d = self.anim_doc()
            if d and d.undo:
                d.redo.append(copy.deepcopy(d.data)); d.data = d.undo.pop()
                self.fill_anim()
            return
        if self.on_packs():                            # AP2: one doc - ai_packs.yaml
            d = self.packs_doc()
            if d and d.undo:
                d.redo.append(copy.deepcopy(d.data)); d.data = d.undo.pop()
                self.fill_packs()
            return
        if self.on_play():                             # VE4: the panel edits nothing
            return
        if self.on_assets():
            trio = self.asset_docs()
            d = self.last_asset_doc
            if (d is None or not d.undo) and trio:
                d = next((x for x in trio if x.undo), None)
            if d and d.undo:
                d.redo.append(copy.deepcopy(d.data)); d.data = d.undo.pop()
                self.fill_assets()
            return
        d = self.doc()
        if d and d.undo:
            d.redo.append(copy.deepcopy(d.data)); d.data = d.undo.pop(); self.fill_list()

    def redo(self):
        self.commit()                      # 0.9.1 (D2)
        if self.on_layout():
            d = self.layout_doc()
            if d and d.redo:
                d.undo.append(copy.deepcopy(d.data)); d.data = d.redo.pop()
                self.fill_layout()
            return
        if self.on_level():
            d = self._level_last_doc if getattr(self, "_level_last_doc", None) is not None \
                else self.doc_by_name("entities.yaml")
            if d and d.redo:
                d.undo.append(copy.deepcopy(d.data)); d.data = d.redo.pop()
                self.fill_level()
            return
        if self.on_anim():                            # VE3: one doc - sprites.yaml
            d = self.anim_doc()
            if d and d.redo:
                d.undo.append(copy.deepcopy(d.data)); d.data = d.redo.pop()
                self.fill_anim()
            return
        if self.on_packs():                            # AP2: one doc - ai_packs.yaml
            d = self.packs_doc()
            if d and d.redo:
                d.undo.append(copy.deepcopy(d.data)); d.data = d.redo.pop()
                self.fill_packs()
            return
        if self.on_play():                             # VE4: the panel edits nothing
            return
        if self.on_assets():
            trio = self.asset_docs()
            d = self.last_asset_doc
            if (d is None or not d.redo) and trio:
                d = next((x for x in trio if x.redo), None)
            if d and d.redo:
                d.undo.append(copy.deepcopy(d.data)); d.data = d.redo.pop()
                self.fill_assets()
            return
        d = self.doc()
        if d and d.redo:
            d.undo.append(copy.deepcopy(d.data)); d.data = d.redo.pop(); self.fill_list()
    # ── copy & paste: entities and fields, with the ID always renamed ──────
    def text_focus(self):
        """A widget that handles its own copy/paste of selected text."""
        w = QApplication.focusWidget()
        return isinstance(w, (QLineEdit, QTextEdit, QPlainTextEdit, QComboBox))

    def copy(self):
        if self.text_focus(): return                    # let the text edit copy text
        self.commit()
        if self.on_assets() or self.on_layout() or self.on_level() or self.on_anim() or self.on_packs() or self.on_play(): return self.assets_only("Copy")
        ref, path = self.selected(), self.key()
        if ref:
            box, k = ref
            self.clip = ("field", str(k), copy.deepcopy(box[k]))
        elif path is not None:
            self.clip = ("entity", str(path[-1]), copy.deepcopy(lookup(self.doc().data, path)))
        else:
            return QMessageBox.information(self, "Copy", "Select an entry or a field to copy.")
        name, value = self.clip[1], self.clip[2]
        try: QApplication.clipboard().setText(dump({name: value}))
        except Exception: pass                          # the internal copy still works
        self.statusBar().showMessage(f"Copied {name} — also on the clipboard as YAML text.", 3000)

    def paste(self):
        if self.text_focus(): return                    # let the text edit paste text
        self.commit()
        if self.on_assets() or self.on_layout() or self.on_level() or self.on_anim() or self.on_packs() or self.on_play(): return self.assets_only("Paste")
        d = self.doc()
        if not d or d.error: return
        if not self.clip:
            return QMessageBox.information(self, "Paste", "Nothing has been copied yet.")
        kind, name, value = self.clip
        if kind == "entity":
            group = self.group()
            box = lookup(d.data, group)
            suggest = name + "_copy"; n = 2
            while suggest in box: suggest = f"{name}_copy{n}"; n += 1
            return self.insert(group, copy.deepcopy(value), suggest)
        target = lookup(d.data, self.key()) if self.key() is not None else None
        if self.selected():
            box, k = self.selected()
            target = box[k] if isinstance(box[k], (dict, list)) else box
        if not isinstance(target, (dict, list)):
            return QMessageBox.information(self, "Paste", "Pick an entry to paste into.")
        val = copy.deepcopy(value)
        d.remember()
        if isinstance(target, list):
            target.append(val); self.goto = (target, len(target) - 1)
        else:
            fname = name
            if fname in target:
                fname, ok = QInputDialog.getText(self, "Paste field",
                    f"{name} already exists here. Field name:", text=fname + "_copy")
                fname = fname.strip()
                if not ok or not fname or fname in target:
                    d.undo.pop(); return
            target[fname] = val; self.goto = (target, fname)
        self.refresh()
    # ── new files and Save As copies ───────────────────────────────────────
    def fresh_name(self, title, label, suggest):
        name, ok = QInputDialog.getText(self, title, label, text=suggest)
        name = name.strip().replace("\\", "/").split("/")[-1]
        if not ok or not name: return None
        if name.lower()[-5:] not in (".yaml", ".yml"): name += ".yaml"
        if (self.folder / name).exists():
            QMessageBox.warning(self, "Not created", f"{name} already exists in this folder.")
            return None
        return name

    def new_file(self):
        if not self.folder:
            return QMessageBox.information(self, "New file", "Open a folder first.")
        name = self.fresh_name("New file", "File name:", "new_data.yaml")
        if not name: return
        self.docs.append(Doc(self.folder / name))
        idx = len(self.docs) - 1
        if self.assets_ok: self.tabs.insertTab(idx, self.docs[-1].path.stem.replace("_", " ").title())
        else: self.tabs.addTab(self.docs[-1].path.stem.replace("_", " ").title())
        self.tabs.setCurrentIndex(idx)
        self.search.clear()
        self.statusBar().showMessage(f"{name} created — add entities, then Save.", 5000)

    def save_as(self):
        self.commit()
        d = self.doc()
        if not d or d.error: return
        name = self.fresh_name("Save a copy", "New file name:", d.path.stem + "_copy.yaml")
        if not name: return
        text = dump(d.data)
        (self.folder / name).write_text(text, encoding="utf-8", newline="\n")
        self.docs.append(Doc(self.folder / name))
        idx = len(self.docs) - 1
        if self.assets_ok: self.tabs.insertTab(idx, self.docs[-1].path.stem.replace("_", " ").title())
        else: self.tabs.addTab(self.docs[-1].path.stem.replace("_", " ").title())
        self.tabs.setCurrentIndex(idx)
        self.statusBar().showMessage(f"Copy saved as {name} (the original is unchanged).", 6000)
    def backup(self):
        tag = hashlib.sha1(str(self.folder.resolve()).encode()).hexdigest()[:6]
        dest = BACKUPS / f"{self.folder.name}-{tag}" / datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")
        dest.mkdir(parents=True)
        for p in self.files(): shutil.copy2(p, dest / p.name)
        return dest
    def save(self):
        self.commit()
        dirty = [d for d in self.docs if d.dirty()]
        if not dirty: return
        try:
            for d in dirty:
                if d.disk is not None and d.path.read_bytes() != d.disk:
                    raise OSError(f"{d.path.name} changed outside GameForge. Nothing was saved; reload first.")
                if d.disk is None and d.path.exists():    # 0.9.1: a new file's name may be taken meanwhile
                    raise OSError(f"{d.path.name} was created by another program after GameForge "
                                  f"made it. Nothing was saved; reload to see it.")
            self.backup()
            for d in dirty:
                text = dump(d.data); temp = d.path.with_suffix(".tmp")
                temp.write_text(text, encoding="utf-8", newline="\n"); temp.replace(d.path)
                d.clean, d.disk = text, d.path.read_bytes()
            self.statusBar().showMessage(f"Saved {len(dirty)} file(s). Backup made first.", 5000)
            LOG.info("save", detail=f"{len(dirty)} file(s)")
            if getattr(self.profile, "auto_build", False):   # VE4: the opt-in —
                self.auto_build_kick()                       # Save all builds too
        except OSError as e:
            QMessageBox.critical(self, "Save failed", str(e))
            LOG.error("save", detail=str(e))
            for d in dirty:                    # 0.9.1 (W1): never leave a stray .tmp in the game folder
                try: d.path.with_suffix(".tmp").unlink(missing_ok=True)
                except OSError: pass
        self.title()
    def restore(self):
        self.commit()                      # 0.9.2 (D2): never drop a typed-but-uncommitted edit
        if not self.folder or not self.discard_ok(): return
        src = QFileDialog.getExistingDirectory(self, "Choose a backup to restore", str(BACKUPS))
        if not src: return
        found = [p for p in Path(src).iterdir() if p.suffix.lower() in (".yaml", ".yml")]
        if not found: return QMessageBox.warning(self, "Restore", "No YAML files in that folder.")
        if QMessageBox.question(self, "Restore", f"Overwrite {len(found)} file(s) in {self.folder}?") != QMessageBox.Yes: return
        self.backup()
        for p in found: shutil.copy2(p, self.folder / p.name)
        self.load(self.folder)
