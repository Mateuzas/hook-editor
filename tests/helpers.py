import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FX = ROOT / "tests" / "fixtures"

needs_fixture = pytest.mark.skipif(not (FX / "manifest.json").exists(), reason="fixture missing - run `make fixture`")
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed (run in the container)")


def truth() -> dict:
    return json.loads((FX / "truth.json").read_text())


def fixture_config():
    from hook_editor.config import load_config
    return load_config(ROOT / "tests" / "fixture_config.yaml")


def tutorial_config():
    """config.tutorial.yaml with the fixture's asset folders and vocabulary."""
    from hook_editor.config import load_config
    cfg = load_config(ROOT / "config.tutorial.yaml")
    cfg.vocabulary = ["Novagrip"]
    cfg.paths.broll, cfg.paths.music, cfg.paths.sfx = "tests/fixtures/broll", "tests/fixtures/music", "tests/fixtures/sfx"
    return cfg
