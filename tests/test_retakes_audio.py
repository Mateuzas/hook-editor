"""Retakes on real speech: a TTS take with a restarted line and a "sorry, let me redo that" goes through
transcription + detection; only the last takes survive in the tightened transcript and audio. Slow."""

import shutil
import subprocess
import sys

import numpy as np
import pytest
import soundfile as sf

from tests.helpers import ROOT, needs_ffmpeg, tutorial_config

pytestmark = [needs_ffmpeg, pytest.mark.slow]

LINES = [
    ("Here is how to put on the sock.", 0.5),
    ("So first you turn the", 0.8),
    ("So first you turn the sock inside out.", 0.5),
    ("Then press the heel against your foot.", 0.9),
    ("Sorry, let me redo that.", 0.7),
    ("Then press the heel firmly against your foot.", 0.5),
    ("You pull the top up.", 0.4),
    ("You pull the tab back.", 0.5),
    ("And that is all there is to it.", 0.8),
]


@pytest.fixture(scope="module")
def analysis(tmp_path_factory):
    pytest.importorskip("piper_tts")
    sys.path.insert(0, str(ROOT / "scripts" / "fixture"))
    from make_fixture import ensure_voice
    from piper_tts import PiperVoice, SynthesisConfig

    d = tmp_path_factory.mktemp("retake")
    voice = PiperVoice.load(ensure_voice())
    cfg = SynthesisConfig(noise_scale=0.0, noise_w_scale=0.0)
    parts = [np.zeros(int(0.4 * 22050), np.float32)]
    for text, gap in LINES:
        parts += [c.audio_float_array.astype(np.float32) for c in voice.synthesize(text, cfg)]
        parts.append(np.zeros(int(gap * 22050), np.float32))
    sf.write(d / "voice.wav", np.concatenate(parts), 22050)
    video = d / "retake_clip.mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=640x360:r=30",
                    "-i", str(d / "voice.wav"), "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(video)], check=True)

    from hook_editor.pipeline import analyze, open_job
    cfg = tutorial_config()
    video, job = open_job(video, set(), cfg.mode)
    yield analyze(video, cfg, job, cfg.seed), job
    shutil.rmtree(job.dir, ignore_errors=True)


def test_only_last_takes_survive(analysis):
    a, _ = analysis
    said = " ".join(w["word"] for w in a["words"]).lower()
    assert [r["reason"] for r in a["retakes"]] == ["restart", "restart"]
    assert said.count("so first you turn the") == 1 and "sorry" not in said
    assert "press the heel against" not in said and "press the heel firmly against" in said
    assert "pull the top up" in said and "pull the tab back" in said   # parallel sentences stay


def test_audio_is_shorter_by_the_cut_takes(analysis):
    a, job = analysis
    full = sf.info(str(job.path("voice.wav"))).duration
    tight = sf.info(str(job.path("voice_tight.wav"))).duration
    cut = sum(r["end"] - r["start"] for r in a["retakes"])
    assert tight < full - cut + 0.3
