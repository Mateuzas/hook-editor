"""Stage 4 - tighten: cut pauses > silence_max_gap and filler words; remap word times.

Outputs the EDL (source frames -> tightened frames), the remapped transcript, and the
tightened voice track. Every later stage works in the tightened timeline.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from ..config import Config
from ..edl import EDL, build_edl, keep_ranges, remap_words
from ..text import FILLERS, norm

PAD_S = 0.08      # breathing room kept around speech at every cut
FADE_S = 0.005    # de-click fade at every audio join (length-preserving)


def filler_indices(words: list[dict]) -> set[int]:
    return {i for i, w in enumerate(words) if norm(w["word"]) in FILLERS}


def tighten(transcript: dict, duration_s: float, cfg: Config,
            extra_drop: set[int] | None = None) -> tuple[EDL, list[dict], set[int]]:
    words = transcript["words"]
    drop = (filler_indices(words) if cfg.pacing.remove_fillers else set()) | (extra_drop or set())
    ranges = keep_ranges(words, duration_s, cfg.pacing.silence_max_gap, PAD_S, drop)
    edl = build_edl(ranges, cfg.output.fps)
    return edl, remap_words(words, edl, drop), drop


def cut_audio(src_wav: Path, edl: EDL, out_wav: Path) -> None:
    audio, sr = sf.read(str(src_wav), dtype="float32", always_2d=False)
    if (sr % edl.fps) != 0:
        raise ValueError(f"{src_wav.name}: sample rate {sr} is not a multiple of {edl.fps} fps")
    spf = sr // edl.fps
    fade = max(1, int(FADE_S * sr))
    ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
    pieces = []
    for i, s in enumerate(edl.segments):
        piece = audio[s.src_start * spf: s.src_end * spf].copy()
        if len(piece) < s.length * spf:  # source shorter than the last frame boundary
            piece = np.pad(piece, (0, s.length * spf - len(piece)))
        if i > 0:
            piece[:fade] *= ramp
        if i < len(edl.segments) - 1:
            piece[-fade:] *= ramp[::-1]
        pieces.append(piece)
    sf.write(str(out_wav), np.concatenate(pieces) if pieces else np.zeros(0, np.float32), sr,
             subtype="PCM_16")
