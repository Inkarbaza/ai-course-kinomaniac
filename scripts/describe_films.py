"""Короткие описания фильмов: модель пересказывает сюжет из Википедии.

    uv run scripts/describe_films.py

Берёт data/wikidata_films.json, для каждого фильма скачивает раздел «Сюжет»
статьи ruwiki; если его нет, раздел Plot английской статьи. Модель пересказывает
текст по-русски в одном-двух предложениях. Год, длительность, страны и языки
модель не трогает: они уже взяты из Wikidata. Готовые описания копятся в
data/descriptions.json, повторный запуск дописывает только недостающие.
"""

import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import truststore
from dotenv import load_dotenv
from openai import OpenAI

truststore.inject_into_ssl()
sys.stdout.reconfigure(encoding="utf-8")

FILMS = Path("data/wikidata_films.json")
OUT = Path("data/descriptions.json")
MODEL = "gpt-6-luna"
HEADERS = {"User-Agent": "kinomaniac-study/0.1"}
LIMIT = 3000
PAUSE = 1.5
INSTRUCTIONS = """Перескажи сюжет фильма по тексту в <статья> одним-двумя
предложениями по-русски, не длиннее 250 знаков. Только завязка, без концовки
и спойлеров, без оценок, без года, режиссёра и актёров. Только факты из статьи.
Ответ: сам пересказ, без кавычек и вступления. Если сюжета в статье нет,
ответь одним словом НЕТ."""
# Заголовки разделов с сюжетом в русской и английской Википедии
PLOT = {"ru": r"Сюжет[^=]*|Синопсис", "en": r"Plot|Synopsis|Premise"}


def get_json(url, tries=5):
    """GET с повтором: на 429 Википедия просит подождать (Retry-After)."""
    for attempt in range(tries):
        try:
            request = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(request, timeout=60) as answer:
                return json.load(answer)
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt == tries - 1:
                raise
            time.sleep(int(error.headers.get("Retry-After") or 10))


def wiki(lang, title, **params):
    query = urllib.parse.urlencode({"action": "query", "titles": title,
                                    "redirects": 1, "format": "json",
                                    "formatversion": 2, **params})
    data = get_json(f"https://{lang}.wikipedia.org/w/api.php?{query}")
    return data["query"]["pages"][0]


def plot(lang, title):
    """Текст раздела с сюжетом или пустая строка."""
    page = wiki(lang, title, prop="extracts", explaintext=1,
                exsectionformat="wiki")
    text = page.get("extract", "")
    found = re.search(rf"^==\s*({PLOT[lang]})\s*==\s*$(.*?)(?=^==\s|\Z)",
                      text, re.M | re.S)
    return found.group(2).strip()[:LIMIT] if found else ""


def english_title(ru_title):
    page = wiki("ru", ru_title, prop="langlinks", lllang="en")
    links = page.get("langlinks") or []
    return links[0]["title"] if links else None


def source_text(ruwiki_url):
    ru_title = urllib.parse.unquote(ruwiki_url.rsplit("/", 1)[1])
    text = plot("ru", ru_title)
    if text:
        return text
    time.sleep(PAUSE)
    en_title = english_title(ru_title)
    if en_title:
        time.sleep(PAUSE)
        return plot("en", en_title)
    return ""


def retell(client, title, text):
    completion = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": INSTRUCTIONS},
            {"role": "user", "content": f"<фильм>{title}</фильм>\n"
                                        f"<статья>{text}</статья>"},
        ],
        max_completion_tokens=300,
        reasoning_effort="none",
    )
    return completion.choices[0].message.content.strip()


def main():
    load_dotenv()
    client = OpenAI()
    films = json.loads(FILMS.read_text(encoding="utf-8"))
    done = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    missing = []
    for film in films:
        if film["qid"] in done:
            continue
        text = source_text(film["ruwiki"])
        answer = retell(client, film["title"], text) if text else "НЕТ"
        if answer.strip(" .").upper() == "НЕТ":
            missing.append(film["title"])
            print(f"{film['title']}: сюжета в Википедии нет")
        else:
            done[film["qid"]] = answer
            OUT.write_text(json.dumps(done, ensure_ascii=False, indent=1),
                           encoding="utf-8")
            print(f"{film['title']}: {answer}")
        time.sleep(PAUSE)
    print(f"\nОписаний: {len(done)} из {len(films)}")
    if missing:
        print("Без описания:", ", ".join(missing))


if __name__ == "__main__":
    main()
