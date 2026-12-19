"""Stage 6 - emphasis: which words pop.

Priority (highest first):
  1. config `emphasis_words`
  2. config `vocabulary` (brand names)
  3. money / percentages / multipliers ("$1M", "90%", "10x")
  4. other numbers, incl. years ("2019", "40")
  5. capitalised proper nouns not at sentence start ("San Francisco" = one unit)
Then capped at `emphasis_max_per_minute` and spread out (`emphasis_min_gap_s` between units).
"""

from __future__ import annotations

import math
import re

from ..config import Config
from ..text import SENTENCE_END, bare, norm

STRONG_NUMBER = re.compile(r"^(\$[\d.,]+[kmb]?|\d[\d.,]*(%|x|k|m|b|bn)|\d[\d.,]*\s*(percent|million|billion))$", re.I)
NUMBER = re.compile(r"^[$€£]?\d[\d.,]*$")
NOT_PROPER = {"I", "I'm", "I've", "I'd", "I'll", "OK", "Okay"}


def _units(words: list[dict], cfg: Config) -> list[dict]:
    want = {norm(w) for w in cfg.emphasis_words}
    vocab = {norm(w) for w in cfg.vocabulary}
    units: list[dict] = []
    i = 0
    while i < len(words):
        w = words[i]
        b = bare(w["word"])
        n = norm(w["word"])
        sentence_start = i == 0 or words[i - 1]["word"].rstrip().endswith(SENTENCE_END)
        if n and n in want:
            units.append({"indices": [i], "priority": 1, "reason": "config"})
        elif n and n in vocab:
            units.append({"indices": [i], "priority": 2, "reason": "brand"})
        elif STRONG_NUMBER.match(b):
            units.append({"indices": [i], "priority": 3, "reason": "money/percent/multiplier"})
        elif NUMBER.match(b):
            units.append({"indices": [i], "priority": 4, "reason": "number"})
        elif b[:1].isupper() and not sentence_start and b not in NOT_PROPER:
            # group consecutive capitalised words: "San Francisco", "Billion Dollar"
            j = i
            while (j + 1 < len(words) and bare(words[j + 1]["word"])[:1].isupper()
                   and not words[j]["word"].rstrip().endswith((",",) + SENTENCE_END)):
                j += 1
            units.append({"indices": list(range(i, j + 1)), "priority": 5, "reason": "proper noun"})
            i = j
        i += 1
    for u in units:
        u["text"] = " ".join(bare(words[k]["word"]) for k in u["indices"])
        u["start"] = words[u["indices"][0]]["start"]
    return units


def pick_emphasis(words: list[dict], cfg: Config, duration_s: float) -> dict:
    candidates = _units(words, cfg)
    cap = math.ceil(cfg.emphasis_max_per_minute * max(duration_s, 1.0) / 60.0)
    chosen: list[dict] = []
    for u in sorted(candidates, key=lambda u: (u["priority"], u["start"])):
        if len(chosen) >= cap:
            break
        if all(abs(u["start"] - c["start"]) >= cfg.emphasis_min_gap_s for c in chosen):
            chosen.append(u)
    chosen.sort(key=lambda u: u["start"])
    return {
        "manual": False,
        "max_units": cap,
        "units": [{k: u[k] for k in ("text", "indices", "reason", "start")} for u in chosen],
        "skipped": [{k: u[k] for k in ("text", "reason", "start")} for u in candidates if u not in chosen],
        "word_indices": sorted(k for u in chosen for k in u["indices"]),
    }


def resolve_units(words: list[dict], units: list[dict]) -> list[int]:
    """Word indices for emphasis units given by text ("Novagrip", "San Francisco").

    Each unit matches the occurrence of its text nearest to its `start` (seconds, optional), so
    hand-edited emphasis.json files stay valid when the transcript changes."""
    keys = [norm(w["word"]) for w in words]
    out: set[int] = set()
    for u in units:
        toks = [norm(t) for t in str(u.get("text", "")).split() if norm(t)]
        if not toks:
            continue
        hits = [i for i in range(len(keys) - len(toks) + 1) if keys[i:i + len(toks)] == toks]
        if not hits:
            continue
        at = float(u.get("start", 0.0))
        i = min(hits, key=lambda k: abs(words[k]["start"] - at))
        out.update(range(i, i + len(toks)))
    return sorted(out)
