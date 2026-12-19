"""Command line entry point: `hook-editor <command>`."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .config import ConfigError, load_config
from .job import parse_force
from .schema import TimelineError, load_and_validate

STAGES = [
    "probe", "normalize", "transcribe", "tighten", "beats", "emphasis",
    "plan_shots", "grade", "reframe", "build_timeline", "render", "qa",
]


def _not_yet(phase: int):
    def run(_args: argparse.Namespace) -> int:
        print(f"Not implemented yet - arrives in Phase {phase}.", file=sys.stderr)
        return 2
    return run


def cmd_validate(args: argparse.Namespace) -> int:
    try:
        load_and_validate(Path(args.timeline))
    except TimelineError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"{args.timeline}: valid")
    return 0


def cmd_check_config(_args: argparse.Namespace) -> int:
    cfg = load_config()
    w, h = cfg.output.size
    print(f"config.yaml OK - {cfg.output.aspect} {w}x{h} @ {cfg.output.fps}fps, seed {cfg.seed}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="hook-editor", description=__doc__)
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="command", required=True)

    def job_opts(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--force", action="append", metavar="STAGE",
                        help=f"redo a stage even if cached (repeatable or comma list; 'all'). Stages: {', '.join(STAGES)}")
        sp.add_argument("--seed", type=int, help="override config seed")

    sp = sub.add_parser("run", help="full pipeline: input video -> output/<name>_edited.mp4")
    sp.add_argument("file")
    sp.add_argument("--variants", type=int, default=1)
    job_opts(sp)
    sp.set_defaults(func=_not_yet(4))

    sp = sub.add_parser("review", help="transcribe and print the transcript for hand edits")
    sp.add_argument("file")
    job_opts(sp)
    sp.set_defaults(func=_not_yet(5))

    sp = sub.add_parser("render", help="re-render an existing job from its (edited) artifacts")
    sp.add_argument("job")
    job_opts(sp)
    sp.set_defaults(func=_not_yet(4))

    sp = sub.add_parser("watch", help="watch input/ and process new files")
    sp.set_defaults(func=_not_yet(5))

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
    except ConfigError as e:
        print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
