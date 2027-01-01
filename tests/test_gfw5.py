"""The GFW5 suite (0.9.17, plan: GameForge Web — the close-out).

GFW5 waited on one thing only: the owner's Windows checklist. The owner
ran it (and the GFW6 owner browser pass) on 2027-01-02 and reports every
step passed — so the site's desktop-download section stops saying NOT
VERIFIED and becomes the verified record. These checks pin that flip:
the honest sentence is gone and the verified facts stand in its place,
the download pins the verified release TAG (never a drifting
releases/latest — a future unverified release must never silently
become "the verified download"), and the README records both completed
passes."""
from pathlib import Path
import re

REPO = Path(__file__).resolve().parents[1]
HTML = REPO / "web" / "index.html"
README = REPO / "README.md"

RELEASE_TAG = "https://github.com/Kn-weather/GameForge/releases/tag/v0.9.16"


class TestTheVerifiedDownloadSection:
    def test_the_windows_state_flipped_to_verified(self):
        """The NOT VERIFIED note is gone; the verified record (the
        checklist, the date, both version rows) stands in its place."""
        html = HTML.read_text(encoding="utf-8")
        flat = re.sub(r"\s+", " ", html)   # the page wraps lines — match on folded text
        assert "the release checklist has not been run on Windows yet" not in flat, \
            "the honest NOT VERIFIED sentence must be gone now that the checklist passed"
        assert "NOT VERIFIED" not in html, \
            "the site must no longer carry a NOT VERIFIED desktop state"
        assert "verified" in html and "2027-01-02" in html, \
            "the verified record must name its date"
        for item in ("launch", "create a new game", "build &amp; play the starter",
                     "export the AI handoff zip"):
            assert item in flat, f"the verified record must name the checklist item: {item}"
        # both versions labeled honestly — the source and the verified build
        assert "Current source" in html, \
            "the GF_VERSION row must be labeled as the source version"
        assert "Verified Windows build" in html and "0.9.16" in html, \
            "the verified build's own version must be named beside it"

    def test_the_download_pins_the_verified_release_tag(self):
        """The download button points at the verified release tag —
        never releases/latest, which a future unverified release would
        silently hijack."""
        html = HTML.read_text(encoding="utf-8")
        assert f'href="{RELEASE_TAG}"' in html, \
            "the download must pin the verified release tag as a real link"
        assert "releases/latest" not in html, \
            "releases/latest would drift to whatever ships next — the pin is the tag"


class TestTheRecord:
    def test_readme_records_both_completed_passes(self):
        """The README carries both results: the Windows checklist pass
        (GFW5) and the five-for-five browser matrix (GFW6)."""
        r = README.read_text(encoding="utf-8")
        assert "The desktop-download section is verified (0.9.17, GFW5)" in r, \
            "the README must record the Windows verification"
        assert "passed on Windows" in r and "2027-01-02" in r, \
            "the README must name the run and its date"
        assert "five for five" in r, \
            "the README must record the completed browser matrix"
        for browser in ("Edge", "Android Chrome", "iPhone Safari"):
            assert browser in r, f"the README must name the verified target: {browser}"
