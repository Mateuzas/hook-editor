"""YouTube chapters from the speaker's signposts."""

import subprocess
from pathlib import Path

from hook_editor.stages.chapters import chapters_txt, ffmetadata, find_chapters
from tests.helpers import needs_ffmpeg


def talk(*sentences_at: tuple[float, str]):
    """Words for sentences starting at given times (0.3 s per word)."""
    out = []
    for t, s in sentences_at:
        for k, w in enumerate(s.split()):
            out.append({"word": w, "start": t + k * 0.3, "end": t + k * 0.3 + 0.25})
    return out


TUTORIAL = talk(
    (0, "Hi, today I will show you how to wear the sock."),
    (20, "First, turn the sock inside out."),
    (50, "Now this part is important."),               # "now" is not a step word
    (28, "Next you will see why."),                     # step word, but only 8 s after "First": no
    (80, "Next, slide your foot in slowly."),
    (110, "It should feel snug."),
    (140, "Okay so step two, pull the heel up."),
    (200, "Finally, fold the cuff over twice."),
    (290, "Thanks for watching."),
)


def test_chapters_from_signposts():
    ch = find_chapters(TUTORIAL, 300)
    assert [c["title"] for c in ch] == ["Intro", "Turn the sock inside out", "Slide your foot in slowly",
                                        "Step two", "Fold the cuff over twice"]
    assert ch[0]["start"] == 0
    assert ch[1]["start"] >= 10                                          # YouTube minimum after 0:00
    assert all(b["start"] - a["start"] >= 12 for a, b in zip(ch[1:], ch[2:]))


def test_titles_dont_end_mid_phrase():
    ch = find_chapters(talk((0, "Hello."), (20, "Step 2 is all about the heel."),
                            (40, "First, wrap the strap around the back of your ankle."), (80, "Bye.")), 90)
    assert [c["title"] for c in ch] == ["Intro", "Step 2 is all about the heel", "Wrap the strap around the back"]


def test_too_few_means_none():
    assert find_chapters(talk((0, "Hello there."), (60, "First, open the box."), (100, "That is all.")), 120) == []


def test_description_text_and_hours():
    txt = chapters_txt([{"start": 0, "title": "Intro"}, {"start": 75.4, "title": "Slide it on"},
                        {"start": 3725, "title": "Wrap up"}])
    assert txt == "0:00 Intro\n1:15 Slide it on\n1:02:05 Wrap up\n"


@needs_ffmpeg
def test_chapters_end_up_in_the_mp4(tmp_path: Path):
    from hook_editor.stages.render import mux

    v, a, meta, out = tmp_path / "v.mp4", tmp_path / "a.wav", tmp_path / "c.ffmeta", tmp_path / "out.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:r=30:d=6", "-c:v", "libx264",
                    str(v)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "6", str(a)],
                   check=True)
    meta.write_text(ffmetadata([{"start": 0, "title": "Intro"}, {"start": 2, "title": "Step one; go"},
                                {"start": 4, "title": "Done"}], 6))
    mux(v, a, out, meta)
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "chapter=start_time:chapter_tags=title",
                        "-of", "csv=p=0", str(out)], capture_output=True, text=True, check=True)
    assert r.stdout.split() == ["0.000000,Intro", "2.000000,Step", "one;", "go", "4.000000,Done"]
