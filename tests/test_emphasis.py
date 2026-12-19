from hook_editor.config import Config
from hook_editor.stages.emphasis import pick_emphasis
from tests.helpers import fixture_config, needs_fixture, truth


def _words(text, step=1.0):
    return [{"word": w, "start": i * step, "end": i * step + 0.5} for i, w in enumerate(text.split())]


def test_priorities_and_reasons():
    cfg = Config(emphasis_words=["ruthless"], vocabulary=["Novagrip"], emphasis_min_gap_s=0)
    words = _words("We were ruthless. Novagrip grew 90% since 2019 in San Francisco.")
    got = {u["text"]: u["reason"] for u in pick_emphasis(words, cfg, 60)["units"]}
    assert got == {"ruthless": "config", "Novagrip": "brand", "90%": "money/percent/multiplier",
                   "2019": "number", "San Francisco": "proper noun"}


def test_sentence_start_capitals_are_not_proper_nouns():
    cfg = Config(emphasis_min_gap_s=0)
    got = pick_emphasis(_words("Today we ship. Everyone knows. I agree."), cfg, 60)["units"]
    assert got == []


def test_cap_and_spacing():
    cfg = Config(emphasis_max_per_minute=2, emphasis_min_gap_s=3.0)
    words = _words("we hit 10x then 20x then 30x then 40x", step=1.0)  # numbers at 2,4,6,8 s
    units = pick_emphasis(words, cfg, 60)["units"]
    assert [u["text"] for u in units] == ["10x", "30x"]  # cap 2, and 20x is within 3 s of 10x


@needs_fixture
def test_fixture_picks_year_number_brand():
    t = truth()
    words = [dict(w) for w in t["words"]]
    picked = {u["text"] for u in pick_emphasis(words, fixture_config(), t["duration_s"])["units"]}
    assert {"2019", "10x", "Novagrip"} <= picked
