"""Сборка большого каталога films_big.json и оценка его размера в токенах.

    uv run scripts/build_big.py

Источники:
- films.json: 56 фильмов основного каталога, с теми же id (ожидания из
  queries.json ссылаются на них);
- data/wikidata_big.json: факты из Wikidata (scripts/fetch_big.py);
- data/big_descriptions.json: начало сюжета из русской Википедии
  (scripts/describe_big.py).

Новые фильмы получают id b-0001… в порядке известности. Размер всего каталога
в токенах оценивается токенизатором o200k_base из tiktoken: токенизатор
gpt-6-luna не опубликован, точное число придёт в usage первого запроса.
"""

import json
import sys
from collections import Counter
from pathlib import Path

import tiktoken

sys.stdout.reconfigure(encoding="utf-8")

CATALOG = Path("films.json")
WIKIDATA = Path("data/wikidata_big.json")
DESCRIPTIONS = Path("data/big_descriptions.json")
OUT = Path("films_big.json")
FIELDS = {"id": str, "title": str, "year": int, "minutes": int, "genres": list,
          "countries": list, "languages": list, "description": str,
          "source": str}
# Фильмы films.json, которые в Wikidata записаны под другим названием или годом:
# QID → id в films.json. Второй раз в каталог они не добавляются.
SAME = {"Q4439869": "kz-02",   # «Старик» = «Шал»
        "Q3719600": "kz-03"}   # «Жаужурек мын бала» = «Жаужүрек мың бала»


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def problems(films):
    found = []
    if len(films) < 1000:
        found.append(f"фильмов {len(films)}, нужно 1000+")
    for film in films:
        for field, kind in FIELDS.items():
            value = film.get(field)
            if not isinstance(value, kind) or isinstance(value, bool) or not value:
                found.append(f"{film.get('id')}: поле {field} = {value!r}")
    for key in ("id", "source"):
        repeats = [x for x, n in Counter(f[key] for f in films).items() if n > 1]
        if repeats:
            found.append(f"повтор {key}: {repeats[:5]}")
    return found


def main():
    films = load(CATALOG)
    descriptions = load(DESCRIPTIONS)
    number = 0
    for film in load(WIKIDATA):
        text = descriptions.get(film["qid"])
        if not text or film["qid"] in SAME:
            continue
        number += 1
        films.append({
            "id": f"b-{number:04d}",
            "title": film["title"],
            "year": film["year"],
            "minutes": film["minutes"],
            "genres": film["genres"],
            "countries": film["countries"],
            "languages": film["languages"],
            "description": text,
            "source": film["source"],
        })
    found = problems(films)
    if found:
        print("Каталог не собран:")
        for line in found[:20]:
            print(" ", line)
        sys.exit(1)
    text = json.dumps(films, ensure_ascii=False)
    OUT.write_text(json.dumps(films, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8")
    tokens = len(tiktoken.get_encoding("o200k_base").encode(text))
    kz = sum("Казахстан" in f["countries"] for f in films)
    genres = Counter(g for f in films for g in f["genres"])
    print(f"{OUT}: {len(films)} фильмов, казахстанских {kz}")
    print(f"Жанры: {', '.join(f'{g} {n}' for g, n in genres.most_common())}")
    print(f"Годы {min(f['year'] for f in films)}-{max(f['year'] for f in films)}, "
          f"минуты {min(f['minutes'] for f in films)}-{max(f['minutes'] for f in films)}")
    print(f"Весь каталог в промпте: {len(text)} символов, около {tokens} токенов "
          f"(o200k_base), на gpt-6-luna около ${tokens * 0.10 / 1_000_000:.4f} "
          f"за запрос только на каталог")


if __name__ == "__main__":
    main()
