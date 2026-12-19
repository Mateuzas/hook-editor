"""Stage 1 - probe: what is this file? Fails clearly when it can't be edited."""

from __future__ import annotations

from pathlib import Path

from ..media import MediaError, ffprobe, parse_rate

HDR_TRANSFERS = {"smpte2084", "arib-std-b67"}


class ProbeError(MediaError):
    pass


def _rotation(v: dict) -> int:
    rot = 0.0
    for sd in v.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = float(sd["rotation"])
    if not rot and "rotate" in (v.get("tags") or {}):
        rot = -float(v["tags"]["rotate"])
    # ffprobe reports display-matrix rotation counter-clockwise; normalise to clockwise 0/90/180/270
    return int(round(-rot)) % 360


def _bit_depth(v: dict) -> int:
    raw = v.get("bits_per_raw_sample")
    if raw and str(raw).isdigit():
        return int(raw)
    pf = v.get("pix_fmt", "")
    for depth in (16, 12, 10):
        if str(depth) in pf:
            return depth
    return 8


def probe(src: Path) -> dict:
    info = ffprobe(src)
    streams = info.get("streams", [])
    v = next((s for s in streams if s["codec_type"] == "video" and
              not (s.get("disposition") or {}).get("attached_pic")), None)
    a = next((s for s in streams if s["codec_type"] == "audio"), None)
    if v is None:
        raise ProbeError(f"{src.name}: no video stream found.")
    if a is None:
        raise ProbeError(
            f"{src.name} has no audio track. The edit is driven by the speaker's voice - "
            "export the clip with its audio (or mux the separately recorded voice in) and try again."
        )
    rot = _rotation(v)
    w, h = int(v["width"]), int(v["height"])
    disp_w, disp_h = (h, w) if rot in (90, 270) else (w, h)
    avg = parse_rate(v.get("avg_frame_rate"))
    real = parse_rate(v.get("r_frame_rate"))
    transfer = v.get("color_transfer") or "unknown"
    return {
        "file": src.name,
        "duration_s": float(info["format"].get("duration") or v.get("duration") or 0),
        "video": {
            "codec": v.get("codec_name"),
            "width": w, "height": h,
            "display_width": disp_w, "display_height": disp_h,
            "rotation": rot,
            "fps": round(avg or real, 4),
            "vfr": bool(avg and real and abs(avg - real) > 0.01),
            "pix_fmt": v.get("pix_fmt"),
            "bit_depth": _bit_depth(v),
            "color_transfer": transfer,
            "color_primaries": v.get("color_primaries") or "unknown",
            "hdr": transfer in HDR_TRANSFERS,
            "start_time": float(v.get("start_time") or 0),
        },
        "audio": {
            "codec": a.get("codec_name"),
            "sample_rate": int(a.get("sample_rate") or 0),
            "channels": int(a.get("channels") or 0),
            "start_time": float(a.get("start_time") or 0),
        },
    }
