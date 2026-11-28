"""Ожидания для замера на большом каталоге: queries_big.json.

    uv run scripts/expect_big.py

Запросы те же 30, что в queries.json, но ожидания там собраны по 56 фильмам.
В films_big.json на «фильм ужасов после 2010 года» подходят десятки фильмов, и
верный выбор не из старого списка must засчитывался бы как ошибка. Поэтому:

- условия, названные в запросе прямо (длительность, годы, язык, жанр),
  записаны как conditions: check.py проверяет каждый показанный фильм функцией
  kino.matches, от размера каталога это не зависит;
- для запросов «про что-то» (путешествия во времени, побег из тюрьмы) must
  дополнен фильмами большого каталога: правилом по полям или описанию плюс
  названия, отобранные вручную;
- у запросов с conditions или правилом старый must не используется: он
  выбирал из 56 фильмов, а не из 1154;
- forbid и no_match остаются из queries.json, кроме двух no_match, которые в
  большом каталоге перестали быть верными: фильмы на хинди с песнями и
  вестерны до двух часов в нём есть.
"""

import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

QUERIES = Path("queries.json")
BIG = Path("films_big.json")
OUT = Path("queries_big.json")

SPACE = r"космос|космич|планет|астронавт|орбит|марс"
TIME_TRAVEL = (r"во времени|машин\w* времени|в прошлое|в будущее"
               r"|временн\w* петл|петл\w* времени")
CALM = {"боевик", "ужасы", "вестерн", "триллер", "военный", "криминал"}

# Номер запроса в queries.json → как строится ожидание.
# conditions: поля Filters; must_rule: правило по фильму; must_titles: названия
# из большого каталога; forbid_rule: правило для forbid; no_match: True/False.
SPECS = {
    0: {"must_titles": ["Довод", "Помни", "Остров проклятых", "Шестое чувство",
                        "Бойцовский клуб", "Эффект бабочки", "Донни Дарко",
                        "Шоу Трумана", "Петля времени"],
        "forbid_rule": lambda f: re.search(SPACE, f["description"].lower())},
    1: {"conditions": {"languages": ["казахский"], "max_minutes": 120}},
    2: {"conditions": {"must_genres": ["комедия"], "exclude_genres": ["ужасы"]}},
    3: {"conditions": {"exclude_genres": ["вестерн"]},
        "must_rule": lambda f: f["year"] < 1970 and not CALM & set(f["genres"])},
    4: {"conditions": {"exclude_genres": ["мелодрама"]}},
    5: {"conditions": {"languages": ["казахский"]},
        "must_rule": lambda f: "казахский" in f["languages"]
        and {"семейный", "мультфильм", "сказка", "комедия"} & set(f["genres"])},
    6: {"conditions": {"must_genres": ["мультфильм"]}},
    7: {"must_rule": lambda f: "Казахстан" in f["countries"]
        and ("исторический" in f["genres"]
             or re.search(r"джунгар|батыр|кочев|отрар", f["description"].lower()))},
    8: {"conditions": {"must_genres": ["комедия"], "max_minutes": 120}},
    9: {"must_rule": lambda f: "Казахстан" in f["countries"]
        and "голод" in f["description"].lower()},
    10: {"conditions": {"must_genres": ["мультфильм"], "max_minutes": 90}},
    11: {"must_rule": lambda f: re.search(TIME_TRAVEL, f["description"].lower())
         and {"фантастика", "фэнтези"} & set(f["genres"]),
         "must_titles": ["Назад в будущее 2", "Назад в будущее 3", "Петля времени",
                         "Грань будущего", "Довод", "Терминатор",
                         "Терминатор 2: Судный день",
                         "Гарри Поттер и узник Азкабана", "Мстители: Финал",
                         "Люди Икс: Дни минувшего будущего", "Эффект бабочки",
                         "Люди в чёрном 3", "Дежа вю",
                         "Приключения мистера Пибоди и Шермана"]},
    12: {"must_rule": lambda f: "СССР" in f["countries"] and "комедия" in f["genres"]},
    13: {"must_titles": ["Побег из Алькатраса", "О, где же ты, брат?",
                         "Побег из курятника"]},
    16: {"no_match": False, "conditions": {"languages": ["хинди"]},
         "must_rule": lambda f: "хинди" in f["languages"] and "мюзикл" in f["genres"]},
    18: {"conditions": {"must_genres": ["драма"], "max_minutes": 90}},
    19: {"conditions": {"year_from": 1990, "year_to": 1999,
                        "exclude_genres": ["мелодрама"]}},
    20: {"conditions": {"must_genres": ["фантастика"], "year_to": 1999}},
    21: {"conditions": {"must_genres": ["мультфильм"], "languages": ["японский"]}},
    22: {"conditions": {"year_from": 2011},
         "must_rule": lambda f: "Казахстан" in f["countries"] and f["year"] >= 2011},
    23: {"conditions": {"must_genres": ["мультфильм"], "exclude_genres": ["ужасы"]}},
    24: {"no_match": False,
         "conditions": {"must_genres": ["вестерн"], "max_minutes": 120}},
    25: {"conditions": {"must_genres": ["ужасы"], "year_from": 2011}},
    26: {"conditions": {"must_genres": ["мелодрама"], "year_to": 1969}},
    27: {"conditions": {"languages": ["казахский"], "must_genres": ["исторический"],
                        "exclude_genres": ["военный"]}},
    28: {"conditions": {"languages": ["русский"], "must_genres": ["комедия"],
                        "max_minutes": 90}},
    29: {"conditions": {"exclude_genres": ["комедия"]},
         "must_rule": lambda f: "СССР" in f["countries"]
         and "комедия" not in f["genres"]},
}


def build(items, films):
    import kino  # запуск из корня проекта: uv run scripts/expect_big.py
    by_title = {}
    for film in films:
        by_title.setdefault(film["title"], film["id"])
    result, missing = [], []
    for n, item in enumerate(items):
        spec = SPECS.get(n, {})
        expect = dict(item.get("expect") or {})
        if spec.get("no_match") is False:
            expect.pop("no_match", None)
        if "conditions" in spec:
            expect["conditions"] = spec["conditions"]
            rule = kino.Filters(**spec["conditions"])
            fit = [f for f in films if kino.matches(f, rule)]
            if not fit:
                missing.append(f"{n}: под conditions не подходит ни один фильм")
        # Старый must собран по 56 фильмам. Где есть conditions или правило,
        # критерий берётся из них, иначе старый список дополняется
        replace = "conditions" in spec or "must_rule" in spec
        must = [] if replace else list(expect.get("must", []))
        expect.pop("must", None)
        if "must_rule" in spec:
            must += [f["id"] for f in films if spec["must_rule"](f)]
        for title in spec.get("must_titles", []):
            if title in by_title:
                must.append(by_title[title])
            else:
                missing.append(f"{n}: нет фильма «{title}»")
        if must:
            expect["must"] = list(dict.fromkeys(must))
        if "forbid_rule" in spec:
            forbid = expect.get("forbid", [])
            forbid += [f["id"] for f in films if spec["forbid_rule"](f)
                       and f["id"] not in expect.get("must", [])]
            expect["forbid"] = list(dict.fromkeys(forbid))
        result.append({"query": item["query"], "expect": expect})
    return result, missing


def main():
    sys.path.insert(0, ".")
    items = json.loads(QUERIES.read_text(encoding="utf-8"))
    films = json.loads(BIG.read_text(encoding="utf-8"))
    result, missing = build(items, films)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8")
    for n, item in enumerate(result):
        e = item["expect"]
        parts = [f"must {len(e['must'])}" if e.get("must") else "",
                 f"forbid {len(e['forbid'])}" if e.get("forbid") else "",
                 f"conditions {e['conditions']}" if e.get("conditions") else "",
                 "no_match" if e.get("no_match") else ""]
        print(f"{n:>2} {item['query'][:46]:46} {'; '.join(p for p in parts if p)}")
    print(f"\nЗаписано {len(result)} запросов в {OUT}")
    for line in missing:
        print("  ", line)


if __name__ == "__main__":
    main()
