"""Repo-relative paths. Nothing else in the pipeline should hard-code a location."""

from __future__ import annotations

import os
from pathlib import Path


def repo_root() -> Path:
    """HOOK_EDITOR_ROOT if set, else the nearest ancestor of this file holding config.yaml."""
    env = os.environ.get("HOOK_EDITOR_ROOT")
    if env:
        return Path(env).resolve()
    for parent in Path(__file__).resolve().parents:
        if (parent / "config.yaml").is_file() and (parent / "timeline.schema.json").is_file():
            return parent
    raise RuntimeError("Could not find the repo root (config.yaml). Set HOOK_EDITOR_ROOT.")


def schema_path() -> Path:
    return repo_root() / "timeline.schema.json"


def work_dir() -> Path:
    return repo_root() / "work"


def output_dir() -> Path:
    return repo_root() / "output"


def input_dir() -> Path:
    return repo_root() / "input"
