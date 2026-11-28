"""Тесты разговора с ботом (dialog.py): уточнение, «ещё», исключения, сброс.

    uv run pytest

Вместо настоящего подбора в Dialogue передаётся FakePick: он запоминает,
какой запрос и какой каталог ему прислали, печатает заготовленный текст и
возвращает заготовленный исход, как это делает kino.pick_big.
"""

import pytest

dialog = pytest.importorskip("dialog")

FILMS = [
    {"id": "d-1", "title": "Брат", "year": 1997, "minutes": 95},
    {"id": "d-2", "title": "Брат 2", "year": 2000, "minutes": 122},
    {"id": "d-3", "title": "Один дома", "year": 1990, "minutes": 103},
    {"id": "d-4", "title": "Шал", "year": 2012, "minutes": 102},
    {"id": "d-5", "title": "Тюльпан", "year": 2008, "minutes": 100},
]


class FakePick:
    """Подбор-заглушка: ответы по очереди, вызовы записываются."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, client, model, query, films):
        self.calls.append({"query": query, "ids": [f["id"] for f in films]})
        outcome, ids, text = self.replies.pop(0)
        print(text)
        return outcome, ids


def ok(*ids):
    return "ok", list(ids), "фильмы: " + ", ".join(ids)


def talk(*replies):
    fake = FakePick(*replies)
    return dialog.Dialogue(client=None, model="m", films=FILMS, pick=fake), fake


# ---------- уточнение ----------

def test_clarify_answer_joined_with_query():
    """На «посоветуй фильм» модель спросила о настроении. Ответ «посмеяться»
    подбирается вместе с исходным запросом, а не сам по себе."""
    chat, fake = talk(("clarify", [], "Уточните, пожалуйста: какое настроение?"),
                      ok("d-3"))
    assert "какое настроение" in chat.handle("посоветуй фильм")
    chat.handle("посмеяться")
    assert "посоветуй фильм" in fake.calls[1]["query"]
    assert "посмеяться" in fake.calls[1]["query"]


# ---------- «ещё» ----------

@pytest.mark.parametrize("more", ["ещё", "Еще", "тағы", "ещё варианты"])
def test_more_sends_no_shown_films(more):
    """«Ещё» повторяет последний запрос, и уже показанные фильмы в подбор не уходят."""
    chat, fake = talk(ok("d-1", "d-2"), ok("d-3"))
    chat.handle("фильм про девяностые")
    reply = chat.handle(more)
    assert fake.calls[1]["query"] == "фильм про девяностые"
    assert {"d-1", "d-2"}.isdisjoint(fake.calls[1]["ids"])
    assert reply == "фильмы: d-3"


def test_more_without_query_gives_hint():
    """«Ещё» в самом начале разговора: подбора нет, бот просит написать запрос."""
    chat, fake = talk()
    assert "запрос" in chat.handle("ещё")
    assert fake.calls == []


# ---------- исключения ----------

def test_watched_film_excluded_till_end():
    """«Уже смотрел Брат»: фильм исключён во всех следующих подборах разговора,
    «Брат 2» при этом остаётся."""
    chat, fake = talk(ok("d-3"), ok("d-4"))
    assert "«Брат»" in chat.handle("уже смотрел Брат")
    assert fake.calls == []
    chat.handle("криминальная драма")
    chat.handle("ещё")
    for call in fake.calls:
        assert "d-1" not in call["ids"]
        assert "d-2" in call["ids"]


def test_watched_and_query_in_one_message():
    """Исключение и запрос в одном сообщении: фильм исключён, подбор сразу."""
    chat, fake = talk(ok("d-3"))
    chat.handle("уже смотрел Брат 2, посоветуй комедию")
    assert len(fake.calls) == 1
    assert "комедию" in fake.calls[0]["query"]
    assert "смотрел" not in fake.calls[0]["query"]
    assert "d-2" not in fake.calls[0]["ids"]
    assert "d-1" in fake.calls[0]["ids"]


def test_several_titles_in_quotes():
    """«Уже смотрел «Брат» и Брат 2»: исключены оба, кавычки не мешают."""
    chat, fake = talk()
    reply = chat.handle("уже смотрел «Брат» и Брат 2")
    assert chat.excluded == {"d-1", "d-2"}
    assert "«Брат»" in reply and "«Брат 2»" in reply


@pytest.mark.xfail(strict=True, reason="название перед глаголом пока не разбирается")
@pytest.mark.parametrize("text, film", [
    ("Шалды көрдім", "d-4"),            # казахский: окончание -ды, глагол в конце
    ("Тюльпанды көргенмін", "d-5"),
    ("брат 2-ні көріп қойдым", "d-2"),
    ("Брат уже смотрел", "d-1"),        # русский с обратным порядком слов
])
def test_watched_title_before_verb(text, film):
    """Название перед глаголом, в том числе с казахским падежным окончанием."""
    chat, fake = talk()
    chat.handle(text)
    assert chat.excluded == {film}
    assert fake.calls == []


def test_unknown_title_reported():
    """Фильма из сообщения нет в каталоге: бот так и отвечает, подбора нет."""
    chat, fake = talk()
    assert "не нашёл" in chat.handle("уже смотрел Аватар").lower()
    assert fake.calls == []


# ---------- сброс ----------

def test_reset_clears_exclusions():
    """После /reset исключённые и показанные фильмы снова доступны."""
    chat, fake = talk(ok("d-3"), ok("d-1"))
    chat.handle("уже смотрел Брат")
    chat.handle("кино на вечер")
    chat.reset()
    chat.handle("кино на вечер")
    assert {"d-1", "d-3"} <= set(fake.calls[1]["ids"])
