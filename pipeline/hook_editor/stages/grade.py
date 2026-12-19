"""Stage 8 - grade: one colour chain for every clip so footage and b-roll match.

creative LUT -> contrast/saturation -> warm colour balance. The vignette is drawn by the
renderer (baking it in would let punch-ins zoom it out of frame).
"""

from __future__ import annotations

from pathlib import Path

from ..config import Config
from ..media import ffmpeg


def is_identity_lut(path: Path) -> bool:
    """True for a .cube that maps every colour to itself (the neutral placeholder): skipping it saves
    a full RGB round trip per frame - about half the grading time."""
    n, rows = None, []
    for line in path.read_text().splitlines():
        t = line.strip()
        if t.startswith("LUT_3D_SIZE"):
            n = int(t.split()[1])
        elif t and (t[0].isdigit() or t[0] in "-."):
            rows.append(t)
    if not n or len(rows) != n ** 3:
        return False
    for i, row in enumerate(rows):   # .cube order: red changes fastest
        want = (i % n / (n - 1), i // n % n / (n - 1), i // (n * n) / (n - 1))
        if any(abs(float(v) - e) > 1e-4 for v, e in zip(row.split(), want)):
            return False
    return True


def grade_chain(cfg: Config) -> str:
    g = cfg.grade
    chain = []
    lut = cfg.resolve(g.lut)
    if lut is not None:
        if not lut.is_file():
            raise FileNotFoundError(f"config grade.lut points to a missing file: {lut}")
        if not is_identity_lut(lut):
            chain.append(f"lut3d=file='{lut}'")
    if g.contrast != 1 or g.saturation != 1:
        chain.append(f"eq=contrast={g.contrast}:saturation={g.saturation}")
    w = g.warmth
    if w:
        chain.append(f"colorbalance=rs={w / 2:.3f}:bs={-w / 2:.3f}:rm={w:.3f}:bm={-w:.3f}:rh={w / 2:.3f}:bh={-w / 2:.3f}")
    return ",".join(chain)


def grade_clip(src: Path, out: Path, cfg: Config, max_long_side: int = 3840) -> None:
    """Grade + conform (CFR at output fps, 8-bit, short GOP so the renderer can seek fast)."""
    fps = cfg.output.fps
    chain = grade_chain(cfg)
    vf = (f"{chain + ',' if chain else ''}scale='if(gt(iw,ih),min(iw,{max_long_side}),-2)':"
          f"'if(gt(iw,ih),-2,min(ih,{max_long_side}))',fps={fps},format=yuv420p")
    out.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg("-i", str(src), "-map", "0:v:0", "-an", "-vf", vf,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-g", str(fps // 2),
           "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
           "-movflags", "+faststart", str(out), what=f"grade {src.name}")
