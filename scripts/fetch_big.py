"""Факты для большого каталога films_big.json: 1000+ фильмов из Wikidata.

    uv run scripts/fetch_big.py

1. Список: фильмы и мультфильмы, о которых есть статьи хотя бы в 35 языковых
   разделах Википедии (мера известности), плюс все казахстанские фильмы со
   статьёй в русской Википедии.
2. Факты пачками по 100 теми же запросами, что и для films.json
   (scripts/fetch_films.py): год, длительность, страны, языки, жанры.
3. Остаются фильмы с полными данными и статьёй в русской Википедии, самые
   известные первыми. Фильмы, которые уже есть в films.json, пропускаются:
   они войдут в большой каталог со своими id.

Результат: data/wikidata_big.json. Описания добавляет scripts/describe_big.py.
"""

import json
import sys
import time
from pathlib import Path

import fetch_films as ff

sys.stdout.reconfigure(encoding="utf-8")

OUT = Path("data/wikidata_big.json")
CACHE = Path("data/big_cache.json")
SMALL = Path("data/wikidata_films.json")
CATALOG = Path("films.json")
TARGET = 1100
MIN_LINKS = 35
BATCH = 100
# фильм, мультфильм, полнометражный мультфильм
TYPES = ["Q11424", "Q202866", "Q29168811"]


def popular():
    """QID → число языковых разделов Википедии со статьёй о фильме."""
    links = {}
    for kind in TYPES:
        rows = ff.sparql(f"""
SELECT ?item ?links WHERE {{
  ?item wdt:P31 wd:{kind}; wikibase:sitelinks ?links.
  FILTER(?links >= {MIN_LINKS})
}}""")
        for row in rows:
            links[ff.qid(row["item"])] = int(row["links"]["value"])
    return links


def kazakh():
    rows = ff.sparql("""
SELECT ?item ?links WHERE {
  ?item wdt:P31/wdt:P279* wd:Q11424; wdt:P495 wd:Q232; wikibase:sitelinks ?links.
  ?article schema:about ?item; schema:isPartOf <https://ru.wikipedia.org/>.
}""")
    return {ff.qid(row["item"]): int(row["links"]["value"]) for row in rows}


def in_batches(ids, fetch):
    """Запрос пачками по BATCH. Скачанные пачки сохраняются в CACHE: после сбоя
    повторный запуск продолжает с места остановки."""
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    result = {} if fetch is not ff.animated else set()
    for start in range(0, len(ids), BATCH):
        batch = ids[start:start + BATCH]
        key = f"{fetch.__name__}:{batch[0]}:{len(batch)}"
        if key not in cache:
            part = fetch(batch)
            cache[key] = list(part) if isinstance(part, set) else part
            CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
            time.sleep(1)
        part = cache[key]
        result.update(part)
        print(f"  {fetch.__name__}: {min(start + BATCH, len(ids))} из {len(ids)}",
              end="\r")
    print()
    return result


def main():
    links = popular()
    kz = kazakh()
    links.update(kz)
    print(f"Кандидатов: {len(links)}, из них казахстанских {len(kz)}")

    small = {f["qid"] for f in json.loads(SMALL.read_text(encoding="utf-8"))}
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    known = {(f["title"].lower(), f["year"]) for f in catalog}
    ids = [i for i in sorted(links, key=links.get, reverse=True) if i not in small]

    found = in_batches(ids, ff.facts)
    minutes = in_batches(ids, ff.durations)
    cartoons = in_batches(ids, ff.animated)

    films = []
    for item in ids:
        row = found.get(item)
        if row is None or not row.get("article") or not row.get("year"):
            continue
        genres = ff.short_genres(ff.split(row.get("genres")))
        if item in cartoons and "мультфильм" not in genres:
            genres = ["мультфильм"] + genres
        film = {
            "qid": item,
            "title": ff.re.sub(r"\s*\(фильм.*\)$", "", row["ru"]["value"]),
            "year": int(row["year"]["value"]),
            "minutes": minutes.get(item),
            "genres": genres,
            "countries": [ff.COUNTRIES.get(c, c) for c in ff.split(row.get("countries"))],
            "languages": [ff.language(x) for x in ff.split(row.get("languages"))],
            "links": links[item],
            "source": f"https://www.wikidata.org/wiki/{item}",
            "ruwiki": row["article"]["value"],
        }
        complete = all(film[k] for k in ("minutes", "genres", "countries", "languages"))
        if complete and (film["title"].lower(), film["year"]) not in known:
            films.append(film)
            known.add((film["title"].lower(), film["year"]))

    kazakh_films = [f for f in films if "Казахстан" in f["countries"]]
    others = [f for f in films if "Казахстан" not in f["countries"]]
    chosen = kazakh_films + others[:TARGET - len(kazakh_films)]
    OUT.write_text(json.dumps(chosen, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"С полными данными: {len(films)}, записано {len(chosen)} "
          f"(казахстанских {len(kazakh_films)}) в {OUT}")


if __name__ == "__main__":
    main()
