"""Stage 9 - reframe: where to crop when the source aspect differs from the output (16:9 -> 9:16).

Face-aware: OpenCV's YuNet face detector samples the proxy a few times per second;
the largest face's centre is tracked, gaps are filled, and the track is median-smoothed. Each main
shot then gets one crop centre (a moving crop inside a 0.8 s shot looks jittery), and consecutive
shots only move the crop when the face really moved (dead zone), so the framing feels locked off.
Without faces (or with face_aware off) everything stays centred.
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np

MODEL_DIR = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "hook-editor"
YUNET_URL = "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
YUNET_SHA256 = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
SCORE_THRESHOLD = 0.8

SAMPLE_EVERY_S = 0.25
DETECT_WIDTH = 640
MEDIAN_WINDOW = 5
DEAD_ZONE = 0.06          # crop only moves between shots if the face moved more than this (fraction)
DEFAULT_FOCUS = (0.5, 0.4)


def ensure_face_model() -> Path:
    """YuNet face detector (MIT, OpenCV Zoo), downloaded once into the models volume."""
    import hashlib
    import urllib.request

    path = MODEL_DIR / "face_detection_yunet_2023mar.onnx"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        urllib.request.urlretrieve(YUNET_URL, tmp)
        tmp.rename(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != YUNET_SHA256:
        path.unlink()
        raise RuntimeError(f"face model download is corrupt (sha256 {digest}); run again to re-download")
    return path


def detect_faces(proxy: Path, fps: int) -> list[dict]:
    """[{frame, x, y, size}] - centre and height of the largest face, normalised 0..1."""
    import cv2

    cap = cv2.VideoCapture(str(proxy))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    scale = DETECT_WIDTH / w
    size = (DETECT_WIDTH, int(round(h * scale)))
    det = cv2.FaceDetectorYN.create(str(ensure_face_model()), "", size, SCORE_THRESHOLD, 0.3, 20)
    step = max(1, round(SAMPLE_EVERY_S * fps))
    out = []
    for f in range(0, n, step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, f)
        ok, img = cap.read()
        if not ok:
            break
        _, faces = det.detect(cv2.resize(img, size))
        if faces is not None and len(faces):
            x, y, fw, fh = max(faces, key=lambda r: r[2] * r[3])[:4]
            out.append({"frame": f, "x": float((x + fw / 2) / size[0]), "y": float((y + fh / 2) / size[1]),
                        "size": float(fh / size[1])})
    cap.release()
    return out


def smooth_track(samples: list[dict], window: int = MEDIAN_WINDOW) -> list[dict]:
    """Median-smooth x/y over neighbouring samples (kills single-frame false positives)."""
    if not samples:
        return []
    xs = np.array([s["x"] for s in samples])
    ys = np.array([s["y"] for s in samples])
    k = window // 2
    out = []
    for i, s in enumerate(samples):
        a, b = max(0, i - k), min(len(samples), i + k + 1)
        out.append({**s, "x": float(np.median(xs[a:b])), "y": float(np.median(ys[a:b]))})
    return out


def focus_for_range(track: list[dict], a: int, b: int) -> tuple[float, float] | None:
    """Median face centre for source frames [a, b), or the nearest sample if none inside."""
    if not track:
        return None
    inside = [s for s in track if a <= s["frame"] < b]
    if not inside:
        mid = (a + b) / 2
        nearest = min(track, key=lambda s: abs(s["frame"] - mid))
        if abs(nearest["frame"] - mid) > 2 * (b - a) + 60:   # too far away to trust
            return None
        inside = [nearest]
    return float(np.median([s["x"] for s in inside])), float(np.median([s["y"] for s in inside]))


def shot_focus(shots: list[dict], track: list[dict]) -> dict[str, dict]:
    """{shot id: {x, y}} for main shots, with a dead zone between consecutive shots."""
    out: dict[str, dict] = {}
    prev: tuple[float, float] | None = None
    for s in shots:
        if s["kind"] != "main":
            continue
        f = focus_for_range(track, s["source_start"], s["source_start"] + (s["end"] - s["start"]))
        if f is None:
            f = prev or DEFAULT_FOCUS
        elif prev is not None and abs(f[0] - prev[0]) < DEAD_ZONE and abs(f[1] - prev[1]) < DEAD_ZONE:
            f = prev
        prev = f
        out[s["id"]] = {"x": round(min(1.0, max(0.0, f[0])), 4), "y": round(min(1.0, max(0.0, f[1])), 4)}
    return out


def reframe(proxy: Path, fps: int, face_aware: bool, needs_crop: bool) -> dict:
    if not (face_aware and needs_crop):
        return {"face_aware": False, "reason": "disabled" if not face_aware else "no crop needed", "track": []}
    raw = detect_faces(proxy, fps)
    return {"face_aware": True, "samples": len(raw), "track": smooth_track(raw)}
