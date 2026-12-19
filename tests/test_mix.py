"""Audio: transcript-driven ducking is real and audible, final loudness hits the target."""

import numpy as np
import pytest
import soundfile as sf

from hook_editor.stages.render import SR, duck_envelope, mix_audio
from tests.helpers import FX, fixture_config, needs_ffmpeg, needs_fixture


def _db(x):
    return 20 * np.log10(np.sqrt(np.mean(np.square(x))) + 1e-12)


def test_envelope_levels_and_ramps():
    n = 10 * SR
    env = duck_envelope([{"start": 4.0, "end": 6.0}], n, base_db=-18, duck_db=-8)
    to_db = lambda i: 20 * np.log10(env[int(i * SR)])
    assert to_db(1.0) == pytest.approx(-18, abs=0.01)
    assert to_db(5.0) == pytest.approx(-26, abs=0.01)
    assert to_db(9.0) == pytest.approx(-18, abs=0.01)
    assert np.max(np.abs(np.diff(20 * np.log10(env)))) < 0.01, "no hard level jumps (clicks)"


def test_short_pauses_stay_ducked():
    env = duck_envelope([{"start": 1.0, "end": 2.0}, {"start": 2.3, "end": 3.0}], 5 * SR, -18, -8)
    assert 20 * np.log10(env[int(2.15 * SR)]) == pytest.approx(-26, abs=0.01)


@needs_fixture
@needs_ffmpeg
def test_mix_ducks_music_by_duck_db(tmp_path):
    """Silent voice + music: the music must be ~duck_db quieter while 'speech' happens."""
    cfg = fixture_config()
    # Music alone is ~20 dB under a -14 LUFS mix; at -14 the limiter would (correctly) catch its
    # kicks. A low target keeps the limiter idle so this checks the ducking itself survives.
    cfg.audio.target_lufs = -30
    fps = 30
    sf.write(str(tmp_path / "voice.wav"), np.zeros(12 * SR, np.float32), SR)
    (tmp_path / "media").mkdir()
    (tmp_path / "media" / "music.wav").write_bytes((FX / "music/beat_120bpm.wav").read_bytes())
    timeline = {
        "fps": fps, "durationFrames": 12 * fps,
        "audio": {"voice": {"path": "voice.wav"}, "sfx": [],
                  "music": {"path": "media/music.wav", "gainDb": -18, "duckDb": -8, "fadeOutFrames": 15}},
    }
    words = [{"start": 4.0, "end": 8.0}]
    info = mix_audio(tmp_path, timeline, words, cfg, tmp_path / "mix.wav")
    y, sr = sf.read(str(tmp_path / "mix.wav"))
    open_ = _db(y[int(1.0 * sr):int(3.5 * sr)])      # whole beats (2 s window = 4 beats)
    ducked = _db(y[int(5.0 * sr):int(7.5 * sr)])
    assert open_ - ducked == pytest.approx(8, abs=1.0)
    assert info["lufs"] == pytest.approx(cfg.audio.target_lufs, abs=1.0)
