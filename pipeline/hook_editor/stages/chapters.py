"""Chapters for long tutorials, from the speaker's own signposts ("First...", "Next...", "Step two...").

A chapter starts at a sentence that opens with a step word (first / next / step / second / finally ...),
at least MIN_GAP_S after the previous chapter (the first one only needs 10 s after the intro). The title is the sentence's first words without the signpost: "Next, slide your foot in slowly."
-> "Slide your foot in slowly". YouTube's rules: the first chapter at 0:00, at least 3 chapters, each >= 10 s.
Fewer than 3 found -> no chapters (a wrong chapter list is worse than none).

Output: <name>_chapters.txt to paste into the video description, and chapter metadata inside the MP4.
"""

from __future__ import annotations

import re
from pathlib import Path

from ..text import norm

MIN_GAP_S = 12.0         # steps are often only 15-30 s apart; only real step words count, so this is safe
MIN_FIRST_S = 10.0       # the first real chapter may follow the 0:00 intro this soon (YouTube's minimum)
MIN_LAST_S = 15.0        # no chapter this close to the end
TITLE_WORDS = 7
TRAILING_STOP = {"the", "a", "an", "to", "of", "and", "or", "your", "my", "our", "is", "are", "all", "about",
                 "in", "on", "with", "for", "at", "into", "it", "this", "that", "so", "but", "you", "we"}
# real step markers only: "now" / "then" are everyday filler ("now this part is important")
SIGNPOSTS = {"first", "firstly", "next", "step", "finally", "lastly", "second", "secondly", "third", "thirdly"}
SKIP_AFTER = {"step": 2}  # "Step two, ..." -> keep "Step two" in the title instead of stripping it
FILLER_LEAD = {"okay", "ok", "so", "and", "alright", "right", "well"}


def _sentence_starts(words: list[dict]) -> list[int]:
    return [i for i, w in enumerate(words) if i == 0 or words[i - 1]["word"].rstrip().endswith((".", "?", "!"))
            or w["start"] - words[i - 1]["end"] >= 0.5]


def _title(words: list[dict], i: int, end: int) -> str:
    toks = [w["word"].strip() for w in words[i:end]]
    while toks and norm(toks[0]) in FILLER_LEAD:
        toks = toks[1:]
    if toks and norm(toks[0]) in SIGNPOSTS and norm(toks[0]) not in SKIP_AFTER:
        toks = toks[1:]
    title = " ".join(toks[:TITLE_WORDS]).strip(" ,;:-—.")
    title = re.split(r"[,;:.?!]", title, maxsplit=1)[0].strip(" -—")   # stop at the first clause break
    parts = title.split()
    while len(parts) > 2 and norm(parts[-1]) in TRAILING_STOP:   # "Step 2 is all about the" -> "Step 2"
        parts.pop()
    title = " ".join(parts)
    return title[:1].upper() + title[1:] if title else ""


def find_chapters(words: list[dict], duration_s: float) -> list[dict]:
    starts = _sentence_starts(words)
    chapters = [{"start": 0.0, "title": "Intro"}]
    for n, i in enumerate(starts):
        lead = [norm(w["word"]) for w in words[i:i + 3]]
        while lead and lead[0] in FILLER_LEAD:
            lead = lead[1:]
        if not lead or lead[0] not in SIGNPOSTS:
            continue
        t = words[i]["start"]
        gap = MIN_FIRST_S if len(chapters) == 1 else MIN_GAP_S
        if t - chapters[-1]["start"] < gap or duration_s - t < MIN_LAST_S:
            continue
        end = starts[n + 1] if n + 1 < len(starts) else len(words)
        title = _title(words, i, end)
        if len(title.split()) >= 2:
            chapters.append({"start": round(max(0.0, t - 0.2), 2), "title": title})
    return chapters if len(chapters) >= 3 else []


def _stamp(s: float) -> str:
    s = int(s)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def chapters_txt(chapters: list[dict]) -> str:
    return "".join(f"{_stamp(c['start'])} {c['title']}\n" for c in chapters)


def ffmetadata(chapters: list[dict], duration_s: float) -> str:
    out = [";FFMETADATA1"]
    for k, c in enumerate(chapters):
        end = chapters[k + 1]["start"] if k + 1 < len(chapters) else duration_s
        title = c["title"].replace("\\", "\\\\").replace("=", "\\=").replace(";", "\\;").replace("#", "\\#")
        out += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={round(c['start'] * 1000)}", f"END={round(end * 1000)}",
                f"title={title}"]
    return "\n".join(out) + "\n"


def write_chapters(chapters: list[dict], duration_s: float, txt: Path, meta: Path) -> None:
    txt.write_text(chapters_txt(chapters))
    meta.write_text(ffmetadata(chapters, duration_s))
