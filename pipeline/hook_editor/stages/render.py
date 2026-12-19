"""Stage 11 - render: Remotion draws the picture (silent), Python mixes the audio, ffmpeg muxes.

Ducking is driven by the transcript: music sits at audio.music_db and drops by audio.duck_db
wherever someone is speaking (with short ramps). That gives exactly the configured levels with
no compressor pumping, and is deterministic.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from ..config import Config
from ..media import MediaError, ffmpeg, loudnorm_measure
from ..paths import repo_root

SR = 48000
DUCK_PRE_S, DUCK_POST_S = 0.12, 0.30   # duck slightly before speech, recover after
DUCK_MERGE_S = 0.6                      # stay ducked across short pauses
RAMP_S = 0.15
MUSIC_FADE_IN_S = 0.3
PEAK_DB = -1.5                          # limiter ceiling


def render_video(job_dir: Path, timeline: dict, out: Path, frames: tuple[int, int] | None = None,
                 engine: str | None = None) -> str:
    """Render the picture. Plain timelines (tutorials) take the fast ffmpeg path; returns the engine used."""
    from .fast_render import eligible, render_fast

    engine = engine or os.environ.get("HOOK_EDITOR_RENDERER") or ("ffmpeg" if eligible(timeline) else "remotion")
    if engine == "ffmpeg" and frames is None:
        render_fast(job_dir, timeline, out, lambda rng, path: render_video(job_dir, timeline, path, rng, "remotion"))
        return "ffmpeg"
    props = job_dir / f"props_{out.stem}.json"
    props.write_text(json.dumps({"timeline": timeline}))
    concurrency = os.environ.get("HOOK_EDITOR_CONCURRENCY", str(min(6, os.cpu_count() or 2)))
    cmd = ["npx", "remotion", "render", "src/index.ts", "Main", str(out),
           f"--props={props}", f"--public-dir={job_dir}", "--muted", "--codec=h264", "--crf=16",
           "--pixel-format=yuv420p", f"--concurrency={concurrency}", "--log=warn"]
    if frames:
        cmd.append(f"--frames={frames[0]}-{frames[1]}")
    res = subprocess.run(cmd, cwd=repo_root() / "render", capture_output=True, text=True)
    if res.returncode != 0:
        tail = "\n".join((res.stderr or res.stdout).strip().splitlines()[-25:])
        raise MediaError(f"Remotion render failed:\n{tail}")
    return "remotion"


def _load_mono(path: Path, tmp: Path) -> np.ndarray:
    """Decode any audio file to 48 kHz mono float32."""
    ffmpeg("-i", str(path), "-vn", "-ac", "1", "-ar", str(SR), "-c:a", "pcm_f32le", str(tmp),
           what=f"decode {path.name}")
    audio, _ = sf.read(str(tmp), dtype="float32")
    tmp.unlink()
    return audio


def _db(x: float) -> float:
    return 10 ** (x / 20)


def duck_envelope(words: list[dict], n: int, base_db: float, duck_db: float) -> np.ndarray:
    """Per-sample gain: base level, ducked by duck_db during speech, with linear ramps."""
    regions: list[list[float]] = []
    for w in words:
        a, b = w["start"] - DUCK_PRE_S, w["end"] + DUCK_POST_S
        if regions and a - regions[-1][1] <= DUCK_MERGE_S:
            regions[-1][1] = max(regions[-1][1], b)
        else:
            regions.append([a, b])
    level_db = np.full(n, base_db, dtype=np.float32)
    for a, b in regions:
        level_db[max(0, int(a * SR)):min(n, int(b * SR))] = base_db + duck_db
    k = max(1, int(RAMP_S * SR))
    smooth = np.convolve(np.pad(level_db, (k, k), mode="edge"), np.ones(k) / k, mode="same")[k:-k]
    return (10 ** (smooth / 20)).astype(np.float32)


def mix_audio(job_dir: Path, timeline: dict, words: list[dict], cfg: Config, out: Path) -> dict:
    fps = timeline["fps"]
    n = int(round(timeline["durationFrames"] / fps * SR))
    mix = np.zeros(n, dtype=np.float32)

    voice, sr = sf.read(str(job_dir / timeline["audio"]["voice"]["path"]), dtype="float32")
    if sr != SR:
        voice = _load_mono(job_dir / timeline["audio"]["voice"]["path"], job_dir / "_v.wav")
    mix[:min(n, len(voice))] += voice[:n]

    m = timeline["audio"]["music"]
    if m:
        music = _load_mono(job_dir / m["path"], job_dir / "_m.wav")
        if len(music) < n:
            music = np.tile(music, n // max(1, len(music)) + 1)
        music = music[:n] * duck_envelope(words, n, m["gainDb"], m["duckDb"])
        fi = int(MUSIC_FADE_IN_S * SR)
        music[:fi] *= np.linspace(0, 1, fi, dtype=np.float32)
        fo = min(n, int(m["fadeOutFrames"] / fps * SR))
        music[n - fo:] *= np.linspace(1, 0, fo, dtype=np.float32)
        mix += music

    cache: dict[str, np.ndarray] = {}
    for ev in timeline["audio"]["sfx"]:
        if ev["path"] not in cache:
            cache[ev["path"]] = _load_mono(job_dir / ev["path"], job_dir / "_s.wav")
        clip = cache[ev["path"]] * _db(ev["gainDb"])
        i = int(ev["atFrame"] / fps * SR)
        j = min(n, i + len(clip))
        mix[i:j] += clip[:j - i]

    raw = job_dir / "mix_raw.wav"
    sf.write(str(raw), mix, SR, subtype="FLOAT")
    # Loudness: one static gain to the target + a peak limiter. (ffmpeg's loudnorm silently
    # switches to dynamic compression when the gain would clip, which flattens the ducking.)
    target = cfg.audio.target_lufs
    meas = loudnorm_measure(raw, target)
    gain = target - float(meas["input_i"])
    ffmpeg("-i", str(raw), "-af",
           f"volume={gain:.2f}dB,alimiter=limit={_db(PEAK_DB):.4f}:attack=5:release=60:level=disabled",
           "-ar", str(SR), "-c:a", "pcm_s16le", str(out), what="final loudness normalisation")
    raw.unlink()
    final = loudnorm_measure(out, target)
    return {"lufs": float(final["input_i"]), "true_peak_db": float(final["input_tp"]), "gain_db": round(gain, 2)}


def mux(video: Path, audio: Path, out: Path, chapters: Path | None = None) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    meta = ["-i", str(chapters), "-map_chapters", "2"] if chapters else []
    ffmpeg("-i", str(video), "-i", str(audio), *meta, "-map", "0:v:0", "-map", "1:a:0",
           "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
           "-movflags", "+faststart", str(out), what="final mux")
