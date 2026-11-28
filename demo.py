"""Заскриптованный разговор с ботом без Telegram: те же реплики на любой модели.

    uv run demo.py                  gpt-6-luna
    uv run demo.py --local          qwen3.5:4b через Ollama

Реплики проверяют уточнение, «ещё», исключение и казахский запрос. Для каждой
печатается ответ и время. Вызовы модели, как всегда, пишутся в calls.jsonl.
"""

import json
import sys
import time

import openai

import bot
import dialog
import kino

SCRIPT = [
    "посоветуй фильм",
    "хочется посмеяться, что-нибудь до полутора часов",
    "ещё",
    "второй уже смотрела",
    "уже смотрел Джентльмены удачи",
    "қазақша отбасылық фильм",
    "Күлпәшті көрдім, тағы бірдеңе ұсыншы",
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    model = bot.settings()
    try:
        client = kino.client_for(model)
    except openai.OpenAIError as error:
        print(error)
        return
    films = json.loads(kino.BIG_CATALOG.read_text(encoding="utf-8"))
    chat = dialog.Dialogue(client, model, films, understand=dialog.read_turn)
    print(f"Модель {model}\n")
    total = 0
    for text in SCRIPT:
        started = time.time()
        reply = chat.handle(text)
        seconds = time.time() - started
        total += seconds
        print(f"> {text}\n{reply}\n[{seconds:.1f} с]\n")
    print(f"Всего {total:.0f} с, исключено {len(chat.excluded)}, "
          f"показано {len(chat.shown)} фильмов без повторов")


if __name__ == "__main__":
    main()
