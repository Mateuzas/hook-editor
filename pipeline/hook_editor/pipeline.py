"""Runs the stages for one job, each cached by artifact (see Job.run_stage)."""

from __future__ import annotations

import json
import logging
import shutil
import time
from pathlib import Path
from typing import Any

from .config import Config
from .edl import EDL
from .job import Job, job_id_for, job_name_for
from .media import AUDIO_EXTS, duration_frames, ffprobe, first_file
from .paths import output_dir

log = logging.getLogger("hook_editor")


def _read(p: Path) -> Any:
    return json.loads(p.read_text())


def _write(p: Path, data: Any) -> None:
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def _media_entry(path: Path, rel: str, fps: int) -> dict:
    v = next(s for s in ffprobe(path)["streams"] if s["codec_type"] == "video")
    return {"path": rel, "durationFrames": duration_frames(path, fps), "width": int(v["width"]), "height": int(v["height"])}


def analyze(video: Path, cfg: Config, job: Job, seed: int) -> dict:
    """Stages 1-7 (+ scenes/stills). Returns the loaded artifacts."""
    from .stages.beats import detect_beats
    from .stages.emphasis import pick_emphasis, resolve_units
    from .stages.normalize import normalize
    from .stages.plan_shots import broll_index, plan_shots
    from .stages.probe import probe
    from .stages.reframe import reframe
    from .stages.scenes import detect_scenes, extract_stills
    from .stages.retakes import detect_retakes, retake_indices
    from .stages.tighten import cut_audio, tighten
    from .stages.transcribe import transcribe

    fps = cfg.output.fps
    p = job.path

    job.run_stage("probe", "probe.json", lambda out: _write(out, probe(video)))
    pr = _read(p("probe.json"))

    def _normalize(out: Path) -> None:
        _write(out, normalize(video, pr, cfg, p("proxy.mp4"), p("voice.wav")))
    job.run_stage("normalize", "normalize.json", _normalize, deps=["probe.json"])

    job.run_stage("transcribe", "transcript.json",
                  lambda out: _write(out, transcribe(p("voice.wav"), cfg)), deps=["normalize.json"])
    transcript = _read(p("transcript.json"))
    if not transcript["words"]:
        raise RuntimeError("No speech found in the video - nothing to edit.")

    want_retakes = cfg.pacing.remove_retakes
    job.run_stage("retakes", "retakes.json",
                  lambda out: _write(out, {"manual": False, "enabled": want_retakes,
                                           "retakes": detect_retakes(transcript["words"]) if want_retakes else []}),
                  deps=["transcript.json"], fresh=lambda out: _read(out)["enabled"] == want_retakes,
                  keep=lambda out: bool(_read(out).get("manual")))
    retakes = _read(p("retakes.json"))["retakes"]

    def _tighten(out: Path) -> None:
        cut = retake_indices(transcript["words"], retakes)
        edl, words, dropped = tighten(transcript, pr["duration_s"], cfg, cut)
        cut_audio(p("voice.wav"), edl, p("voice_tight.wav"))
        _write(p("transcript_tight.json"), {"language": transcript["language"], "words": words,
                                            "dropped_fillers": sorted(dropped - cut),
                                            "dropped_retakes": sorted(cut)})
        _write(out, edl.to_json())
    job.run_stage("tighten", "edl.json", _tighten, deps=["transcript.json", "retakes.json"])
    edl = EDL.from_json(_read(p("edl.json")))
    words = _read(p("transcript_tight.json"))["words"]

    music = first_file(cfg.resolve(cfg.paths.music), AUDIO_EXTS) if cfg.audio.music else None
    job.run_stage("beats", "beats.json", lambda out: _write(out, detect_beats(music)),
                  fresh=lambda out: _read(out)["music"] == (music.name if music else None))
    beats = _read(p("beats.json"))

    duration = edl.total_frames / fps
    job.run_stage("emphasis", "emphasis.json",
                  lambda out: _write(out, pick_emphasis(words, cfg, duration)), deps=["edl.json"],
                  keep=lambda out: bool(_read(out).get("manual")))
    emphasis = _read(p("emphasis.json"))
    # units are the source of truth (by text), so hand edits survive transcript changes
    emphasis["word_indices"] = resolve_units(words, emphasis.get("units", []))

    def _scenes(out: Path) -> None:
        scenes = detect_scenes(p("proxy.mp4"), fps)
        _write(p("scenes.json"), scenes)
        _write(out, extract_stills(p("proxy.mp4"), scenes, p("stills"), fps))
    if cfg.timeline_card:   # stills only feed the timeline card
        job.run_stage("scenes", "stills.json", _scenes, deps=["normalize.json"])
    elif not p("stills.json").exists():
        _write(p("stills.json"), [])
    stills = _read(p("stills.json"))

    w, h = pr["video"]["display_width"], pr["video"]["display_height"]
    needs_crop = any(abs(w / h - ow / oh) > 0.01 for ow, oh in cfg.output.sizes.values())
    want_faces = cfg.reframe.face_aware and needs_crop
    job.run_stage("reframe", "reframe.json",
                  lambda out: _write(out, reframe(p("proxy.mp4"), fps, cfg.reframe.face_aware, needs_crop)),
                  deps=["normalize.json"], fresh=lambda out: _read(out)["face_aware"] == want_faces)
    track = _read(p("reframe.json"))["track"]

    brolls = broll_index(cfg.resolve(cfg.paths.broll), fps, lambda f: duration_frames(f, fps))

    def _plan(out: Path) -> None:
        _write(out, plan_shots(words, edl, emphasis, beats["beats"], brolls, stills, cfg, seed))
    job.run_stage("plan_shots", "plan.json", _plan,
                  deps=["edl.json", "emphasis.json", "beats.json", "stills.json"],
                  fresh=lambda out: _read(out)["seed"] == seed)
    plan = _read(p("plan.json"))
    return {"probe": pr, "transcript": transcript, "words": words, "edl": edl, "emphasis": emphasis,
            "beats": beats, "plan": plan, "music": music, "brolls": brolls, "face_track": track,
            "retakes": retakes}


def produce(video: Path, cfg: Config, job: Job, seed: int, a: dict, suffix: str = "",
            render: bool = True) -> dict:
    """Stages 8-12: grade, timeline, render, mix, mux, QA."""
    from .stages.build_timeline import build_timeline, subtitle_cues, to_srt
    from .stages.grade import grade_clip
    from .stages.qa import contact_sheet, report
    from .stages.render import mix_audio, mux, render_video

    fps = cfg.output.fps
    p = job.path
    plan = a["plan"]
    media_dir = p("media")
    used_broll = {s["media"] for s in plan["shots"] if s["media"] != "main"}
    by_name = {b.name: b for b in a["brolls"]}

    def _grade(out: Path) -> None:
        grade_clip(p("proxy.mp4"), media_dir / "main_graded.mp4", cfg)
        for name in sorted(used_broll):
            grade_clip(by_name[name].path, media_dir / "broll" / f"{name}.mp4", cfg)
        _write(out, {"graded": ["main"] + sorted(used_broll)})
    job.run_stage("grade", "media/grade.json", _grade, deps=["normalize.json", "plan.json"],
                  fresh=lambda out: set(_read(out)["graded"]) >= {"main", *used_broll})

    # brand assets + audio into the job dir (the renderer's public dir)
    brand = media_dir / "brand"
    brand.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cfg.resolve(cfg.captions.font), brand / "caption.ttf")
    shutil.copyfile(cfg.resolve(cfg.captions.emphasis_font), brand / "caption_emphasis.ttf")
    logo = cfg.resolve(cfg.end_card.logo)
    if cfg.end_card.enabled and logo is not None:
        if not logo.is_file():
            raise FileNotFoundError(f"config end_card.logo points to a missing file: {logo}")
        shutil.copyfile(logo, brand / "logo.png")
    music_rel = None
    if a["music"]:
        music_rel = f"media/music{a['music'].suffix.lower()}"
        shutil.copyfile(a["music"], p(music_rel))
    sfx = {}
    for kind in ("whoosh", "tick"):
        f = next((x for x in sorted(cfg.resolve(cfg.paths.sfx).glob(f"{kind}.*")) if x.suffix.lower() in AUDIO_EXTS), None)
        if f:
            (media_dir / "sfx").mkdir(exist_ok=True)
            shutil.copyfile(f, media_dir / "sfx" / f.name)
            sfx[kind] = f"media/sfx/{f.name}"

    media = {"main": _media_entry(media_dir / "main_graded.mp4", "media/main_graded.mp4", fps)}
    for name in sorted(used_broll):
        media[name] = _media_entry(media_dir / "broll" / f"{name}.mp4", f"media/broll/{name}.mp4", fps)

    from .config import FORMAT_USE, format_tag
    from .stages.reframe import shot_focus

    t0 = time.perf_counter()
    focus = shot_focus(plan["shots"], a["face_track"])   # source coordinates: shared by every format
    timelines = {}
    for fmt, size in cfg.output.sizes.items():
        timelines[fmt] = build_timeline(plan, a["words"], a["emphasis"], media, cfg, music_rel, sfx, focus, size)
        _write(p(f"timeline{suffix}_{format_tag(fmt)}.json"), timelines[fmt])
    log.info("[%s] %-14s done    %.2fs", job.name, "build_timeline", time.perf_counter() - t0)
    first = next(iter(timelines.values()))
    if not render:
        return {"timeline": first, "timelines": timelines}

    stem = job.meta().get("name", job_name_for(video)) + suffix
    out_dir = output_dir() / ("tutorials" if cfg.mode == "tutorial" else "") / stem
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    mix_info = mix_audio(p(""), first, a["words"], cfg, p(f"mix{suffix}.wav"))   # same sound in every format
    log.info("[%s] %-14s done    %.2fs", job.name, "mix", time.perf_counter() - t0)

    chapters, meta = [], None
    if cfg.chapters:
        from .stages.chapters import find_chapters, write_chapters
        chapters = find_chapters(a["words"], first["durationFrames"] / fps)
        if chapters:
            meta = p(f"chapters{suffix}.ffmeta")
            write_chapters(chapters, first["durationFrames"] / fps, out_dir / f"{stem}_chapters.txt", meta)

    reports = []
    for fmt, timeline in timelines.items():
        tag = format_tag(fmt)
        name = f"{stem}_{tag}"
        final = out_dir / f"{name}.mp4"
        t0 = time.perf_counter()
        engine = render_video(p(""), timeline, p(f"video{suffix}_{tag}.mp4"))
        mux(p(f"video{suffix}_{tag}.mp4"), p(f"mix{suffix}.wav"), final, meta)
        log.info("[%s] %-14s done    %.2fs  (%s)", job.name, f"render {fmt}", time.perf_counter() - t0, engine)
        contact_sheet(final, timeline, out_dir / f"{name}_contact.jpg")
        shutil.copyfile(p(f"timeline{suffix}_{tag}.json"), out_dir / f"{name}_timeline.json")
        rep = {"format": fmt, "use": FORMAT_USE[fmt],
               **report(final, timeline, a["words"], mix_info, hook=cfg.mode == "hook"),
               "retakes_removed": [r["text"] for r in a["retakes"]],
               "chapters": chapters}
        if timeline["durationFrames"] / fps > cfg.output.max_duration_s:
            rep["warning"] = f"longer than output.max_duration_s ({cfg.output.max_duration_s} s)"
        reports.append(rep)
    _write(out_dir / f"{stem}_qa.json", {"formats": reports})
    (out_dir / f"{stem}.srt").write_text(to_srt(subtitle_cues(a["words"], cfg.captions.max_chars,
                                                               cfg.captions.max_lines, fps, plan["total_frames"]), fps))
    return reports


def open_job(video: Path, force: set[str], mode: str = "hook") -> tuple[Path, Job]:
    video = video if video.is_absolute() else (Path.cwd() / video)
    if not video.is_file():
        raise FileNotFoundError(f"input video not found: {video}")
    # a tutorial edit of the same file is a different job (different cuts, captions, cache)
    job = Job(job_id_for(video) + ("-tutorial" if mode == "tutorial" else ""), force=force)
    job.write_meta({"source": str(video), "name": job_name_for(video)})
    return video, job


def run_job(video: Path, cfg: Config, force: set[str], seed: int | None, variants: int = 1,
            analyze_only: bool = False) -> list[dict]:
    video, job = open_job(video, force, cfg.mode)
    return _run(video, job, cfg, seed, variants, analyze_only)


def render_existing(job_id: str, cfg: Config, force: set[str], seed: int | None, variants: int = 1) -> list[dict]:
    """Re-render a job from its (possibly hand-edited) artifacts; the source video isn't needed
    unless a stage before transcription is forced."""
    job = Job(job_id, force=force)
    if not job.dir.is_dir():
        known = sorted(d.name for d in job.root.iterdir() if d.is_dir() and not d.name.startswith("_"))
        raise FileNotFoundError(f"no job '{job_id}' in work/. Known jobs: {', '.join(known) or 'none'}")
    if not job.path("transcript.json").exists():
        raise FileNotFoundError(f"job '{job_id}' has no transcript yet - run `make review` or `make run` first")
    video = Path(job.meta().get("source", job.dir / "missing-source"))
    return _run(video, job, cfg, seed, variants, False)


def _run(video: Path, job: Job, cfg: Config, seed: int | None, variants: int, analyze_only: bool) -> list[dict]:
    base_seed = cfg.seed if seed is None else seed
    reports = []
    for v in range(max(1, variants)):
        s = base_seed + v
        analysis = analyze(video, cfg, job, s)
        if analyze_only:
            reports.append({"job": job.name, "plan_stats": analysis["plan"]["stats"]})
            continue
        for rep in produce(video, cfg, job, s, analysis, suffix="" if variants <= 1 else f"_v{v + 1}"):
            rep["job"] = job.name
            reports.append(rep)
    return reports
