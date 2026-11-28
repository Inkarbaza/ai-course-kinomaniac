"""Описания для большого каталога: начало раздела «Сюжет» русской Википедии.

    uv run scripts/describe_big.py

Модель здесь не участвует: описание это первые предложения раздела «Сюжет»
статьи (если раздела нет, то начала статьи), не длиннее 300 знаков. Текст
Википедии распространяется по лицензии CC BY-SA 4.0. Готовые описания копятся
в data/big_descriptions.json, повторный запуск дописывает только недостающие.
"""

import json
import re
import sys
import time
import urllib.parse
from pathlib import Path

import describe_films as df

sys.stdout.reconfigure(encoding="utf-8")

FILMS = Path("data/wikidata_big.json")
OUT = Path("data/big_descriptions.json")
MAX = 300
PAUSE = 1.0
# Граница предложения: знак конца, пробел и заглавная буква или кавычка
SENTENCE = re.compile(r"(?<=[.!?…])\s+(?=[А-ЯЁA-Z«\"(])")


def article_text(url):
    title = urllib.parse.unquote(url.rsplit("/", 1)[1])
    page = df.wiki("ru", title, prop="extracts", explaintext=1,
                   exsectionformat="wiki")
    return page.get("extract", "")


def plot_or_intro(text):
    found = re.search(rf"^==\s*({df.PLOT['ru']})\s*==\s*$(.*?)(?=^==\s|\Z)",
                      text, re.M | re.S)
    body = found.group(2) if found else text.split("\n==", 1)[0]
    body = re.sub(r"^=+.*=+\s*$", "", body, flags=re.M)  # подзаголовки
    return " ".join(body.split())


def shorten(text):
    """Целые предложения, пока влезают в MAX знаков; длинное первое режется по слову."""
    result = ""
    for sentence in SENTENCE.split(text):
        if len(result) + len(sentence) + 1 > MAX:
            break
        result = f"{result} {sentence}".strip()
    if not result and text:
        result = text[:MAX].rsplit(" ", 1)[0].rstrip(",;:—-") + "…"
    return result


def main():
    films = json.loads(FILMS.read_text(encoding="utf-8"))
    done = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    todo = [f for f in films if f["qid"] not in done]
    print(f"Описаний есть {len(done)}, нужно ещё {len(todo)}")
    for n, film in enumerate(todo, 1):
        text = shorten(plot_or_intro(article_text(film["ruwiki"])))
        if text:
            done[film["qid"]] = text
        if n % 20 == 0 or n == len(todo):
            OUT.write_text(json.dumps(done, ensure_ascii=False, indent=1),
                           encoding="utf-8")
            print(f"  {n} из {len(todo)}: {film['title']}: {text[:80]}")
        time.sleep(PAUSE)
    print(f"Описаний: {len(done)} из {len(films)}")


if __name__ == "__main__":
    main()
