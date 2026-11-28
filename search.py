"""Отбор кандидатов без языковой модели: правила для условий и TF-IDF по тексту.

Условия запроса («до двух часов», «90-х», «на казахском», «без ужасов»)
разбираются регулярными выражениями и небольшим словарём, в том числе для
казахских слов. Похожесть запроса на фильм считается TF-IDF по буквенным
n-граммам названия, жанров, стран, языков и описания: n-граммы ловят разные
формы одного слова («комедия», «комедии», «комедию»). Казахские слова запроса
дополняются русскими переводами из словаря, потому что описания на русском.
"""

import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# Основа слова → жанр каталога. Порядок важен: «мелодрама» раньше «драмы».
GENRE_WORDS = [
    ("мелодрам", "мелодрама"), ("романтич", "мелодрама"),
    ("драм", "драма"), ("комеди", "комедия"), ("смешн", "комедия"),
    ("күлкілі", "комедия"), ("ужас", "ужасы"), ("хоррор", "ужасы"),
    ("страшн", "ужасы"), ("қорқынышты", "ужасы"), ("фантаст", "фантастика"),
    ("фэнтез", "фэнтези"), ("мульт", "мультфильм"), ("анимац", "мультфильм"),
    ("вестерн", "вестерн"), ("семейн", "семейный"), ("отбасылық", "семейный"),
    ("детск", "семейный"), ("балалар", "семейный"), ("приключ", "приключения"),
    ("боевик", "боевик"), ("триллер", "триллер"), ("криминал", "криминал"),
    ("детектив", "детектив"), ("историч", "исторический"), ("тарихи", "исторический"),
    ("военн", "военный"), ("войн", "военный"), ("соғыс", "военный"),
    ("биограф", "биография"), ("мюзикл", "мюзикл"), ("музыкальн", "мюзикл"),
    ("сказк", "сказка"), ("ертегі", "сказка"),
]
# Слова о языке фильма → язык каталога
LANGUAGE_WORDS = [
    (r"на казахском|казахском языке|қазақша|қазақ тілінде", "казахский"),
    (r"на русском|русском языке|орысша", "русский"),
    (r"на английском|английском языке|ағылшынша", "английский"),
    (r"японск", "японский"), (r"французск", "французский"), (r"корейск", "корейский"),
    (r"итальянск", "итальянский"), (r"испанск", "испанский"), (r"немецк", "немецкий"),
    (r"хинди|индийск", "хинди"),
]
# Казахские слова запроса → русские слова, которые встречаются в описаниях
KAZAKH_WORDS = {
    "қазақ": "казахский казахстан", "отбасылық": "семья семейный",
    "балалар": "дети детский", "мультфильм": "мультфильм", "тарихи": "исторический",
    "батыр": "батыр воин герой", "соғыс": "война", "махаббат": "любовь",
    "күлкілі": "комедия смешной", "қорқынышты": "ужасы страшный", "ертегі": "сказка",
    "фильм": "фильм", "жылдан": "", "кейінгі": "", "туралы": "",
}
# Слова о стране → страна каталога. Стран нет в Filters, поэтому они не
# отсеивают фильмы, а только поднимают их в списке
COUNTRY_WORDS = [
    (r"советск|ссср", "СССР"), (r"казахск|казахстан|қазақ", "Казахстан"),
    (r"американск|голливуд", "США"), (r"японск", "Япония"),
    (r"французск", "Франция"), (r"индийск", "Индия"),
    (r"корейск", "Республика Корея"), (r"итальянск", "Италия"),
    (r"британск", "Великобритания"), (r"российск", "Россия"),
]
NEGATION = {"без", "не", "кроме", "нет"}
HOURS = {"часа": 60, "одного": 60, "полутора": 90, "двух": 120, "трёх": 180, "трех": 180}
MUST_BOOST = 0.15


def words(text):
    return re.findall(r"[\w-]+", text.lower().replace("ё", "е"))


def genres_in(query):
    """Жанры запроса: (нужные, исключённые). «Без», «не», «кроме» перед словом
    или казахское «емес» после него исключают жанр."""
    tokens = words(query)
    must, exclude = [], []
    for i, token in enumerate(tokens):
        genre = next((g for stem, g in GENRE_WORDS if token.startswith(stem)), None)
        if genre is None:
            continue
        negated = (NEGATION & set(tokens[max(0, i - 2):i])
                   or "емес" in tokens[i + 1:i + 2])
        target = exclude if negated else must
        if genre not in target:
            target.append(genre)
    return must, exclude


def minutes_in(query):
    text = query.lower()
    found = re.search(r"до (\d+) мин", text)
    if found:
        return int(found.group(1))
    found = re.search(r"до (\d+|" + "|".join(HOURS) + r") час", text)
    if found:
        value = found.group(1)
        return int(value) * 60 if value.isdigit() else HOURS[value]
    return None


def years_in(query):
    """(год от, год до) или (None, None)."""
    text = query.lower()
    decade = re.search(r"\b(\d{2}|\d{4})-х", text)
    if decade:
        start = int(decade.group(1))
        start = start + (1900 if start >= 30 else 2000) if start < 100 else start
        return start, start + 9
    before = re.search(r"до (\d{4})( год|\b)", text)
    after = re.search(r"после (\d{4})|(\d{4}) жылдан кейін", text)
    if before or after:
        year_from = int(after.group(1) or after.group(2)) + 1 if after else None
        year_to = int(before.group(1)) - 1 if before else None
        return year_from, year_to
    exact = re.search(r"\b(\d{4}) года\b", text)
    if exact:
        return int(exact.group(1)), int(exact.group(1))
    return None, None


def conditions(query, languages):
    """Условия запроса в виде полей Filters. languages: языки каталога."""
    must, exclude = genres_in(query)
    year_from, year_to = years_in(query)
    text = query.lower()
    langs = [lang for pattern, lang in LANGUAGE_WORDS
             if re.search(pattern, text) and lang in languages]
    return {"max_minutes": minutes_in(query), "year_from": year_from,
            "year_to": year_to, "languages": langs or None,
            "exclude_genres": exclude or None, "must_genres": must or None}


def countries_in(query):
    text = query.lower()
    return [country for pattern, country in COUNTRY_WORDS if re.search(pattern, text)]


def expanded(query):
    """Запрос с русскими переводами казахских слов."""
    extra = [KAZAKH_WORDS[w] for w in words(query) if w in KAZAKH_WORDS]
    return " ".join([query] + extra)


def document(film):
    return " ".join([film["title"], " ".join(film["genres"]),
                     " ".join(film["countries"]), " ".join(film["languages"]),
                     film["description"]])


_cache = {}


def vectors(films):
    """TF-IDF всего каталога считается один раз на каталог.

    Ключ это id фильмов: бот каждый раз передаёт новый список без показанных
    фильмов, и по адресу списка в памяти его не отличить от прежнего."""
    key = tuple(str(f["id"]) for f in films)
    if key not in _cache:
        vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5),
                                     sublinear_tf=True)
        matrix = vectorizer.fit_transform(document(f).lower() for f in films)
        _cache.clear()
        _cache[key] = (vectorizer, matrix)
    return _cache[key]


def rank(query, films, pool, k, must_genres=None):
    """До k id из pool (индексы в films) по похожести на запрос.

    Фильм получает прибавку MUST_BOOST за каждый нужный жанр и за страну,
    названную в запросе."""
    vectorizer, matrix = vectors(films)
    query_vector = vectorizer.transform([expanded(query).lower()])
    scores = cosine_similarity(query_vector, matrix[pool]).ravel()
    wanted = set(countries_in(query))
    for n, index in enumerate(pool):
        genres = set(films[index]["genres"])
        scores[n] += MUST_BOOST * len(genres & set(must_genres or []))
        scores[n] += MUST_BOOST * bool(wanted & set(films[index]["countries"]))
    best = sorted(range(len(pool)), key=lambda n: scores[n], reverse=True)[:k]
    return [films[pool[n]]["id"] for n in best]
