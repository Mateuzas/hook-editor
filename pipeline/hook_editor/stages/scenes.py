"""Scene detection on the proxy + sharp still extraction for the timeline interstitial cards."""

from __future__ import annotations

from pathlib import Path

MIN_CANDIDATES = 6
SAMPLES_PER_RANGE = 7


def detect_scenes(proxy: Path, fps: int) -> list[dict]:
    from scenedetect import ContentDetector, detect

    scenes = detect(str(proxy), ContentDetector(threshold=27.0), show_progress=False)
    out = [{"start_frame": s.get_frames(), "end_frame": e.get_frames()} for s, e in scenes]
    if not out:  # one continuous shot
        import cv2
        n = int(cv2.VideoCapture(str(proxy)).get(cv2.CAP_PROP_FRAME_COUNT))
        out = [{"start_frame": 0, "end_frame": n}]
    for s in out:
        s["start"] = round(s["start_frame"] / fps, 3)
        s["end"] = round(s["end_frame"] / fps, 3)
    return out


def _ranges(scenes: list[dict]) -> list[tuple[int, int, int]]:
    """(scene index, start frame, end frame); split the longest until we have enough ranges."""
    rs = [(i, s["start_frame"], s["end_frame"]) for i, s in enumerate(scenes)]
    while len(rs) < MIN_CANDIDATES:
        k = max(range(len(rs)), key=lambda j: rs[j][2] - rs[j][1])
        i, a, b = rs[k]
        if b - a < 2 * SAMPLES_PER_RANGE:
            break
        mid = (a + b) // 2
        rs[k:k + 1] = [(i, a, mid), (i, mid, b)]
    return rs


def extract_stills(proxy: Path, scenes: list[dict], out_dir: Path, fps: int) -> list[dict]:
    """Sharpest frame (Laplacian variance) from each scene range, saved as JPEG."""
    import cv2

    out_dir.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(proxy))
    stills = []
    for n, (scene, a, b) in enumerate(_ranges(scenes)):
        margin = max(1, (b - a) // 10)  # avoid frames right at a cut
        best = None
        for k in range(SAMPLES_PER_RANGE):
            f = a + margin + (b - a - 2 * margin) * k // max(1, SAMPLES_PER_RANGE - 1)
            cap.set(cv2.CAP_PROP_POS_FRAMES, f)
            ok, img = cap.read()
            if not ok:
                continue
            gray = cv2.cvtColor(cv2.resize(img, (640, int(640 * img.shape[0] / img.shape[1]))), cv2.COLOR_BGR2GRAY)
            sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            if best is None or sharp > best[0]:
                best = (sharp, f, img)
        if best is None:
            continue
        sharp, f, img = best
        h, w = img.shape[:2]
        scale = min(1.0, 1080 / max(h, w))
        if scale < 1:
            img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
        name = f"still_{n:02d}.jpg"
        cv2.imwrite(str(out_dir / name), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
        stills.append({"path": f"stills/{name}", "scene": scene, "frame": f,
                       "time": round(f / fps, 3), "sharpness": round(sharp, 1)})
    cap.release()
    return stills
