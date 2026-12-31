"""GameForge test suite — one command runs everything and stops on failure:

    python -m pytest          (Windows:  py -m pytest)

Headless by design: Qt runs offscreen and HOME points at a throwaway folder,
so the app's config, profiles, backups and logs never touch the real ones.
Install the dependencies first (the tested pins, incl. pytest):
    py -m pip install -r requirements.txt
"""
import os, sys, tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
_HOME = Path(os.environ.get("GF_TEST_HOME") or tempfile.mkdtemp(prefix="gf-tests-home-"))
os.environ["HOME"] = str(_HOME)          # Path.home() honours HOME on Windows too
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox, QInputDialog, QFileDialog
from PySide6.QtGui import QDesktopServices

import gameforge as gf

REPO = Path(__file__).resolve().parents[1]
SAMPLE = REPO / "sample"

# ── scripted dialogs: modal choices become deterministic, never blocking ────
CALLS = {"mb": [], "urls": []}
SCRIPT = {"getText": [], "getItem": [], "getOpen": [], "getDir": []}

class FakeMB(QMessageBox):
    @staticmethod
    def question(*a, **k):
        CALLS["mb"].append(("question", a[1] if len(a) > 1 else ""))
        return QMessageBox.Yes
    @staticmethod
    def information(*a, **k):
        CALLS["mb"].append(("information", a[1] if len(a) > 1 else "",
                            a[2] if len(a) > 2 else ""))
        return QMessageBox.Ok
    @staticmethod
    def warning(*a, **k):
        CALLS["mb"].append(("warning", a[1] if len(a) > 1 else "",
                            a[2] if len(a) > 2 else ""))
        return QMessageBox.Ok
    @staticmethod
    def critical(*a, **k):
        CALLS["mb"].append(("critical", a[1] if len(a) > 1 else "",
                            a[2] if len(a) > 2 else ""))
        return QMessageBox.Ok

class FakeInput(QInputDialog):
    @staticmethod
    def getText(*a, **k):
        return SCRIPT["getText"].pop(0) if SCRIPT["getText"] else ("new_id", True)
    @staticmethod
    def getItem(*a, **k):
        return SCRIPT["getItem"].pop(0) if SCRIPT["getItem"] else ("", False)

class FakeDlg(QFileDialog):
    @staticmethod
    def getOpenFileName(*a, **k):
        return (SCRIPT["getOpen"].pop(0), "") if SCRIPT["getOpen"] else ("", "")
    @staticmethod
    def getExistingDirectory(*a, **k):
        return SCRIPT["getDir"].pop(0) if SCRIPT["getDir"] else ""

class FakeDesk(QDesktopServices):
    @staticmethod
    def openUrl(u):
        CALLS["urls"].append(u.toString())

@pytest.fixture(scope="session")
def app():
    yield QApplication.instance() or QApplication(sys.argv)

@pytest.fixture(autouse=True)
def fake_dialogs(monkeypatch):
    CALLS["mb"].clear(); CALLS["urls"].clear()
    for k in SCRIPT: SCRIPT[k].clear()
    monkeypatch.setattr(gf, "QMessageBox", FakeMB)
    monkeypatch.setattr(gf, "QInputDialog", FakeInput)
    monkeypatch.setattr(gf, "QFileDialog", FakeDlg)
    monkeypatch.setattr(gf, "QDesktopServices", FakeDesk)
    yield

@pytest.fixture()
def win(app):
    w = gf.Main()
    w.show()                     # offscreen too: focus (commit) needs a shown window
    app.processEvents()
    yield w
    w.close()
