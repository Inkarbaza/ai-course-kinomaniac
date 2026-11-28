"""Журнал вызовов calls.jsonl: исход, токены, секунды и цена каждого вызова.

    uv run show.py        последние 10 вызовов и итог по всему журналу
    uv run show.py all    все вызовы

Один запрос пользователя это один или два вызова модели: step filters (разбор
условий) и step choice (выбор фильмов). Строки без step записаны до появления
фильтров, в них только выбор. Запросы считаются по строкам выбора.
"""

import json
import sys
from collections import Counter
from pathlib import Path

JOURNAL = Path("calls.jsonl")
LAST = 10


def cached(usage):
    """Сколько входных токенов взято из кэша промпта."""
    details = usage.get("prompt_tokens_details") or {}
    return details.get("cached_tokens") or 0


def is_request(row):
    return row.get("step", "choice") == "choice"


def table(rows):
    print(f"{'время':19}  {'модель':21}  {'шаг':7}  {'исход':13}  {'вход':>6}  "
          f"{'кэш':>6}  {'выход':>5}  {'сек':>5}  {'$':>8}")
    for row in rows:
        usage = row.get("usage") or {}
        print(f"{row.get('time', ''):19}  {row.get('model', ''):21}  "
              f"{row.get('step', ''):7}  {row.get('outcome', ''):13}  "
              f"{usage.get('prompt_tokens', 0):>6}  {cached(usage):>6}  "
              f"{usage.get('completion_tokens', 0):>5}  {row.get('seconds', 0):>5}  "
              f"{row.get('usd', 0):>8.5f}")


def summary(rows):
    requests = [row for row in rows if is_request(row)]
    outcomes = Counter(row.get("outcome") for row in requests)
    usages = [row.get("usage") or {} for row in rows]
    print()
    print(f"Запросов: {len(requests)} ("
          + ", ".join(f"{name} {n}" for name, n in outcomes.most_common())
          + f"), вызовов модели: {len(rows)}")
    print(f"Токенов: вход {sum(u.get('prompt_tokens', 0) for u in usages)} "
          f"(из кэша {sum(cached(u) for u in usages)}), "
          f"выход {sum(u.get('completion_tokens', 0) for u in usages)}")
    print(f"Отклонено чужих id: {sum(len(r.get('rejected') or []) for r in rows)}, "
          f"отброшено нарушений условий: "
          f"{sum(len(r.get('violations') or []) for r in rows)}")
    print(f"Стоимость всего журнала: ${sum(row.get('usd') or 0 for row in rows):.4f}")
    # Средняя цена и время одного запроса (оба шага) по каждой модели
    for model in sorted({row.get("model") for row in rows}):
        mine = [row for row in rows if row.get("model") == model]
        n = sum(is_request(row) for row in mine)
        if not n:
            continue
        one = sum(row.get("usd") or 0 for row in mine) / n
        seconds = sum(row.get("seconds", 0) for row in mine) / n
        print(f"{model}: запросов {n}, один запрос ${one:.5f} ({seconds:.1f} с), "
              f"1000 запросов ${one * 1000:.2f}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if not JOURNAL.exists():
        print("Журнал пуст: файла calls.jsonl ещё нет")
        return
    lines = JOURNAL.read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines if line.strip()]
    table(rows if "all" in sys.argv[1:] else rows[-LAST:])
    summary(rows)


if __name__ == "__main__":
    main()
