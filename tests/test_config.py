from pathlib import Path

import pytest

from hook_editor.config import ConfigError, load_config


def test_repo_config_loads():
    cfg = load_config()
    assert cfg.output.sizes == {"9:16": (1080, 1920), "4:5": (1080, 1350), "1:1": (1080, 1080), "16:9": (1920, 1080)}
    assert cfg.pacing.punch_in_levels[0] == 1.0
    assert cfg.resolve(cfg.grade.lut).is_file(), "shipped neutral LUT should exist"
    assert cfg.resolve(cfg.captions.font).is_file(), "shipped Inter font should exist"


def test_empty_config_uses_defaults(tmp_path: Path):
    p = tmp_path / "c.yaml"
    p.write_text("")
    cfg = load_config(p)
    assert cfg.captions.color == "#FFFFFF"
    assert cfg.end_card.background == "#1F4BFF"


def test_partial_section_keeps_other_defaults(tmp_path: Path):
    p = tmp_path / "c.yaml"
    p.write_text("captions:\n  size_px: 80\n")
    cfg = load_config(p)
    assert cfg.captions.size_px == 80
    assert cfg.captions.color == "#FFFFFF"


def test_error_names_the_setting(tmp_path: Path):
    p = tmp_path / "c.yaml"
    p.write_text("pacing:\n  punch_in_levels: [1.0, 3.0]\n")
    with pytest.raises(ConfigError, match="pacing.punch_in_levels"):
        load_config(p)


def test_typo_key_rejected(tmp_path: Path):
    p = tmp_path / "c.yaml"
    p.write_text("pacing:\n  target_shot: 0.8\n")
    with pytest.raises(ConfigError, match="pacing.target_shot"):
        load_config(p)


def test_16x9(tmp_path: Path):
    p = tmp_path / "c.yaml"
    p.write_text('output:\n  formats: ["16:9", "16:9"]\n')
    assert load_config(p).output.sizes == {"16:9": (1920, 1080)}
