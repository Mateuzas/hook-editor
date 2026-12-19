"""timeline.json validation: JSON Schema + the structural rules a schema cannot express.

Mirrored in render/src/timeline/validate.ts. Keep the two in step.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from .paths import schema_path


class TimelineError(Exception):
    pass


@lru_cache(maxsize=1)
def _validator() -> Draft202012Validator:
    schema = json.loads(schema_path().read_text())
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def semantic_errors(t: dict[str, Any]) -> list[str]:
    errs: list[str] = []
    end = t["durationFrames"]
    card = t.get("endCard")
    content_end = card["startFrame"] if card else end

    if card and card["startFrame"] + card["durationFrames"] != end:
        errs.append("endCard must finish exactly at durationFrames")

    # Shots tile [0, content_end) with no gaps or overlaps.
    cursor = 0
    for i, s in enumerate(t["shots"]):
        if s["startFrame"] != cursor:
            kind = "gap" if s["startFrame"] > cursor else "overlap"
            errs.append(f"shots[{i}] ({s['id']}): {kind} - starts at {s['startFrame']}, expected {cursor}")
        cursor = s["startFrame"] + s["durationFrames"]
        media = t["media"].get(s["mediaId"])
        if media is None:
            errs.append(f"shots[{i}] ({s['id']}): unknown mediaId '{s['mediaId']}'")
        elif s["sourceStartFrame"] + s["durationFrames"] > media["durationFrames"]:
            errs.append(f"shots[{i}] ({s['id']}): runs past the end of media '{s['mediaId']}'")
    if cursor != content_end:
        errs.append(f"shots end at frame {cursor}, expected {content_end}")

    ids = [s["id"] for s in t["shots"]]
    if len(ids) != len(set(ids)):
        errs.append("shot ids must be unique")

    prev_end = 0
    for i, c in enumerate(t["captions"]):
        if c["endFrame"] <= c["startFrame"]:
            errs.append(f"captions[{i}] '{c['text']}': endFrame must be after startFrame")
        if c["startFrame"] < prev_end:
            errs.append(f"captions[{i}] '{c['text']}': overlaps the previous caption")
        prev_end = c["endFrame"]
        if c["endFrame"] > content_end:
            errs.append(f"captions[{i}] '{c['text']}': runs into the end card")

    for i, it in enumerate(t["interstitials"]):
        if it["startFrame"] + it["durationFrames"] > content_end:
            errs.append(f"interstitials[{i}]: runs past the content end")

    for i, tr in enumerate(t["transitions"]):
        if not 0 < tr["atFrame"] < content_end:
            errs.append(f"transitions[{i}]: atFrame {tr['atFrame']} is outside the content")

    for i, fx in enumerate(t["audio"]["sfx"]):
        if fx["atFrame"] >= end:
            errs.append(f"audio.sfx[{i}]: atFrame {fx['atFrame']} is past the end")
    return errs


def validate_timeline(t: dict[str, Any]) -> None:
    """Raise TimelineError listing every problem, or return None."""
    schema_errs = sorted(_validator().iter_errors(t), key=lambda e: list(e.path))
    if schema_errs:
        msgs = [f"{'/'.join(map(str, e.path)) or '<root>'}: {e.message}" for e in schema_errs]
        raise TimelineError("timeline.json fails the schema:\n  - " + "\n  - ".join(msgs))
    errs = semantic_errors(t)
    if errs:
        raise TimelineError("timeline.json is inconsistent:\n  - " + "\n  - ".join(errs))


def load_and_validate(path: Path) -> dict[str, Any]:
    t = json.loads(path.read_text())
    validate_timeline(t)
    return t
