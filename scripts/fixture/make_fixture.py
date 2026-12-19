#!/usr/bin/env python3
"""Generate the deterministic test fixture used by every later phase.

Writes tests/fixtures/:
  founder_story.mp4         ~30 s, 1920x1080 30 fps H.264 + AAC. TTS founder story over moving test
                            patterns, 6 visual "scenes", burnt-in source timecode + frame number.
  founder_story_10bit.mov   first 8 s as HEVC Main10 (yuv420p10le) - exercises normalize.
  no_audio.mp4              2 s, video only - probe must reject it.
  voice.wav                 the clean TTS voice exactly as muxed (before room tone), 22.05 kHz.
  truth.json                per-word ground truth (from piper phoneme alignments), phrases,
                            inserted silences, beats, expected entities.
  broll/*.mp4               3 clips whose filenames are keywords spoken in the story.
  music/beat_120bpm.wav     synthetic 120 BPM track with known beat times.
  sfx/whoosh.wav, sfx/tick.wav
  manifest.json             generator version + sha256 of every file (reproducibility check).

Same generator version + same pinned voice = byte-identical files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

GENERATOR_VERSION = 4
ROOT = Path(os.environ.get("HOOK_EDITOR_ROOT", Path(__file__).resolve().parents[2]))
OUT = ROOT / "tests" / "fixtures"
FONT = ROOT / "assets" / "brand" / "Inter-Bold.ttf"

VOICE = "en_US-lessac-medium"
VOICE_SHA256 = "5efe09e69902187827af646e1a6e9d269dee769f9877d17b16b1b46eeaaf019f"
VOICE_DIR = Path(os.environ.get("PIPER_VOICE_DIR", "/models/piper"))

FPS = 30
W, H = 1920, 1080
OUT_SR = 48000
TAIL_S = 0.6          # silence after the last word
BPM = 120

# The story. `[spoken words|Display]` = what the TTS says vs. what a correct transcript shows.
# Each line is synthesized separately; `gap` is digital silence inserted after it (on top of
# piper's own pauses), so we get known long pauses (> 0.35 s, to be cut) and short ones (kept).
SCRIPT: list[tuple[str, float]] = [
    ("In [twenty nineteen|2019], I was broke, sleeping on a friend's couch in San Francisco.", 0.9),
    ("Everyone told me socks were a boring business.", 0.25),
    ("So I built Novagrip, a sock with a grip that never slips.", 1.0),
    ("We never raised a single dollar from investors.", 0.45),
    ("By [twenty twenty three|2023], we had grown [ten X|10x].", 0.3),
    ("Our first office was one tiny desk, and the whole team was three people.", 0.8),
    ("Today we ship to [forty|40] countries, and we are just getting started.", 0.0),
]

EXPECTED = {
    "years": [2019, 2023],
    "numbers": ["10x"],
    "brand": "Novagrip",
    "proper_nouns": ["San Francisco", "Novagrip"],
    "broll_keywords": {
        "product-closeup_socks_grip.mp4": ["socks", "grip"],
        "office_team_desk.mp4": ["office", "team", "desk"],
        "san-francisco_street_city.mp4": ["san", "francisco"],
    },
}

PUNCT_PHONEMES = set(",.!?;:—-")
SILENT_PHONEMES = {"^", "$", "_"} | PUNCT_PHONEMES


def log(msg: str) -> None:
    print(f"[fixture] {msg}", flush=True)


def run(cmd: list[str]) -> None:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        sys.exit(f"command failed ({res.returncode}): {' '.join(cmd)}\n{res.stderr[-3000:]}")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write_wav(path: Path, audio: np.ndarray, sr: int) -> None:
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


# --------------------------------------------------------------------------------------- voice

@dataclass
class Unit:
    spoken: list[str]   # words the TTS says
    display: str        # word a correct transcript shows


def parse_line(line: str) -> list[Unit]:
    units: list[Unit] = []
    for m in re.finditer(r"\[([^|\]]+)\|([^\]]+)\]([^\s]*)|(\S+)", line):
        if m.group(4):
            units.append(Unit([m.group(4)], m.group(4)))
        else:
            spoken = m.group(1).split()
            trailing = m.group(3) or ""
            spoken[-1] += trailing
            units.append(Unit(spoken, m.group(2) + trailing))
    return units


def ensure_voice() -> Path:
    model = VOICE_DIR / f"{VOICE}.onnx"
    if not model.exists():
        log(f"downloading piper voice {VOICE} -> {VOICE_DIR} (one time, ~63 MB)")
        VOICE_DIR.mkdir(parents=True, exist_ok=True)
        run([sys.executable, "-m", "piper.download_voices", VOICE, "--data-dir", str(VOICE_DIR)])
    got = sha256(model)
    if got != VOICE_SHA256:
        sys.exit(f"piper voice {model} has sha256 {got}, expected {VOICE_SHA256}.\n"
                 "The upstream voice changed; delete it and update VOICE_SHA256 + GENERATOR_VERSION.")
    return model


def word_spans(alignments, sr: int) -> list[tuple[float, float]]:
    """(start, end) seconds of each spoken word, from phoneme alignments within one chunk."""
    spans: list[tuple[float, float]] = []
    pos = 0
    cur_start = cur_end = None
    for a in alignments:
        n = int(a.num_samples)
        ph = a.phoneme
        if ph == " " or ph in SILENT_PHONEMES:
            if cur_start is not None:
                spans.append((cur_start / sr, cur_end / sr))
                cur_start = cur_end = None
        else:
            if cur_start is None:
                cur_start = pos
            cur_end = pos + n
        pos += n
    if cur_start is not None:
        spans.append((cur_start / sr, cur_end / sr))
    return spans


def synthesize() -> tuple[np.ndarray, int, dict]:
    from piper_tts import PiperVoice, SynthesisConfig

    voice = PiperVoice.load(ensure_voice(), include_alignments=True)
    cfg = SynthesisConfig(noise_scale=0.0, noise_w_scale=0.0)  # zero noise = deterministic output

    pieces: list[np.ndarray] = []
    words: list[dict] = []
    phrases: list[dict] = []
    inserted_silences: list[dict] = []
    t = 0.0
    sr = 22050
    for pi, (line, gap) in enumerate(SCRIPT):
        units = parse_line(line)
        tts_text = " ".join(w for u in units for w in u.spoken)
        chunks = list(voice.synthesize(tts_text, cfg, include_alignments=True))
        if len(chunks) != 1:
            sys.exit(f"line {pi} produced {len(chunks)} chunks; keep each line one sentence: {line!r}")
        c = chunks[0]
        sr = c.sample_rate
        audio = c.audio_float_array.astype(np.float32)
        total = sum(int(a.num_samples) for a in c.phoneme_alignments)
        if abs(total - len(audio)) > 256:
            sys.exit(f"line {pi}: alignments cover {total} samples but audio has {len(audio)}")
        spans = word_spans(c.phoneme_alignments, sr)
        n_spoken = sum(len(u.spoken) for u in units)
        if len(spans) != n_spoken:
            sys.exit(f"line {pi}: espeak produced {len(spans)} words, script has {n_spoken} - "
                     f"rephrase so they match: {line!r}")

        k = 0
        for u in units:
            s, e = spans[k][0], spans[k + len(u.spoken) - 1][1]
            k += len(u.spoken)
            words.append({
                "word": u.display,
                "bare": re.sub(r"[^\w']", "", u.display),
                "spoken": " ".join(u.spoken),
                "start": round(t + s, 4),
                "end": round(t + e, 4),
                "phrase": pi,
            })
        phrase_words = [w for w in words if w["phrase"] == pi]
        phrases.append({
            "index": pi,
            "text": " ".join(u.display for u in units),
            "start": phrase_words[0]["start"],
            "end": phrase_words[-1]["end"],
            "gap_after_s": gap,
        })
        pieces.append(audio)
        t += len(audio) / sr
        if gap > 0:
            inserted_silences.append({"start": round(t, 4), "end": round(t + gap, 4)})
            pieces.append(np.zeros(int(round(gap * sr)), dtype=np.float32))
            t += gap

    pieces.append(np.zeros(int(round(TAIL_S * sr)), dtype=np.float32))
    voice_audio = np.concatenate(pieces)

    # Every silence between consecutive words, as a listener hears it.
    pauses = [
        {"after_word": i, "start": words[i]["end"], "end": words[i + 1]["start"],
         "duration": round(words[i + 1]["start"] - words[i]["end"], 4)}
        for i in range(len(words) - 1)
    ]
    truth = {
        "voice": {"model": VOICE, "sha256": VOICE_SHA256, "sample_rate": sr,
                  "timing_resolution_s": round(256 / sr, 4)},
        "duration_s": round(len(voice_audio) / sr, 4),
        "words": words,
        "phrases": phrases,
        "inserted_silences": inserted_silences,
        "pauses": pauses,
        "expected": EXPECTED,
    }
    return voice_audio, sr, truth


# ---------------------------------------------------------------------------------- music / sfx

def make_music(duration: float) -> tuple[np.ndarray, list[float]]:
    sr = OUT_SR
    n = int(duration * sr)
    t = np.arange(n) / sr
    out = np.zeros(n, dtype=np.float64)
    beat = 60 / BPM
    beats = [round(i * beat, 4) for i in range(int(duration / beat) + 1) if i * beat < duration - 0.3]
    # kick on every beat: pitch-swept sine with fast decay
    kl = int(0.3 * sr)
    kt = np.arange(kl) / sr
    kick = np.sin(2 * np.pi * (50 * kt + 70 * (1 - np.exp(-kt * 30)) / 30)) * np.exp(-kt * 12)
    rng = np.random.default_rng(1234)
    hat = rng.standard_normal(int(0.04 * sr)) * np.exp(-np.arange(int(0.04 * sr)) / sr * 90)
    hat = np.diff(hat, prepend=0)  # crude high-pass
    for b in beats:
        i = int(b * sr)
        out[i:i + kl] += 0.9 * kick[: max(0, min(kl, n - i))]
        j = int((b + beat / 2) * sr)
        if j + len(hat) < n:
            out[j:j + len(hat)] += 0.15 * hat
    # A-minor pad, changing chord every 2 bars
    chords = [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (196.0, 246.94, 293.66), (164.81, 207.65, 246.94)]
    bar = 4 * beat
    for ci in range(int(duration / (2 * bar)) + 1):
        s, e = int(ci * 2 * bar * sr), min(n, int((ci + 1) * 2 * bar * sr))
        if s >= n:
            break
        seg = t[s:e]
        for f in chords[ci % len(chords)]:
            out[s:e] += 0.05 * np.sin(2 * np.pi * f * seg)
    fade = int(0.5 * sr)
    out[:fade] *= np.linspace(0, 1, fade)
    out[-fade:] *= np.linspace(1, 0, fade)
    return (out / np.max(np.abs(out)) * 0.8).astype(np.float32), beats


def make_whoosh() -> np.ndarray:
    sr = OUT_SR
    n = int(0.6 * sr)
    rng = np.random.default_rng(99)
    noise = rng.standard_normal(n)
    # band sweep via a moving one-pole low-pass
    out = np.zeros(n)
    y = 0.0
    for i in range(n):
        a = 0.02 + 0.5 * (i / n)
        y += a * (noise[i] - y)
        out[i] = y
    env = np.sin(np.pi * np.arange(n) / n) ** 2
    out = out * env
    return (out / np.max(np.abs(out)) * 0.7).astype(np.float32)


def make_tick() -> np.ndarray:
    sr = OUT_SR
    tt = np.arange(int(0.025 * sr)) / sr
    return (0.6 * np.sin(2 * np.pi * 1800 * tt) * np.exp(-tt * 250)).astype(np.float32)


# ---------------------------------------------------------------------------------------- video

# Single-threaded filters + encoders: threaded gradients/x264 made output differ between runs.
THREADS = ["-filter_complex_threads", "1", "-filter_threads", "1"]
BITEXACT = ["-threads", "1", "-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact", "-map_metadata", "-1"]


def esc_text(s: str) -> str:
    return s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def wave_gradient(size: str, r: str, g: str, b: str) -> str:
    """Deterministic moving colour field (ffmpeg's `gradients` source ignores its seed)."""
    w, h = (int(x) for x in size.split("x"))
    return (f"nullsrc=size={w // 4}x{h // 4}:rate={FPS},"
            f"geq=r='{r}':g='{g}':b='{b}',scale={w}:{h}:flags=bicubic")


def scene_sources(size: str) -> list[tuple[str, str]]:
    w, h = size.split("x")
    small = f"{int(w) // 4}x{int(h) // 4}"
    up = f"scale={w}:{h}:flags=neighbor"
    return [
        ("testsrc2", f"testsrc2=size={size}:rate={FPS}"),
        ("life", f"life=size={small}:rate={FPS}:seed=7:mold=10:life_color=#ff9a3c:death_color=#1c2340:mold_color=#3a1c40,{up}"),
        ("bars", f"smptehdbars=size={size}:rate={FPS}"),
        ("cellauto", f"cellauto=size={small}:rate={FPS}:rule=110:seed=5,{up},colorchannelmixer=rr=0.2:gg=0.9:bb=0.6"),
        ("gradient", wave_gradient(size, "128+100*sin(X/40+T*1.5)", "90+80*sin(Y/30+T)", "150+90*sin((X+Y)/60-T*0.8)")
         + ",drawgrid=w=120:h=120:t=3:c=white@0.5"),
        ("testsrc", f"testsrc=size={size}:rate={FPS}"),
    ]


def render_main(out: Path, audio_wav: Path, duration: float) -> list[dict]:
    sources = scene_sources(f"{W}x{H}")
    n = len(sources)
    seg = duration / n
    chains, labels, scenes = [], [], []
    font = esc_text(str(FONT))
    for i, (name, src) in enumerate(sources):
        d = seg if i < n - 1 else duration - seg * (n - 1)
        label = esc_text(f"SCENE {i + 1} - {name}")
        chains.append(
            f"{src},trim=duration={d:.4f},setpts=PTS-STARTPTS,format=yuv420p,setsar=1,"
            f"drawtext=fontfile='{font}':text='{label}':x=60:y=h-140:fontsize=56:fontcolor=white:"
            f"box=1:boxcolor=black@0.55:boxborderw=14[v{i}]"
        )
        labels.append(f"[v{i}]")
        scenes.append({"index": i, "pattern": name, "start": round(i * seg, 4), "end": round(i * seg + d, 4)})
    stamp = esc_text("SRC ") + "%{pts\\:hms}" + esc_text("   F ") + "%{frame_num}"
    graph = ";".join(chains) + ";" + "".join(labels) + f"concat=n={n}:v=1:a=0," + (
        f"drawtext=fontfile='{font}':text='{stamp}':x=60:y=60:fontsize=64:fontcolor=white:"
        f"box=1:boxcolor=black@0.6:boxborderw=16[v]"
    )
    run(["ffmpeg", "-v", "error", "-y", *THREADS, "-filter_complex", graph, "-i", str(audio_wav),
         "-map", "[v]", "-map", "0:a",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p", "-r", str(FPS),
         "-c:a", "aac", "-b:a", "192k", "-ar", str(OUT_SR), "-ac", "2",
         "-t", f"{duration:.4f}", "-movflags", "+faststart", *BITEXACT, str(out)])
    return scenes


def render_broll(out: Path, seconds: float, title: str, src: str, tone_hz: int) -> None:
    font = esc_text(str(FONT))
    vf = (f"{src},trim=duration={seconds},setpts=PTS-STARTPTS,format=yuv420p,setsar=1,"
          f"drawtext=fontfile='{font}':text='{esc_text(title)}':x=(w-tw)/2:y=(h-th)/2:fontsize=90:"
          f"fontcolor=white:box=1:boxcolor=black@0.5:boxborderw=24[v]")
    run(["ffmpeg", "-v", "error", "-y", *THREADS, "-filter_complex", vf,
         "-f", "lavfi", "-i", f"sine=frequency={tone_hz}:sample_rate={OUT_SR}:duration={seconds}",
         "-map", "[v]", "-map", "0:a",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p", "-r", str(FPS),
         "-c:a", "aac", "-b:a", "128k", "-t", str(seconds), *BITEXACT, str(out)])


# ----------------------------------------------------------------------------------------- main

def files_in(d: Path) -> list[Path]:
    return sorted(p for p in d.rglob("*") if p.is_file() and p.name != "manifest.json")


def up_to_date() -> bool:
    mf = OUT / "manifest.json"
    if not mf.exists():
        return False
    m = json.loads(mf.read_text())
    if m.get("generator_version") != GENERATOR_VERSION:
        return False
    return all((OUT / rel).is_file() and sha256(OUT / rel) == h for rel, h in m["files"].items())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="regenerate even if up to date")
    args = ap.parse_args()

    if not args.force and up_to_date():
        log(f"up to date ({OUT.relative_to(ROOT)}/manifest.json)")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    for p in files_in(OUT):
        p.unlink()

    log("synthesizing voice")
    voice, sr, truth = synthesize()
    write_wav(OUT / "voice.wav", voice, sr)

    # What the camera mic "hears": voice at 48 kHz plus a faint room-tone floor (~-55 dBFS),
    # so silence detection is tested against a realistic noise floor, not digital zero.
    run(["ffmpeg", "-v", "error", "-y", "-i", str(OUT / "voice.wav"), "-ar", str(OUT_SR),
         *BITEXACT, str(OUT / "_voice48.wav")])
    with wave.open(str(OUT / "_voice48.wav")) as w:
        v48 = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32767
    rng = np.random.default_rng(2024)
    room = np.convolve(rng.standard_normal(len(v48)), np.ones(8) / 8, mode="same") * 10 ** (-55 / 20) * 2.8
    write_wav(OUT / "_mic.wav", v48 + room.astype(np.float32), OUT_SR)

    duration = truth["duration_s"]
    log(f"rendering main video ({duration:.1f} s)")
    truth["scenes"] = render_main(OUT / "founder_story.mp4", OUT / "_mic.wav", duration)

    log("rendering 10-bit HEVC variant, no-audio clip, b-roll")
    run(["ffmpeg", "-v", "error", "-y", "-i", str(OUT / "founder_story.mp4"), "-t", "8",
         "-c:v", "libx265", "-preset", "fast", "-crf", "26", "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1",
         "-x265-params", "log-level=error:pools=1:frame-threads=1",
         "-c:a", "copy", *BITEXACT, str(OUT / "founder_story_10bit.mov")])
    run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate={FPS}:duration=2",
         "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", *BITEXACT, str(OUT / "no_audio.mp4")])

    (OUT / "broll").mkdir(exist_ok=True)
    render_broll(OUT / "broll/product-closeup_socks_grip.mp4", 5, "PRODUCT socks grip",
                 wave_gradient("1080x1920", "230+25*sin(Y/50+T*2)", "110+60*sin(X/30+T)", "90+40*sin(Y/80-T)")
                 + ",drawgrid=w=90:h=90:t=2:c=white@0.4", 440)
    render_broll(OUT / "broll/office_team_desk.mp4", 3, "B-ROLL office team desk",
                 f"testsrc2=size=1920x1080:rate={FPS},hue=s=0.3", 550)
    render_broll(OUT / "broll/san-francisco_street_city.mp4", 3, "B-ROLL san francisco street",
                 wave_gradient("1920x1080", "60+40*sin(X/50+T)", "70+40*sin(Y/40+T*1.2)", "130+60*sin((X-Y)/70+T)")
                 + ",drawgrid=w=160:h=160:t=4:c=white@0.6", 660)

    log("synthesizing music + sfx")
    music, beats = make_music(duration + 4.0)
    write_wav(OUT / "music/beat_120bpm.wav", music, OUT_SR)
    write_wav(OUT / "sfx/whoosh.wav", make_whoosh(), OUT_SR)
    write_wav(OUT / "sfx/tick.wav", make_tick(), OUT_SR)
    truth["music"] = {"file": "music/beat_120bpm.wav", "bpm": BPM, "beats": beats}

    for tmp in ("_voice48.wav", "_mic.wav"):
        (OUT / tmp).unlink()
    (OUT / "truth.json").write_text(json.dumps(truth, indent=2) + "\n")

    manifest = {
        "generator_version": GENERATOR_VERSION,
        "files": {str(p.relative_to(OUT)): sha256(p) for p in files_in(OUT)},
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    log(f"done: {len(manifest['files'])} files, {len(truth['words'])} words, {duration:.1f} s")


if __name__ == "__main__":
    main()
