"""Silence removal: keep-ranges, frame quantisation, time remapping, and sample-exact audio."""

import numpy as np
import pytest

from hook_editor.edl import EDL, Segment, build_edl, keep_ranges, remap_words
from tests.helpers import FX, fixture_config, needs_fixture, truth


def _w(word, s, e):
    return {"word": word, "start": s, "end": e}


def test_long_pause_cut_short_pause_kept():
    words = [_w("a", 1.0, 1.4), _w("b", 1.6, 2.0), _w("c", 3.0, 3.5)]  # 0.2 s gap kept, 1.0 s gap cut
    r = keep_ranges(words, 5.0, max_gap=0.35, pad=0.08)
    assert r == [(0.92, 2.08), (2.92, 3.58)]


def test_filler_removed():
    words = [_w("so", 0.0, 0.3), _w("um", 0.4, 0.7), _w("we", 0.8, 1.0)]
    r = keep_ranges(words, 2.0, max_gap=0.35, pad=0.08, drop={1})
    assert r[0][1] <= 0.4 and r[1][0] >= 0.7


def test_build_edl_quantises_outward_and_merges():
    edl = build_edl([(0.92, 2.08), (2.09, 3.0)], fps=30)
    assert edl.segments == [Segment(27, 90, 0)]  # 2.08*30=62.4->63 touches 2.09*30=62.7->62: merged
    edl = build_edl([(1.0, 2.0), (3.0, 3.5)], fps=30)
    assert edl.segments == [Segment(30, 60, 0), Segment(90, 105, 30)]
    assert edl.joins == [30] and edl.total_frames == 45


def test_mapping_roundtrip():
    edl = EDL(30, [Segment(30, 60, 0), Segment(90, 105, 30)])
    assert edl.src_to_dst(1.5) == pytest.approx(0.5)
    assert edl.src_to_dst(3.2) == pytest.approx(1.2)
    assert edl.src_to_dst(2.5, "start") == pytest.approx(1.0)   # in a removed gap -> next kept frame
    assert edl.src_to_dst(2.5, "end") == pytest.approx(1.0)     # -> end of previous segment
    assert edl.dst_to_src_frame(35) == 95
    assert edl.dst_to_src_frame(29) == 59


def test_remapped_words_keep_duration_and_order():
    words = [_w("a", 1.0, 1.4), _w("b", 1.6, 2.0), _w("c", 3.0, 3.5)]
    edl = build_edl(keep_ranges(words, 5.0, 0.35, 0.08), 30)
    out = remap_words(words, edl)
    for o, w in zip(out, words):
        assert o["end"] - o["start"] == pytest.approx(w["end"] - w["start"], abs=1e-6)
    assert [o["start"] for o in out] == sorted(o["start"] for o in out)
    assert out[2]["start"] - out[1]["end"] < 0.35  # the long pause is gone


@needs_fixture
def test_fixture_tighten_is_sample_exact():
    """Every word's audio in the tightened track is bit-identical to the source at the remapped time."""
    import soundfile as sf
    from hook_editor.stages.tighten import cut_audio, tighten

    t = truth()
    cfg = fixture_config()
    words = [{"word": w["word"], "start": w["start"], "end": w["end"], "confidence": 1.0} for w in t["words"]]
    edl, tight, _ = tighten({"words": words}, t["duration_s"], cfg)
    assert edl.total_frames / 30 < t["duration_s"] - 3.0, "long pauses should be removed"

    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "tight.wav"
        cut_audio(FX / "voice.wav", edl, out)
        src, sr = sf.read(str(FX / "voice.wav"), dtype="int16")
        dst, _ = sf.read(str(out), dtype="int16")
    assert len(dst) == edl.total_frames * sr // 30
    spf = sr // 30
    for w, tw in zip(words, tight):
        a, b = int(round(w["start"] * sr)), int(round(w["end"] * sr))
        seg = next(s for s in edl.segments if s.src_start * spf <= a < s.src_end * spf)
        c = a - seg.src_start * spf + seg.dst_start * spf          # exact destination sample
        np.testing.assert_array_equal(dst[c:c + (b - a)], src[a:b], err_msg=f"word {w['word']!r} misaligned")
        assert abs(tw["start"] * sr - c) <= 3, "remapped word time disagrees with the audio cut"

    # every remaining gap between words is <= silence_max_gap (+ frame rounding)
    gaps = [b["start"] - a["end"] for a, b in zip(tight, tight[1:])]
    assert max(gaps) <= cfg.pacing.silence_max_gap + 2 / 30
