from pathlib import Path

from hook_editor.job import Job, job_name_for, parse_force


def test_stage_runs_then_caches(tmp_path: Path):
    calls = []

    def stage(out: Path):
        calls.append(1)
        out.write_text("x")

    job = Job("demo", root=tmp_path)
    job.run_stage("probe", "probe.json", stage)
    job.run_stage("probe", "probe.json", stage)
    assert len(calls) == 1


def test_force_reruns(tmp_path: Path):
    calls = []

    def stage(out: Path):
        calls.append(1)
        out.write_text("x")

    Job("demo", root=tmp_path).run_stage("probe", "probe.json", stage)
    Job("demo", root=tmp_path, force={"probe"}).run_stage("probe", "probe.json", stage)
    Job("demo", root=tmp_path, force={"all"}).run_stage("probe", "probe.json", stage)
    assert len(calls) == 3


def test_hand_edited_artifact_is_kept(tmp_path: Path):
    job = Job("demo", root=tmp_path)
    job.dir.mkdir()
    job.path("transcript.json").write_text("edited")
    job.run_stage("transcribe", "transcript.json", lambda out: out.write_text("fresh"))
    assert job.path("transcript.json").read_text() == "edited"


def test_job_name_is_filesystem_safe():
    assert job_name_for(Path("input/My Founder Story (v2).mov")) == "My_Founder_Story_v2"


def test_parse_force():
    assert parse_force(["probe,transcribe", "qa"]) == {"probe", "transcribe", "qa"}
    assert parse_force(None) == set()
