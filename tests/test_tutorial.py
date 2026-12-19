"""Tutorial mode: subtitles, calm sentence-aligned cuts, no hook effects, routing by folder."""

import threading
import time
from pathlib import Path

import pytest

from hook_editor.config import config_for, load_config
from hook_editor.stages.build_timeline import subtitle_cues, to_srt, wrap_lines
from hook_editor.watch import Watcher
from tests.helpers import FX, ROOT, needs_fixture, truth, tutorial_config


def _words(text: str, gap: float = 0.05, dur: float = 0.3):
    out, t = [], 0.0
    for w in text.split():
        out.append({"word": w, "start": round(t, 3), "end": round(t + dur, 3), "confidence": 0.9})
        t += dur + gap
    return out


def test_preset_loads_and_is_calm():
    cfg = load_config(ROOT / "config.tutorial.yaml")
    assert cfg.mode == "tutorial" and cfg.captions.style == "subtitles"
    assert cfg.output.formats == ["16:9"] and not cfg.timeline_card and cfg.pacing.transition_every == 0
    assert not cfg.audio.music and not cfg.audio.sfx and cfg.emphasis_max_per_minute == 0


def test_folder_picks_the_preset(tmp_path: Path):
    assert config_for(Path("input/tutorials/setup.mp4")).mode == "tutorial"
    assert config_for(Path("input/take.mp4")).mode == "hook"
    explicit = tmp_path / "c.yaml"
    explicit.write_text("seed: 1\n")
    assert config_for(Path("input/tutorials/x.mp4"), explicit).mode == "hook", "--config wins"


def test_rerender_of_a_tutorial_job_uses_the_preset():
    from hook_editor.config import config_for_job
    assert config_for_job("setup-1a2b3c4d-tutorial").mode == "tutorial"
    assert config_for_job("take-1a2b3c4d").mode == "hook"


def test_wrap_lines_balances_two_lines():
    text = "Now press and hold the button until the light turns blue"
    out = wrap_lines(text, 42, 2)
    a, b = out.split("\n")
    assert len(a) <= 42 and len(b) <= 42 and abs(len(a) - len(b)) <= 10
    assert wrap_lines("Short line.", 42, 2) == "Short line."


def test_cues_follow_sentences_and_limits():
    words = _words("First, open the box. Take out the sock and turn it inside out so the grip faces you. "
                   "Then slide your foot in slowly and pull the heel up until it sits snugly on your heel.")
    cues = subtitle_cues(words, 42, 2, 30, 10_000)
    texts = [c["text"].replace("\n", " ") for c in cues]
    assert texts[0] == "First, open the box."                          # sentence end closes a cue
    assert all(len(line) <= 42 for c in cues for line in c["text"].split("\n"))
    assert all(c["text"].count("\n") <= 1 for c in cues)
    assert " ".join(texts).split() == [w["word"] for w in words]        # nothing lost or duplicated
    for a, b in zip(cues, cues[1:]):
        assert a["endFrame"] <= b["startFrame"]
    assert all((c["endFrame"] - c["startFrame"]) / 30 <= 6.5 for c in cues)
    assert all(not c["emphasis"] and c["confidence"] == 0.9 for c in cues)


def test_pause_splits_and_short_gap_bridges():
    w = _words("Hello there friend") + [{"word": "Next", "start": 3.0, "end": 3.3}]
    cues = subtitle_cues(w, 42, 2, 30, 200)
    assert [c["text"] for c in cues] == ["Hello there friend", "Next"]
    assert cues[0]["endFrame"] < cues[1]["startFrame"], "a long pause leaves the screen clean"


def test_srt_format():
    srt = to_srt([{"text": "Hi there.", "startFrame": 0, "endFrame": 45, "emphasis": False},
                  {"text": "Line one\nline two", "startFrame": 3600 * 30 + 15, "endFrame": 3600 * 30 + 60,
                   "emphasis": False}], 30)
    assert srt == ("1\n00:00:00,000 --> 00:00:01,500\nHi there.\n\n"
                   "2\n01:00:00,500 --> 01:00:02,000\nLine one\nline two\n")


@needs_fixture
def test_tutorial_plan_is_calm_and_cuts_between_sentences():
    from hook_editor.stages.emphasis import pick_emphasis
    from hook_editor.stages.plan_shots import plan_shots
    from hook_editor.stages.tighten import tighten

    t = truth()
    cfg = tutorial_config()
    words = [{"word": w["word"], "start": w["start"], "end": w["end"], "confidence": 1.0} for w in t["words"]]
    edl, tight, _ = tighten({"words": words}, t["duration_s"], cfg)
    emph = pick_emphasis(tight, cfg, edl.total_frames / 30)
    plan = plan_shots(tight, edl, emph, [], [], [], cfg, 42)
    assert emph["units"] == []
    assert plan["transitions"] == [] and plan["interstitials"] == []
    assert plan["stats"]["avg_shot_s"] > 2.5, plan["stats"]
    # every planned (non-jump) cut lands on a sentence start
    starts = {round(w["start"] * 30): k for k, w in enumerate(tight)}
    joins = set(edl.joins)
    for s in plan["shots"][1:]:
        if s["start"] in joins or s["start"] not in starts:
            continue
        k = starts[s["start"]]
        prev = tight[k - 1]
        assert prev["word"].rstrip().endswith((".", "?", "!")) or tight[k]["start"] - prev["end"] >= 0.5, s
    assert {s["zoom"] for s in plan["shots"]} <= {1.0, 1.1}


def test_watcher_routes_tutorials_folder(tmp_path: Path):
    inbox = tmp_path / "input"
    tut = inbox / "tutorials"
    tut.mkdir(parents=True)
    seen: list[tuple[str, str]] = []
    w = Watcher(inbox, lambda p: seen.append(("hook", p.name)), poll=0.2, stable_interval=0.1, stable_checks=2,
                routes={tut: lambda p: seen.append(("tutorial", p.name))})
    done = lambda: (tut / "done" / "lesson.mp4").exists() and (inbox / "done" / "hook.mp4").exists()
    deadline = time.monotonic() + 15
    th = threading.Thread(target=w.run, kwargs={"stop": lambda: done() or time.monotonic() > deadline})
    th.start()
    time.sleep(0.4)
    (tut / "lesson.mp4").write_bytes(b"v")
    (inbox / "hook.mp4").write_bytes(b"v")
    th.join()
    assert sorted(seen) == [("hook", "hook.mp4"), ("tutorial", "lesson.mp4")]


def test_identity_lut_is_skipped(tmp_path: Path):
    from hook_editor.stages.grade import grade_chain, is_identity_lut

    assert is_identity_lut(ROOT / "assets" / "luts" / "film.cube")
    warm = tmp_path / "warm.cube"
    n = 2
    rows = [f"{min(1, r + 0.1):.4f} {g:.4f} {b:.4f}" for b in (0, 1) for g in (0, 1) for r in (0, 1)]
    warm.write_text(f"LUT_3D_SIZE {n}\n" + "\n".join(rows) + "\n")
    assert not is_identity_lut(warm)
    cfg = load_config(ROOT / "config.tutorial.yaml")
    assert grade_chain(cfg) == "eq=contrast=1.03:saturation=1.0"
    cfg.grade.contrast = 1.0
    assert grade_chain(cfg) == ""


def test_crop_rect_matches_renderer_maths():
    from hook_editor.stages.fast_render import crop_rect

    # same footage size as output, no zoom: the whole frame
    assert crop_rect(1920, 1080, 1920, 1080, {"x": 0.5, "y": 0.4}, 1.0) == (1920, 1080, 0, 0)
    # 10% punch-in towards a face at x=0.3: window 1746x982 around the face, inside the frame
    cw, ch, x, y = crop_rect(1920, 1080, 1920, 1080, {"x": 0.3, "y": 0.4}, 1.1)
    assert (cw, ch) == (1746, 982)
    assert x == round(0.3 * 1920 * (1 - 1 / 1.1)) and y == round(0.4 * 1080 * (1 - 1 / 1.1))
    # 16:9 -> 9:16 centred: a 608-wide column in the middle (same as cropGeometry's posX 0.5)
    cw, ch, x, y = crop_rect(1920, 1080, 1080, 1920, {"x": 0.5, "y": 0.4}, 1.0)
    assert (cw, ch, y) == (608, 1080, 0) and abs(x - (1920 - 608) / 2) <= 1


def test_ass_subtitles():
    from hook_editor.stages.fast_render import ass_subtitles, eligible

    tl = {"width": 1920, "height": 1080, "fps": 30, "transitions": [], "interstitials": [], "shots": [],
          "style": {"vignette": False, "captions": {"sizePx": 46, "color": "#FFFFFF", "shadow": True,
                                                     "positionY": 0.92, "background": True, "mode": "subtitles"}},
          "captions": [{"text": "Hold {this}\nbutton", "startFrame": 2, "endFrame": 45, "emphasis": False}]}
    ass = ass_subtitles(tl)
    assert "Dialogue: 0,0:00:00.06,0:00:01.50,Sub,,0,0,0,,{\\fad(100,0)}Hold \\{this\\}\\Nbutton" in ass
    assert ",4,16,0,2," in ass   # box style, padding, bottom-centre
    assert eligible(tl)
    tl["style"]["captions"]["mode"] = "words"
    assert not eligible(tl)
