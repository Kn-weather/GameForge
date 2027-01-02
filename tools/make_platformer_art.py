#!/usr/bin/env python3
"""Generate the starter-platformer's placeholder art (RE1+RE2, plan v4).

The platformer starter's sprites are deterministic pixel art: the
committed PNGs must equal a fresh run byte for byte (a suite check, the
no-drift pattern the repo uses for every generated file). Standard
library only, like the builder. Run from the repo root:

    python tools/make_platformer_art.py

Writes into starter-platformer/assets_src/sprites/:
  knight.png      32x32, facing right (drawSprite flips it for left)
  tile_grass.png  32x32, a grass-topped dirt block
  tile_stone.png  32x32, a mortared stone block
  flag.png        32x32, the goal flag on a pole
"""
import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "starter-platformer" / "assets_src" / "sprites"

W = H = 32


# ═══════════════════════════ the pieces ═══════════════════════════════════

KNIGHT_PALETTE = {
    "O": (20, 22, 28, 255),     # outline / visor slit
    "H": (143, 154, 166, 255),  # steel
    "D": (74, 83, 97, 255),     # dark steel (legs, belt, chest line)
    "P": (160, 58, 42, 255),    # the plume
    "G": (201, 168, 76, 255),   # a brass edge on the helm (the accent color)
}

KNIGHT_GRID = [
    "................................",
    "..........PPPP..................",
    ".........PPPP...................",
    "........PPP.....................",
    ".......GHHHHHG.................",
    "......GHHHHHHHG................",
    ".....GHHHHHHHHHG...............",
    ".....HHHHHHHHHHH...............",
    ".....HHHHOOOOOHH...............",
    ".....HHHHOOOOOHH...............",
    "......GHHHHHHHG................",
    "......GHHHHHHHG................",
    "....OGHHHHHHHHHGO..............",
    "...OGHHHHHHHHHHHGO.............",
    "...OHHHHHHHHHHHHHO.............",
    "...OHHHDDDDDDDHHHO.............",
    "...OHHHDDDDDDDHHHO.............",
    "...OHHHHHHHHHHHHHO.............",
    "...OHHHHHHHHHHHHHO.............",
    "....OHHHHHHHHHHHO..............",
    "....ODDDDDDDDDDDO..............",
    ".....OHHHHHHHHHO................",
    ".....OHHH...HHHO...............",
    ".....OHHH...HHHO...............",
    ".....OHHH...HHHO...............",
    ".....OHHH...HHHO...............",
    ".....OHHH...HHHO...............",
    ".....ODDD...DDDO...............",
    "....ODDDD...DDDDO..............",
    "...OGGGGO...OGGGGO.............",
    "................................",
    "................................",
]

GRASS_PALETTE = {
    "L": (106, 168, 79, 255),    # lit grass (the top cap)
    "G": (79, 133, 58, 255),     # grass
    "D": (92, 62, 44, 255),      # dirt
    "d": (74, 49, 35, 255),      # dark dirt (pocks)
    "S": (120, 112, 100, 255),   # a buried stone
}

GRASS_GRID = [
    "LLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLL",
    "LLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLL",
    "LGGLLGLLGGLLGLLLGGLLGLLLGGLLGLL",
    "GGGGGGGGGGGGGGGGGGGGGGGGGGGGGGG",
    "GGDGGGGGGDGGGGGGGGDGGGGGGDGGGGG",
    "DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDD",
    "DDdDDDDDDDDDDdDDDDDDDDDDDDdDDDD",
    "DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDD",
    "DDDDDDDSSSDDDDDDDDDDDDDDDDDDDDD",
    "DDDDDDSSSSSDDDDDDDDDDDDDDDDDDDD",
    "DDDDDDDSSSDDDDDDDDDDDDDDDDDDDDD",
    "DDdDDDDDDDDDDDDDDDDDDdDDDDDDDDD",
    "DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDdDDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDD",
    "DDDDDDDDDDSSSDDDDDDDDDDDDDDDDDD",
    "DDDDDDDDDSSSSSDDDDDDDDDDDDDDDDD",
    "DDDDDDDDDDSSSDDDDDDDDDDDDDDDDDD",
    "DDdDDDDDDDDDDDDDDDDDDDDDDDdDDDD",
    "DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDDDDDDdDDDDDDDDDD",
    "DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDD",
    "DDDDSSSDDDDDDDDDDDDDDDDDDDDDDDD",
    "DDDDSSSSSDDDDDDDDDDDDDDDDDDDDDD",
    "DDDDSSSDDDDDDDDDDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDD",
    "DDdDDDDDDDDDDDDDDDDDDDDDDdDDDDD",
    "DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDD",
]

STONE_PALETTE = {
    "S": (139, 143, 148, 255),   # stone face
    "s": (113, 118, 124, 255),   # shaded stone (bottom course shading)
    "M": (84, 88, 94, 255),      # mortar
}

STONE_GRID = [
    "MMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMM",
    "SSSSSSSSSSSSSSSSMSSSSSSSSSSSSSS",
    "SSSSSSSSSSSSSSSSMSSSSSSSSSSSSSS",
    "SSSSSSSSSSSSSSSSMSSSSSSSSSSSSSS",
    "SSSSSSSSSSSSSSSSMSSSSSSSSSSSSSS",
    "SSSSSSSSSSSSSSSSMSSSSSSSSSSSSSS",
    "SSSSSSSSSSSSSSSSMSSSSSSSSSSSSSS",
    "SSSSSSSSSSSSSSSSMSSSSSSSSSSSSSS",
    "SSSSSSSSSSSSSSSSMSSSSSSSSSSSSSS",
    "SSSSSSSSSSSSSSSSMSSSSSSSSSSSSSS",
    "SSSSSSSSSSSSSSSSMSSSSSSSSSSSSSS",
    "SSSSSSSSSSSSSSSSMSSSSSSSSSSSSSS",
    "SSSSSSSSSSSSSSSSMSSSSSSSSSSSSSS",
    "SSSSSSSSSSSSSSSSMSSSSSSSSSSSSSS",
    "SSSSSSSSSSSSSSSSMSSSSSSSSSSSSSS",
    "MMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMM",
    "SSSMSSSSSSSSSSSSSSSSSSSSSSSSSSS",
    "SSSMSSSSSSSSSSSSSSSSSSSSSSSSSSS",
    "SSSMSSSSSSSSSSSSSSSSSSSSSSSSSSS",
    "SSSMSSSSSSSSSSSSSSSSSSSSSSSSSSS",
    "SSSMSSSSSSSSSSSSSSSSSSSSSSSSSSS",
    "SSSMSSSSSSSSSSSSSSSSSSSSSSSSSSS",
    "SSSMSSSSSSSSSSSSSSSSSSSSSSSSSSS",
    "SSSMSSSSSSSSSSSSSSSSSSSSSSSSSSS",
    "SSSMSSSSSSSSSSSSSSSSSSSSSSSSSSS",
    "SSSMSSSSSSSSSSSSSSSSSSSSSSSSSSS",
    "SSSMSSSSSSSSSSSSSSSSSSSSSSSSSSS",
    "SSSMSSSSSSSSSSSSSSSSSSSSSSSSSSS",
    "SSSMSSSSSSSSSSSSSSSSSSSSSSSSSSS",
    "SSSMSSSSSSSSSSSSSSSSSSSSSSSSSSS",
    "SSSMSSSSSSSSSSSSSSSSSSSSSSSSSSS",
    "ssssssssssssssssssssssssssssssss",
]

FLAG_PALETTE = {
    "O": (20, 22, 28, 255),      # outline
    "M": (120, 108, 88, 255),    # the wooden pole
    "G": (201, 168, 76, 255),    # the banner (the accent gold)
    "g": (160, 132, 54, 255),    # the banner's shaded edge
    "S": (139, 143, 148, 255),   # the base stones
}

FLAG_GRID = [
    "................................",
    "................................",
    ".....OOOOOO.....................",
    ".....OMGGGO.....................",
    ".....OMGGGGGO...................",
    ".....OMGGGGGGO.................",
    ".....OMGGGGGGGO...............",
    ".....OMGGGGGGGGO..............",
    ".....OMGGGGGGGGGO.............",
    ".....OMGGGGGGGGGGO............",
    ".....OMGGGGGGGGGGGO...........",
    ".....OMGGGgggggggGO..........",
    ".....OMGGGggggggggGO.........",
    ".....OMGGggggggggggGO........",
    ".....OMGggggggggggggO........",
    ".....OMggggggggggggggO.......",
    ".....OMO......................",
    ".....OMO.......................",
    ".....OMO.......................",
    ".....OMO.......................",
    ".....OMO.......................",
    ".....OMO.......................",
    ".....OMO.......................",
    ".....OMO.......................",
    ".....OMO.......................",
    ".....OMO.......................",
    "....OSSO.......................",
    "...OSSSSO......................",
    "..OSSSSSSO.....................",
    "...OSSSSO......................",
    "....OOOO.......................",
    "................................",
]


# ═══════════════════════════ the writer ═══════════════════════════════════

def chunk(tag, data):
    """One PNG chunk: length, tag, data, crc — the spec's exact order."""
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def write_png(path, grid, palette):
    raw = b"".join(
        b"\x00" + b"".join(bytes(palette[c]) if c != "." else b"\x00\x00\x00\x00"
                           for c in row)
        for row in grid
    )
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 6, 0, 0, 0)   # 8-bit RGBA, no interlace
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", ihdr)
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)
    return png


def pieces():
    """The generated art, as {filename: (grid, palette)} — every row
    normalized to the 32-wide cell (trailing sky is transparent padding)."""
    def fit(rows):
        return [r.ljust(W, ".")[:W] for r in rows]
    return {
        "knight.png": ([("." * 4 + r).ljust(W, ".")[:W] for r in KNIGHT_GRID], KNIGHT_PALETTE),
        "tile_grass.png": (fit(GRASS_GRID), GRASS_PALETTE),
        "tile_stone.png": (fit(STONE_GRID), STONE_PALETTE),
        "flag.png": (fit(FLAG_GRID), FLAG_PALETTE),
    }


def main():
    for fname, (grid, palette) in sorted(pieces().items()):
        assert len(grid) == H, f"{fname}: the grid must have {H} rows (got {len(grid)})"
        for row in grid:
            assert len(row) == W, f"{fname}: a row must be {W} wide (got {len(row)})"
            for c in row:
                assert c == "." or c in palette, f"{fname}: unknown grid char {c!r}"
        data = write_png(OUT / fname, grid, palette)
        print(f"wrote {OUT / fname} ({len(data)} bytes)")


if __name__ == "__main__":
    main()
