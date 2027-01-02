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
# 0.9.14 (GFW2+GFW4): pin playwright's browser registry BEFORE the HOME
# redirect below — otherwise the browser-gated web tests cannot find their
# Chromium (it lives under the REAL user folder). Harmless when playwright
# is not installed; an explicit PLAYWRIGHT_BROWSERS_PATH always wins.
if "PLAYWRIGHT_BROWSERS_PATH" not in os.environ:
    _pb = (Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright"
           if sys.platform == "win32" else Path.home() / ".cache" / "ms-playwright")
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(_pb)
_HOME = Path(os.environ.get("GF_TEST_HOME") or tempfile.mkdtemp(prefix="gf-tests-home-"))
os.environ["HOME"] = str(_HOME)          # Path.home() honours HOME on Windows too
# VE4: QtWebEngine's Chromium sandbox needs a setuid helper this container
# lacks — headless only; the shipped app never disables it (on Windows the
# sandbox works out of the box).
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")  # headless: no GPU here
# 0.9.4: the reorganization moved the source into build/ — the suite's import
# path follows it, and the sample folder now lives under docs/.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "build"))

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox, QInputDialog, QFileDialog
from PySide6.QtGui import QDesktopServices

import gameforge as gf

REPO = Path(__file__).resolve().parents[1]
SAMPLE = REPO / "docs" / "sample"       # 0.9.4: sample/ moved under docs/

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
    # 0.9.3 (E0): the app is split into modules, so the scripted choices are
    # patched on the Qt classes themselves — the same fakes, the same recorded
    # calls, but every module sees them, and a module this fixture does not
    # know about can never raise a real modal dialog inside a headless run.
    monkeypatch.setattr(QMessageBox, "question", staticmethod(FakeMB.question))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(FakeMB.information))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(FakeMB.warning))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(FakeMB.critical))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(FakeInput.getText))
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(FakeInput.getItem))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(FakeDlg.getOpenFileName))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(FakeDlg.getExistingDirectory))
    monkeypatch.setattr(QDesktopServices, "openUrl", staticmethod(FakeDesk.openUrl))
    yield

@pytest.fixture()
def win(app):
    w = gf.Main()
    w.show()                     # offscreen too: focus (commit) needs a shown window
    app.processEvents()
    yield w
    w.close()
