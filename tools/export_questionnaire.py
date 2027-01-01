#!/usr/bin/env python3
"""Export the New Game wizard's question bank as shared/new_game_questions.json.

GFW1 (0.9.12, plan: GameForge Web). The Python bank in
build/gameforge_newgame.py stays THE authority; this tool writes its mirror
as JSON — the file the GameForge Web interview (GFW2) will render and the
web/desktop parity fixtures test against. Never edit the JSON by hand:
change the bank, then run

    python tools/export_questionnaire.py

The suite (tests/test_gfw1.py) fails if the committed JSON ever differs
from a fresh export, so the two can never drift apart silently.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "build"))

import gameforge_newgame as ng   # noqa: E402  (path set above)


def build_bank():
    """The mirror as plain data — exactly what the module defines, nothing
    more (no versions here on purpose: the mirror tracks the bank, and the
    bank does not carry the GameForge version)."""
    return {
        "wizard_version": ng.WIZARD_VERSION,
        "stages": [{"id": k, "title": t} for k, t in ng.STAGES],
        "genre_stages": [{"id": k, "title": t} for k, t in ng.GENRE_STAGES],
        "genre_to_stage": dict(ng.GENRE_TO_STAGE),
        "questions": [dict(q) for q in ng.QUESTIONS],
    }


def export(dest=None):
    """Write the mirror (deterministic: indent 2, UTF-8, one trailing
    newline) and return its path."""
    dest = Path(dest) if dest is not None else ROOT / "shared" / "new_game_questions.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(build_bank(), indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")
    return dest


if __name__ == "__main__":
    out = export(sys.argv[1] if len(sys.argv) > 1 else None)
    print(f"wrote {out} ({len(build_bank()['questions'])} questions)")
