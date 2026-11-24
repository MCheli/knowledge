"""Generate the Home Screen icons in frontend/public (pure Python, no Pillow).

Draws the favicon's three-node graph glyph on the theme colour. Run from the repo root:
    python3 scripts/make_icons.py
"""

from __future__ import annotations

import math
import struct
import sys
import zlib
from pathlib import Path

BG = (0x2F, 0x7F, 0x74)
LINE = (0xE9, 0xF5, 0xF2)
DOT = (0xFB, 0xFA, 0xF7)
OUT = Path(__file__).resolve().parents[1] / "frontend" / "public"


def _png(width: int, height: int, rows: list[bytes]) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return (
            struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
        )

    raw = b"".join(b"\x00" + r for r in rows)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def _dist_to_segment(px, py, ax, ay, bx, by) -> float:
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def render(size: int, *, rounded: bool, pad: float) -> bytes:
    """pad is the fraction of the canvas kept as safe margin around the glyph."""
    radius = size * 0.22 if rounded else 0.0
    # Glyph points in a 64-unit box, scaled into the padded area.
    scale = size * (1 - 2 * pad) / 64
    off = size * pad
    pts = [(20, 42), (32, 20), (46, 36)]
    pts = [(off + x * scale, off + y * scale) for x, y in pts]
    segs = [(pts[0], pts[1]), (pts[1], pts[2]), (pts[0], pts[2])]
    line_w = 3 * scale / 2
    dot_r = 6 * scale
    rows: list[bytes] = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            px, py = x + 0.5, y + 0.5
            # Rounded-square mask.
            alpha = 255
            if rounded:
                cx = min(max(px, radius), size - radius)
                cy = min(max(py, radius), size - radius)
                d = math.hypot(px - cx, py - cy)
                if d > radius:
                    alpha = 0
                elif d > radius - 1:
                    alpha = int(255 * (radius - d))
            color = BG
            if alpha:
                for a, b in segs:
                    if _dist_to_segment(px, py, *a, *b) <= line_w:
                        color = LINE
                for cx, cy in pts:
                    if math.hypot(px - cx, py - cy) <= dot_r:
                        color = DOT
            row += bytes((*color, alpha))
        rows.append(bytes(row))
    return _png(size, size, rows)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "icon-192.png").write_bytes(render(192, rounded=True, pad=0.0))
    (OUT / "icon-512.png").write_bytes(render(512, rounded=True, pad=0.0))
    # Maskable: opaque, glyph inside the 80% safe zone.
    (OUT / "icon-maskable-512.png").write_bytes(render(512, rounded=False, pad=0.12))
    # iOS applies its own corner mask; the icon must be opaque.
    (OUT / "apple-touch-icon.png").write_bytes(render(180, rounded=False, pad=0.0))
    print("wrote icons to", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
