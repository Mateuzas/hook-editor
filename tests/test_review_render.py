"""Phase 5 acceptance: hand edits to transcript.json / emphasis.json change the re-rendered captions.

Slow: transcribes a renamed copy of the fixture (own job id) and builds timelines (no video render).
"""

import json
import shutil

import pytest

from hook_editor.job import Job
from hook_editor.pipeline import analyze, open_job, produce
from tests.helpers import FX, ROOT, fixture_config, needs_ffmpeg, needs_fixture

pytestmark = [needs_fixture, needs_ffmpeg, pytest.mark.slow]


@pytest.fixture(scope="module")
def job(tmp_path_factory):
    src = tmp_path_factory.mktemp("in") / "review_copy.mp4"
    shutil.copyfile(FX / "founder_story.mp4", src)
    video, job = open_job(src, set())
    yield video, job
    shutil.rmtree(job.dir, ignore_errors=True)


def _timeline(video, job: Job):
    cfg = fixture_config()
    a = analyze(video, cfg, job, cfg.seed)
    return produce(video, cfg, job, cfg.seed, a, render=False)["timeline"]


def test_edited_transcript_changes_captions(job):
    video, j = job
    before = [c["text"] for c in _timeline(video, j)["captions"]]
    assert "couch" in before
    t = json.loads(j.path("transcript.json").read_text())
    for w in t["words"]:
        if w["word"] == "couch":
            w["word"] = "sofa"
    j.path("transcript.json").write_text(json.dumps(t))
    after = [c["text"] for c in _timeline(video, j)["captions"]]
    assert "sofa" in after and "couch" not in after
    assert len(after) == len(before)


def test_manual_emphasis_is_used_and_kept(job):
    video, j = job
    e = json.loads(j.path("emphasis.json").read_text())
    e["units"] = [{"text": "sofa"}, {"text": "San Francisco"}]
    e["manual"] = True
    j.path("emphasis.json").write_text(json.dumps(e))
    # touch the transcript again: upstream changes must not overwrite a manual emphasis file
    j.path("transcript.json").write_text(j.path("transcript.json").read_text())
    tl = _timeline(video, j)
    popped = [c["text"] for c in tl["captions"] if c["emphasis"]]
    assert popped == ["sofa", "San", "Francisco"]  # "...a friend's sofa in San Francisco"
    assert json.loads(j.path("emphasis.json").read_text())["manual"] is True
