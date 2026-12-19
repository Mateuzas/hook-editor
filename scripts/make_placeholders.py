#!/usr/bin/env python3
"""Generate the placeholder assets that ship with the repo (stdlib only, deterministic).

- assets/luts/film.cube : 17^3 identity LUT (no colour change). Swap for a real film LUT.
- assets/brand/logo.png : 512x512 white ring on transparent background. Swap for your logo.
"""
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def write_identity_lut(path: Path, size: int = 17) -> None:
    lines = [
        "# Neutral identity LUT shipped by hook-editor. Replace with your own .cube.",
        'TITLE "hook-editor neutral"',
        f"LUT_3D_SIZE {size}",
    ]
    step = size - 1
    # .cube order: red changes fastest, then green, then blue
    for b in range(size):
        for g in range(size):
            for r in range(size):
                lines.append(f"{r / step:.6f} {g / step:.6f} {b / step:.6f}")
    path.write_text("\n".join(lines) + "\n")


def write_ring_png(path: Path, size: int = 512) -> None:
    c = size / 2
    outer, inner = size * 0.42, size * 0.30
    rows = []
    for y in range(size):
        row = bytearray([0])  # filter type: none
        for x in range(size):
            d = ((x + 0.5 - c) ** 2 + (y + 0.5 - c) ** 2) ** 0.5
            # 1px anti-aliased edges
            a = max(0.0, min(1.0, outer - d + 0.5)) * max(0.0, min(1.0, d - inner + 0.5))
            row += bytes([255, 255, 255, int(a * 255)])
        rows.append(bytes(row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(b"".join(rows), 9))
    png += chunk(b"IEND", b"")
    path.write_bytes(png)


if __name__ == "__main__":
    write_identity_lut(ROOT / "assets/luts/film.cube")
    write_ring_png(ROOT / "assets/brand/logo.png")
    print("wrote assets/luts/film.cube and assets/brand/logo.png")
