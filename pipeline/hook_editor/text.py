"""Small text helpers shared by transcription, emphasis and b-roll matching."""

from __future__ import annotations

import re

FILLERS = {"um", "uh", "uhm", "umm", "erm", "er", "ah", "hmm", "mm", "mhm"}
SENTENCE_END = (".", "!", "?")
TRAILING_PUNCT = ",.;:!?…\"'”’)"


def norm(word: str) -> str:
    """Lowercase alphanumerics only: 'Novagrip,' -> 'novagrip', '$1M' -> '1m'."""
    return re.sub(r"[^0-9a-z]", "", word.lower())


def bare(word: str) -> str:
    """Strip surrounding punctuation but keep inner symbols: '“$1M,”' -> '$1M'."""
    return word.strip(" " + TRAILING_PUNCT + "“‘(")


def lemma(word: str) -> str:
    """Very small lemmatiser for keyword matching: lowercase, drop possessive and plural -s."""
    w = norm(word.replace("’", "'").split("'")[0])
    if len(w) > 3 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def trailing_punct(word: str) -> str:
    m = re.search(r"[" + re.escape(TRAILING_PUNCT) + r"]+$", word)
    return m.group(0) if m else ""


# --- number verbalisation (for forced alignment only: aligners know letters, not digits) -------

_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
_SCALE_WORDS = {"k": "thousand", "m": "million", "mm": "million", "b": "billion", "bn": "billion"}


def _int_words(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ("" if n % 10 == 0 else " " + _ONES[n % 10])
    if n < 1000:
        return _ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + _int_words(n % 100))
    for size, name in ((10**9, "billion"), (10**6, "million"), (1000, "thousand")):
        if n >= size:
            rest = n % size
            return _int_words(n // size) + " " + name + ("" if rest == 0 else " " + _int_words(rest))
    return str(n)


def _year_words(n: int) -> str:
    if 2000 <= n <= 2009:
        return "two thousand" + ("" if n == 2000 else " " + _ONES[n - 2000])
    hi, lo = divmod(n, 100)
    return _int_words(hi) + (" hundred" if lo == 0 else (" oh " + _ONES[lo] if lo < 10 else " " + _int_words(lo)))


def verbalize(word: str) -> str:
    """Spoken form of a token, letters and spaces only: '2019' -> 'twenty nineteen',
    '10x' -> 'ten x', '$1.5M' -> 'one point five million dollars', '90%' -> 'ninety percent'.
    Non-numeric words are returned lowercased with punctuation removed."""
    w = bare(word).lower().replace(",", "")
    m = re.fullmatch(r"([$€£]?)(\d+)(?:\.(\d+))?(%|x|k|mm|m|bn|b|st|nd|rd|th|s)?", w)
    if not m:
        return re.sub(r"[^a-z' ]", "", w.replace("-", " ")).strip() or w
    cur, whole, frac, suf = m.groups()
    n = int(whole)
    if not frac and not cur and suf in (None, "s") and 1100 <= n <= 2099:
        spoken = _year_words(n)
    else:
        spoken = _int_words(n) if n < 10**12 else " ".join(_ONES[int(d)] for d in whole)
    if frac:
        spoken += " point " + " ".join(_ONES[int(d)] for d in frac)
    if suf == "%":
        spoken += " percent"
    elif suf == "x":
        spoken += " x"
    elif suf in _SCALE_WORDS:
        spoken += " " + _SCALE_WORDS[suf]
    elif suf == "s":  # "1990s"
        spoken += "s"
    if cur:
        spoken += {"$": " dollars", "€": " euros", "£": " pounds"}[cur]
    return spoken
