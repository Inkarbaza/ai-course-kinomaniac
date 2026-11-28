"""Два замера большого каталога films_big.json на наборе queries.json.

    uv run check_big.py recall          отбор отдельно, без модели
    uv run check_big.py big             весь путь: 30 кандидатов → модель
    uv run check_big.py whole           весь путь: весь каталог в промпте
    uv run check_big.py big --runs 3    несколько прогонов, --model как в check.py

Запросы те же, что в queries.json, ожидания из queries_big.json: они собраны
под большой каталог (scripts/expect_big.py).

recall: для каждого запроса с must проверяется, попал ли хотя бы один фильм из
must в 30 кандидатов candidates(); для запросов с conditions считается доля
кандидатов, которые подходят под условия. Модель не вызывается, это бесплатно.

big и whole: тот же прогон, что в check.py (доля пройденных, токены, цена,
секунды), но подбор идёт через kino.pick_big или kino.pick_all по films_big.json.
"""

import json
import sys
import time
from pathlib import Path

import openai

import check
import kino

BIG = Path("films_big.json")
QUERIES = Path("queries_big.json")
K = 30


def recall(films, items):
    by_id = {str(f["id"]): f for f in films}
    hits, total, shares, seconds = 0, 0, [], []
    for item in items:
        expect = item.get("expect") or {}
        must = set(expect.get("must", []))
        if not must and not expect.get("conditions"):
            continue
        started = time.time()
        ids = [str(i) for i in kino.candidates(item["query"], films, K)]
        seconds.append(time.time() - started)
        line = []
        if must:
            found = [i for i in ids if i in must]
            total += 1
            hits += bool(found)
            names = "; ".join(by_id[i]["title"] for i in found[:3]) or "-"
            line.append(f"{'✅' if found else '❌'} must: {names}")
        if expect.get("conditions"):
            # Подходящих фильмов в каталоге может быть меньше K: доля считается
            # от того, сколько их вообще можно было найти
            rule = kino.Filters(**expect["conditions"])
            fit = sum(kino.matches(f, rule) for f in films)
            good = sum(kino.matches(by_id[i], rule) for i in ids)
            share = good / max(min(K, fit), 1)
            shares.append(share)
            line.append(f"условия: {good} из {min(K, fit)} возможных")
        print(f"{item['query'][:44]:44}  {' | '.join(line)}")
    print(f"\nФильм из must попал в {K} кандидатов: {hits} из {total} запросов "
          f"({hits / total:.0%})")
    print(f"Кандидаты подходят под условия запроса: в среднем "
          f"{sum(shares) / len(shares):.0%} по {len(shares)} запросам")
    print(f"Отбор: в среднем {sum(seconds) / len(seconds) * 1000:.0f} мс на запрос, "
          f"первый запрос {seconds[0] * 1000:.0f} мс (TF-IDF всего каталога)")


def full_path(films, items, mode):
    model = check.option("--model", kino.MODEL, str)
    runs = check.option("--runs", 1)
    pause = check.option("--pause", 0, float)
    pick = kino.pick_big if mode == "big" else kino.pick_all
    try:
        client = kino.client_for(model)
    except openai.OpenAIError as error:
        print(error)
        return
    print(f"Модель {model}, {mode}: {len(items)} запросов × {runs}")
    results = []
    for n in range(1, runs + 1):
        print(f"\nПрогон {n}")
        results.append(check.run_once(client, model, items, films, pause, pick))
    for n, stats in enumerate(results, 1):
        s = check.summary(stats, len(items))
        rows = [r for r in stats["rows"] if r.get("usage")]
        tokens = sum(r["usage"]["prompt_tokens"] for r in rows) / max(len(rows), 1)
        print(f"\nПрогон {n}: пройдено {s['passed']} из {s['checked']} "
              f"({s['passed'] / s['checked']:.0%}), чужих id {s['rejected']}, "
              f"нарушений {s['violations']}")
        print(f"  входных токенов на запрос {tokens:.0f}, {s['seconds']:.1f} с на "
              f"запрос, ${s['usd']:.4f} за прогон (${s['usd'] / len(items):.5f} "
              f"за запрос)")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    mode = sys.argv[1] if len(sys.argv) > 1 else "recall"
    films = json.loads(BIG.read_text(encoding="utf-8"))
    items = json.loads(QUERIES.read_text(encoding="utf-8"))
    if mode == "recall":
        recall(films, items)
    elif mode in ("big", "whole"):
        full_path(films, items, mode)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
