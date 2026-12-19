"""Typed loading of config.yaml. Errors name the exact setting to fix."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .paths import repo_root

HEX = r"^#[0-9A-Fa-f]{6}$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# Every output format: pixel size and where it's meant to be posted.
FORMATS: dict[str, tuple[int, int]] = {"9:16": (1080, 1920), "4:5": (1080, 1350), "1:1": (1080, 1080), "16:9": (1920, 1080)}
FORMAT_USE = {
    "9:16": "TikTok, Instagram Reels & Stories, YouTube Shorts, Facebook Reels, vertical ads",
    "4:5": "Instagram & Facebook feed posts and feed ads",
    "1:1": "square feed posts, carousels, LinkedIn / X, square ads",
    "16:9": "YouTube, Facebook / LinkedIn landscape, website, in-stream ads",
}
Format = Literal["9:16", "4:5", "1:1", "16:9"]


def format_tag(fmt: str) -> str:
    return fmt.replace(":", "x")


class OutputCfg(_Strict):
    formats: list[Format] = Field(default_factory=lambda: list(FORMATS), min_length=1)
    fps: Literal[24, 25, 30, 60] = 30
    max_duration_s: float = Field(75, gt=0)

    @field_validator("formats")
    @classmethod
    def _dedupe(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))

    @property
    def sizes(self) -> dict[str, tuple[int, int]]:
        return {f: FORMATS[f] for f in self.formats}


class InputCfg(_Strict):
    input_lut: str | None = None
    tonemap: Literal["hable", "mobius", "reinhard"] = "hable"
    proxy_max_side: int = Field(3840, ge=720)   # working copy resolution cap (lower = faster on long videos)


class TranscriptionCfg(_Strict):
    model: str = "small"
    language: str | None = None
    align: bool = True


class CaptionsCfg(_Strict):
    font: str = "assets/brand/Inter-Medium.ttf"
    emphasis_font: str = "assets/brand/Inter-Bold.ttf"
    size_px: float = Field(64, gt=0)
    emphasis_scale: float = Field(2.4, ge=1)
    position_y: float = Field(0.5, ge=0, le=1)
    color: str = Field("#FFFFFF", pattern=HEX)
    shadow: bool = True
    style: Literal["words", "subtitles"] = "words"   # one popping word at a time, or 1-2 line subtitles
    max_chars: int = Field(42, ge=10)                 # subtitles: characters per line
    max_lines: Literal[1, 2] = 2                      # subtitles: lines per cue
    background: bool = False                          # subtitles: dark box behind the text


class PacingCfg(_Strict):
    target_shot_s: float = Field(0.8, gt=0)
    jitter_s: float = Field(0.3, ge=0)
    max_shot_s: float = Field(2.5, gt=0)
    product_hold_s: float = Field(2.0, gt=0)
    punch_in_levels: list[float] = Field(default_factory=lambda: [1.0, 1.15, 1.08, 1.22], min_length=1)
    ken_burns: float = Field(0.04, ge=0, le=0.2)
    transition_every: int = Field(6, ge=0)        # 0 = no whip transitions
    prefer_sentence_cuts: bool = False             # cut between sentences when one is in range
    beat_snap_ms: float = Field(120, ge=0)
    silence_max_gap: float = Field(0.35, gt=0)
    remove_fillers: bool = True
    remove_retakes: bool = False                   # keep only the last attempt of a restarted line

    @field_validator("punch_in_levels")
    @classmethod
    def _levels_in_range(cls, v: list[float]) -> list[float]:
        bad = [x for x in v if not 1.0 <= x <= 2.0]
        if bad:
            raise ValueError(f"every level must be between 1.0 and 2.0, got {bad}")
        return v


class GradeCfg(_Strict):
    lut: str | None = "assets/luts/film.cube"
    saturation: float = Field(0.85, ge=0)
    contrast: float = Field(1.08, ge=0)
    warmth: float = Field(0.06, ge=-1, le=1)
    vignette: bool = True


class EndCardCfg(_Strict):
    enabled: bool = True
    background: str = Field("#1F4BFF", pattern=HEX)
    logo: str | None = "assets/brand/logo.png"
    tagline: str = ""
    duration_s: float = Field(2.0, gt=0)


class AudioCfg(_Strict):
    music_db: float = Field(-18, le=0)
    duck_db: float = Field(-8, le=0)
    sfx: bool = True
    music: bool = True
    target_lufs: float = Field(-14, le=0)


class ReframeCfg(_Strict):
    face_aware: bool = True


class PathsCfg(_Strict):
    broll: str = "assets/broll"
    music: str = "assets/music"
    sfx: str = "assets/sfx"


class Config(_Strict):
    mode: Literal["hook", "tutorial"] = "hook"
    seed: int = 42
    output: OutputCfg = OutputCfg()
    input: InputCfg = InputCfg()
    transcription: TranscriptionCfg = TranscriptionCfg()
    captions: CaptionsCfg = CaptionsCfg()
    emphasis_words: list[str] = Field(default_factory=list)
    emphasis_max_per_minute: int = Field(10, ge=0)
    emphasis_min_gap_s: float = Field(3.0, ge=0)
    vocabulary: list[str] = Field(default_factory=list)
    pacing: PacingCfg = PacingCfg()
    grade: GradeCfg = GradeCfg()
    timeline_card: bool = True
    chapters: bool = False                         # YouTube chapters from signposts ("First...", "Next...")
    timeline_triggers: list[str] = Field(default_factory=list)
    end_card: EndCardCfg = EndCardCfg()
    audio: AudioCfg = AudioCfg()
    reframe: ReframeCfg = ReframeCfg()
    paths: PathsCfg = PathsCfg()

    def resolve(self, rel: str | None) -> Path | None:
        """Turn a repo-relative config path into an absolute one."""
        return None if rel is None else (repo_root() / rel).resolve()


class ConfigError(Exception):
    pass


TUTORIAL_CONFIG = "config.tutorial.yaml"


def config_for(video: Path, explicit: Path | None = None) -> Config:
    """Explicit --config wins; videos in a `tutorials` folder use config.tutorial.yaml; else config.yaml."""
    if explicit is None and video.parent.name == "tutorials":
        return load_config(repo_root() / TUTORIAL_CONFIG)
    return load_config(explicit)


def config_for_job(job_id: str, explicit: Path | None = None) -> Config:
    """Re-rendering a tutorial job uses the tutorial style unless --config says otherwise."""
    if explicit is None and job_id.endswith("-tutorial"):
        return load_config(repo_root() / TUTORIAL_CONFIG)
    return load_config(explicit)


def load_config(path: Path | None = None) -> Config:
    """config.yaml, or HOOK_EDITOR_CONFIG (repo-relative or absolute), or an explicit path."""
    import os

    if path is None and os.environ.get("HOOK_EDITOR_CONFIG"):
        env = Path(os.environ["HOOK_EDITOR_CONFIG"])
        path = env if env.is_absolute() else repo_root() / env
    path = path or repo_root() / "config.yaml"
    try:
        raw = yaml.safe_load(path.read_text()) or {}
    except FileNotFoundError as e:
        raise ConfigError(f"Config file not found: {path}") from e
    except yaml.YAMLError as e:
        raise ConfigError(f"{path} is not valid YAML: {e}") from e
    try:
        return Config.model_validate(raw)
    except ValidationError as e:
        lines = [f"{path} has invalid settings:"]
        for err in e.errors():
            key = ".".join(str(p) for p in err["loc"])
            lines.append(f"  - {key}: {err['msg']}")
        raise ConfigError("\n".join(lines)) from e
