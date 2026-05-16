from app.services.content import resolve_content
from app.services.entries import normalize_slug, slugify


def test_resolve_direct_locale():
    translations = [
        {"locale": "yo", "status": "CANONICAL", "headline": "Y", "body": {}},
        {"locale": "en", "status": "CANONICAL", "headline": "E", "body": {}},
    ]
    r = resolve_content(translations, "en")
    assert r is not None
    assert r["locale"] == "en"
    assert r["is_fallback"] is False


def test_resolve_fallback_to_yo():
    translations = [
        {"locale": "yo", "status": "CANONICAL", "headline": "Y", "body": {}},
    ]
    r = resolve_content(translations, "en")
    assert r is not None
    assert r["locale"] == "yo"
    assert r["is_fallback"] is True


def test_resolve_never_falls_back_to_english():
    translations = [
        {"locale": "en", "status": "CANONICAL", "headline": "E", "body": {}},
    ]
    r = resolve_content(translations, "fr")
    assert r is None


def test_slugify_uses_first_three_words_without_diacritics():
    text = "Ka guyan ninu ewe, ka sebé sìnu épo ẹ̀pà, eniti o yo ma yo."

    assert slugify(text) == "ka-guyan-ninu"


def test_normalize_slug_keeps_custom_slug_words_without_diacritics():
    text = "Àkọ́lé Tí Mo Fẹ́"

    assert normalize_slug(text) == "akole-ti-mo-fe"
