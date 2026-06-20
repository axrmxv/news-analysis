"""Тесты словарного классификатора отрасли."""

from app.clustering.industry import DictionaryIndustryClassifier

clf = DictionaryIndustryClassifier()


def test_oil_and_gas():
    assert clf.classify("Газпром увеличил добычу газа на скважине") == "нефтегаз"


def test_finance():
    assert clf.classify("Сбербанк сообщил о росте прибыли и акций") == "финансы"


def test_it():
    assert clf.classify("Яндекс выпустил новое приложение и цифровой сервис") == "IT"


def test_unknown_returns_none():
    assert clf.classify("Сегодня в городе прошёл фестиваль воздушных змеев") is None
