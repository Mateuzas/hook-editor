"""Stage 12 - qa: contact sheet (a frame from every shot) + a short report."""

from __future__ import annotations

import math
from pathlib import Path

from ..media import ffmpeg, ffprobe

LOW_CONFIDENCE = 0.6
COLS = 8


def contact_sheet(video: Path, timeline: dict, out: Path) -> None:
    frames = [s["startFrame"] + min(3, s["durationFrames"] // 2) for s in timeline["shots"]]
    frames += [it["startFrame"] + it["durationFrames"] // 2 for it in timeline["interstitials"]]
    if timeline["endCard"]:
        frames.append(timeline["endCard"]["startFrame"] + timeline["endCard"]["durationFrames"] - 5)
    frames = sorted(set(frames))
    rows = math.ceil(len(frames) / COLS)
    select = "+".join(f"eq(n\\,{f})" for f in frames)
    ffmpeg("-i", str(video), "-vf", f"select='{select}',scale=180:-2,tile={COLS}x{rows}:padding=4:color=white",
           "-frames:v", "1", "-q:v", "3", str(out), what="contact sheet")


def report(video: Path, timeline: dict, words: list[dict], mix_info: dict) -> dict:
    fps = timeline["fps"]
    info = ffprobe(video)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    shots = timeline["shots"]
    lengths = [s["durationFrames"] / fps for s in shots]
    low = [{"word": w["word"], "at_s": round(w["start"], 2), "confidence": w["confidence"]}
           for w in words if w.get("confidence", 1) < LOW_CONFIDENCE]
    return {
        "file": video.name,
        "duration_s": round(float(info["format"]["duration"]), 2),
        "video": f'{v["codec_name"]} {v.get("profile")} {v["pix_fmt"]} {v["width"]}x{v["height"]}',
        "cuts": len(shots) - 1,
        "avg_shot_s": round(sum(lengths) / len(lengths), 2),
        "longest_shot_s": round(max(lengths), 2),
        "broll_shots": sum(1 for s in shots if s["kind"] != "main"),
        "transitions": len(timeline["transitions"]),
        "interstitials": len(timeline["interstitials"]),
        "emphasis_words": [c["text"] for c in timeline["captions"] if c["emphasis"]],
        "lufs": round(mix_info["lufs"], 1),
        "true_peak_db": round(mix_info["true_peak_db"], 1),
        "low_confidence_words": low,
    }
