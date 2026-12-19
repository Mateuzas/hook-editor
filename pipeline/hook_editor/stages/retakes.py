"""Stage 3b - retakes: when the speaker restarts a line, keep only the last attempt.

  "So first you open the... sorry. So first you open the box."   ->  "So first you open the box."
  "Press and hold the button. Press and hold the button for three seconds."  ->  the second one.

The transcript is split into phrases (sentence ends, or pauses). Phrase A is a retake of a later phrase B
(at most MAX_AHEAD phrases / WINDOW_S seconds later) when
  - B restarts A: the same first 3 words (2 if A is only 2-3 words long), B's start matches A for
    >= 80% of A's words, and B goes on to say more (or repeats A exactly), or
  - B repeats A: >= 85% the same words, A at least 4 words long, B not shorter.
Punctuation is not trusted (Whisper sometimes leaves it out).
Phrases between A and B are dropped too, but only if they are nothing but fillers or "sorry / let me
redo that"-style cues; if real content sits between them, A is kept (it isn't a retake).
Parallel sentences ("You open the box. You open the lid.") are therefore kept.
"""

from __future__ import annotations

from difflib import SequenceMatcher

from ..text import FILLERS, lemma

PAUSE_S = 0.4
WINDOW_S = 20.0
MAX_AHEAD = 4
PREFIX = 3
SENTENCE_MATCH = 0.8
REPEAT_MATCH = 0.85
EXACT_MATCH = 0.95
CUE_WORDS = {"sorry", "again", "redo", "restart", "oops", "wait", "scratch", "cut", "hmm", "okay", "ok",
             "no", "let", "me", "that", "do", "try", "start", "over", "one", "more", "time", "take", "sec",
             "second", "hold", "on", "actually", "i'll", "i", "will", "this", "it"}
CUE_MARKERS = {"sorry", "redo", "restart", "oops", "scratch", "again", "over"}


def _tok(word: str) -> str:
    return lemma(word)


def phrases(words: list[dict]) -> list[list[int]]:
    out: list[list[int]] = []
    cur: list[int] = []
    for i, w in enumerate(words):
        if cur and (words[cur[-1]]["word"].rstrip().endswith((".", "?", "!", "...", "-", "—"))
                    or w["start"] - words[cur[-1]]["end"] >= PAUSE_S):
            out.append(cur)
            cur = []
        cur.append(i)
    if cur:
        out.append(cur)
    return out


def _content(words: list[dict], idx: list[int]) -> list[str]:
    return [t for t in (_tok(words[i]["word"]) for i in idx) if t and t not in FILLERS]


def _is_cue(toks: list[str]) -> bool:
    """Only fillers, or a short 'sorry, let me do that again' aside."""
    return not toks or (len(toks) <= 8 and all(t in CUE_WORDS for t in toks) and any(t in CUE_MARKERS for t in toks))


def _ratio(a: list[str], b: list[str]) -> float:
    return SequenceMatcher(a=a, b=b, autojunk=False).ratio()


def detect_retakes(words: list[dict]) -> list[dict]:
    ph = phrases(words)
    toks = [_content(words, p) for p in ph]
    dropped: set[int] = set()
    found: list[dict] = []
    for j, tj in enumerate(toks):
        if j in dropped or len(tj) < 2:
            continue
        for k in range(j + 1, min(len(ph), j + 1 + MAX_AHEAD)):
            if words[ph[k][0]]["start"] - words[ph[j][-1]]["end"] > WINDOW_S:
                break
            tk = toks[k]
            if not tk:
                continue
            n = min(PREFIX, len(tj))
            # B must say A again (>= 80% of A's words, punctuation isn't trusted) and then say MORE -
            # or repeat it exactly. Same length with a word swapped ("the red button" / "the blue
            # button") is a parallel sentence: missing a retake keeps content, a wrong cut loses it.
            longer_or_same = len(tk) > len(tj) or _ratio(tj, tk) >= EXACT_MATCH
            restart = ((n >= 3 or len(tj) <= 3) and tk[:n] == tj[:n]
                       and _ratio(tj, tk[:len(tj)]) >= SENTENCE_MATCH and longer_or_same)
            repeat = len(tj) >= 4 and _ratio(tj, tk) >= REPEAT_MATCH and longer_or_same
            if restart or repeat:
                between = list(range(j + 1, k))
                if all(_is_cue(toks[m]) for m in between):
                    for m in [j, *between]:
                        dropped.add(m)
                    idx = [i for m in [j, *between] for i in ph[m]]
                    found.append({
                        "start": words[idx[0]]["start"], "end": words[idx[-1]]["end"],
                        "text": " ".join(words[i]["word"].strip() for i in idx),
                        "kept": " ".join(words[i]["word"].strip() for i in ph[k])[:80],
                        "reason": "repeat" if repeat and not restart else "restart",
                    })
                break   # only the nearest matching later phrase counts
    return found


def retake_indices(words: list[dict], retakes: list[dict]) -> set[int]:
    """Words whose start lies inside a (possibly hand-edited) retake range."""
    return {i for i, w in enumerate(words)
            for r in retakes if r["start"] - 1e-3 <= w["start"] <= r["end"] + 1e-3}
