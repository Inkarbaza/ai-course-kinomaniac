"""Факты о фильмах из Wikidata: название, год, длительность, страны, языки, жанры.

    uv run scripts/fetch_films.py

Результат: data/wikidata_films.json. Описаний здесь нет, их пишет
scripts/describe_films.py, а films.json собирает scripts/build_catalog.py.

Год берётся самый ранний из дат публикации (P577), длительность в минутах
(P2047, при нескольких значениях самая короткая, обычно прокатная версия),
страны из P495, язык оригинала из P364, жанры из P136. Подписи русские.
"""

import http.client
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import truststore

# Сертификаты проверяет Windows, а не устаревший набор внутри Python
truststore.inject_into_ssl()
sys.stdout.reconfigure(encoding="utf-8")

ENDPOINT = "https://query.wikidata.org/sparql"
HEADERS = {"User-Agent": "kinomaniac-study/0.1"}
OUT = Path("data/wikidata_films.json")

# Казахстанские фильмы сверх пяти из films_kz_example.json
KAZAKH = {
    "Q733059": "Монгол",
    "Q1325503": "Кочевник",
    "Q584029": "Тюльпан",
    "Q27048815": "Аманат",
    "Q40805406": "Дорога к матери",
    "Q15270612": "Ер Тостик и Айдахар",
    "Q52009401": "Айка",
    "Q2658852": "Подарок Сталину",
}

# Остальной мир: космос и «похожее, но не про космос», семейное и мультфильмы,
# комедии, ужасы, вестерны, мелодрамы, старое спокойное кино
WORLD = {
    "Q13417189": "Интерстеллар",
    "Q2579784": "Гравитация",
    "Q18547944": "Марсианин",
    "Q103474": "Космическая одиссея 2001 года",
    "Q125772": "Солярис",
    "Q25188": "Начало",
    "Q20382729": "Прибытие",
    "Q46551": "Престиж",
    "Q208269": "Вечное сияние чистого разума",
    "Q91540": "Назад в будущее",
    "Q488655": "День сурка",
    "Q155653": "Унесённые призраками",
    "Q39571": "Мой сосед Тоторо",
    "Q171048": "История игрушек",
    "Q174811": "Вверх",
    "Q5815826": "Тайна Коко",
    "Q27590871": "Приключения Паддингтона 2",
    "Q6144664": "Головоломка",
    "Q3521099": "Отель «Гранд Будапешт»",
    "Q595": "1+1",
    "Q105031": "Один дома",
    "Q484048": "Амели",
    "Q913426": "Ирония судьбы, или С лёгким паром!",
    "Q625110": "Джентльмены удачи",
    "Q186341": "Сияние",
    "Q25136235": "Прочь",
    "Q39070473": "Тихое место",
    "Q41483": "Хороший, плохой, злой",
    "Q104137": "Непрощённый",
    "Q2306068": "Белое солнце пустыни",
    "Q172241": "Побег из Шоушенка",
    "Q134773": "Форрест Гамп",
    "Q61448040": "Паразиты",
    "Q2345": "12 разгневанных мужчин",
    "Q44578": "Титаник",
    "Q20856802": "Ла-Ла Ленд",
    "Q201293": "Римские каникулы",
    "Q83495": "Матрица",
    "Q1757288": "Безумный Макс: Дорога ярости",
    "Q1192679": "Брат",
    "Q26060": "Токийская повесть",
    "Q484675": "Леон",
}

# Жанры Wikidata длинные («научно-фантастический фильм»), в каталоге короткие слова.
# Порядок важен: «мелодрама» проверяется раньше «драмы».
GENRES = [
    (r"мелодрам|романтич", "мелодрама"),
    (r"драм", "драма"),
    (r"комед", "комедия"),
    (r"фантаст", "фантастика"),
    (r"фэнтез", "фэнтези"),
    (r"ужас|хоррор", "ужасы"),
    (r"вестерн", "вестерн"),
    (r"анимац|мульт|аниме", "мультфильм"),
    (r"семейн|детск", "семейный"),
    (r"приключ", "приключения"),
    (r"боевик|экшн", "боевик"),
    (r"триллер", "триллер"),
    (r"криминал|гангстер|нуар", "криминал"),
    (r"детектив", "детектив"),
    (r"истори", "исторический"),
    (r"военн|о войне", "военный"),
    (r"биограф", "биография"),
    (r"мюзикл|музыкальн", "мюзикл"),
    (r"спорт", "спорт"),
]
# Жанров нет в Wikidata, взяты из карточки статьи в русской Википедии
MANUAL_GENRES = {
    "Q40805406": ["драма"],
    "Q15270612": ["мультфильм", "сказка"],  # в статье карточка «Мультфильм»
}
COUNTRIES = {
    "Соединённые Штаты Америки": "США",
    "Союз Советских Социалистических Республик": "СССР",
}
# Единицы длительности в Wikidata: минута, секунда, час
UNITS = {"Q7727": 1, "Q11574": 1 / 60, "Q25235": 60}


def sparql(query, tries=6):
    """Запрос к Wikidata. На 429 сервер просит подождать (Retry-After),
    5xx бывают при перегрузке: в обоих случаях запрос повторяется позже."""
    url = ENDPOINT + "?" + urllib.parse.urlencode({"query": query,
                                                   "format": "json"})
    for attempt in range(tries):
        try:
            request = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(request, timeout=120) as answer:
                return json.load(answer)["results"]["bindings"]
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == tries - 1:
                raise
            time.sleep(int(error.headers.get("Retry-After") or 30))
        except (urllib.error.URLError, http.client.HTTPException, OSError):
            # обрыв соединения или неполный ответ
            if attempt == tries - 1:
                raise
            time.sleep(30)


def qid(binding):
    return binding["value"].rsplit("/", 1)[1]


def split(binding):
    """GROUP_CONCAT возвращает строку через |, пустая строка значит «нет данных»."""
    return [x for x in binding["value"].split("|") if x] if binding else []


def facts(ids):
    values = " ".join(f"wd:{i}" for i in ids)
    rows = sparql(f"""
SELECT ?item ?ru ?article (MIN(YEAR(?date)) AS ?year)
  (GROUP_CONCAT(DISTINCT ?country; separator="|") AS ?countries)
  (GROUP_CONCAT(DISTINCT ?language; separator="|") AS ?languages)
  (GROUP_CONCAT(DISTINCT ?genre; separator="|") AS ?genres)
WHERE {{
  VALUES ?item {{ {values} }}
  ?item rdfs:label ?ru FILTER(LANG(?ru) = "ru")
  OPTIONAL {{ ?item wdt:P577 ?date }}
  OPTIONAL {{ ?item wdt:P495/rdfs:label ?country FILTER(LANG(?country) = "ru") }}
  OPTIONAL {{ ?item wdt:P364/rdfs:label ?language FILTER(LANG(?language) = "ru") }}
  OPTIONAL {{ ?item wdt:P136/rdfs:label ?genre FILTER(LANG(?genre) = "ru") }}
  OPTIONAL {{ ?article schema:about ?item;
                       schema:isPartOf <https://ru.wikipedia.org/> }}
}} GROUP BY ?item ?ru ?article""")
    return {qid(r["item"]): r for r in rows}


def durations(ids):
    values = " ".join(f"wd:{i}" for i in ids)
    rows = sparql(f"""
SELECT ?item ?amount ?unit WHERE {{
  VALUES ?item {{ {values} }}
  ?item p:P2047 ?statement.
  ?statement a wikibase:BestRank;
             psv:P2047 [ wikibase:quantityAmount ?amount;
                         wikibase:quantityUnit ?unit ].
}}""")
    minutes = {}
    for r in rows:
        factor = UNITS.get(qid(r["unit"]))
        if factor:
            value = round(float(r["amount"]["value"]) * factor)
            minutes.setdefault(qid(r["item"]), []).append(value)
    return {item: min(values) for item, values in minutes.items()}


def animated(ids):
    """Мультфильм в Wikidata это тип объекта (P31), а не жанр."""
    values = " ".join(f"wd:{i}" for i in ids)
    rows = sparql(f"""
SELECT DISTINCT ?item WHERE {{
  VALUES ?item {{ {values} }}
  ?item wdt:P31/wdt:P279* wd:Q202866.
}}""")
    return {qid(r["item"]) for r in rows}


def short_genres(raw):
    result = []
    for genre in raw:
        for pattern, word in GENRES:
            if re.search(pattern, genre.lower()) and word not in result:
                result.append(word)
                break
    return result


def language(label):
    return label.removesuffix(" язык")


def main():
    ids = list(KAZAKH) + list(WORLD)
    found = facts(ids)
    minutes = durations(ids)
    cartoons = animated(ids)
    films, problems = [], []
    for item in ids:
        row = found.get(item)
        if row is None:
            problems.append(f"{item}: нет русского названия")
            continue
        raw_genres = split(row.get("genres"))
        genres = MANUAL_GENRES.get(item) or short_genres(raw_genres)
        if item in cartoons and "мультфильм" not in genres:
            genres = ["мультфильм"] + genres
        film = {
            "qid": item,
            "title": re.sub(r"\s*\(фильм.*\)$", "", row["ru"]["value"]),
            "year": int(row["year"]["value"]) if row.get("year") else None,
            "minutes": minutes.get(item),
            "genres": genres,
            "countries": [COUNTRIES.get(c, c) for c in split(row.get("countries"))],
            "languages": [language(x) for x in split(row.get("languages"))],
            "kazakh": item in KAZAKH,
            "source": f"https://www.wikidata.org/wiki/{item}",
            "ruwiki": row["article"]["value"] if row.get("article") else None,
            "genres_wikidata": raw_genres,
        }
        empty = [k for k in ("year", "minutes", "genres", "countries",
                             "languages", "ruwiki") if not film[k]]
        if empty:
            problems.append(f"{item} {film['title']}: пусто {', '.join(empty)}")
        films.append(film)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(films, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    for f in films:
        print(f"{f['qid']:>10}  {f['year']}  {f['minutes']!s:>4} мин  "
              f"{f['title']}  | {', '.join(f['genres'])} | "
              f"{', '.join(f['countries'])} | {', '.join(f['languages'])}")
    print(f"\nЗаписано {len(films)} фильмов в {OUT}")
    if problems:
        print("Нужно дополнить вручную:")
        for line in problems:
            print(" ", line)


if __name__ == "__main__":
    main()
