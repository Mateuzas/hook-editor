"""Phase 4 acceptance: fixture -> finished, phone-compatible MP4 + contact sheet + QA report.

Slow: runs the whole pipeline including the Remotion render (~2 min, cached analysis reused).
"""

import json
import struct
from pathlib import Path

import pytest

from hook_editor.media import ffprobe
from tests.helpers import FX, ROOT, fixture_config, needs_ffmpeg, needs_fixture

pytestmark = [needs_fixture, needs_ffmpeg, pytest.mark.slow]


def top_level_atoms(path: Path) -> list[str]:
    atoms, pos = [], 0
    size_total = path.stat().st_size
    with path.open("rb") as f:
        while pos < size_total:
            f.seek(pos)
            head = f.read(16)
            size, kind = struct.unpack(">I4s", head[:8])
            if size == 1:
                size = struct.unpack(">Q", head[8:16])[0]
            atoms.append(kind.decode("latin-1"))
            if size == 0:
                break
            pos += size
    return atoms


@pytest.fixture(scope="module")
def report():
    from hook_editor.pipeline import run_job
    reports = run_job(FX / "founder_story.mp4", fixture_config(), set(), None)
    assert [r["format"] for r in reports] == ["9:16", "4:5", "1:1", "16:9"]
    return reports[0]


OUT = ROOT / "output" / "founder_story"
SIZES = {"9x16": (1080, 1920), "4x5": (1080, 1350), "1x1": (1080, 1080), "16x9": (1920, 1080)}


def test_outputs_exist(report):
    assert (OUT / "founder_story_qa.json").is_file()
    for tag in SIZES:
        for suffix in (".mp4", "_contact.jpg", "_timeline.json"):
            assert (OUT / f"founder_story_{tag}{suffix}").is_file(), tag + suffix


@pytest.mark.parametrize("tag", SIZES)
def test_phone_compatible(report, tag):
    path = OUT / f"founder_story_{tag}.mp4"
    info = ffprobe(path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert (v["codec_name"], v["profile"], v["pix_fmt"]) == ("h264", "High", "yuv420p")
    assert (v["width"], v["height"], v["r_frame_rate"]) == (*SIZES[tag], "30/1")
    assert a["codec_name"] == "aac" and a["sample_rate"] == "48000"
    atoms = top_level_atoms(path)
    assert atoms.index("moov") < atoms.index("mdat"), "faststart: moov must come before mdat"


def test_report_and_duration(report):
    tl = json.loads((OUT / "founder_story_9x16_timeline.json").read_text())
    assert report["duration_s"] == pytest.approx(tl["durationFrames"] / tl["fps"], abs=0.1)
    assert abs(report["avg_shot_s"] - 0.8) <= 0.2
    assert report["interstitials"] == 2 and report["transitions"] >= 1
    assert report["lufs"] == pytest.approx(-14, abs=1.0)
    assert report["true_peak_db"] <= -1.0


def test_formats_share_the_edit(report):
    """Same cuts, captions and sound in every ratio; only the frame size differs."""
    tls = {t: json.loads((OUT / f"founder_story_{t}_timeline.json").read_text()) for t in SIZES}
    base = tls["9x16"]
    for t, tl in tls.items():
        assert (tl["width"], tl["height"]) == SIZES[t]
        for key in ("durationFrames", "shots", "captions", "interstitials", "transitions", "audio"):
            assert tl[key] == base[key], f"{t}: {key} differs"
