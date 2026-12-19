from hook_editor.stages.transcribe import apply_vocabulary
from hook_editor.text import bare, lemma, norm, verbalize


def test_verbalize_numbers():
    assert verbalize("2019,") == "twenty nineteen"
    assert verbalize("2005") == "two thousand five"
    assert verbalize("1990s") == "nineteen ninetys"
    assert verbalize("10x.") == "ten x"
    assert verbalize("$1.5M") == "one point five million dollars"
    assert verbalize("90%") == "ninety percent"
    assert verbalize("1,000") == "one thousand"
    assert verbalize("40") == "forty"
    assert verbalize("Novagrip,") == "novagrip"


def test_norm_bare_lemma():
    assert norm("Novagrip,") == "novagrip"
    assert bare("“$1M,”") == "$1M"
    assert lemma("Socks") == "sock" and lemma("friend's") == "friend" and lemma("cities") == "city"
    assert lemma("business") == "business"


def _w(word, s, e, c=0.9):
    return {"word": word, "start": s, "end": e, "confidence": c}


def test_vocabulary_merges_split_brand():
    words = [_w("built", 0, 0.3), _w("Nova", 0.35, 0.6), _w("grip,", 0.6, 0.9, 0.5), _w("a", 1.0, 1.1)]
    out = apply_vocabulary(words, ["Novagrip"])
    assert [w["word"] for w in out] == ["built", "Novagrip,", "a"]
    assert out[1]["start"] == 0.35 and out[1]["end"] == 0.9 and out[1]["confidence"] == 0.5


def test_vocabulary_fixes_spelling_and_case():
    out = apply_vocabulary([_w("novagripp.", 0, 1)], ["Novagrip"])
    assert out[0]["word"] == "Novagrip."


def test_vocabulary_leaves_other_words():
    words = [_w("grip", 0, 0.3), _w("never", 0.4, 0.7)]
    assert apply_vocabulary(words, ["Novagrip"]) == words
