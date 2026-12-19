"""Stage 12 - qa: contact sheet (a frame from every shot) + a short report."""

from __future__ import annotations

import math
from pathlib import Path

from ..media import ffmpeg, ffprobe

LOW_CONFIDENCE = 0.6
MAX_TILES = 48
COLS = 8


def contact_sheet(video: Path, timeline: dict, out: Path) -> None:
    frames = [s["startFrame"] + min(3, s["durationFrames"] // 2) for s in timeline["shots"]]
    frames += [it["startFrame"] + it["durationFrames"] // 2 for it in timeline["interstitials"]]
    if timeline["endCard"]:
        frames.append(timeline["endCard"]["startFrame"] + timeline["endCard"]["durationFrames"] - 5)
    frames = sorted(set(frames))
    if len(frames) > MAX_TILES:   # long videos: an even sample keeps the sheet (and the filter) small
        frames = [frames[round(i * (len(frames) - 1) / (MAX_TILES - 1))] for i in range(MAX_TILES)]
    rows = math.ceil(len(frames) / COLS)
    select = "+".join(f"eq(n\\,{f})" for f in frames)
    ffmpeg("-i", str(video), "-vf", f"select='{select}',scale=180:-2,tile={COLS}x{rows}:padding=4:color=white",
           "-frames:v", "1", "-q:v", "3", str(out), what="contact sheet")


HOOK_FIRST_WORD_S = 0.5
HOOK_EMPHASIS_WITHIN_S = 3.0


def hook_check(timeline: dict) -> list[str]:
    """No-LLM sanity check of the first seconds, where viewers decide to stay or scroll."""
    fps = timeline["fps"]
    caps = timeline["captions"]
    warnings = []
    if not caps:
        return ["no captions at all - was any speech recognised?"]
    first = caps[0]["startFrame"] / fps
    if first > HOOK_FIRST_WORD_S:
        warnings.append(f"first word starts at {first:.2f} s (> {HOOK_FIRST_WORD_S} s): start talking "
                        "immediately - trim the head of the clip or check pacing.silence_max_gap")
    if not any(c["emphasis"] and c["startFrame"] < HOOK_EMPHASIS_WITHIN_S * fps for c in caps):
        warnings.append(f"no emphasis word in the first {HOOK_EMPHASIS_WITHIN_S:.0f} s: open with a number, "
                        "a name or a strong word (or add one to emphasis_words)")
    return warnings


def report(video: Path, timeline: dict, words: list[dict], mix_info: dict, hook: bool = True) -> dict:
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
        "hook_warnings": hook_check(timeline) if hook else [],
    }
