"""Stage 2 - normalize: constant-frame-rate 8-bit Rec.709 proxy + loudness-normalised mono voice.

Handles: rotation (ffmpeg auto-rotates), variable frame rate, 10-bit, HDR (tone-mapped),
log footage (camera LUT from config.input.input_lut), audio/video start offsets.
"""

from __future__ import annotations

from pathlib import Path

from ..config import Config
from ..media import ffmpeg, loudnorm_filter, loudnorm_measure

VOICE_SR = 48000
VOICE_LUFS = -16.0      # voice level for analysis/mix; the final mix is normalised to audio.target_lufs
MAX_LONG_SIDE = 3840


def video_filter(probe: dict, cfg: Config) -> str:
    v = probe["video"]
    chain: list[str] = []
    if v["hdr"]:
        chain.append(
            "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
            f"tonemap={cfg.input.tonemap}:desat=0,zscale=t=bt709:m=bt709:r=tv"
        )
    lut = cfg.resolve(cfg.input.input_lut)
    if lut is not None:
        if not lut.is_file():
            raise FileNotFoundError(f"config input.input_lut points to a missing file: {lut}")
        chain.append(f"lut3d=file='{lut}'")
    w, h = v["display_width"], v["display_height"]
    cap = min(MAX_LONG_SIDE, cfg.input.proxy_max_side)
    if max(w, h) > cap:
        chain.append(f"scale={cap}:-2" if w >= h else f"scale=-2:{cap}")
    chain.append(f"fps={cfg.output.fps}")
    chain.append("format=yuv420p")
    return ",".join(chain)


def normalize(src: Path, probe: dict, cfg: Config, proxy_out: Path, voice_out: Path) -> dict:
    vf = video_filter(probe, cfg)
    ffmpeg("-i", str(src), "-map", "0:v:0", "-an", "-vf", vf,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-g", str(cfg.output.fps // 2),
           "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
           "-movflags", "+faststart", str(proxy_out), what="video normalize")

    # keep audio in sync with video when the streams start at different times
    offset = probe["audio"]["start_time"] - probe["video"]["start_time"]
    pre = ""
    if offset > 0.001:
        pre = f"adelay={int(offset * 1000)}:all=1,"
    elif offset < -0.001:
        pre = f"atrim=start={-offset:.4f},asetpts=PTS-STARTPTS,"
    pre += "aformat=channel_layouts=mono,"
    m = loudnorm_measure(src, VOICE_LUFS, pre)
    ln = loudnorm_filter(m, VOICE_LUFS)
    ffmpeg("-i", str(src), "-map", "0:a:0", "-af", pre + ln, "-ar", str(VOICE_SR), "-ac", "1",
           "-c:a", "pcm_s16le", str(voice_out), what="voice extract")
    return {"video_filter": vf, "audio_offset_s": round(offset, 4),
            "voice_input_lufs": float(m["input_i"]), "voice_target_lufs": VOICE_LUFS}
