"""The no-code loop — Project (the per-folder game name, build command,
build folder, play file and drop-down lists, stored outside the game
folder), Build (Ctrl+B: run the game's own build command, stream its
output, and on failure jump to the file it names — and to the KEY on the
Assets page when a manifest failure names one) and Play (Ctrl+P: open the
built game file)."""
import re
from pathlib import Path
from PySide6.QtCore import QProcess, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPlainTextEdit, QPushButton,
                               QWidget)
from gameforge_log import LOG


class BuildMixin:
    """The Project / Build / Play half of the Main window."""

    # ── project / build / play: the no-code loop ───────────────────────────
    def pick_dir(self, w, title):
        """Folder picker that fills a path field, opening where it points."""
        start = w.text().strip() or (str(self.folder.parent) if self.folder else "")
        p = QFileDialog.getExistingDirectory(self, title, start)
        if p: w.setText(p)

    def pick_file(self, w, title):
        """File picker that fills a path field, opening where it points."""
        start = w.text().strip() or (str(self.folder.parent) if self.folder else "")
        p, _ = QFileDialog.getOpenFileName(self, title, start, "Game file (*.html *.htm);;All files (*)")
        if p: w.setText(p)

    def project_ui(self):
        """Build the Project dialog; returns (dialog, widgets) for project()."""
        p = self.profile
        dlg = QDialog(self); dlg.setWindowTitle("Project")
        form = QFormLayout(dlg)
        widgets = {"game": QLineEdit(p.game), "cmd": QLineEdit(p.build_cmd),
                   "wdir": QLineEdit(p.build_dir), "play": QLineEdit(p.play)}
        def with_browse(key, fn, title):
            b = QPushButton("Browse…")
            # 0.9.11 (G5): bound-method connection — the dialog's buttons are
            # C++-deleted when it closes, and a lambda capturing the window
            # would outlive them as a zombie connection (a later-event-loop
            # abort). The payload rides the button; Qt cleans up the rest.
            b.clicked.connect(self.browse_clicked)
            b._gf = (fn, widgets[key], title)
            box = QWidget(); lay = QHBoxLayout(box)
            lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(4)
            lay.addWidget(widgets[key], 1); lay.addWidget(b)
            widgets["browse_" + key] = b
            return box
        enums = QPlainTextEdit(", ".join(f"{k}: {', '.join(v)}" for k, v in p.enums.items()))
        enums.setPlaceholderText("one per line:  facing: west, east")
        widgets["enums"] = enums
        auto = QCheckBox("Auto-build on Save all (VE4) — Save all builds, then Play is fresh")
        auto.setChecked(bool(getattr(p, "auto_build", False)))
        widgets["auto"] = auto
        rows = [("Game name", widgets["game"]), ("Build command", widgets["cmd"]),
                ("Build folder", with_browse("wdir", self.pick_dir, "Choose the build folder")),
                ("Play file", with_browse("play", self.pick_file, "Choose the game file")),
                ("Drop-down lists", enums), ("Play turnaround", auto)]
        for label, w in rows: form.addRow(label, w)
        hint = QLabel("Changes are stored outside the game folder, so the game's repo checks stay green.")
        hint.setWordWrap(True); form.addRow(hint)
        btns = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Close); form.addRow(btns)
        btns.accepted.connect(dlg.accept)
        return dlg, widgets

    def project(self):
        if getattr(self, "profile", None) is None:   # 0.9.1: no folder open is a message, not a crash
            return QMessageBox.information(self, "Project",
                "Open a folder first — Project settings are per folder.")
        dlg, w = self.project_ui()
        if dlg.exec() != QDialog.Accepted: return
        p = self.profile
        p.game, p.build_cmd, p.build_dir, p.play = (w["game"].text().strip(), w["cmd"].text().strip(),
            w["wdir"].text().strip(), w["play"].text().strip())
        p.auto_build = w["auto"].isChecked()               # VE4: the opt-in
        p.enums = {}
        for line in w["enums"].toPlainText().splitlines():
            if ":" in line:
                k, _, rest = line.partition(":")
                vals = [x.strip() for x in rest.split(",") if x.strip()]
                if k.strip() and vals: p.enums[k.strip()] = vals
        p.save(); self.title()
        self.statusBar().showMessage(f"Project saved for {p.game or self.folder.name}.", 5000)

    def build(self):
        self.commit()
        p = getattr(self, "profile", None)
        if not p or not p.build_cmd or not p.build_dir:
            return QMessageBox.information(self, "Build", "No build command is set. Use the Project button.")
        if any(d.dirty() for d in self.docs):
            if QMessageBox.question(self, "Build", "Save the changes first, then build?") != QMessageBox.Yes:
                return
            self.save()
            if any(d.dirty() for d in self.docs):
                return QMessageBox.critical(self, "Build", "The files did not save, so nothing was built.")
        if self.proc is not None:
            return QMessageBox.information(self, "Build", "A build is already running.")
        self._spawn_build(p)

    def _spawn_build(self, p):
        """The QProcess act both Build and the VE4 auto-build share (the
        G5 bound-method connections, the streamed output, the dock)."""
        self.outd.show(); self.out.clear()
        self.out.appendPlainText(f"$ {p.build_cmd}   (in {p.build_dir})\n")
        args = QProcess.splitCommand(p.build_cmd)
        self.proc = QProcess(self)
        self.proc.setWorkingDirectory(p.build_dir)
        self.proc.readyReadStandardOutput.connect(self.proc_out)   # 0.9.11 (G5): bound
        self.proc.readyReadStandardError.connect(self.proc_err)    # methods, no lambdas
        self.proc.finished.connect(self.built)
        self.proc.errorOccurred.connect(self.build_failed_to_start)   # 0.9.1 (C2)
        self.proc.start(args[0], args[1:])
        self.statusBar().showMessage("Building…")

    def auto_build_kick(self):
        """VE4: the project's opt-in — Save all builds immediately, so the
        edit→play gap is one keystroke cycle (Ctrl+S, then Ctrl+P shows the
        fresh build). No dialogs: it runs only after a successful save, and
        a busy build queue is a status note, not a question."""
        p = getattr(self, "profile", None)
        if not p or not p.build_cmd or not p.build_dir:
            return
        if self.proc is not None:
            self.statusBar().showMessage("A build is already running — Play after it finishes.", 8000)
            return
        self._spawn_build(p)

    def browse_clicked(self):
        fn, w, title = self.sender()._gf
        fn(w, title)

    def proc_out(self):
        p = self.sender()                     # the process that streamed, not self.proc
        self.out.appendPlainText(bytes(p.readAllStandardOutput()).decode("utf-8", "replace").rstrip("\n"))

    def proc_err(self):
        p = self.sender()
        self.out.appendPlainText(bytes(p.readAllStandardError()).decode("utf-8", "replace").rstrip("\n"))
    def build_failed_to_start(self, err):
        """0.9.1 (C2): QProcess could not run the command at all (a bad
        executable or interpreter) — say so, clean up, log; the Build button
        stays usable instead of dying until restart."""
        if self.proc is None: return
        self.proc.deleteLater(); self.proc = None
        note = f"The build command could not start (error {err}). Check the Project build command."
        self.out.appendPlainText(note)
        self.statusBar().showMessage("Build failed to start — see the output panel.", 8000)
        LOG.error("build", detail=note)
    def built(self, code, _status):
        if self.proc is None: return        # 0.9.1 (C2): errorOccurred already handled it
        self.proc.deleteLater(); self.proc = None
        out = self.out.toPlainText()
        if code == 0:
            self.statusBar().showMessage("Build OK — the game is updated. Press Play.", 8000)
        else:
            self.statusBar().showMessage("Build failed — see the output panel.", 8000)
            LOG.error("build", detail=f"exit {code}\n{out[-4000:]}")   # 0.9.1: build failures are logged
            m = re.search(r"([A-Za-z0-9_ .\-\/]+\.ya?ml)[^\n]*?line (\d+)", out)
            if not m:
                m = re.search(r"([A-Za-z0-9_ .\-\/]+\.ya?ml)", out)
            if m:
                self.jump(m.group(1).strip(), int(m.group(2)) if m.lastindex == 2 else None)
    def jump(self, filename, line):
        """Switch to the erroring file's tab and, when the build names a line,
        select the entity that line belongs to (entries keep their own start
        lines from the parser). 0.9: a manifest failure names a KEY, not a
        line — land on that key in the Assets page instead."""
        name = Path(filename).name
        if (getattr(self, "packs_ok", False) and name == "ai_packs.yaml"):
            m = re.search(r"ai_packs\.ya?ml:\s*([a-z0-9_]+)(?::\s*'([^']+)')?",
                          self.out.toPlainText())
            if m:
                self.goto_packs(m.group(1), m.group(2))
                self.statusBar().showMessage(
                    f"Jumped to {m.group(1)}" +
                    (f"'s behavior '{m.group(2)}'" if m.group(2) else "") +
                    " on the Packs tab — see the output panel.", 8000)
                return
        if (getattr(self, "assets_ok", False) and name in ("graphics.yaml", "audio.yaml")):
            m = re.search(r"(?:graphics|audio)\.ya?ml:\s*([a-z0-9_]+):", self.out.toPlainText())
            if m:
                self.tabs.setCurrentIndex(len(self.docs))
                self.fill_assets(select=m.group(1))
                self.statusBar().showMessage(f"Jumped to {m.group(1)} on the Assets page — see the output panel.", 8000)
                return
        for i, d in enumerate(self.docs):
            if d.path.name == name:
                self.tabs.setCurrentIndex(i)
                if line:
                    starts = []
                    def collect(node, path):
                        for k, v in (node.items() if isinstance(node, dict) else []):
                            start = getattr(getattr(v, "lc", None), "line", None)
                            if start is not None and start < line:
                                starts.append((start, path + (k,)))
                            if isinstance(v, dict) and len(path) < 2:
                                collect(v, path + (k,))
                    collect(d.data, ())
                    if starts:
                        starts.sort()
                        self.fill_list(select=starts[-1][1])
                self.statusBar().showMessage(f"Jumped to {name}" + (f" line {line}" if line else "") + " — see the output panel.", 8000)
                return
    def play(self):
        p = getattr(self, "profile", None)
        if not p or not p.play:
            return QMessageBox.information(self, "Play", "No game file is set. Use the Project button.")
        target = Path(p.play)
        if not target.is_absolute() and self.folder:
            target = (self.folder / target).resolve()
        if not target.is_file():
            return QMessageBox.warning(self, "Play", f"Can't find {target}.\nBuild the game first?")
        # the VE2 bug's other half: a stale build plays old data silently —
        # when any settings file is newer than the game file, say so.
        newest = 0.0
        try:
            if self.folder:
                newest = max((f.stat().st_mtime for f in Path(self.folder).glob("*.yaml")
                              if f.is_file()), default=0.0)
        except OSError:
            pass
        if newest > target.stat().st_mtime:
            if QMessageBox.question(self, "Play",
                    f"{target.name} is older than your latest settings changes — "
                    "it may not show them.\n\nBuild first, or Play anyway?") \
                    != QMessageBox.Yes:
                return
        if self.play_panel_available():            # VE4-L: the game plays inside
            return self.play_in_app(target)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))
