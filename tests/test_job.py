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


def test_job_id_changes_with_content(tmp_path: Path):
    from hook_editor.job import job_id_for

    a = tmp_path / "take.mp4"
    a.write_bytes(b"x" * 1000)
    first = job_id_for(a)
    assert first.startswith("take-") and len(first) == len("take-") + 8
    assert job_id_for(a) == first
    a.write_bytes(b"y" * 1000)
    assert job_id_for(a) != first, "a new take with the same name must not reuse the old cache"


def test_manual_artifact_is_kept_even_when_stale(tmp_path: Path):
    import os

    job = Job("demo", root=tmp_path)
    job.dir.mkdir()
    job.path("emphasis.json").write_text('{"manual": true}')
    job.path("edl.json").write_text("{}")
    os.utime(job.path("emphasis.json"), (1, 1))  # older than its dependency
    job.run_stage("emphasis", "emphasis.json", lambda out: out.write_text("auto"), deps=["edl.json"],
                  keep=lambda out: "manual\": true" in out.read_text())
    assert "manual" in job.path("emphasis.json").read_text()
