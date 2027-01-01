#!/usr/bin/env python3
"""Generate the starter-platformer's placeholder knight (RE1, plan v4).

The platformer starter needs one real sprite so the whole path is honest:
entities.yaml -> graphics.yaml -> ASSETS -> drawSprite. This generator
writes that sprite as deterministic pixel art — the committed PNG must
equal a fresh run byte for byte (a suite check, the no-drift pattern the
repo uses for every generated file). Standard library only, like the
builder. Run from the repo root:

    python tools/make_knight_png.py

Writes starter-platformer/assets_src/sprites/knight.png (32x32, facing
right; drawSprite flips it for left).
"""
import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "starter-platformer" / "assets_src" / "sprites" / "knight.png"

W = H = 32

# the palette: one char in the grid = one flat color (or '.' = transparent)
PALETTE = {
    "O": (20, 22, 28, 255),     # outline / visor slit
    "H": (143, 154, 166, 255),  # steel
    "D": (74, 83, 97, 255),     # dark steel (legs, belt, chest line)
    "P": (160, 58, 42, 255),    # the plume
    "G": (201, 168, 76, 255),   # a brass edge on the helm (the accent color)
}

# 32 rows x 32 cols, facing right. The plume trails left; the visor slit
# sits right-of-center (the facing); feet ground the figure.
GRID = [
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
    ".....OHHHHHHHHHO...............",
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


def chunk(tag, data):
    """One PNG chunk: length, tag, data, crc — the spec's exact order."""
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def write_png(path, grid):
    raw = b"".join(
        b"\x00" + b"".join(bytes(PALETTE[c]) if c != "." else b"\x00\x00\x00\x00"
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


def pixel_grid():
    """The shifted grid — the figure centered in its 32x32 cell."""
    shift = 4
    return [("." * shift + r).ljust(W, ".")[:W] for r in GRID]


def main():
    assert len(GRID) == H, f"the grid must have {H} rows (got {len(GRID)})"
    grid = pixel_grid()
    for row in grid:
        assert len(row) == W
        for c in row:
            assert c == "." or c in PALETTE, f"unknown grid char {c!r}"
    data = write_png(OUT, grid)
    print(f"wrote {OUT} ({len(data)} bytes)")


if __name__ == "__main__":
    main()
