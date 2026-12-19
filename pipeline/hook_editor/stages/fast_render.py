"""Fast render path for "plain" timelines (tutorials): straight cuts, static crop/zoom per shot,
subtitles, end card. ffmpeg does the picture (~10x faster than drawing every frame in Chrome);
Remotion renders only the end card. Hooks (whips, interstitials, Ken Burns, word pops) never use this.

Pixel parity with the Remotion renderer: the crop maths mirrors render/src/timeline/crop.ts + Shot.tsx,
subtitles are drawn by libass with the same font, size, box and bottom position as Subtitle.tsx
(the box has square corners instead of rounded ones).
"""

from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path

from ..media import ffmpeg

SHOTS_PER_CHUNK = 16   # inputs per ffmpeg call (each open input holds a decoder)
X264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p",
        "-profile:v", "high", "-bf", "2"]


def eligible(tl: dict) -> bool:
    return (not tl["transitions"] and not tl["interstitials"] and not tl["style"]["vignette"]
            and tl["style"]["captions"]["mode"] == "subtitles"
            and all(s["kenBurns"] == 0 for s in tl["shots"]))


def crop_rect(mw: int, mh: int, w: int, h: int, focus: dict, zoom: float) -> tuple[int, int, int, int]:
    """Source-pixel crop (cw, ch, x, y) that, scaled to w x h, equals Remotion's cover + focus + zoom."""
    s = max(w / mw, h / mh)

    def axis(f: float, scaled: float, out: float) -> tuple[float, float]:   # (crop start, zoom origin)
        spare = scaled - out
        if spare <= 0.5:
            return 0.0, min(1.0, max(0.0, f))
        start = min(spare, max(0.0, f * scaled - out / 2))
        return start, min(1.0, max(0.0, (f * scaled - start) / out))

    sx, ox = axis(focus["x"], mw * s, w)
    sy, oy = axis(focus["y"], mh * s, h)
    vx, vy = sx + ox * w * (1 - 1 / zoom), sy + oy * h * (1 - 1 / zoom)   # visible window, scaled space
    cw, ch = w / zoom / s, h / zoom / s
    x, y = vx / s, vy / s
    cw, ch = min(mw, max(2, round(cw / 2) * 2)), min(mh, max(2, round(ch / 2) * 2))
    x, y = min(mw - cw, max(0, round(x))), min(mh - ch, max(0, round(y)))
    return cw, ch, x, y


def _ass_time(frame: int, fps: int) -> str:
    cs = math.floor(frame * 100 / fps)     # floor: a cue never starts a frame late
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _ass_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", "\\N")


def ass_subtitles(tl: dict) -> str:
    st = tl["style"]["captions"]
    w, h, fps = tl["width"], tl["height"], tl["fps"]
    size = st["sizePx"]
    colour = st["color"].lstrip("#")
    primary = f"&H00{colour[4:6]}{colour[2:4]}{colour[0:2]}"
    if st["background"]:   # BorderStyle 4: one box behind the whole cue, Outline = padding
        border, outline, shadow, back = 4, round(size * 0.35), 0, "&H61000000"
    else:
        border, outline, shadow, back = 1, round(size * 0.06) if st["shadow"] else 0, 0, "&H80000000"
    margin_v = round((1 - st["positionY"]) * h) + (round(size * 0.35) if st["background"] else 0)
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {w}", f"PlayResY: {h}", "WrapStyle: 2",
        "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
        "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Sub,Inter Medium,{size * 1.2:.0f},{primary},{primary},&H80000000,{back},0,0,0,0,100,100,0,0,"
        f"{border},{outline},{shadow},2,{round(w * 0.08)},{round(w * 0.08)},{margin_v},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for c in tl["captions"]:
        lines.append(f"Dialogue: 0,{_ass_time(c['startFrame'], fps)},{_ass_time(c['endFrame'], fps)},Sub,,0,0,0,,"
                     f"{{\\fad(100,0)}}{_ass_escape(c['text'])}")
    return "\n".join(lines) + "\n"


def _render_chunk(job_dir: Path, tl: dict, shots: list[dict], ass: Path, out: Path) -> None:
    fps, w, h = tl["fps"], tl["width"], tl["height"]
    args: list[str] = []
    graph: list[str] = []
    for i, s in enumerate(shots):
        m = tl["media"][s["mediaId"]]
        # -ss a hair before the frame: frame k (pts k/fps) is the first kept; trim makes the count exact
        args += ["-ss", f"{max(0.0, (s['sourceStartFrame'] - 0.1) / fps):.4f}",
                 "-t", f"{s['durationFrames'] / fps + 1:.4f}", "-i", str(job_dir / m["path"])]
        cw, ch, x, y = crop_rect(m["width"], m["height"], w, h, s["focus"], s["zoom"])
        graph.append(f"[{i}:v]fps={fps},trim=end_frame={s['durationFrames']},setpts=PTS-STARTPTS,"
                     f"crop={cw}:{ch}:{x}:{y},scale={w}:{h}:flags=lanczos,setsar=1,format=yuv420p[v{i}]")
    start = shots[0]["startFrame"]
    total = sum(s["durationFrames"] for s in shots)
    graph.append("".join(f"[v{i}]" for i in range(len(shots))) + f"concat=n={len(shots)}:v=1:a=0[c]")
    graph.append(f"[c]setpts=PTS-STARTPTS+{start}/{fps}/TB,subtitles=f='{ass}':fontsdir='{job_dir / 'media' / 'brand'}',"
                 f"setpts=PTS-STARTPTS[out]")
    ffmpeg(*args, "-filter_complex", ";".join(graph), "-map", "[out]", "-frames:v", str(total),
           "-r", str(fps), *X264, "-an", str(out), what="fast render")


def render_fast(job_dir: Path, tl: dict, out: Path, render_end_card) -> None:
    """render_end_card(frame_range, path) renders those timeline frames with Remotion."""
    fps = tl["fps"]
    tmp = out.parent / (out.stem + "_chunks")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    ass = tmp / "subs.ass"
    ass.write_text(ass_subtitles(tl))
    shots = tl["shots"]
    parts: list[Path] = []
    for n in range(0, len(shots), SHOTS_PER_CHUNK):
        part = tmp / f"part_{n // SHOTS_PER_CHUNK:04d}.mp4"
        _render_chunk(job_dir, tl, shots[n:n + SHOTS_PER_CHUNK], ass, part)
        parts.append(part)
    ec = tl["endCard"]
    if ec:
        raw = tmp / "endcard_remotion.mp4"
        render_end_card((ec["startFrame"], ec["startFrame"] + ec["durationFrames"] - 1), raw)
        part = tmp / "part_endcard.mp4"   # re-encode with the same settings so the parts concat losslessly
        ffmpeg("-i", str(raw), "-frames:v", str(ec["durationFrames"]), "-r", str(fps), *X264, "-an", str(part),
               what="end card")
        parts.append(part)
    listing = tmp / "parts.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in parts))
    ffmpeg("-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", "-movflags", "+faststart", str(out),
           what="join parts")
    shutil.rmtree(tmp, ignore_errors=True)


def frame_count(path: Path) -> int:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
                        "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True, check=True)
    return int(r.stdout.strip())
