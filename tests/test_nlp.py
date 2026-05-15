from app.nlp import build_normalized_forms, fold_for_search


def test_fold_strips_tone():
    assert fold_for_search("àwọ") == "awo"


def test_build_normalized_forms_includes_query_fold():
    forms = build_normalized_forms("àwọ")
    assert "awo" in forms
