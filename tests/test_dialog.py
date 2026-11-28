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


# ---------- разбор реплики моделью: модель понимает, код сверяет ----------


class FakeUnderstand:
    """Разбор-заглушка: отдаёт готовый Turn и запоминает, что ему показали."""

    def __init__(self, *turns):
        self.turns = list(turns)
        self.calls = []

    def __call__(self, client, model, text, last_shown, question):
        self.calls.append({"text": text, "shown": [f["id"] for f in last_shown]})
        return self.turns.pop(0)


def smart(understand, *replies):
    fake = FakePick(*replies)
    chat = dialog.Dialogue(client=None, model="m", films=FILMS, pick=fake,
                           understand=understand)
    return chat, fake


def turn(**fields):
    return dialog.Turn(**{"more": False, "watched_numbers": [], "watched_titles": [],
                          "query": None, **fields})


def test_watched_by_number():
    """«Второй уже смотрела» после ответа из трёх фильмов: исключён второй."""
    understand = FakeUnderstand(turn(query="кино на вечер"),
                                turn(watched_numbers=[2]))
    chat, fake = smart(understand, ok("d-3", "d-4", "d-5"))
    chat.handle("кино на вечер")
    reply = chat.handle("второй уже смотрела")
    assert chat.excluded == {"d-4"}
    assert "«Шал»" in reply
    assert understand.calls[1]["shown"] == ["d-3", "d-4", "d-5"]


def test_number_out_of_list():
    """Модель назвала номер 7, а показано три фильма: ничего не исключено."""
    understand = FakeUnderstand(turn(query="кино"), turn(watched_numbers=[7]))
    chat, fake = smart(understand, ok("d-3", "d-4", "d-5"))
    chat.handle("кино")
    assert "не нашёл" in chat.handle("седьмой видел").lower()
    assert chat.excluded == set()


def test_watched_title_with_typo():
    """«Тюльпанн» с опечаткой: код находит «Тюльпан» по близкому названию."""
    chat, fake = smart(FakeUnderstand(turn(watched_titles=["Тюльпанн"])))
    chat.handle("тюльпанн уже видела")
    assert chat.excluded == {"d-5"}


def test_model_title_not_in_catalog():
    """Модель вернула название, которого нет в каталоге: бот так и отвечает."""
    chat, fake = smart(FakeUnderstand(turn(watched_titles=["Аватар"])))
    assert "не нашёл" in chat.handle("аватар смотрел").lower()
    assert chat.excluded == set()


def test_watched_number_and_query():
    """Исключение по номеру и новый запрос в одном сообщении: подбор сразу."""
    understand = FakeUnderstand(turn(query="кино"),
                                turn(watched_numbers=[1], query="комедия"))
    chat, fake = smart(understand, ok("d-1"), ok("d-3"))
    chat.handle("кино")
    chat.handle("первый видел, давай комедию")
    assert fake.calls[1]["query"] == "комедия"
    assert "d-1" not in fake.calls[1]["ids"]


def test_rules_when_model_fails():
    """Разбор моделью не удался (None): сообщение разбирают правила."""
    chat, fake = smart(FakeUnderstand(None))
    chat.handle("уже смотрел Брат")
    assert chat.excluded == {"d-1"}


def test_read_turn_prompt_and_journal(tmp_path, monkeypatch):
    """В промпте сообщение и пронумерованный показанный список, в журнале step dialog."""
    import json

    from test_kino import FakeClient, completion

    monkeypatch.chdir(tmp_path)
    client = FakeClient(completion(turn(watched_numbers=[2])))
    result = dialog.read_turn(client, "m", "второй уже смотрела", FILMS[:2], None)
    assert result.watched_numbers == [2]
    prompt = client.prompt()
    assert "<сообщение>второй уже смотрела</сообщение>" in prompt
    assert "1. Брат (1997)" in prompt and "2. Брат 2 (2000)" in prompt
    row = json.loads((tmp_path / "calls.jsonl").read_text(encoding="utf-8"))
    assert row["step"] == "dialog"


def test_found_flag_for_button():
    """Флаг found (кнопка «Ещё варианты») стоит только после ответа с фильмами."""
    chat, fake = talk(ok("d-3"), ("no_match", [], "ничего нет"), ok("d-4"))
    chat.handle("кино на вечер")
    assert chat.found
    chat.handle("уже смотрел Брат")
    assert not chat.found
    chat.handle("мультфильм 2031 года")
    assert not chat.found
    chat.more()
    assert chat.found
