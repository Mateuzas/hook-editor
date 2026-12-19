"""Shot planning on the fixture's ground-truth transcript (fast: no transcription needed)."""

import numpy as np
import pytest

from hook_editor.media import duration_frames
from hook_editor.stages.emphasis import pick_emphasis
from hook_editor.stages.plan_shots import broll_index, plan_shots
from hook_editor.stages.tighten import tighten
from tests.helpers import FX, fixture_config, needs_ffmpeg, needs_fixture, truth

pytestmark = [needs_fixture, needs_ffmpeg]
FAKE_STILLS = [{"path": f"stills/still_{i:02d}.jpg", "scene": i, "frame": i * 100, "sharpness": 100.0 + i}
               for i in range(6)]


def make_plan(seed=42, **overrides):
    t = truth()
    cfg = fixture_config()
    for k, v in overrides.items():
        setattr(cfg.pacing, k, v)
    words = [{"word": w["word"], "start": w["start"], "end": w["end"], "confidence": 1.0} for w in t["words"]]
    edl, tight, _ = tighten({"words": words}, t["duration_s"], cfg)
    emph = pick_emphasis(tight, cfg, edl.total_frames / 30)
    brolls = broll_index(FX / "broll", 30, lambda p: duration_frames(p, 30))
    plan = plan_shots(tight, edl, emph, t["music"]["beats"], brolls, FAKE_STILLS, cfg, seed)
    return plan, edl, tight, cfg


@pytest.fixture(scope="module")
def planned():
    return make_plan()


def test_shots_tile_the_timeline(planned):
    plan, edl, _, _ = planned
    shots = plan["shots"]
    assert shots[0]["start"] == 0 and shots[-1]["end"] == edl.total_frames
    assert all(a["end"] == b["start"] for a, b in zip(shots, shots[1:]))


def test_average_shot_length_on_target(planned):
    plan, _, _, cfg = planned
    assert abs(plan["stats"]["avg_shot_s"] - cfg.pacing.target_shot_s) <= 0.2


def test_shot_length_limits(planned):
    plan, _, _, cfg = planned
    for s in plan["shots"]:
        length = (s["end"] - s["start"]) / 30
        limit = cfg.pacing.product_hold_s if s["kind"] == "product" else cfg.pacing.max_shot_s
        assert length <= limit + 1e-9, s


def test_main_shots_are_lip_synced_and_never_span_a_jump_cut(planned):
    plan, edl, _, _ = planned
    for s in plan["shots"]:
        if s["kind"] != "main":
            continue
        seg = edl.segment_at_dst(s["start"])
        assert s["end"] <= seg.dst_end, f"{s['id']} spans a jump cut"
        assert s["source_start"] == seg.src_start + (s["start"] - seg.dst_start)


def test_every_jump_cut_is_a_shot_boundary(planned):
    plan, edl, _, _ = planned
    starts = {s["start"] for s in plan["shots"]}
    covered_by_broll = [(s["start"], s["end"]) for s in plan["shots"] if s["kind"] != "main"]
    for j in edl.joins:
        assert j in starts or any(a < j < b for a, b in covered_by_broll)


def test_punch_in_alternates(planned):
    plan, _, _, cfg = planned
    mains = [s for s in plan["shots"] if s["kind"] == "main"]
    assert all(a["zoom"] != b["zoom"] for a, b in zip(mains, mains[1:]))
    assert {s["zoom"] for s in mains} == set(cfg.pacing.punch_in_levels)


def test_broll_matches_spoken_keywords(planned):
    plan, _, tight, _ = planned
    used = {s["media"]: s for s in plan["shots"] if s["kind"] != "main"}
    assert set(used) == {"product-closeup_socks_grip", "office_team_desk", "san-francisco_street_city"}
    assert used["product-closeup_socks_grip"]["kind"] == "product"
    sock_word = next(w for w in tight if w["word"].lower().startswith("socks"))
    s = used["product-closeup_socks_grip"]
    assert s["start"] <= round(sock_word["start"] * 30) < s["end"]


def test_interstitials_at_years(planned):
    plan, _, tight, _ = planned
    its = plan["interstitials"]
    assert [(i["from_year"], i["to_year"]) for i in its] == [(2009, 2019), (2019, 2023)]
    w2019 = next(w for w in tight if w["word"].startswith("2019"))
    assert its[0]["start"] == round(w2019["start"] * 30)
    assert all(3 <= len(i["cards"]) <= 6 for i in its)


def test_transitions_spacing(planned):
    plan, _, _, cfg = planned
    starts = [s["start"] for s in plan["shots"]]
    idx = [starts.index(t["at"]) for t in plan["transitions"]]
    assert plan["transitions"], "expected at least one whip"
    assert all(b - a >= cfg.pacing.transition_every - 2 for a, b in zip(idx, idx[1:]))


def test_deterministic_per_seed():
    a, *_ = make_plan(seed=7)
    b, *_ = make_plan(seed=7)
    c, *_ = make_plan(seed=8)
    assert a == b
    assert a["shots"] != c["shots"]
