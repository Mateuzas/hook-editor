"""probe / normalize / beats on the real fixture files."""

import json
import statistics
from pathlib import Path

import pytest

from hook_editor.media import ffprobe
from hook_editor.stages.beats import detect_beats
from hook_editor.stages.normalize import normalize
from hook_editor.stages.probe import ProbeError, probe
from tests.helpers import FX, fixture_config, needs_ffmpeg, needs_fixture, truth

pytestmark = [needs_fixture, needs_ffmpeg]


def test_probe_main():
    p = probe(FX / "founder_story.mp4")
    assert p["video"]["fps"] == 30 and p["video"]["width"] == 1920 and not p["video"]["hdr"]
    assert p["audio"]["sample_rate"] == 48000


def test_probe_rejects_silent_video():
    with pytest.raises(ProbeError, match="no audio track"):
        probe(FX / "no_audio.mp4")


def test_normalize_10bit(tmp_path: Path):
    src = FX / "founder_story_10bit.mov"
    p = probe(src)
    assert p["video"]["bit_depth"] == 10
    info = normalize(src, p, fixture_config(), tmp_path / "proxy.mp4", tmp_path / "voice.wav")
    v = next(s for s in ffprobe(tmp_path / "proxy.mp4")["streams"] if s["codec_type"] == "video")
    assert v["pix_fmt"] == "yuv420p" and v["r_frame_rate"] == "30/1"
    a = ffprobe(tmp_path / "voice.wav")["streams"][0]
    assert a["sample_rate"] == "48000" and a["channels"] == 1
    assert info["voice_target_lufs"] == -16.0


def test_beats_on_grid():
    t = truth()
    got = detect_beats(FX / t["music"]["file"])["beats"]
    errs = [min(abs(b - x) for x in t["music"]["beats"]) for b in got]
    assert len(got) >= 0.9 * len(t["music"]["beats"])
    assert statistics.median(errs) < 0.04
