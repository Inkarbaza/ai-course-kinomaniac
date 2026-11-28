"""Описания для большого каталога: начало раздела «Сюжет» русской Википедии.

    uv run scripts/describe_big.py

Модель здесь не участвует: описание это первые предложения раздела «Сюжет»
статьи (если раздела нет, то начала статьи), не длиннее 300 знаков. Текст
Википедии распространяется по лицензии CC BY-SA 4.0. Готовые описания копятся
в data/big_descriptions.json. Повторный запуск дописывает недостающие и заново
скачивает слабые: слишком короткие, оборванные на сокращении, со ссылкой
«См. …» или со знаками ударения.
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
# Описание короче этого дополняется началом следующего предложения
MIN = 120
PAUSE = 1.0
# Граница предложения: знак конца, пробел и заглавная буква или кавычка
SENTENCE = re.compile(r"(?<=[.!?…])\s+(?=[А-ЯЁA-Z«\"(])")
# Сокращения, после которых точка не заканчивает предложение: «(англ. Rekall)»
ABBREVIATION = re.compile(
    r"\b(англ|яп|фр|нем|итал|исп|каз|кит|кор|лат|т|г|гг|им|св|ок|др|ст)\.$")
ACCENT = "\u0301"  # знак ударения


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
    return " ".join(body.replace(ACCENT, "").split())


def sentences(text):
    """Предложения текста. Кусок после сокращения приклеивается к предыдущему,
    ссылки на другие статьи («См. …») выбрасываются."""
    result = []
    for piece in SENTENCE.split(text):
        if result and ABBREVIATION.search(result[-1]):
            result[-1] += " " + piece
        else:
            result.append(piece)
    return [x for x in result if not x.startswith("См.")]


def cut(text, size):
    """Начало текста не длиннее size знаков, по границе слова, с многоточием."""
    return text[:size].rsplit(" ", 1)[0].rstrip(",;:—-") + "…"


def shorten(text):
    """Целые предложения, пока влезают в MAX знаков. Если вышло короче MIN,
    добавляется начало следующего предложения, обрезанное по слову."""
    result, rest = "", sentences(text)
    while rest and len(result) + len(rest[0]) + 1 <= MAX:
        result = f"{result} {rest.pop(0)}".strip()
    if rest and len(result) < MIN:
        result = f"{result} {cut(rest[0], MAX - len(result) - 1)}".strip()
    return result


def weak(text):
    return (len(text) < MIN or text.startswith("См.") or ACCENT in text
            or ABBREVIATION.search(text) is not None)


def main():
    films = json.loads(FILMS.read_text(encoding="utf-8"))
    done = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    todo = [f for f in films if f["qid"] not in done or weak(done[f["qid"]])]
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
