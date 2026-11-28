"""Опыт с памятью модели: год и длительность 10 фильмов без каталога.

    uv run memory.py            облачная модель gpt-6-luna
    uv run memory.py --local    локальная qwen3.5:4b

Модель получает только названия фильмов из films.json и отвечает по памяти.
Код сравнивает её ответы с каталогом. Расхождение по году: год не совпал.
Расхождение по длительности: разница больше 3 минут (разные версии одного
фильма отличаются на минуту-две). Фильмы выбираются случайно с постоянным
seed: 5 казахстанских и 5 остальных, чтобы опыт повторялся.
"""

import json
import random
import sys
from pathlib import Path

import openai
from dotenv import load_dotenv
from openai import OpenAI
from pydantic import BaseModel

import kino

SEED = 2026
TOLERANCE = 3
INSTRUCTIONS = """Для каждого фильма из <фильмы> укажи год выхода и
длительность в минутах. Отвечай по памяти. Название пиши точно как в списке."""


class Fact(BaseModel):
    title: str
    year: int
    minutes: int


class Facts(BaseModel):
    films: list[Fact]


def sample(films):
    rng = random.Random(SEED)
    kazakh = [f for f in films if "Казахстан" in f["countries"]]
    other = [f for f in films if "Казахстан" not in f["countries"]]
    return rng.sample(kazakh, 5) + rng.sample(other, 5)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if "--local" in sys.argv:
        client = OpenAI(base_url=kino.LOCAL_URL, api_key="ollama")
        model = kino.LOCAL_MODEL
    else:
        load_dotenv()
        client, model = OpenAI(), kino.MODEL
    films = sample(json.loads(kino.CATALOG.read_text(encoding="utf-8")))
    titles = "\n".join(f["title"] for f in films)
    try:
        completion = client.chat.completions.parse(
            model=model,
            messages=[{"role": "system", "content": INSTRUCTIONS},
                      {"role": "user", "content": f"<фильмы>\n{titles}\n</фильмы>"}],
            response_format=Facts,
            reasoning_effort="none",
        )
    except openai.OpenAIError as error:
        print("Модель не ответила:", error)
        return
    answers = {a.title: a for a in completion.choices[0].message.parsed.films}

    rows, wrong_year, wrong_minutes = [], 0, 0
    print(f"Модель {model}, без каталога\n")
    print(f"{'фильм':34}  {'каталог':>12}  {'модель':>12}  расхождения")
    for film in films:
        answer = answers.get(film["title"])
        year = answer.year if answer else None
        minutes = answer.minutes if answer else None
        bad_year = year != film["year"]
        bad_minutes = minutes is None or abs(minutes - film["minutes"]) > TOLERANCE
        wrong_year += bad_year
        wrong_minutes += bad_minutes
        notes = ", ".join(n for n, bad in [("год", bad_year),
                                           ("длительность", bad_minutes)] if bad)
        print(f"{film['title'][:34]:34}  {film['year']:>4}, {film['minutes']:>3} мин  "
              f"{year!s:>4}, {minutes!s:>3} мин  {notes or 'нет'}")
        rows.append({"title": film["title"], "catalog": [film["year"], film["minutes"]],
                     "model": [year, minutes], "kazakh": "Казахстан" in film["countries"]})

    print(f"\nРасхождений: год {wrong_year} из 10, длительность {wrong_minutes} из 10")
    for group, flag in [("казахстанские", True), ("остальные", False)]:
        part = [r for r in rows if r["kazakh"] == flag]
        bad = sum(r["model"][0] != r["catalog"][0] for r in part)
        print(f"  {group}: ошибок в году {bad} из {len(part)}")
    result = Path(f"data/memory_{model.replace(':', '_')}.json")
    result.write_text(json.dumps({"model": model, "rows": rows}, ensure_ascii=False,
                                 indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
