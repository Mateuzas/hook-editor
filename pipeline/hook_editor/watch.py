"""Drop-folder mode: process every video that lands in input/.

A file is picked up once its size has stopped changing (so half-copied files are left alone),
processed, then moved to <its folder>/done/ - or to <its folder>/failed/ with a .log explaining why.
Several folders can be watched, each with its own processor (input/ = hooks, input/tutorials/ = tutorials).
Files are processed one at a time, whichever folder they land in.
Uses polling, which works reliably on Docker Desktop bind mounts (inotify events often don't).
"""

from __future__ import annotations

import logging
import queue
import shutil
import time
import traceback
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers.polling import PollingObserver

from .media import VIDEO_EXTS

log = logging.getLogger("hook_editor")
PARTIAL_SUFFIXES = {".part", ".crdownload", ".download", ".tmp"}


def is_candidate(p: Path) -> bool:
    return (p.is_file() and p.suffix.lower() in VIDEO_EXTS and not p.name.startswith(".")
            and not any(s in PARTIAL_SUFFIXES for s in p.suffixes))


def wait_until_stable(p: Path, interval: float = 1.0, checks: int = 3, timeout: float = 3600) -> bool:
    """True once the file size is unchanged for `checks` consecutive polls (and non-zero)."""
    last, same, t0 = -1, 0, time.monotonic()
    while time.monotonic() - t0 < timeout:
        if not p.exists():
            return False
        size = p.stat().st_size
        same = same + 1 if size == last and size > 0 else 0
        if same >= checks:
            return True
        last = size
        time.sleep(interval)
    return False


def _unique(dest: Path) -> Path:
    if not dest.exists():
        return dest
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return dest.with_name(f"{dest.stem}_{stamp}{dest.suffix}")


class _Handler(FileSystemEventHandler):
    def __init__(self, q: "queue.Queue[Path]") -> None:
        self.q = q

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.q.put(Path(str(event.src_path)))

    def on_moved(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.q.put(Path(str(event.dest_path)))


class Watcher:
    def __init__(self, inbox: Path, process: Callable[[Path], None], poll: float = 2.0,
                 stable_interval: float = 1.0, stable_checks: int = 3,
                 routes: dict[Path, Callable[[Path], None]] | None = None) -> None:
        self.inbox = inbox
        self.routes = {inbox: process, **(routes or {})}
        self.poll = poll
        self.stable_interval = stable_interval
        self.stable_checks = stable_checks
        self.q: "queue.Queue[Path]" = queue.Queue()
        self.seen: set[Path] = set()

    def handle(self, p: Path) -> None:
        process = self.routes.get(p.parent)
        if p in self.seen or process is None or not is_candidate(p):
            return
        done, failed = p.parent / "done", p.parent / "failed"
        self.seen.add(p)
        log.info("watch: new file %s - waiting for the copy to finish", p.name)
        if not wait_until_stable(p, self.stable_interval, self.stable_checks):
            log.warning("watch: %s disappeared or never settled - skipped", p.name)
            self.seen.discard(p)
            return
        t0 = time.perf_counter()
        try:
            process(p)
        except Exception as e:  # noqa: BLE001 - every failure goes to input/failed/ with its log
            dest = _unique(failed / p.name)
            failed.mkdir(parents=True, exist_ok=True)
            shutil.move(str(p), dest)
            dest.with_suffix(dest.suffix + ".log").write_text(
                f"{datetime.now().isoformat(timespec='seconds')}  {p.name} failed: {e}\n\n{traceback.format_exc()}")
            log.error("watch: %s FAILED (%s) - moved to %s/ with a .log", p.name, e, failed)
        else:
            done.mkdir(parents=True, exist_ok=True)
            shutil.move(str(p), _unique(done / p.name))
            log.info("watch: %s done in %.0fs - original moved to %s/", p.name, time.perf_counter() - t0, done)
        finally:
            self.seen.discard(p)

    def run(self, stop: Callable[[], bool] = lambda: False) -> None:
        observer = PollingObserver(timeout=self.poll)
        for folder in self.routes:
            folder.mkdir(parents=True, exist_ok=True)
            for p in sorted(folder.iterdir()):   # files dropped while the watcher was down
                self.q.put(p)
            observer.schedule(_Handler(self.q), str(folder), recursive=False)
            log.info("watch: watching %s", folder)
        observer.start()
        log.info("watch: drop videos into the folders above; Ctrl-C to stop")
        try:
            while not stop():
                try:
                    self.handle(self.q.get(timeout=0.5))
                except queue.Empty:
                    pass
        finally:
            observer.stop()
            observer.join()
