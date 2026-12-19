"""Stage 8 - grade: one colour chain for every clip so footage and b-roll match.

creative LUT -> contrast/saturation -> warm colour balance. The vignette is drawn by the
renderer (baking it in would let punch-ins zoom it out of frame).
"""

from __future__ import annotations

from pathlib import Path

from ..config import Config
from ..media import ffmpeg


def grade_chain(cfg: Config) -> str:
    g = cfg.grade
    chain = []
    lut = cfg.resolve(g.lut)
    if lut is not None:
        if not lut.is_file():
            raise FileNotFoundError(f"config grade.lut points to a missing file: {lut}")
        chain.append(f"lut3d=file='{lut}'")
    chain.append(f"eq=contrast={g.contrast}:saturation={g.saturation}")
    w = g.warmth
    if w:
        chain.append(f"colorbalance=rs={w / 2:.3f}:bs={-w / 2:.3f}:rm={w:.3f}:bm={-w:.3f}:rh={w / 2:.3f}:bh={-w / 2:.3f}")
    return ",".join(chain)


def grade_clip(src: Path, out: Path, cfg: Config, max_long_side: int = 3840) -> None:
    """Grade + conform (CFR at output fps, 8-bit, short GOP so the renderer can seek fast)."""
    fps = cfg.output.fps
    vf = (f"{grade_chain(cfg)},scale='if(gt(iw,ih),min(iw,{max_long_side}),-2)':"
          f"'if(gt(iw,ih),-2,min(ih,{max_long_side}))',fps={fps},format=yuv420p")
    out.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg("-i", str(src), "-map", "0:v:0", "-an", "-vf", vf,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-g", str(fps // 2),
           "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
           "-movflags", "+faststart", str(out), what=f"grade {src.name}")
