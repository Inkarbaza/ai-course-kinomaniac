"""Журнал вызовов calls.jsonl: исход, токены, секунды и цена каждого вызова.

    uv run show.py        последние 10 вызовов и итог по всему журналу
    uv run show.py all    все вызовы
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


def table(rows):
    print(f"{'время':19}  {'модель':11}  {'исход':13}  {'вход':>6}  {'кэш':>6}  "
          f"{'выход':>5}  {'сек':>5}  {'$':>8}")
    for row in rows:
        usage = row.get("usage") or {}
        print(f"{row.get('time', ''):19}  {row.get('model', ''):11}  "
              f"{row.get('outcome', ''):13}  {usage.get('prompt_tokens', 0):>6}  "
              f"{cached(usage):>6}  {usage.get('completion_tokens', 0):>5}  "
              f"{row.get('seconds', 0):>5}  {row.get('usd', 0):>8.5f}")


def summary(rows):
    outcomes = Counter(row.get("outcome") for row in rows)
    usages = [row.get("usage") or {} for row in rows]
    rejected = sum(len(row.get("rejected") or []) for row in rows)
    print()
    print(f"Вызовов: {len(rows)} ("
          + ", ".join(f"{name} {n}" for name, n in outcomes.most_common()) + ")")
    print(f"Токенов: вход {sum(u.get('prompt_tokens', 0) for u in usages)} "
          f"(из кэша {sum(cached(u) for u in usages)}), "
          f"выход {sum(u.get('completion_tokens', 0) for u in usages)}")
    print(f"Отклонено чужих id: {rejected}")
    print(f"Стоимость всего журнала: ${sum(row.get('usd') or 0 for row in rows):.4f}")
    # Средняя цена одного запроса по каждой модели, только вызовы с токенами
    for model in sorted({row.get("model") for row in rows}):
        priced = [row for row in rows if row.get("model") == model
                  and row.get("usage")]
        if not priced:
            continue
        one = sum(row.get("usd") or 0 for row in priced) / len(priced)
        avg_in = sum(row["usage"]["prompt_tokens"] for row in priced) / len(priced)
        seconds = sum(row.get("seconds", 0) for row in priced) / len(priced)
        print(f"{model}: один запрос ${one:.5f} (вход {avg_in:.0f} токенов, "
              f"{seconds:.1f} с), 1000 запросов ${one * 1000:.2f}")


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
