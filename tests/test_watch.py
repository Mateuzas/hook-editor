"""Drop-folder watcher: waits for files to finish copying, routes results to done/ or failed/."""

import threading
import time
from pathlib import Path

from hook_editor.watch import Watcher, is_candidate, wait_until_stable


def test_candidates(tmp_path: Path):
    for name in ("a.mp4", "b.MOV", ".hidden.mp4", "c.mp4.part", "notes.txt"):
        (tmp_path / name).write_bytes(b"1")
    assert sorted(p.name for p in tmp_path.iterdir() if is_candidate(p)) == ["a.mp4", "b.MOV"]


def test_wait_until_stable_waits_for_growing_file(tmp_path: Path):
    f = tmp_path / "growing.mp4"
    f.write_bytes(b"")

    def writer():
        for _ in range(5):
            with f.open("ab") as h:
                h.write(b"x" * 100)
            time.sleep(0.05)

    t = threading.Thread(target=writer)
    t.start()
    assert wait_until_stable(f, interval=0.1, checks=3)
    t.join()
    assert f.stat().st_size == 500


def _run_watcher(inbox: Path, process, until, timeout=15.0):
    w = Watcher(inbox, process, poll=0.2, stable_interval=0.1, stable_checks=2)
    deadline = time.monotonic() + timeout
    th = threading.Thread(target=w.run, kwargs={"stop": lambda: until() or time.monotonic() > deadline})
    th.start()
    return th


def test_success_and_failure_routing(tmp_path: Path):
    inbox = tmp_path / "input"
    inbox.mkdir()
    (inbox / "already_there.mp4").write_bytes(b"old")      # present before the watcher starts
    processed: list[str] = []

    def process(p: Path):
        processed.append(p.name)
        if "bad" in p.name:
            raise RuntimeError("no audio track")

    done = lambda: (inbox / "done" / "already_there.mp4").exists() and (inbox / "done" / "good.mp4").exists() \
        and (inbox / "failed" / "bad.mp4").exists()
    th = _run_watcher(inbox, process, done)
    time.sleep(0.5)
    (inbox / "good.mp4").write_bytes(b"video")
    (inbox / "bad.mp4").write_bytes(b"video")
    th.join()
    assert done()
    assert sorted(processed) == ["already_there.mp4", "bad.mp4", "good.mp4"]
    log = (inbox / "failed" / "bad.mp4.log").read_text()
    assert "no audio track" in log and "Traceback" in log
    assert not any(is_candidate(p) for p in inbox.iterdir()), "inbox emptied"
