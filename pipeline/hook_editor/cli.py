"""Command line entry point: `hook-editor <command>`."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .config import ConfigError, config_for, load_config
from .job import parse_force
from .schema import TimelineError, load_and_validate

STAGES = [
    "probe", "normalize", "transcribe", "retakes", "tighten", "beats", "emphasis",
    "scenes", "reframe", "plan_shots", "grade", "build_timeline", "render", "qa",
]


def cmd_validate(args: argparse.Namespace) -> int:
    try:
        load_and_validate(Path(args.timeline))
    except TimelineError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"{args.timeline}: valid")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    from .pipeline import run_job

    cfg = config_for(Path(args.file), Path(args.config) if args.config else None)
    reports = run_job(Path(args.file), cfg, args.force, args.seed, args.variants, args.analyze_only)
    for rep in reports:
        if args.analyze_only:
            print(f"analysis done: work/{rep['job']}/  {rep['plan_stats']}")
        else:
            print_report(rep)
    return 0


def print_report(rep: dict) -> None:
    print(f"\n== {rep['file']}  (job {rep.get('job', '?')}) ==")
    if rep.get("use"):
        print(f"  for             {rep['use']}")
    for k in ("duration_s", "video", "cuts", "avg_shot_s", "longest_shot_s", "broll_shots",
              "transitions", "interstitials", "lufs", "true_peak_db"):
        print(f"  {k:<15} {rep[k]}")
    print(f"  {'emphasis':<15} {', '.join(rep['emphasis_words'])}")
    if rep.get("warning"):
        print(f"  WARNING: {rep['warning']}")
    for w in rep.get("hook_warnings", []):
        print(f"  HOOK: {w}")
    if rep.get("chapters"):
        print(f"  {'chapters':<15} " + " | ".join(f"{int(c['start']) // 60}:{int(c['start']) % 60:02d} {c['title']}"
                                                  for c in rep["chapters"]))
    for t in rep.get("retakes_removed", []):
        print(f"  retake cut:     {t!r}")
    for w in rep["low_confidence_words"]:
        print(f"  check word: {w['word']!r} at {w['at_s']}s (confidence {w['confidence']})")


def cmd_render(args: argparse.Namespace) -> int:
    from .config import config_for_job
    from .pipeline import render_existing

    cfg = config_for_job(args.job, Path(args.config) if args.config else None)
    for rep in render_existing(args.job, cfg, args.force, args.seed):
        print_report(rep)
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    from .pipeline import run_job

    cfg = config_for(Path(args.file), Path(args.config) if args.config else None)
    rep = run_job(Path(args.file), cfg, args.force, args.seed, analyze_only=True)[0]
    print_review(rep["job"])
    return 0


def print_review(job_id: str) -> None:
    import json

    from rich.console import Console
    from rich.text import Text

    from .paths import work_dir

    d = work_dir() / job_id
    words = json.loads((d / "transcript.json").read_text())["words"]
    tight = json.loads((d / "transcript_tight.json").read_text())["words"]
    emph = json.loads((d / "emphasis.json").read_text())
    retakes = json.loads((d / "retakes.json").read_text()).get("retakes", []) if (d / "retakes.json").exists() else []
    from .stages.emphasis import resolve_units
    from .stages.retakes import retake_indices
    cut = retake_indices(words, retakes)
    pops = {tight[i]["word"] for i in resolve_units(tight, emph.get("units", []))}
    con = Console(highlight=False)
    text = Text()
    low = 0
    for i, w in enumerate(words):
        style = ""
        if i in cut:
            style = "dim strike"
        elif w.get("confidence", 1) < 0.6:
            style, low = "bold red underline", low + 1
        elif w["word"] in pops:
            style = "bold yellow"
        text.append(w["word"], style=style)
        text.append(" ")
    con.rule(f"[bold]{job_id}")
    con.print(text)
    con.print()
    con.print("[bold red underline]red[/] = low confidence (check these), [bold yellow]yellow[/] = pops (emphasis), "
              "[dim strike]struck out[/] = retake, cut")
    con.print(f"{len(words)} words, {low} low-confidence, {len(emph.get('units', []))} emphasis units, "
              f"{len(retakes)} retakes cut")
    for n, r in enumerate(retakes, 1):
        con.print(f"  retake {n} at {r['start']:.1f}s: [dim strike]{r['text']}[/]  ->  kept: {r['kept']}")
    con.print(f"""
To fix it before rendering:
  1. Words:    edit [cyan]work/{job_id}/transcript.json[/] - change a "word", or delete an entry to drop it.
  2. Emphasis: edit "units" in [cyan]work/{job_id}/emphasis.json[/] - add {{"text": "grip"}} or remove entries,
               then set [bold]"manual": true[/] so your choice is kept.
  3. Retakes:  in [cyan]work/{job_id}/retakes.json[/] delete an entry to keep that take, or add one
               ({{"start": 12.3, "end": 15.0}} in seconds of the original video) to cut a stretch;
               set [bold]"manual": true[/].
  4. Render:   [bold]make render JOB={job_id}[/]
""")


def cmd_watch(args: argparse.Namespace) -> int:
    from .config import TUTORIAL_CONFIG
    from .paths import input_dir, repo_root
    from .pipeline import run_job
    from .watch import Watcher

    def processor(config: Path | None):
        def process(video: Path) -> None:
            cfg = load_config(config)  # re-read: edits apply to the next file
            for rep in run_job(video, cfg, set(), None, args.variants):
                print_report(rep)
        return process

    hooks = input_dir()
    tutorials = hooks / "tutorials"
    tutorials.mkdir(parents=True, exist_ok=True)
    Watcher(hooks, processor(Path(args.config) if args.config else None),
            routes={tutorials: processor(Path(args.tutorial_config) if args.tutorial_config
                                         else repo_root() / TUTORIAL_CONFIG)}).run()
    return 0


def cmd_check_config(_args: argparse.Namespace) -> int:
    cfg = load_config()
    sizes = ", ".join(f"{f} ({w}x{h})" for f, (w, h) in cfg.output.sizes.items())
    print(f"config.yaml OK - {sizes} @ {cfg.output.fps}fps, seed {cfg.seed}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="hook-editor", description=__doc__)
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="command", required=True)

    def job_opts(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--force", action="append", metavar="STAGE",
                        help=f"redo a stage even if cached (repeatable or comma list; 'all'). Stages: {', '.join(STAGES)}")
        sp.add_argument("--seed", type=int, help="override config seed")
        sp.add_argument("--config", help="use this config file instead of config.yaml")

    sp = sub.add_parser("run", help="full pipeline: input video -> output/<name>/<name>_9x16.mp4 (+ every format in config)")
    sp.add_argument("file")
    sp.add_argument("--variants", type=int, default=1, help="render N versions with seeds seed..seed+N-1")
    sp.add_argument("--analyze-only", action="store_true", help="stop after shot planning (stages 1-7)")
    job_opts(sp)
    sp.set_defaults(func=cmd_run)

    sp = sub.add_parser("review", help="transcribe and print the transcript for hand edits")
    sp.add_argument("file")
    job_opts(sp)
    sp.set_defaults(func=cmd_review)

    sp = sub.add_parser("render", help="re-render an existing job from its (edited) artifacts")
    sp.add_argument("job", help="job id, i.e. a folder name in work/ (printed by `review`)")
    job_opts(sp)
    sp.set_defaults(func=cmd_render)

    sp = sub.add_parser("watch", help="watch input/ and process new files")
    sp.add_argument("--config", help="config for input/ (default config.yaml)")
    sp.add_argument("--tutorial-config", help="config for input/tutorials/ (default config.tutorial.yaml)")
    sp.add_argument("--variants", type=int, default=1)
    sp.set_defaults(func=cmd_watch)

    sp = sub.add_parser("validate", help="check a timeline.json against the schema")
    sp.add_argument("timeline")
    sp.set_defaults(func=cmd_validate)

    sp = sub.add_parser("check-config", help="load and validate config.yaml")
    sp.set_defaults(func=cmd_check_config)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-5s %(message)s",
        datefmt="%H:%M:%S",
    )
    if hasattr(args, "force"):
        args.force = parse_force(args.force)
    try:
        return args.func(args)
    except (ConfigError, FileNotFoundError) as e:
        print(e, file=sys.stderr)
        return 1
    except Exception as e:  # stage errors carry a message that says what to fix
        if args.verbose:
            raise
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
