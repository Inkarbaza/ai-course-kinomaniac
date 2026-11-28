"""Прогон набора запросов queries.json через pick и проверка ожиданий.

    uv run check.py                                облачная модель gpt-6-luna
    uv run check.py --local                        локальная qwen3.5:4b через Ollama
    uv run check.py --model gemini-3.5-flash-lite  другая модель из kino.MODELS
    uv run check.py --runs 3                       весь набор 3 раза
    uv run check.py --pause 5                      пауза 5 с между запросами

Каждый вызов, как обычно, пишется в calls.jsonl. По каждому прогону печатаются
доля пройденных запросов, нарушения условий (фильмы из каталога, которые модель
назвала вопреки фильтрам), чужие id, секунды на запрос и цена.

Запрос с ожиданием не пройден, если вместо фильмов пришёл уточняющий вопрос
(clarify). Иначе он пройден, если:
- ожидался no_match, и исход no_match;
- есть must: исход ok и в ответе хотя бы один фильм из must;
- есть conditions (поля Filters): исход ok и каждый показанный фильм
  подходит под эти условия, проверка той же функцией kino.matches;
- есть forbid: в ответе нет ни одного фильма из forbid.
"""

import contextlib
import io
import json
import sys
import time
from collections import Counter
from pathlib import Path

import openai

import kino

QUERIES = Path("queries.json")


def option(name, default, kind=int):
    """Значение после флага: --runs 3 → 3."""
    if name in sys.argv:
        return kind(sys.argv[sys.argv.index(name) + 1])
    return default


def journal_rows():
    if not kino.JOURNAL.exists():
        return []
    lines = kino.JOURNAL.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def passed(expect, outcome, ids, films=()):
    """True/False для запроса с ожиданием, None если ожидания нет."""
    if not expect:
        return None
    shown = {str(i) for i in ids}
    if outcome == "clarify":
        # вопрос вместо ответа: человек фильма не получил
        return False
    if expect.get("no_match"):
        return outcome == "no_match"
    if expect.get("must") and not (outcome == "ok"
                                   and shown & set(expect["must"])):
        return False
    if expect.get("conditions"):
        rule = kino.Filters(**expect["conditions"])
        by_id = {str(f["id"]): f for f in films}
        if outcome != "ok" or not all(i in by_id and kino.matches(by_id[i], rule)
                                      for i in shown):
            return False
    return not shown & set(expect.get("forbid", []))


def count(rows, field):
    return sum(len(row.get(field) or []) for row in rows)


def run_once(client, model, items, films, pause, pick=kino.pick):
    """Один прогон набора: строка на запрос и итоги прогона.

    pick: функция подбора (kino.pick, kino.pick_big или kino.pick_all)."""
    titles = {str(f["id"]): f["title"] for f in films}
    stats = {"verdicts": [], "outcomes": Counter(), "rows": []}
    for item in items:
        before = len(journal_rows())
        # pick печатает фильмы для пользователя, здесь нужен только итог
        with contextlib.redirect_stdout(io.StringIO()):
            outcome, ids = pick(client, model, item["query"], films)
        rows = journal_rows()[before:]
        verdict = passed(item.get("expect"), outcome, ids, films)
        stats["verdicts"].append(verdict)
        stats["outcomes"][outcome] += 1
        stats["rows"] += rows
        mark = {True: "✅", False: "❌", None: "  "}[verdict]
        shown = "; ".join(titles[str(i)] for i in ids) or "-"
        broken = count(rows, "violations")
        note = f"  [нарушений {broken}]" if broken else ""
        print(f"{mark} {outcome:13} {item['query'][:44]:44}  {shown}{note}")
        time.sleep(pause)
    return stats


def summary(stats, queries):
    checked = [v for v in stats["verdicts"] if v is not None]
    rows = stats["rows"]
    return {
        "passed": sum(checked), "checked": len(checked),
        "violations": count(rows, "violations"),
        "rejected": count(rows, "rejected"),
        "seconds": sum(row.get("seconds", 0) for row in rows) / queries,
        "usd": sum(row.get("usd") or 0 for row in rows),
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    model = kino.LOCAL_MODEL if "--local" in sys.argv else kino.MODEL
    model = option("--model", model, str)
    runs = option("--runs", 1)
    pause = option("--pause", 0, float)
    try:
        client = kino.client_for(model)
    except openai.OpenAIError as error:
        print(error)
        return
    films = json.loads(kino.CATALOG.read_text(encoding="utf-8"))
    items = json.loads(QUERIES.read_text(encoding="utf-8"))
    print(f"Модель {model}: {len(items)} запросов × {runs} прогонов")

    results = []
    for n in range(1, runs + 1):
        print(f"\nПрогон {n}")
        results.append(run_once(client, model, items, films, pause))

    table = [summary(stats, len(items)) for stats in results]
    print(f"\nМодель: {model}")
    print(f"{'прогон':8}{'пройдено':>14}{'нарушений':>11}{'чужих id':>10}"
          f"{'с/запрос':>10}{'$ прогона':>11}")
    for n, s in enumerate(table, 1):
        share = s["passed"] / s["checked"] if s["checked"] else 0
        print(f"{n:<8}{s['passed']:>6} из {s['checked']:<2} {share:>4.0%}"
              f"{s['violations']:>10}{s['rejected']:>10}{s['seconds']:>10.1f}"
              f"{s['usd']:>11.4f}")

    outcomes = sum((stats["outcomes"] for stats in results), Counter())
    total_passed = sum(s["passed"] for s in table)
    total_checked = sum(s["checked"] for s in table)
    every = sum(all(stats["verdicts"][i] for stats in results)
                for i in range(len(items))
                if results[0]["verdicts"][i] is not None)
    print(f"\nИсходы: {dict(outcomes)}")
    print(f"Чужих id поймано: {sum(s['rejected'] for s in table)}")
    print(f"Нарушений условий отброшено: {sum(s['violations'] for s in table)}")
    print(f"Пройдено: {total_passed} из {total_checked} запросов с ожиданием "
          f"({total_passed / max(total_checked, 1):.0%})")
    if runs > 1:
        print(f"Пройдено во всех {runs} прогонах: {every} из {len(items)}")
    print(f"Секунд на запрос: {sum(s['seconds'] for s in table) / runs:.1f}, "
          f"стоимость: ${sum(s['usd'] for s in table):.4f}")


if __name__ == "__main__":
    main()
