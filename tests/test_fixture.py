"""Phase 1: the generated fixture is complete, consistent and matches its manifest.

Generate it with `make fixture` (`make test` does this automatically).
"""

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

FX = Path(__file__).resolve().parent / "fixtures"

pytestmark = [
    pytest.mark.skipif(not (FX / "manifest.json").exists(), reason="fixture missing - run `make fixture`"),
    pytest.mark.skipif(shutil.which("ffprobe") is None, reason="ffprobe not installed (run tests in the container)"),
]


def probe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    return json.loads(out)


def streams(path: Path, kind: str) -> list[dict]:
    return [s for s in probe(path)["streams"] if s["codec_type"] == kind]


@pytest.fixture(scope="module")
def truth() -> dict:
    return json.loads((FX / "truth.json").read_text())


def test_manifest_hashes_match():
    m = json.loads((FX / "manifest.json").read_text())
    assert len(m["files"]) >= 11
    for rel, h in m["files"].items():
        assert hashlib.sha256((FX / rel).read_bytes()).hexdigest() == h, f"{rel} changed since generation"


def test_main_video_shape(truth):
    p = FX / "founder_story.mp4"
    (v,) = streams(p, "video")
    (a,) = streams(p, "audio")
    assert (v["width"], v["height"]) == (1920, 1080)
    assert v["r_frame_rate"] == "30/1"
    assert v["pix_fmt"] == "yuv420p"
    assert a["sample_rate"] == "48000"
    dur = float(probe(p)["format"]["duration"])
    assert 25 <= dur <= 35, "fixture should be ~30 s"
    assert abs(dur - truth["duration_s"]) < 0.1


def test_10bit_variant():
    (v,) = streams(FX / "founder_story_10bit.mov", "video")
    assert v["codec_name"] == "hevc" and v["pix_fmt"] == "yuv420p10le"


def test_no_audio_clip_has_no_audio():
    assert streams(FX / "no_audio.mp4", "audio") == []


def test_words_are_ordered_and_inside_audio(truth):
    words = truth["words"]
    assert len(words) >= 60
    prev_end = 0.0
    for w in words:
        assert w["start"] < w["end"], w
        assert w["start"] >= prev_end - 1e-6, f"overlap at {w}"
        prev_end = w["end"]
    assert prev_end < truth["duration_s"]


def test_expected_entities_are_spoken(truth):
    bare = [w["bare"] for w in truth["words"]]
    exp = truth["expected"]
    for year in exp["years"]:
        assert str(year) in bare
    for num in exp["numbers"]:
        assert num in bare
    assert exp["brand"] in bare
    lower = {b.lower() for b in bare}
    for fname, keys in exp["broll_keywords"].items():
        assert (FX / "broll" / fname).is_file()
        assert set(keys) <= lower, f"{fname}: keywords {keys} not all spoken"


def test_silences_for_tighten_stage(truth):
    pauses = [p["duration"] for p in truth["pauses"]]
    long_ = [p for p in pauses if p > 0.35]
    short = [p for p in pauses if 0.1 < p <= 0.35]
    assert len(long_) >= 4, "need several pauses the tighten stage must cut"
    assert len(short) >= 3, "need pauses the tighten stage must keep"
    for s in truth["inserted_silences"]:
        assert any(p["start"] <= s["start"] and p["end"] >= s["end"] for p in truth["pauses"])


def test_scenes_cover_video(truth):
    scenes = truth["scenes"]
    assert len(scenes) == 6
    assert scenes[0]["start"] == 0
    assert abs(scenes[-1]["end"] - truth["duration_s"]) < 1e-3


def test_music_beats(truth):
    m = truth["music"]
    beats = m["beats"]
    assert m["bpm"] == 120
    assert all(abs((b2 - b1) - 0.5) < 1e-6 for b1, b2 in zip(beats, beats[1:]))
    assert beats[-1] > truth["duration_s"], "music must outlast the voice"
    for f in ("music/beat_120bpm.wav", "sfx/whoosh.wav", "sfx/tick.wav"):
        assert (FX / f).is_file()
