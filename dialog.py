"""Разговор с ботом: уточнение, «ещё» и исключения поверх подбора kino.

Один объект Dialogue это один разговор (один чат в Telegram). Он помнит:
- shown: фильмы, которые уже показаны;
- excluded: фильмы, которые человек уже смотрел;
- last_query: последний запрос, по которому были показаны фильмы («ещё»);
- pending: запрос, на который модель задала уточняющий вопрос.

Повторы и исключения убирает код, а не просьба в промпте: в подбор уходит
каталог без показанных и исключённых фильмов. Контракт pick не меняется.
"""

import contextlib
import io
import re

import kino

# «ещё», «еще варианты», «тағы»: повторить последний запрос
MORE = re.compile(r"(давай |покажи )?(еще|тағы)( (варианты|фильмы|что-нибудь|раз))?")
# «уже смотрел Брат», «видела Шал», «не предлагай Брат 2», «Шалды көрдім»
WATCHED = re.compile(r"(уже )?(смотрел[аи]?|видел[аи]?|не предлагай"
                     r"|көрдім|көрдік|көргенмін|көріп қойдым)\s*")
# Окончание винительного падежа в казахском: «Шалды», «Күлпәшті», «Брат 2-ні»
SUFFIXES = ("", "ны", "ні", "ды", "ді", "ты", "ті", "н",
            "-ны", "-ні", "-ды", "-ді", "-ты", "-ті")
# Между названиями: запятая, «и», кавычки
BETWEEN = re.compile(r"[\s,«»\"']*(и\s+)?[\s«»\"']*")
WORD = re.compile(r"\w{3,}")

HINT = ("Сначала напишите запрос: что хотите посмотреть, жанр, настроение "
        "или условия.")
UNKNOWN = ("Не нашёл такой фильм в каталоге. Напишите название так, "
           "как оно пишется по-русски.")
EMPTY = "Подходящих фильмов, которые вы ещё не видели, в каталоге не осталось."


def norm(text):
    """Без регистра и ё. Длина строки не меняется, поэтому индексы совпадают."""
    return text.lower().replace("ё", "е")


class Dialogue:
    def __init__(self, client, model, films, pick=kino.pick_big):
        self.client, self.model, self.films, self.pick = client, model, films, pick
        # Названия каталога для поиска в сообщении: длинные первыми,
        # чтобы «Брат 2» не читался как «Брат»
        self.titles = sorted(((norm(f["title"]), f) for f in films),
                             key=lambda pair: len(pair[0]), reverse=True)
        self.reset()

    def reset(self):
        self.shown, self.excluded = set(), set()
        self.last_query = self.pending = None

    def handle(self, text):
        """Ответ бота на одно сообщение пользователя."""
        text = text.strip()
        if MORE.fullmatch(norm(text).strip(" .!?")):
            return self.run(self.last_query) if self.last_query else HINT
        found = WATCHED.search(norm(text))
        if found:
            start, (films, end) = found.start(), self.watched(text, found.end())
            if not films:
                # порядок «Күлпәшті көрдім» или «Брат уже смотрел»
                films, start = self.before(text, found.start())
                end = found.end()
            if not films:
                return UNKNOWN
            self.excluded |= {str(f["id"]) for f in films}
            names = ", ".join(f"«{f['title']}»" for f in films)
            text = (text[:start] + " " + text[end:]).strip(" ,.;:-—«»\"'")
            if not WORD.search(text):
                return f"Понял, {names} больше не предложу."
        if self.pending:
            text = f"{self.pending}. Уточнение: {text}"
            self.pending = None
        return self.run(text)

    def watched(self, text, start):
        """Названия каталога подряд с позиции start: «Брат и Брат 2».

        Возвращает фильмы и позицию, где названия закончились."""
        low, films, pos = norm(text), [], start
        while True:
            pos = BETWEEN.match(low, pos).end()
            film = next((f for title, f in self.titles if low.startswith(title, pos)
                         and not low[pos + len(title):pos + len(title) + 1].isalnum()),
                        None)
            if film is None:
                return films, pos if films else start
            films.append(film)
            pos += len(norm(film["title"]))

    def before(self, text, stop):
        """Название, которым кончается текст перед глаголом, с казахским
        окончанием или без него. Возвращает ([фильм], начало названия)."""
        tail = norm(text[:stop]).rstrip(" «»\"'")
        for title, film in self.titles:
            for suffix in SUFFIXES:
                start = len(tail) - len(title) - len(suffix)
                if (tail.endswith(title + suffix)
                        and (start == 0 or not tail[start - 1].isalnum())):
                    return [film], start
        return [], stop

    def run(self, query):
        """Подбор по каталогу без показанных и исключённых фильмов."""
        hidden = self.shown | self.excluded
        available = [f for f in self.films if str(f["id"]) not in hidden]
        if not available:
            return EMPTY
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            outcome, ids = self.pick(self.client, self.model, query, available)
        if outcome == "clarify":
            self.pending = query
        elif outcome == "ok":
            self.last_query = query
            self.shown |= {str(i) for i in ids}
        return printed.getvalue().strip() or "Не получилось подобрать, попробуйте ещё раз."
