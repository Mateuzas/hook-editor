"""Phase 6: face-aware reframe, beat-snapped cuts, hook check."""

import pytest

from hook_editor.stages.qa import hook_check
from hook_editor.stages.reframe import DEFAULT_FOCUS, detect_faces, focus_for_range, shot_focus, smooth_track
from tests.helpers import FX, needs_ffmpeg, needs_fixture
from tests.test_plan_shots import make_plan


def _track(points):
    return [{"frame": f, "x": x, "y": y, "size": 0.3} for f, x, y in points]


def test_median_smoothing_drops_a_single_false_positive():
    tr = _track([(0, 0.3, 0.4), (8, 0.31, 0.4), (16, 0.9, 0.1), (24, 0.3, 0.41), (32, 0.29, 0.4)])
    assert smooth_track(tr)[2]["x"] == pytest.approx(0.3, abs=0.01)


def test_focus_per_shot_with_dead_zone():
    tr = _track([(f, 0.30 + (0.02 if f > 60 else 0), 0.4) for f in range(0, 120, 8)]
                + [(f, 0.70, 0.4) for f in range(120, 240, 8)])
    shots = [{"id": "a", "kind": "main", "start": 0, "end": 30, "source_start": 0},
             {"id": "b", "kind": "main", "start": 30, "end": 60, "source_start": 70},   # face moved 0.02: hold
             {"id": "x", "kind": "broll", "start": 60, "end": 90, "source_start": 0},
             {"id": "c", "kind": "main", "start": 90, "end": 120, "source_start": 150}]  # moved 0.4: follow
    f = shot_focus(shots, tr)
    assert f["a"] == f["b"] == {"x": 0.3, "y": 0.4}
    assert f["c"]["x"] == pytest.approx(0.7)
    assert "x" not in f


def test_no_faces_means_centred():
    shots = [{"id": "a", "kind": "main", "start": 0, "end": 30, "source_start": 0}]
    assert shot_focus(shots, [])["a"] == {"x": DEFAULT_FOCUS[0], "y": DEFAULT_FOCUS[1]}
    assert focus_for_range([], 0, 30) is None


@needs_fixture
@needs_ffmpeg
def test_detector_finds_no_faces_in_test_patterns():
    """False positives would make the crop wander; the fixture has no faces at all."""
    assert detect_faces(FX / "founder_story.mp4", 30) == []


@needs_fixture
@needs_ffmpeg
def test_cuts_snap_to_beats():
    def on_beat_share(plan, beats):
        beat_frames = {round(b * 30) for b in beats}
        cuts = [s["start"] for s in plan["shots"][1:]]
        return sum(1 for c in cuts if any(abs(c - b) <= 1 for b in beat_frames)) / len(cuts)

    from tests.helpers import truth
    beats = truth()["music"]["beats"]
    with_beats, *_ = make_plan(seed=3)
    import hook_editor.stages.plan_shots as ps
    t = truth()
    # same plan without music for comparison
    from tests.helpers import fixture_config
    from hook_editor.stages.tighten import tighten
    from hook_editor.stages.emphasis import pick_emphasis
    cfg = fixture_config()
    words = [{"word": w["word"], "start": w["start"], "end": w["end"], "confidence": 1.0} for w in t["words"]]
    edl, tight, _ = tighten({"words": words}, t["duration_s"], cfg)
    without = ps.plan_shots(tight, edl, pick_emphasis(tight, cfg, 20), [], [], [], cfg, 3)
    assert on_beat_share(with_beats, beats) > on_beat_share(without, beats) + 0.2


def _tl(first_frame, emph_frame):
    caps = [{"text": "a", "startFrame": first_frame, "endFrame": first_frame + 5, "emphasis": False},
            {"text": "B", "startFrame": emph_frame, "endFrame": emph_frame + 5, "emphasis": True}]
    return {"fps": 30, "captions": caps}


def test_hook_check():
    assert hook_check(_tl(3, 20)) == []
    late = hook_check(_tl(30, 40))
    assert len(late) == 1 and "first word starts at 1.00 s" in late[0]
    no_pop = hook_check(_tl(3, 120))
    assert len(no_pop) == 1 and "no emphasis word in the first 3 s" in no_pop[0]
