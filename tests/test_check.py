"""Правила, по которым check.py засчитывает запрос."""

import check

FILMS = [
    {"id": "c-1", "title": "Короткая комедия", "minutes": 85, "year": 2015,
     "genres": ["комедия"], "languages": ["русский"]},
    {"id": "c-2", "title": "Длинная комедия", "minutes": 150, "year": 2015,
     "genres": ["комедия"], "languages": ["русский"]},
]
SHORT_COMEDY = {"conditions": {"must_genres": ["комедия"], "max_minutes": 120}}


def test_conditions_pass_when_every_film_fits():
    """Все показанные фильмы подходят под условия: запрос пройден."""
    assert check.passed(SHORT_COMEDY, "ok", ["c-1"], FILMS) is True


def test_conditions_fail_on_one_wrong_film():
    """Один фильм из показанных длиннее двух часов: запрос не пройден."""
    assert check.passed(SHORT_COMEDY, "ok", ["c-1", "c-2"], FILMS) is False


def test_conditions_need_ok_outcome():
    """no_match на запрос, под который есть фильмы, не засчитывается."""
    assert check.passed(SHORT_COMEDY, "no_match", [], FILMS) is False


def test_without_expectation_nothing_to_check():
    assert check.passed(None, "ok", ["c-1"], FILMS) is None
