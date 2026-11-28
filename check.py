"""Прогон набора запросов queries.json через pick и проверка ожиданий.

    uv run check.py                облачная модель gpt-6-luna
    uv run check.py --local        локальная qwen3.5:4b через Ollama
    uv run check.py --runs 3       каждый запрос по 3 раза

Каждый вызов, как обычно, пишется в calls.jsonl. В конце печатаются исходы,
сколько чужих id поймала проверка в коде и сколько запросов с ожиданием
пройдено.

Запрос с ожиданием пройден, если:
- ожидался no_match, и исход no_match;
- есть must: исход ok и в ответе хотя бы один фильм из must;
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
from dotenv import load_dotenv
from openai import OpenAI

import kino

QUERIES = Path("queries.json")


def option(name, default):
    """Значение после флага: --runs 3 → 3."""
    if name in sys.argv:
        return int(sys.argv[sys.argv.index(name) + 1])
    return default


def journal_rows():
    if not kino.JOURNAL.exists():
        return []
    lines = kino.JOURNAL.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def passed(expect, outcome, ids):
    """True/False для запроса с ожиданием, None если ожидания нет."""
    if not expect:
        return None
    shown = {str(i) for i in ids}
    if expect.get("no_match"):
        return outcome == "no_match"
    if expect.get("must") and not (outcome == "ok"
                                   and shown & set(expect["must"])):
        return False
    return not shown & set(expect.get("forbid", []))


def client_and_model():
    if "--local" in sys.argv:
        return (OpenAI(base_url=kino.LOCAL_URL, api_key="ollama", max_retries=0),
                kino.LOCAL_MODEL)
    load_dotenv()
    return OpenAI(), kino.MODEL


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        client, model = client_and_model()
    except openai.OpenAIError:
        print("Нет ключа: скопируйте .env.example в .env и впишите OPENAI_API_KEY")
        return
    runs = option("--runs", 1)
    films = json.loads(kino.CATALOG.read_text(encoding="utf-8"))
    titles = {str(f["id"]): f["title"] for f in films}
    items = json.loads(QUERIES.read_text(encoding="utf-8"))
    print(f"Модель {model}: {len(items)} запросов × {runs} = "
          f"{len(items) * runs} вызовов\n")

    outcomes, results, new_rows = Counter(), [], []
    started = time.time()
    for run in range(runs):
        for item in items:
            before = len(journal_rows())
            # pick печатает фильмы для пользователя, здесь нужен только итог
            with contextlib.redirect_stdout(io.StringIO()):
                outcome, ids = kino.pick(client, model, item["query"], films)
            rows = journal_rows()[before:]
            new_rows += rows
            outcomes[outcome] += 1
            verdict = passed(item.get("expect"), outcome, ids)
            results.append(verdict)
            mark = {True: "✅", False: "❌", None: "  "}[verdict]
            shown = "; ".join(titles[str(i)] for i in ids) or "-"
            print(f"{mark} {outcome:13} {item['query'][:48]:48}  {shown}")
    seconds = time.time() - started

    rejected = sum(len(row.get("rejected") or []) for row in new_rows)
    usd = sum(row.get("usd") or 0 for row in new_rows)
    checked = [r for r in results if r is not None]
    print(f"\nМодель: {model}")
    print(f"Исходы: {dict(outcomes)}")
    print(f"Чужих id поймано: {rejected}")
    print(f"Пройдено: {sum(checked)} из {len(checked)} запросов с ожиданием")
    print(f"Время: {seconds:.0f} с, стоимость: ${usd:.4f}")


if __name__ == "__main__":
    main()
