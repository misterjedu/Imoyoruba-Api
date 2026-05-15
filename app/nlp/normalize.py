"""Yorùbá search normalization (rule-based v1)."""

import re
import unicodedata

# Map stripped base vowels to common toned variants for query expansion (v1 heuristic).
VOWEL_VARIANTS: dict[str, list[str]] = {
    "a": ["a", "á", "à", "ā"],
    "e": ["e", "é", "è", "ē", "ẹ", "ẹ́", "ẹ̀"],
    "i": ["i", "í", "ì", "ī"],
    "o": ["o", "ó", "ò", "ō", "ọ", "ọ́", "ọ̀"],
    "u": ["u", "ú", "ù", "ū"],
}


def normalize_nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def strip_diacritics(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text)
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn")


def fold_for_search(text: str) -> str:
    """Lowercase ASCII-folded form for indexing."""
    return strip_diacritics(normalize_nfc(text)).lower()


def _expand_query_variants(query: str) -> list[str]:
    """Expand a stripped query into toned variant keys (bounded)."""
    q = fold_for_search(query).strip()
    if not q:
        return []
    forms = {q}
    for i, ch in enumerate(q):
        if ch not in VOWEL_VARIANTS:
            continue
        new_forms: set[str] = set()
        for base in forms:
            for variant in VOWEL_VARIANTS[ch]:
                new_forms.add(base[:i] + variant + base[i + 1 :])
        forms = new_forms
        if len(forms) > 64:
            break
    return list(forms)[:32]


def build_normalized_forms(*texts: str) -> list[str]:
    """Build search index normalized forms from headline/body fragments."""
    out: set[str] = set()
    for raw in texts:
        if not raw:
            continue
        folded = fold_for_search(raw)
        out.add(folded)
        for token in re.findall(r"[\w\u0300-\u036f]+", folded, flags=re.UNICODE):
            if len(token) >= 2:
                out.update(_expand_query_variants(token))
    return sorted(out)
