"""Тесты отбора кандидатов без модели (search.py, kino.candidates, kino.pick_big).

    uv run pytest
"""

import json

import pytest
from test_kino import FakeClient, answer

import kino
import search

# Небольшой каталог с разными жанрами, языками, годами и длительностью
FILMS = [
    {"id": "a-1", "title": "Степной батыр", "year": 2012, "minutes": 132,
     "genres": ["исторический", "военный"], "countries": ["Казахстан"],
     "languages": ["казахский"], "description": "Юный батыр собирает войско."},
    {"id": "a-2", "title": "Аул смеётся", "year": 2016, "minutes": 90,
     "genres": ["комедия"], "countries": ["Казахстан"],
     "languages": ["казахский", "русский"], "description": "Родственники спасают гостиницу."},
    {"id": "a-3", "title": "Дом в лесу", "year": 1980, "minutes": 119,
     "genres": ["ужасы"], "countries": ["США"], "languages": ["английский"],
     "description": "Семья зимует в пустом отеле."},
    {"id": "a-4", "title": "Лесной дух", "year": 1988, "minutes": 86,
     "genres": ["мультфильм", "семейный"], "countries": ["Япония"],
     "languages": ["японский"], "description": "Сёстры знакомятся с духом леса."},
    {"id": "a-5", "title": "Звёздный путь домой", "year": 2014, "minutes": 169,
     "genres": ["фантастика"], "countries": ["США"], "languages": ["английский"],
     "description": "Экспедиция ищет новую планету для людей."},
    {"id": "a-6", "title": "Весёлый пёс", "year": 1995, "minutes": 80,
     "genres": ["мультфильм", "комедия"], "countries": ["США"],
     "languages": ["английский"], "description": "Игрушечный пёс ищет хозяина."},
]


@pytest.fixture(autouse=True)
def workdir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


# ---------- разбор условий правилами ----------

def test_conditions_from_russian_query():
    """Все условия запроса разобраны без модели."""
    found = search.conditions("мультфильм на казахском до полутора часов, без ужасов",
                              ["казахский", "русский"])
    assert found["max_minutes"] == 90
    assert found["languages"] == ["казахский"]
    assert found["exclude_genres"] == ["ужасы"]
    assert found["must_genres"] == ["мультфильм"]


@pytest.mark.parametrize("query, years", [
    ("фильмы 90-х", (1990, 1999)),
    ("фантастика, снятая до 2000 года", (None, 1999)),
    ("фильм ужасов, вышедший после 2010 года", (2011, None)),
    ("2010 жылдан кейінгі қазақ фильмі", (2011, None)),
    ("мультфильм 2031 года", (2031, 2031)),
    ("доброе кино про Алматы", (None, None)),
])
def test_years(query, years):
    """Десятилетия, «до», «после», казахское «жылдан кейін» и точный год."""
    assert search.years_in(query) == years


def test_kazakh_negation():
    """Казахское «емес» после жанра исключает его, как «без» в русском."""
    must, exclude = search.genres_in("қорқынышты емес отбасылық мультфильм")
    assert exclude == ["ужасы"]
    assert must == ["семейный", "мультфильм"]


def test_russian_negation_words():
    """«Но не» и «кроме» тоже исключают жанр."""
    assert search.genres_in("советский фильм, но не комедия") == ([], ["комедия"])
    assert search.genres_in("что-нибудь старое, кроме вестернов") == ([], ["вестерн"])


# ---------- candidates ----------

def test_candidates_respect_hard_conditions():
    """«До полутора часов, без ужасов»: длинные фильмы и ужасы не попадают."""
    ids = kino.candidates("фильм до полутора часов, без ужасов", FILMS, 30)
    assert set(ids) == {"a-2", "a-4", "a-6"}


def test_candidates_limited_by_k():
    ids = kino.candidates("фильм", FILMS, 2)
    assert len(ids) == 2
    assert set(ids) <= {f["id"] for f in FILMS}


def test_candidates_never_empty():
    """Под условия не подходит ничего: условия ослабляются, список не пустой."""
    assert kino.candidates("мультфильм 2031 года", FILMS, 3)


def test_must_genre_ranks_first():
    """Нужный жанр поднимает фильм наверх, но не отсекает остальные."""
    ids = kino.candidates("комедия", FILMS, 6)
    assert set(ids[:2]) == {"a-2", "a-6"}
    assert len(ids) == 6


def test_country_word_ranks_first():
    """«Японский» поднимает фильм из Японии, хотя слова «Япония» в запросе нет."""
    ids = kino.candidates("японский фильм про лес", FILMS, 6)
    assert ids[0] == "a-4"


def test_kazakh_words_find_russian_description():
    """Казахский запрос про батыра находит фильм с русским описанием про батыра."""
    ids = kino.candidates("қазақ батыры туралы тарихи фильм", FILMS, 1)
    assert ids == ["a-1"]


# ---------- pick_big ----------

def test_pick_big_sends_only_candidates():
    """Модели уходят только k кандидатов, остальной каталог в промпт не попадает."""
    client = FakeClient(answer("a-2"))
    outcome, ids = kino.pick_big(client, "m", "комедия", FILMS, k=2)
    assert (outcome, ids) == ("ok", ["a-2"])
    prompt = client.prompt()
    assert '"Аул смеётся"' in prompt
    assert '"Степной батыр"' not in prompt


def test_pick_big_alien_id_rejected():
    """Чужой id в ответе: invalid, ничего не показано, как в обычном pick."""
    client = FakeClient(answer("a-2", "zz-999"))
    assert kino.pick_big(client, "m", "комедия", FILMS) == ("invalid", [])
    with open(kino.JOURNAL, encoding="utf-8") as file:
        row = json.loads(file.readlines()[-1])
    assert row["rejected"] == ["zz-999"]
    assert row["mode"] == "big"


@pytest.mark.xfail(strict=True, reason="статуса clarify ещё нет")
def test_pick_big_clarify(capsys):
    """Уточнение работает и на большом каталоге: clarify, фильмов нет."""
    client = FakeClient(answer(status="clarify"))
    assert kino.pick_big(client, "m", "что посмотреть?", FILMS) == ("clarify", [])
    assert "Уточните" in capsys.readouterr().out


def test_pick_all_sends_whole_catalog():
    """Вариант для сравнения: весь каталог в промпте, без разбора условий."""
    client = FakeClient(answer("a-5"))
    assert kino.pick_all(client, "m", "космос", FILMS) == ("ok", ["a-5"])
    assert all(f'"{film["title"]}"' in client.prompt() for film in FILMS)
    assert client.schemas() == [kino.Choice]
