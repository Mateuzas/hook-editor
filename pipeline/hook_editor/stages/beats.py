"""Stage 5 - beats: beat times of the music track (only when music is present)."""

from __future__ import annotations

from pathlib import Path


def detect_beats(music: Path | None) -> dict:
    if music is None:
        return {"music": None, "bpm": None, "beats": []}
    import librosa
    import numpy as np

    y, sr = librosa.load(str(music), sr=22050, mono=True)
    # Track the low band (kick/bass): full-band onsets lock onto off-beat hi-hats.
    env = librosa.onset.onset_strength(y=y, sr=sr, fmax=200, n_mels=32)
    if float(env.max()) <= 1e-6:  # no low end at all - fall back to full band
        env = librosa.onset.onset_strength(y=y, sr=sr)
    tempo, beats = librosa.beat.beat_track(onset_envelope=env, sr=sr, units="time")
    return {
        "music": music.name,
        "bpm": round(float(np.atleast_1d(tempo)[0]), 2),
        "beats": [round(float(b), 4) for b in beats],
    }
