"""ffmpeg / ffprobe helpers with error messages that say what went wrong."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".mxf", ".webm"}
AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".aif", ".aiff"}


class MediaError(RuntimeError):
    pass


def run(cmd: list[str], what: str) -> subprocess.CompletedProcess:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        tail = "\n".join(res.stderr.strip().splitlines()[-15:])
        raise MediaError(f"{what} failed (exit {res.returncode}):\n{tail}\ncommand: {' '.join(cmd)}")
    return res


def ffmpeg(*args: str, what: str) -> subprocess.CompletedProcess:
    return run(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-v", "error", *args], what)


def ffprobe(path: Path) -> dict:
    if not path.is_file():
        raise MediaError(f"file not found: {path}")
    res = run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
              f"ffprobe {path.name}")
    return json.loads(res.stdout)


def parse_rate(rate: str | None) -> float:
    if not rate or rate in ("0/0", "0"):
        return 0.0
    num, _, den = rate.partition("/")
    return float(num) / float(den or 1)


def duration_frames(path: Path, fps: int) -> int:
    info = ffprobe(path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    if v.get("nb_frames", "0").isdigit() and int(v["nb_frames"]) > 0:
        return int(v["nb_frames"])
    return int(float(info["format"]["duration"]) * fps)


def first_file(folder: Path, exts: set[str]) -> Path | None:
    if not folder.is_dir():
        return None
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in exts and not p.name.startswith("."))
    return files[0] if files else None


def loudnorm_measure(src: Path, target: float, pre: str = "", stream: str = "0:a:0") -> dict:
    """First loudnorm pass; the JSON summary is printed at info level on stderr."""
    import re

    res = run(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(src), "-map", stream, "-af",
               f"{pre}loudnorm=I={target}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
              "loudness measurement")
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", res.stderr, re.S)
    if not m:
        raise MediaError(f"could not read loudness measurement for {src.name}")
    return json.loads(m.group(0))


def loudnorm_filter(m: dict, target: float) -> str:
    return (f"loudnorm=I={target}:TP=-1.5:LRA=11:linear=true:"
            f"measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
            f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}")
