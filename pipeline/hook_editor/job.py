"""A job = one input video and its work/<job>/ directory.

Stages are cached by artifact: if the artifact exists the stage is skipped, so re-runs are
fast and a hand-edited artifact (e.g. transcript.json) is used as-is. `force` redoes a stage.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from .paths import work_dir

log = logging.getLogger("hook_editor")


def job_name_for(video: Path) -> str:
    """Stable, filesystem-safe job name from the input file name."""
    return re.sub(r"[^A-Za-z0-9._-]+", "_", video.stem).strip("_") or "job"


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

    def run_stage(self, name: str, artifact: str, fn: Callable[[Path], None]) -> Path:
        """Run `fn(out_path)` unless `artifact` already exists (and the stage isn't forced)."""
        out = self.path(artifact)
        if out.exists() and name not in self.force and "all" not in self.force:
            log.info("[%s] %-14s cached  (%s)", self.name, name, artifact)
            return out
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
