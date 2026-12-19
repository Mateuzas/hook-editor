"""Stage 7 - plan_shots: the edit itself. Everything here is in tightened-timeline frames.

1. Cut points: every EDL join is a forced cut (it's a jump cut anyway - punch-ins hide it);
   between joins, cut every target_shot_s +- jitter, snapped to the nearest word start and
   to a music beat when one is within beat_snap_ms.
2. Sources: main footage at the matching source frame (lip sync), or a b-roll clip when a
   spoken word matches its filename keywords. Product clips may hold up to product_hold_s.
3. Consecutive main shots cycle through punch_in_levels.
4. Whip transitions every transition_every (+-2) cuts.
5. Timeline interstitial at years (1900-2099) / timeline_triggers, max 2.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..config import Config
from ..edl import EDL
from ..media import VIDEO_EXTS
from ..text import bare, lemma

MIN_SHOT_S = 0.4
BROLL_HOOK_GUARD_S = 1.0          # keep the speaker on screen for the opening second
INTERSTITIAL_S = 2.0
INTERSTITIAL_MIN_S = 1.5
YEAR = re.compile(r"^(19|20)\d\d$")
STOP = {"the", "and", "for", "with", "mp4", "mov", "clip", "broll", "b", "roll", "final", "edit", "v1", "v2"}
MAX_TRANSITION_FRAMES = 8


@dataclass
class Broll:
    name: str
    path: Path
    keywords: set[str]
    frames: int
    is_product: bool
    used: bool = field(default=False)


SENTENCE_GAP_S = 0.5     # a pause this long also counts as a sentence break


def broll_index(folder: Path, fps: int, frames_of) -> list[Broll]:
    out = []
    if not folder.is_dir():
        return out
    for p in sorted(folder.iterdir()):
        if p.suffix.lower() not in VIDEO_EXTS or p.name.startswith("."):
            continue
        tokens = {lemma(t) for t in re.split(r"[_\-\s.]+", p.stem) if t}
        kws = {t for t in tokens if len(t) >= 3 and t not in STOP}
        out.append(Broll(p.stem, p, kws, frames_of(p), "product" in tokens))
    return out


def _cut_points(words: list[dict], edl: EDL, beats: list[float], cfg: Config, rng) -> list[int]:
    fps = cfg.output.fps
    total = edl.total_frames
    pc = cfg.pacing
    min_len = round(MIN_SHOT_S * fps)
    max_len = round(pc.max_shot_s * fps)
    starts = sorted({round(w["start"] * fps) for w in words})
    sentence = sorted({round(w["start"] * fps) for k, w in enumerate(words) if k and (
        words[k - 1]["word"].rstrip().endswith((".", "?", "!")) or w["start"] - words[k - 1]["end"] >= SENTENCE_GAP_S)})
    beat_frames = [round(b * fps) for b in beats]
    snap = round(pc.beat_snap_ms / 1000 * fps)
    forced = [j for j in edl.joins if 0 < j < total]

    cuts = [0]
    pos = 0
    while True:
        target = round(max(MIN_SHOT_S, rng.uniform(pc.target_shot_s - pc.jitter_s,
                                                    pc.target_shot_s + pc.jitter_s)) * fps)
        nxt_forced = next((f for f in forced if f > pos), total)
        if nxt_forced - pos <= target + min_len // 2:
            cut = nxt_forced
        else:
            want = pos + target
            lo, hi = pos + min_len, min(pos + max_len, nxt_forced - min_len)
            options = [s for s in starts if lo <= s <= hi]
            if pc.prefer_sentence_cuts:
                # between sentences, not too early: from half the target length on
                calm = [s for s in sentence if max(lo, pos + target // 2) <= s <= hi]
                options = calm or options
            cut = min(options, key=lambda s: (abs(s - want), s)) if options else min(want, nxt_forced)
            near = [b for b in beat_frames if abs(b - cut) <= snap and pos + min_len <= b <= nxt_forced - min_len]
            if near:
                cut = min(near, key=lambda b: abs(b - cut))
        if total - cut < min_len:
            cut = total
        if cut >= total:
            break
        cuts.append(cut)
        pos = cut
    cuts.append(total)
    return cuts


def _main_shot(a: int, b: int, edl: EDL) -> dict:
    return {"start": a, "end": b, "media": "main", "source_start": edl.dst_to_src_frame(a), "kind": "main"}


def _split_main(a: int, b: int, edl: EDL) -> list[dict]:
    """Main-footage shots covering [a, b), split at EDL joins so none spans a jump cut."""
    bounds = [a] + [j for j in edl.joins if a < j < b] + [b]
    return [_main_shot(x, y, edl) for x, y in zip(bounds, bounds[1:])]


def _place_broll(shots: list[dict], words: list[dict], brolls: list[Broll], edl: EDL, cfg: Config) -> None:
    fps = cfg.output.fps
    guard = round(BROLL_HOOK_GUARD_S * fps)
    hold = round(cfg.pacing.product_hold_s * fps)
    for w in words:
        lw = lemma(w["word"])
        f = round(w["start"] * fps)
        if f < guard:
            continue
        for br in brolls:
            if br.used or lw not in br.keywords:
                continue
            k = next((i for i, s in enumerate(shots) if s["start"] <= f < s["end"]), None)
            if k is None or shots[k]["kind"] != "main" or k == 0:
                continue
            a = shots[k]["start"]
            b = shots[k]["end"]
            if br.is_product:  # hold: absorb following main shots up to product_hold_s
                while k + 1 < len(shots) and shots[k + 1]["kind"] == "main" and shots[k + 1]["end"] - a <= hold:
                    b = shots.pop(k + 1)["end"]
            b = min(b, a + br.frames)
            replacement = [{"start": a, "end": b, "media": br.name, "source_start": 0,
                            "kind": "product" if br.is_product else "broll"}]
            if b < shots[k]["end"]:
                replacement += _split_main(b, shots[k]["end"], edl)
            shots[k:k + 1] = replacement
            br.used = True
            break


def _interstitials(words: list[dict], cfg: Config, stills: list[dict], total: int) -> list[dict]:
    fps = cfg.output.fps
    triggers = [[lemma(t) for t in p.split()] for p in cfg.timeline_triggers]
    lw = [lemma(w["word"]) for w in words]
    years_seen: list[int] = []
    out: list[dict] = []
    for i, w in enumerate(words):
        b = bare(w["word"])
        year = int(b) if YEAR.match(b) else None
        is_trigger = any(lw[i:i + len(t)] == t for t in triggers if t)
        if is_trigger and year is None:  # use a year spoken shortly after the phrase
            year = next((int(bare(x["word"])) for x in words[i:i + 8] if YEAR.match(bare(x["word"]))), None)
        if year is None:
            continue
        start = round(w["start"] * fps)
        prev_year = years_seen[-1] if years_seen else None
        if YEAR.match(b):
            years_seen.append(year)
        if len(out) >= 2 or (out and start < out[-1]["start"] + out[-1]["duration"] + fps):
            continue
        dur = min(round(INTERSTITIAL_S * fps), total - start)
        if dur < round(INTERSTITIAL_MIN_S * fps):
            continue
        from_year = prev_year if prev_year and prev_year != year else year - 10
        out.append({"start": start, "duration": dur, "from_year": from_year, "to_year": year, "word": i})
    # cards: sharpest stills, distinct scenes first, different subsets per interstitial
    ranked = sorted(stills, key=lambda s: -s["sharpness"])
    distinct, seen = [], set()
    for s in ranked:
        if s["scene"] not in seen:
            distinct.append(s)
            seen.add(s["scene"])
    pool = distinct + [s for s in ranked if s not in distinct]
    for n, it in enumerate(out):
        k = min(6, len(pool))
        rot = (n * 3) % max(1, len(pool))
        cards = (pool[rot:] + pool[:rot])[:k]
        it["cards"] = [c["path"] for c in cards]
    return [it for it in out if len(it["cards"]) >= 3]


def _transitions(cuts: list[int], interstitials: list[dict], cfg: Config, rng) -> list[dict]:
    blocked = [(it["start"] - 10, it["start"] + it["duration"] + 10) for it in interstitials]
    every = cfg.pacing.transition_every
    if every == 0:
        return []
    out = []
    countdown = every + int(rng.integers(-2, 3))
    for c in cuts[1:-1]:
        countdown -= 1
        if countdown > 0:
            continue
        if any(a <= c <= b for a, b in blocked):
            continue
        out.append({"at": c, "duration": int(rng.integers(6, MAX_TRANSITION_FRAMES + 1)),
                    "direction": str(rng.choice(["left", "right", "up", "down"]))})
        countdown = max(1, every + int(rng.integers(-2, 3)))
    return out


def plan_shots(words: list[dict], edl: EDL, emphasis: dict, beats: list[float], brolls: list[Broll],
               stills: list[dict], cfg: Config, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    fps = cfg.output.fps
    total = edl.total_frames
    cuts = _cut_points(words, edl, beats, cfg, rng)
    shots: list[dict] = []
    for a, b in zip(cuts, cuts[1:]):
        shots.extend(_split_main(a, b, edl))
    _place_broll(shots, words, brolls, edl, cfg)

    levels = cfg.pacing.punch_in_levels
    n_main = 0
    for i, s in enumerate(shots):
        s["id"] = f"s{i + 1:03d}"
        if s["kind"] == "main":
            s["zoom"] = levels[n_main % len(levels)]
            n_main += 1
        else:
            s["zoom"] = 1.0
        s["ken_burns"] = cfg.pacing.ken_burns

    interstitials = _interstitials(words, cfg, stills, total) if cfg.timeline_card else []
    transitions = _transitions([s["start"] for s in shots] + [total], interstitials, cfg, rng)
    lengths = [(s["end"] - s["start"]) / fps for s in shots]
    return {
        "fps": fps,
        "total_frames": total,
        "seed": seed,
        "shots": shots,
        "interstitials": interstitials,
        "transitions": transitions,
        "stats": {
            "shots": len(shots),
            "avg_shot_s": round(float(np.mean(lengths)), 3),
            "avg_main_shot_s": round(float(np.mean([l for l, s in zip(lengths, shots) if s["kind"] == "main"] or [0])), 3),
            "max_shot_s": round(max(lengths), 3),
            "broll_used": [b.name for b in brolls if b.used],
        },
    }
