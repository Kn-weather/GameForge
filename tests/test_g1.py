"""The G1 decouple suite (0.9.10): the editor reads project.yaml, and the
Assets page opens for ANY GameForge-format project — not just Rogue
Tyrants' exact three-file shape. Synthetic non-RT projects cover:
project.yaml as the project source, an audio-only project (the Test Game
shape), a flat sprites-only project, and the Add-new-key degradation.
Rogue Tyrants itself is covered by the real-data gate (unchanged path)."""
import wave
from pathlib import Path

import gameforge as gf
from conftest import CALLS
from util import fresh


def make_wav(path, frames=200):
    """A real tiny WAV (stdlib) — the manifest row's size must match."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
        w.writeframes(b"\x00\x01" * frames)
    return path.stat().st_size


def engine_project(tmp_path, name="G1 Game", audio=True, graphics=False,
                   sprites=False):
    """A synthetic GameForge-format project: project.yaml + settings/ with
    the chosen manifests, real asset files, no sprites.yaml unless asked."""
    root = tmp_path / "proj"
    root.mkdir()
    (root / "project.yaml").write_text(
        f"name: '{name}'\nversion: 'v0.1.0'\nsettings: 'settings'\n"
        "build_command: 'py build.py'\nbuild_folder: '.'\nplay_file: 'index.html'\n",
        encoding="utf-8")
    s = root / "settings"; s.mkdir()
    files = {"theme.yaml": "colors:\n  accent: '#c9a84c'\n"}
    if audio:
        cue = make_wav(root / "assets_src/audio/cue_click.wav")
        song = make_wav(root / "assets_src/audio/music_loop.wav")
        files["audio.yaml"] = (
            "audio:\n"
            f"  cue_click:\n    file: 'assets_src/audio/cue_click.wav'\n    size: {cue}\n"
            "    format: 'wav'\n    channel: 'sfx'\n"
            f"  music_loop:\n    file: 'assets_src/audio/music_loop.wav'\n    size: {song}\n"
            "    format: 'wav'\n    channel: 'music'\n")
    if graphics:
        png = util_png(root / "assets_src/sprites/rock.png")
        files["graphics.yaml"] = (
            "sprites:\n"
            f"  rock:\n    file: 'assets_src/sprites/rock.png'\n    size: {png}\n"
            "    format: 'png'\n")
    if sprites:
        files["sprites.yaml"] = (
            "families:\n  rock:\n    facing: 'west'\n    clips:\n"
            "      idle:\n        frames: 1\n        fps: 4\n        first: 1\n"
            "models:\n  hero:\n    family: 'rock'\nstatics:\n  rock2: true\n")
    for fname, text in files.items():
        (s / fname).write_text(text, encoding="utf-8")
    return root, s


def util_png(path):
    """A real 1x1 PNG."""
    import struct, zlib
    def chunk(t, data):
        c = struct.pack(">I", len(data)) + t + data
        return c + struct.pack(">I", zlib.crc32(t + data) & 0xffffffff)
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
    raw = zlib.compress(b"\x00\xff\x00\x00\xff")
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return len(data)


def tree_caps(win):
    return [win.names.topLevelItem(i).text(0) for i in range(win.names.topLevelItemCount())]


class TestProjectYaml:
    def test_profile_reads_project_yaml(self, win, app, tmp_path):
        root, s = engine_project(tmp_path, name="Fancy Display Name")
        win.load(s); app.processEvents()
        p = win.profile
        assert p.game == "Fancy Display Name"          # from project.yaml, not the folder name
        assert p.build_cmd == "py build.py"
        assert Path(p.build_dir) == root
        assert p.play.endswith("index.html") and Path(p.play).parent == root

    def test_fallback_still_detects_the_old_layout(self, win, app, tmp_path):
        root = fresh(tmp_path, "legacygame")
        (root / "build.py").write_text("print('legacy')\n", encoding="utf-8")
        s = root / "settings"; s.mkdir()
        (s / "theme.yaml").write_text("colors:\n  accent: '#c9a84c'\n", encoding="utf-8")
        win.load(s); app.processEvents()
        assert win.profile.game == "legacygame"        # the RT heuristic, unchanged
        assert win.profile.build_cmd == "python build.py"


class TestAssetsDecoupled:
    def test_audio_only_project_gets_the_assets_tab(self, win, app, tmp_path):
        root, s = engine_project(tmp_path)             # audio.yaml only — the Test Game shape
        win.load(s); app.processEvents()
        assert win.assets_ok
        names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
        assert "Assets" in names                    # (a play file earns the
        assert names[-1] == "Play"                  # VE4 panel tab after it)
        win.tabs.setCurrentIndex(len(win.docs)); app.processEvents()
        caps = tree_caps(win)
        assert any("Audio · music (1)" in c for c in caps)
        assert any("Audio · sfx (1)" in c for c in caps)
        assert not any("families" in c for c in caps)  # no sprites.yaml, no family groups

    def test_audio_panel_and_selection(self, win, app, tmp_path):
        root, s = engine_project(tmp_path)
        win.load(s); app.processEvents()
        win.tabs.setCurrentIndex(len(win.docs)); app.processEvents()
        leaf = win.names.topLevelItem(0).child(0)
        win.names.setCurrentItem(leaf); app.processEvents()
        assert win.asset_selection() == ("audio", "cue_click") or win.asset_selection() == ("audio", "music_loop")
        text = "\n".join(win.fields.topLevelItem(i).text(0) + " " + win.fields.topLevelItem(i).text(1)
                         for i in range(win.fields.topLevelItemCount()))
        assert "assets_src/audio/" in text

    def test_sprites_only_flat_project(self, win, app, tmp_path):
        root, s = engine_project(tmp_path, audio=False, graphics=True)
        win.load(s); app.processEvents()
        assert win.assets_ok
        win.tabs.setCurrentIndex(len(win.docs)); app.processEvents()
        caps = tree_caps(win)
        assert any(c.startswith("Sprites (1)") for c in caps)
        assert not any("Audio" in c for c in caps)
        win.names.setCurrentItem(win.names.topLevelItem(0).child(0)); app.processEvents()
        assert win.asset_selection() is not None       # the flat key still selects + panels

    def test_full_shape_still_groups(self, win, app, tmp_path):
        root, s = engine_project(tmp_path, audio=True, graphics=True, sprites=True)
        win.load(s); app.processEvents()
        win.tabs.setCurrentIndex(len(win.docs)); app.processEvents()
        caps = tree_caps(win)
        assert any("families (1)" in c for c in caps) and any("models (1)" in c for c in caps)
        assert any("Statics (1)" in c for c in caps)
        assert any("Audio · music (1)" in c for c in caps)   # channel discovery, RT order preserved

    def test_add_new_key_degrades_gracefully(self, win, app, tmp_path):
        root, s = engine_project(tmp_path)             # audio-only
        win.load(s); app.processEvents()
        win.tabs.setCurrentIndex(len(win.docs)); app.processEvents()
        before = gf.dump(win.doc_by_name("audio.yaml").data)
        CALLS["mb"].clear()
        win.add_asset_key("frame")                     # sprites.yaml isn't declared
        app.processEvents()
        assert CALLS["mb"] and CALLS["mb"][0][0] == "information"
        assert gf.dump(win.doc_by_name("audio.yaml").data) == before   # nothing changed

    def test_broken_manifest_warns_but_good_side_works(self, win, app, tmp_path):
        root, s = engine_project(tmp_path)
        (s / "graphics.yaml").write_text("sprites: 'not a group'\n", encoding="utf-8")
        win.load(s); app.processEvents()
        # each manifest stands alone: audio works, the misshapen graphics.yaml
        # is called out by name — never silently skipped
        assert win.assets_ok
        win.tabs.setCurrentIndex(len(win.docs)); app.processEvents()
        caps = tree_caps(win)
        assert any("Audio ·" in c for c in caps)
        assert not any("Sprites" in c or "families" in c for c in caps)
        assert "graphics.yaml is present but not the manifest shape" in win.statusBar().currentMessage()
