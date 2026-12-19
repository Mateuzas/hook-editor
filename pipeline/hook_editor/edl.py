"""Edit decision list: which source frames survive tightening, and time mapping both ways.

All boundaries are whole frames so audio and picture are cut at exactly the same instants.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Segment:
    src_start: int   # first source frame kept (inclusive)
    src_end: int     # end source frame (exclusive)
    dst_start: int   # where it lands in the tightened timeline

    @property
    def length(self) -> int:
        return self.src_end - self.src_start

    @property
    def dst_end(self) -> int:
        return self.dst_start + self.length


@dataclass
class EDL:
    fps: int
    segments: list[Segment]

    @property
    def total_frames(self) -> int:
        return self.segments[-1].dst_end if self.segments else 0

    @property
    def joins(self) -> list[int]:
        """Destination frames where two non-contiguous source ranges meet (jump cuts)."""
        return [s.dst_start for s in self.segments[1:]]

    def to_json(self) -> dict:
        return {"fps": self.fps, "total_frames": self.total_frames,
                "segments": [asdict(s) for s in self.segments]}

    @classmethod
    def from_json(cls, d: dict) -> "EDL":
        return cls(d["fps"], [Segment(**s) for s in d["segments"]])

    # -- mapping ---------------------------------------------------------------------------

    def src_to_dst(self, t: float, side: str = "start") -> float:
        """Map a source time (s) to tightened time (s).

        Times inside a removed region snap to the next kept frame (side="start") or the end of
        the previous kept segment (side="end"), so a word clipped by a cut stays inside the edit.
        """
        f = t * self.fps
        starts = [s.src_start for s in self.segments]
        i = bisect_right(starts, f) - 1
        if i >= 0 and f < self.segments[i].src_end:
            s = self.segments[i]
            return (s.dst_start + f - s.src_start) / self.fps
        if side == "start":
            nxt = self.segments[i + 1] if i + 1 < len(self.segments) else None
            return (nxt.dst_start if nxt else self.total_frames) / self.fps
        prev = self.segments[i] if i >= 0 else None
        return (prev.dst_end if prev else 0) / self.fps

    def dst_to_src_frame(self, dst_frame: int) -> int:
        starts = [s.dst_start for s in self.segments]
        i = max(0, bisect_right(starts, dst_frame) - 1)
        s = self.segments[i]
        return s.src_start + (dst_frame - s.dst_start)

    def segment_at_dst(self, dst_frame: int) -> Segment:
        starts = [s.dst_start for s in self.segments]
        return self.segments[max(0, bisect_right(starts, dst_frame) - 1)]


def keep_ranges(words: list[dict], duration: float, max_gap: float, pad: float,
                drop: set[int] | None = None) -> list[tuple[float, float]]:
    """Source time ranges to keep: speech, with pauses longer than `max_gap` cut out.

    `drop` = indices of words to remove (fillers). Each kept range is padded by `pad` on both
    sides (never into a dropped word).
    """
    drop = drop or set()
    ranges: list[tuple[float, float]] = []
    cur: list[float] | None = None
    prev_kept = None
    barrier = 0.0  # end of the last dropped word: ranges must not reach back into it
    for i, w in enumerate(words):
        if i in drop:
            if cur is not None:
                cur[1] = min(cur[1] + pad, w["start"])
                ranges.append((cur[0], cur[1]))
                cur = None
            barrier = w["end"]
            continue
        if cur is not None and prev_kept is not None and w["start"] - prev_kept["end"] <= max_gap:
            cur[1] = w["end"]
        else:
            if cur is not None:
                ranges.append((cur[0], min(cur[1] + pad, w["start"] - pad)))
            cur = [max(barrier, w["start"] - pad, 0.0), w["end"]]
        prev_kept = w
    if cur is not None:
        ranges.append((cur[0], min(cur[1] + pad, duration)))
    return ranges


def build_edl(ranges: list[tuple[float, float]], fps: int) -> EDL:
    """Quantise keep-ranges to frames (outward), merge any that touch, lay them end to end."""
    frames: list[list[int]] = []
    for a, b in ranges:
        fa, fb = math.floor(a * fps + 1e-6), math.ceil(b * fps - 1e-6)  # outward to whole frames
        if fb <= fa:
            continue
        if frames and fa <= frames[-1][1]:
            frames[-1][1] = max(frames[-1][1], fb)
        else:
            frames.append([fa, fb])
    segs, dst = [], 0
    for fa, fb in frames:
        segs.append(Segment(fa, fb, dst))
        dst += fb - fa
    return EDL(fps, segs)


def remap_words(words: list[dict], edl: EDL, drop: set[int] | None = None) -> list[dict]:
    drop = drop or set()
    out = []
    for i, w in enumerate(words):
        if i in drop:
            continue
        nw = dict(w)
        nw["src_start"], nw["src_end"] = w["start"], w["end"]
        nw["start"] = round(edl.src_to_dst(w["start"], "start"), 4)
        nw["end"] = round(edl.src_to_dst(w["end"], "end"), 4)
        if nw["end"] <= nw["start"]:
            nw["end"] = nw["start"] + 1 / edl.fps
        out.append(nw)
    return out
