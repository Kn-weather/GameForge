"""The real-data gate: run headless against a read-only copy of the Rogue
Tyrants settings (approved as optional in the step-1 report).

Point the suite at your copy with:

    GF_RT_SETTINGS=/path/to/Rogue-Tyrants/settings  python -m pytest

No game-repo file is ever written — the tests only load and inspect. When
the variable is unset (e.g. on a machine without the game repo) these tests
skip with an explicit reason.
"""
import os
from pathlib import Path

import pytest

import gameforge as gf
from conftest import SAMPLE  # noqa: F401  (shared fixture home)
import util
from util import fresh

RT = Path(os.environ.get("GF_RT_SETTINGS", ""))

def _rt_ok():
    return RT.is_dir() and (RT.parent / "build.py").is_file()

pytestmark = pytest.mark.skipif(
    not _rt_ok(),
    reason="GF_RT_SETTINGS does not point at a Rogue Tyrants settings/ folder with build.py beside it")


@pytest.fixture()
def rtcopy(tmp_path):
    """A COPY of the game's settings folder + build.py — never the original."""
    root = tmp_path / "rtgame"
    root.mkdir()
    util.shutil.copytree(RT, root / "settings", dirs_exist_ok=True)
    util.shutil.copy2(RT.parent / "build.py", root / "build.py")
    return root / "settings"


class TestRealData:
    def test_all_files_parse(self, win, app, rtcopy):               # C-06
        win.load(rtcopy)
        app.processEvents()
        assert len(win.docs) == 11
        assert not [d.path.name for d in win.docs if d.error]

    def test_assets_tab_present(self, win, app, rtcopy):            # C-07
        win.load(rtcopy)
        app.processEvents()
        assert win.assets_ok and win.tabs.tabText(11) == "Assets"
        # 0.9.11 (G5): RT's layout.yaml also opens the Layout tab beside it
        assert win.tabs.count() == 13 and win.tabs.tabText(12) == "Layout"

    def test_every_tab_renders(self, win, app, rtcopy):             # C-08
        win.load(rtcopy)
        for i in range(len(win.docs)):
            win.tabs.setCurrentIndex(i); app.processEvents()

    def test_byte_round_trip_all_files(self, win, app, rtcopy):     # C-09
        win.load(rtcopy)
        bad = [d.path.name for d in win.docs
               if gf.dump(d.data) != d.disk.decode("utf-8-sig")]
        assert bad == []

    def test_assets_tree_groups(self, win, app, rtcopy):            # C-10, C-11
        win.load(rtcopy)
        win.tabs.setCurrentIndex(len(win.docs)); app.processEvents()
        caps = [win.names.topLevelItem(i).text(0) for i in range(win.names.topLevelItemCount())]
        assert len(caps) == 5
        assert any("families (48)" in c for c in caps)
        assert any("models (9)" in c for c in caps)
        assert any("Statics (28)" in c for c in caps)
        leaf = win.names.topLevelItem(0).child(0).child(0)
        win.names.setCurrentItem(leaf); app.processEvents()
        assert win.fields.topLevelItemCount() > 0 and win.asset_selection() is not None
