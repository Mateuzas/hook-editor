"""Retake detection: keep the last attempt of a restarted / repeated line, never parallel sentences."""

from hook_editor.stages.retakes import detect_retakes, retake_indices


def W(*phrases: str, pause: float = 0.6, gap: float = 0.05, dur: float = 0.25):
    """Words from phrases; a pause between phrases."""
    out, t = [], 0.0
    for p in phrases:
        for w in p.split():
            out.append({"word": w, "start": round(t, 3), "end": round(t + dur, 3)})
            t += dur + gap
        t += pause
    return out


def kept(words):
    cut = retake_indices(words, detect_retakes(words))
    return " ".join(w["word"] for i, w in enumerate(words) if i not in cut)


def test_restart_fragment():
    w = W("So first you open the", "So first you open the box and take out the sock.")
    assert kept(w) == "So first you open the box and take out the sock."
    assert detect_retakes(w)[0]["reason"] == "restart"


def test_repeated_finished_sentence():
    w = W("Press and hold the button.", "Press and hold the button for three seconds.")
    assert kept(w) == "Press and hold the button for three seconds."


def test_sorry_aside_and_fillers_go_too():
    w = W("Now slide your foot", "um sorry, let me redo that.", "Now slide your foot in slowly.")
    assert kept(w) == "Now slide your foot in slowly."


def test_chain_of_attempts_keeps_the_last():
    w = W("The grip pads", "The grip pads face", "The grip pads face down.")
    assert kept(w) == "The grip pads face down."


def test_parallel_sentences_are_kept():
    w = W("You open the box.", "You open the lid.", "Then you pull the tab.", "Then you pull it again.")
    assert kept(w) == " ".join(x["word"] for x in w)
    assert detect_retakes(w) == []


def test_content_between_blocks_a_retake():
    w = W("Turn it inside out", "This helps the grip face outward.", "Turn it inside out first.")
    assert detect_retakes(w) == []


def test_too_far_apart_is_not_a_retake():
    w = W("Put the sock on", pause=25) + [{"word": x, "start": 40 + i * 0.3, "end": 40.25 + i * 0.3}
                                           for i, x in enumerate("Put the sock on again later.".split())]
    assert detect_retakes(w) == []


def test_tighten_drops_retake_audio():
    from hook_editor.config import Config
    from hook_editor.stages.tighten import tighten

    w = W("So first you open the", "So first you open the box.")
    cut = retake_indices(w, detect_retakes(w))
    edl, tight, dropped = tighten({"words": w}, w[-1]["end"] + 0.5, Config(), cut)
    assert [x["word"] for x in tight] == "So first you open the box.".split()
    assert tight[0]["start"] < 0.2, "the kept take moves to the start"
    assert edl.total_frames / 30 < (w[-1]["end"] - w[5]["start"]) + 0.5


def test_without_punctuation():
    """Whisper sometimes returns no punctuation at all: the same decisions must come out."""
    w = W("So first you turn the", "So first you turn the sock inside out",
          "You pull the top up", "You pull the tab back")
    assert kept(w) == "So first you turn the sock inside out You pull the top up You pull the tab back"


def test_swapped_word_is_a_new_sentence():
    w = W("Press the red button now.", "Press the blue button now.",
          "Hold it for five seconds until it beeps", "Hold it for ten seconds until it beeps")
    assert detect_retakes(w) == []


def test_exact_repeat_is_a_retake():
    w = W("Fold the cuff over twice.", "Fold the cuff over twice.")
    assert kept(w) == "Fold the cuff over twice."
