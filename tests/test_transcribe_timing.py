"""Phase 2 acceptance: transcription + alignment vs. the fixture's exact word timings.

Slow (~1 min on CPU; first run downloads ~0.8 GB of models into the `models` volume).
"""

import difflib
import re
import statistics
from pathlib import Path

import pytest

from hook_editor.stages.normalize import normalize
from hook_editor.stages.probe import probe
from hook_editor.stages.transcribe import transcribe
from tests.helpers import FX, fixture_config, needs_ffmpeg, needs_fixture, truth

pytestmark = [needs_fixture, needs_ffmpeg, pytest.mark.slow]


def _norm(s):
    return re.sub(r"[^0-9a-z]", "", s.lower())


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    d = tmp_path_factory.mktemp("tx")
    src = FX / "founder_story.mp4"
    cfg = fixture_config()
    normalize(src, probe(src), cfg, d / "proxy.mp4", d / "voice.wav")
    return transcribe(d / "voice.wav", cfg)


def test_words_recognised(result):
    got = [_norm(w["word"]) for w in result["words"]]
    want = [_norm(w["word"]) for w in truth()["words"]]
    assert difflib.SequenceMatcher(None, want, got).ratio() >= 0.95
    assert "Novagrip" in {w["word"].strip(",.") for w in result["words"]}, "vocabulary fix"


def test_word_timing_within_80ms(result):
    tw = truth()["words"]
    ww = result["words"]
    sm = difflib.SequenceMatcher(None, [_norm(w["word"]) for w in tw], [_norm(w["word"]) for w in ww], autojunk=False)
    pairs = [(tw[b.a + k], ww[b.b + k]) for b in sm.get_matching_blocks() for k in range(b.size)]
    ds = [abs(w["start"] - t["start"]) for t, w in pairs]
    de = [abs(w["end"] - t["end"]) for t, w in pairs]
    within = sum(1 for a, b in zip(ds, de) if a <= 0.08 and b <= 0.08) / len(pairs)
    print(f"\nwithin 80ms: {within:.0%}  start median {statistics.median(ds)*1000:.0f} ms  "
          f"end median {statistics.median(de)*1000:.0f} ms")
    assert within >= 0.90
    assert statistics.median(ds) <= 0.03
    assert statistics.median(de) <= 0.05
    # word ends must not be cut short (silence removal pads only 80 ms)
    short = [t["word"] for t, w in pairs if w["end"] < t["end"] - 0.12]
    assert len(short) <= 2, short
