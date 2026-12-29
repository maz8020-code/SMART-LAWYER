from __future__ import annotations

import re

_TASHKEEL_RE = re.compile(r"[\u0617-\u061A\u064B-\u0652\u0670\u0640]")
_ALEF_RE = re.compile(r"[\u0622\u0623\u0625\u0671]")
_WS_RE = re.compile(r"\s+")


def normalize_arabic(text: str | None) -> str:
    """Normalize Arabic/Latin text for typo-tolerant fuzzy legal search."""
    if not text:
        return ""
    s = _TASHKEEL_RE.sub("", text)
    s = _ALEF_RE.sub("ا", s)
    s = s.replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    s = _WS_RE.sub(" ", s).strip().lower()
    return s


def arabic_matches(query: str, *fields: str | None) -> bool:
    """Return True if all normalized query tokens appear across the combined fields."""
    nq = normalize_arabic(query)
    if not nq:
        return True
    tokens = [t for t in nq.split(" ") if t]
    haystack = " ".join(normalize_arabic(f) for f in fields if f)
    return all(tok in haystack for tok in tokens)
