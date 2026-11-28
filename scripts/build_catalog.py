"""Сборка каталога films.json и проверка его формата.

    uv run scripts/build_catalog.py

Источники:
- data/films_kz_example.json: пять казахстанских фильмов из раздатки курса;
- data/wikidata_films.json: факты из Wikidata (scripts/fetch_films.py);
- data/descriptions.json: пересказы сюжета (scripts/describe_films.py).

id строковые: kz-01… для казахстанских фильмов, f-001… для остальных.
"""

import json
import sys
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

EXAMPLE = Path("data/films_kz_example.json")
WIKIDATA = Path("data/wikidata_films.json")
DESCRIPTIONS = Path("data/descriptions.json")
OUT = Path("films.json")
FIELDS = {"id": str, "title": str, "year": int, "minutes": int, "genres": list,
          "countries": list, "languages": list, "description": str,
          "source": str}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def problems(films):
    found = []
    if not 40 <= len(films) <= 60:
        found.append(f"фильмов {len(films)}, нужно 40-60")
    for film in films:
        for field, kind in FIELDS.items():
            value = film.get(field)
            if not isinstance(value, kind) or isinstance(value, bool) or not value:
                found.append(f"{film.get('id')}: поле {field} = {value!r}")
    for key in ("id", "title"):
        repeats = [x for x, n in Counter(f[key] for f in films).items() if n > 1]
        if repeats:
            found.append(f"повтор {key}: {repeats}")
    kazakh = [f for f in films if "Казахстан" in f["countries"]]
    if len(kazakh) < 5:
        found.append(f"казахстанских фильмов {len(kazakh)}, нужно 5")
    return found


def main():
    films = [{field: film[field] for field in FIELDS} for film in load(EXAMPLE)]
    descriptions = load(DESCRIPTIONS)
    wikidata = load(WIKIDATA)
    kazakh = [f for f in wikidata if f["kazakh"]]
    world = [f for f in wikidata if not f["kazakh"]]
    numbered = ([(f"kz-{n:02d}", f) for n, f in enumerate(kazakh, len(films) + 1)]
                + [(f"f-{n:03d}", f) for n, f in enumerate(world, 1)])
    for film_id, film in numbered:
        films.append({
            "id": film_id,
            "title": film["title"],
            "year": film["year"],
            "minutes": film["minutes"],
            "genres": film["genres"],
            "countries": film["countries"],
            "languages": film["languages"],
            "description": descriptions.get(film["qid"], ""),
            "source": film["source"],
        })
    found = problems(films)
    if found:
        print("Каталог не собран:")
        for line in found:
            print(" ", line)
        sys.exit(1)
    OUT.write_text(json.dumps(films, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8")
    kz = sum("Казахстан" in f["countries"] for f in films)
    genres = Counter(g for f in films for g in f["genres"])
    print(f"{OUT}: {len(films)} фильмов, казахстанских {kz}")
    print("Жанры:", ", ".join(f"{g} {n}" for g, n in genres.most_common()))
    print("Годы:", min(f["year"] for f in films), "-", max(f["year"] for f in films),
          "| минуты:", min(f["minutes"] for f in films), "-",
          max(f["minutes"] for f in films))


if __name__ == "__main__":
    main()
