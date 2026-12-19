import copy
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "render" / "fixtures" / "timeline.sample.json"


@pytest.fixture
def sample_timeline() -> dict:
    return copy.deepcopy(json.loads(SAMPLE.read_text()))
