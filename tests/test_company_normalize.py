"""Тесты нормализации названий компаний."""

from app.clustering.normalize import company_key, normalize_company


def test_strip_legal_form_and_quotes():
    assert normalize_company('ООО «Ромашка»') == "Ромашка"
    assert normalize_company('ПАО "Газпром"') == "Газпром"
    assert normalize_company("АО Сбербанк") == "Сбербанк"


def test_plain_name_unchanged():
    assert normalize_company("Яндекс") == "Яндекс"


def test_empty_and_only_legal_form():
    assert normalize_company(None) is None
    assert normalize_company("   ") is None
    assert normalize_company("ООО") is None


def test_company_key_is_case_insensitive():
    assert company_key("Газпром") == company_key("ГАЗПРОМ")
    assert company_key(None) is None
