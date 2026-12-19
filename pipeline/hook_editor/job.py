"""A job = one input video and its work/<job>/ directory.

Stages are cached by artifact: if the artifact exists the stage is skipped, so re-runs are
fast and a hand-edited artifact (e.g. transcript.json) is used as-is. `force` redoes a stage.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from .paths import work_dir

log = logging.getLogger("hook_editor")


def job_name_for(video: Path) -> str:
    """Filesystem-safe name from the input file name (used for output file names)."""
    return re.sub(r"[^A-Za-z0-9._-]+", "_", video.stem).strip("_") or "job"


def job_id_for(video: Path) -> str:
    """Job directory name: file name + short content hash, so a new take with the same name
    never reuses the old take's cached transcript/plan."""
    h = hashlib.sha256()
    size = video.stat().st_size
    h.update(str(size).encode())
    with video.open("rb") as f:
        h.update(f.read(1 << 20))
        if size > 2 << 20:
            f.seek(-(1 << 20), 2)
            h.update(f.read())
    return f"{job_name_for(video)}-{h.hexdigest()[:8]}"


@dataclass
class Job:
    name: str
    root: Path = field(default_factory=work_dir)
    force: set[str] = field(default_factory=set)

    @property
    def dir(self) -> Path:
        return self.root / self.name

    def path(self, artifact: str) -> Path:
        return self.dir / artifact

    def meta(self) -> dict:
        f = self.path("job.json")
        return json.loads(f.read_text()) if f.exists() else {}

    def write_meta(self, data: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path("job.json").write_text(json.dumps({**self.meta(), **data}, indent=2) + "\n")

    def run_stage(self, name: str, artifact: str, fn: Callable[[Path], None],
                  deps: Iterable[str] = (), fresh: Callable[[Path], bool] | None = None,
                  keep: Callable[[Path], bool] | None = None) -> Path:
        """Run `fn(out_path)` unless `artifact` is up to date.

        Up to date = it exists, the stage isn't forced, no dependency artifact is newer
        (so hand-editing transcript.json re-runs everything downstream), and `fresh(out)`
        (if given) agrees - e.g. the plan was made with the current seed.
        """
        out = self.path(artifact)
        forced = name in self.force or "all" in self.force
        if out.exists() and not forced and keep is not None and keep(out):
            log.info("[%s] %-14s kept    (%s is marked manual)", self.name, name, artifact)
            return out
        stale = [d for d in deps if self.path(d).exists() and out.exists()
                 and self.path(d).stat().st_mtime > out.stat().st_mtime]
        if out.exists() and not forced and not stale and (fresh is None or fresh(out)):
            log.info("[%s] %-14s cached  (%s)", self.name, name, artifact)
            return out
        if stale:
            log.info("[%s] %-14s rerun   (%s changed)", self.name, name, ", ".join(stale))
        self.dir.mkdir(parents=True, exist_ok=True)
        t0 = time.perf_counter()
        fn(out)
        if not out.exists():
            raise RuntimeError(f"stage '{name}' finished but did not write {out}")
        log.info("[%s] %-14s done    %.2fs", self.name, name, time.perf_counter() - t0)
        return out


def parse_force(values: Iterable[str] | None) -> set[str]:
    out: set[str] = set()
    for v in values or ():
        out.update(x.strip() for x in v.split(",") if x.strip())
    return out
