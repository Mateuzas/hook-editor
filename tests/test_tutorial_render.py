"""Tutorial acceptance: fixture -> 16:9 video with subtitle cues, .srt, no hook effects. Slow."""

import json

import pytest

from hook_editor.media import ffprobe
from tests.helpers import FX, ROOT, needs_ffmpeg, needs_fixture, tutorial_config

pytestmark = [needs_fixture, needs_ffmpeg, pytest.mark.slow]
OUT = ROOT / "output" / "tutorials" / "founder_story"


@pytest.fixture(scope="module")
def reports():
    from hook_editor.pipeline import run_job
    return run_job(FX / "founder_story.mp4", tutorial_config(), set(), None)


def test_tutorial_outputs(reports):
    assert [r["format"] for r in reports] == ["16:9"]
    rep = reports[0]
    assert rep["job"].endswith("-tutorial")
    assert rep["transitions"] == 0 and rep["interstitials"] == 0 and rep["emphasis_words"] == []
    assert rep["hook_warnings"] == []
    v = next(s for s in ffprobe(OUT / "founder_story_16x9.mp4")["streams"] if s["codec_type"] == "video")
    assert (v["width"], v["height"]) == (1920, 1080)
    tl = json.loads((OUT / "founder_story_16x9_timeline.json").read_text())
    assert tl["style"]["captions"]["mode"] == "subtitles"
    assert tl["audio"]["music"] is None and tl["audio"]["sfx"] == []
    assert len(tl["captions"]) < 25 and all(len(c["text"].split()) >= 2 for c in tl["captions"][:-1])
    srt = (OUT / "founder_story.srt").read_text()
    assert srt.startswith("1\n00:00:00,") and "Novagrip" in srt
