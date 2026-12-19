"""Stage 3 - transcribe: words with timestamps.

faster-whisper (CPU int8) recognises the words; WhisperX (wav2vec2 forced alignment) then
re-times them, which is much tighter than Whisper's own word timestamps. Words the aligner
cannot place (typically digits like "2019") keep Whisper's timing, clamped between neighbours.
Config `vocabulary` is used as the initial prompt and as a post-pass fixer.
"""

from __future__ import annotations

import difflib
import logging
from pathlib import Path

from ..config import Config
from ..text import norm, trailing_punct, verbalize

log = logging.getLogger("hook_editor")
MIN_WORD_S = 0.04
BRIDGE_FRAMES = 8   # 80 ms of near-silence is a closure, not the end of the word


def transcribe(audio: Path, cfg: Config) -> dict:
    from faster_whisper import WhisperModel

    tc = cfg.transcription
    model = WhisperModel(tc.model, device="cpu", compute_type="int8")
    prompt = ", ".join(cfg.vocabulary) if cfg.vocabulary else None
    segments, info = model.transcribe(
        str(audio), language=tc.language, word_timestamps=True, initial_prompt=prompt,
        beam_size=5, condition_on_previous_text=False,
    )
    segments = list(segments)
    words = [
        {"word": w.word.strip(), "start": float(w.start), "end": float(w.end),
         "confidence": round(float(w.probability), 3)}
        for s in segments for w in (s.words or []) if w.word.strip()
    ]
    aligned = 0
    if tc.align and words:
        try:
            aligned = align_whisperx(audio, segments, info.language, words)
        except Exception as e:  # alignment is an improvement, never a hard requirement
            log.warning("WhisperX alignment unavailable for '%s' (%s) - using Whisper word timings",
                        info.language, e)
    fix_order(words)
    refine_ends(words, audio)
    words = apply_vocabulary(words, cfg.vocabulary)
    for w in words:
        w["start"], w["end"] = round(w["start"], 3), round(w["end"], 3)
    return {
        "language": info.language,
        "model": tc.model,
        "aligned_words": aligned,
        "words": words,
    }


def align_whisperx(audio: Path, segments, language: str, words: list[dict]) -> int:
    """Re-time words in-place with WhisperX forced alignment. Returns how many were re-timed.

    The aligner only knows letters, so each word is sent in its spoken form ("2019" ->
    "twenty nineteen") and the timings of its spoken tokens are mapped back onto it.
    """
    import whisperx

    wav = whisperx.load_audio(str(audio))
    model_a, meta = whisperx.load_align_model(language_code=language, device="cpu")
    # assign our words to Whisper segments by time, then build spoken text per segment
    seg_words: list[list[int]] = [[] for _ in segments]
    for i, w in enumerate(words):
        mid = (w["start"] + w["end"]) / 2
        k = min(range(len(segments)), key=lambda j: 0 if segments[j].start <= mid <= segments[j].end
                else min(abs(mid - segments[j].start), abs(mid - segments[j].end)))
        seg_words[k].append(i)
    spoken = {i: verbalize(words[i]["word"]).split() or [norm(words[i]["word"]) or "a"] for i in range(len(words))}
    inputs, owners = [], []
    for seg, idx in zip(segments, seg_words):
        if not idx:
            continue
        tokens, own = [], []
        for i in idx:
            tokens += spoken[i]
            own += [i] * len(spoken[i])
        inputs.append({"start": seg.start, "end": seg.end, "text": " ".join(tokens)})
        owners.append(own)
    result = whisperx.align(inputs, model_a, meta, wav, "cpu", return_char_alignments=False)

    spans: dict[int, list[float]] = {}
    for seg_out, own in zip(result["segments"], owners):
        out_words = seg_out.get("words", [])
        if len(out_words) != len(own):  # tokenisation mismatch: skip this segment, keep Whisper times
            log.debug("alignment token count mismatch (%d vs %d)", len(out_words), len(own))
            continue
        for aw, i in zip(out_words, own):
            if "start" in aw and "end" in aw:
                sp = spans.setdefault(i, [aw["start"], aw["end"]])
                sp[0], sp[1] = min(sp[0], aw["start"]), max(sp[1], aw["end"])
    for i, (a, b) in spans.items():
        words[i]["start"], words[i]["end"] = float(a), float(b)
    return len(spans)


def refine_ends(words: list[dict], audio: Path, max_extend: float = 0.5) -> None:
    """Aligners end words early (especially before a pause); extend each word end through the
    audio while it is still clearly above the noise floor, never into the next word."""
    import numpy as np
    import soundfile as sf

    y, sr = sf.read(str(audio), dtype="float32", always_2d=False)
    hop = int(0.01 * sr)
    n = len(y) // hop
    if n == 0:
        return
    frames = y[: n * hop].reshape(n, hop)
    db = 20 * np.log10(np.sqrt((frames ** 2).mean(axis=1)) + 1e-9)
    floor = float(np.percentile(db, 10))
    speech = float(np.percentile(db, 80))
    thresh = max(floor + 12.0, speech - 30.0)
    for i, w in enumerate(words):
        limit = words[i + 1]["start"] - 0.01 if i + 1 < len(words) else w["end"] + max_extend
        limit = min(limit, w["end"] + max_extend)
        f = int(w["end"] / 0.01)
        end_f = min(int(limit / 0.01), n)
        last_voiced = f - 1
        # walk forward; bridge short dips (stop-consonant closures like the "p" in "slips")
        while f < end_f and f - last_voiced <= BRIDGE_FRAMES:
            if db[f] > thresh:
                last_voiced = f
            f += 1
        w["end"] = max(w["end"], min(limit, (last_voiced + 1) * 0.01))


def fix_order(words: list[dict]) -> None:
    """Guarantee start < end and no overlaps (unaligned words can collide with aligned neighbours)."""
    for i, w in enumerate(words):
        if i > 0 and w["start"] < words[i - 1]["end"]:
            w["start"] = words[i - 1]["end"]
        if i + 1 < len(words) and w["end"] > words[i + 1]["start"]:
            w["end"] = max(w["start"] + MIN_WORD_S, words[i + 1]["start"])
        if w["end"] - w["start"] < MIN_WORD_S:
            w["end"] = w["start"] + MIN_WORD_S


def apply_vocabulary(words: list[dict], vocab: list[str], threshold: float = 0.85) -> list[dict]:
    """Fix brand names / spellings: 'nova grip' or 'Novagripp' -> 'Novagrip' (merging words if needed)."""
    if not vocab:
        return words
    out = list(words)
    for term in vocab:
        t = norm(term)
        if len(t) < 3:
            continue
        i = 0
        while i < len(out):
            best = None
            for n in (1, 2, 3):
                window = out[i:i + n]
                if len(window) < n:
                    break
                joined = "".join(norm(w["word"]) for w in window)
                ratio = 1.0 if joined == t else difflib.SequenceMatcher(None, joined, t).ratio()
                if ratio >= threshold and (best is None or ratio > best[1]):
                    best = (n, ratio)
            if best:
                n = best[0]
                window = out[i:i + n]
                merged = {
                    "word": term + trailing_punct(window[-1]["word"]),
                    "start": window[0]["start"], "end": window[-1]["end"],
                    "confidence": min(w["confidence"] for w in window),
                }
                if merged["word"] != window[0]["word"] or n > 1:
                    log.info("vocabulary: %r -> %r", " ".join(w["word"] for w in window), merged["word"])
                out[i:i + n] = [merged]
            i += 1
    return out
