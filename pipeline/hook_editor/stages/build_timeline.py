"""Stage 10 - build_timeline: assemble the validated timeline.json the renderer draws."""

from __future__ import annotations

from ..config import Config
from ..schema import validate_timeline
from ..text import bare

CAPTION_BRIDGE_S = 0.4    # gaps shorter than this keep the previous word on screen
CAPTION_HOLD_S = 0.15     # otherwise hold a word this long after it's spoken
EMPHASIS_HOLD_S = 0.25    # emphasis words hold a bit longer (into the gap)
COUNTER_FRACTION = 0.7    # the year counter animates over this share of the interstitial
WHOOSH_LEAD = 3           # frames before the cut
WHOOSH_DB, TICK_DB = -8.0, -14.0
MAX_TICKS = 12


def caption_text(word: str) -> str:
    w = bare(word)
    return w + ("?" if word.rstrip().endswith("?") else "!" if word.rstrip().endswith("!") else "")


def build_captions(words: list[dict], emphasis_idx: set[int], fps: int, content_end: int) -> list[dict]:
    caps: list[dict] = []
    prev_end = 0
    for i, w in enumerate(words):
        text = caption_text(w["word"])
        if not text:
            continue
        s = max(round(w["start"] * fps), prev_end)
        word_end = round(w["end"] * fps)
        nxt = round(words[i + 1]["start"] * fps) if i + 1 < len(words) else content_end
        hold = EMPHASIS_HOLD_S if i in emphasis_idx else CAPTION_HOLD_S
        e = nxt if nxt - word_end <= round(CAPTION_BRIDGE_S * fps) else word_end + round(hold * fps)
        e = min(max(e, s + 1), content_end, max(nxt, s + 1))
        if s >= content_end:
            break
        cap = {"text": text, "startFrame": s, "endFrame": e, "emphasis": i in emphasis_idx}
        if "confidence" in w:
            cap["confidence"] = max(0.0, min(1.0, float(w["confidence"])))
        caps.append(cap)
        prev_end = e
    return caps


def build_timeline(plan: dict, words: list[dict], emphasis: dict, media: dict, cfg: Config,
                   music: str | None, sfx: dict[str, str], focus: dict[str, dict] | None = None,
                   size: tuple[int, int] = (1080, 1920)) -> dict:
    fps = cfg.output.fps
    w, h = size
    content = plan["total_frames"]
    ec = cfg.end_card
    end_frames = round(ec.duration_s * fps) if ec.enabled else 0
    total = content + end_frames

    shots = [{
        "id": s["id"], "startFrame": s["start"], "durationFrames": s["end"] - s["start"],
        "mediaId": s["media"], "sourceStartFrame": s["source_start"], "kind": s["kind"],
        "zoom": s["zoom"], "kenBurns": s["ken_burns"],
        "focus": (focus or {}).get(s["id"], {"x": 0.5, "y": 0.4 if s["kind"] == "main" else 0.5}),
    } for s in plan["shots"]]

    interstitials = [{
        "type": "timeline", "startFrame": it["start"], "durationFrames": it["duration"],
        "fromYear": it["from_year"], "toYear": it["to_year"], "cards": it["cards"],
    } for it in plan["interstitials"]]

    transitions = [{"type": "whip", "atFrame": t["at"], "durationFrames": t["duration"],
                    "direction": t["direction"]} for t in plan["transitions"]]

    sfx_events = []
    if cfg.audio.sfx and "whoosh" in sfx:
        for t in transitions:
            sfx_events.append({"kind": "whoosh", "path": sfx["whoosh"],
                               "atFrame": max(0, t["atFrame"] - WHOOSH_LEAD), "gainDb": WHOOSH_DB})
    if cfg.audio.sfx and "tick" in sfx:
        for it in interstitials:
            steps = min(MAX_TICKS, abs(it["toYear"] - it["fromYear"]))
            span = it["durationFrames"] * COUNTER_FRACTION
            for k in range(1, steps + 1):
                sfx_events.append({"kind": "tick", "path": sfx["tick"],
                                   "atFrame": it["startFrame"] + round(span * k / steps), "gainDb": TICK_DB})
    sfx_events.sort(key=lambda e: e["atFrame"])

    tl = {
        "version": 1, "fps": fps, "width": w, "height": h, "durationFrames": total, "seed": plan["seed"],
        "media": media,
        "shots": shots,
        "captions": build_captions(words, set(emphasis["word_indices"]), fps, content),
        "interstitials": interstitials,
        "transitions": transitions,
        "audio": {
            "voice": {"path": "voice_tight.wav"},
            "music": None if music is None else {
                "path": music, "gainDb": cfg.audio.music_db, "duckDb": cfg.audio.duck_db,
                "fadeOutFrames": max(end_frames, round(0.5 * fps)),
            },
            "sfx": sfx_events,
        },
        "endCard": None if not ec.enabled else {
            "startFrame": content, "durationFrames": end_frames, "background": ec.background,
            "logo": "media/brand/logo.png" if ec.logo else None, "tagline": ec.tagline,
        },
        "style": {
            "vignette": cfg.grade.vignette,
            "captions": {
                "font": "media/brand/caption.ttf", "emphasisFont": "media/brand/caption_emphasis.ttf",
                "sizePx": cfg.captions.size_px, "emphasisScale": cfg.captions.emphasis_scale,
                "positionY": cfg.captions.position_y, "color": cfg.captions.color.upper(),
                "shadow": cfg.captions.shadow,
            },
        },
    }
    validate_timeline(tl)
    return tl
