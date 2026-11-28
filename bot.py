"""Telegram-бот Киноманьяк: подбор по большому каталогу в диалоге.

    uv run bot.py                      облачная gpt-6-luna
    uv run bot.py --local              локальная qwen3.5:4b через Ollama, $0
    uv run bot.py --model ИМЯ          другая модель из kino.MODELS

Токен бота TELEGRAM_BOT_TOKEN берётся из .env, его выдаёт @BotFather.
У каждого чата свой разговор dialog.Dialogue: показанные и исключённые фильмы
помнятся до /reset. Подбор идёт по films_big.json через kino.pick_big.
"""

import asyncio
import json
import os
import sys
import threading

import openai
from dotenv import load_dotenv
from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import (Application, CommandHandler, ContextTypes,
                          MessageHandler, filters)

import dialog
import kino

HELLO = """Привет! Я подбираю фильмы из своего каталога (1154 фильма).

Напишите, что хотите посмотреть, по-русски или по-казахски:
• «комедия для вечера с друзьями, без ужасов»
• «что посмотреть с мамой на казахском, до двух часов»
• «қазақша отбасылық фильм»

«ещё» покажет другие фильмы по тому же запросу.
«второй уже смотрела» или «Күлпәшті көрдім» уберёт фильм до конца разговора.
/reset начнёт разговор заново."""

# Подбор печатает ответ в stdout, а перехват stdout общий на весь процесс:
# подборы идут по одному. Локальная модель всё равно отвечает по очереди.
LOCK = threading.Lock()
# Сообщение Telegram не длиннее 4096 знаков
LIMIT = 4000


def settings():
    model = kino.LOCAL_MODEL if "--local" in sys.argv else kino.MODEL
    if "--model" in sys.argv:
        model = sys.argv[sys.argv.index("--model") + 1]
    return model


def conversation(context):
    """Разговор этого чата; создаётся при первом сообщении."""
    if "dialogue" not in context.chat_data:
        data = context.bot_data
        context.chat_data["dialogue"] = dialog.Dialogue(
            data["client"], data["model"], data["films"],
            understand=dialog.read_turn)
    return context.chat_data["dialogue"]


def answer(chat, text):
    with LOCK:
        return chat.handle(text)


async def typing(bot, chat_id, done):
    """Значок «печатает…», пока идёт подбор: Telegram показывает его 5 секунд."""
    while not done.is_set():
        await bot.send_chat_action(chat_id, ChatAction.TYPING)
        try:
            await asyncio.wait_for(done.wait(), timeout=4)
        except TimeoutError:
            pass


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    conversation(context).reset()
    await update.message.reply_text(HELLO)


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    conversation(context).reset()
    await update.message.reply_text("Начнём заново: показанные и исключённые "
                                    "фильмы забыты. Что хотите посмотреть?")


async def message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    done = asyncio.Event()
    indicator = asyncio.create_task(typing(context.bot, update.effective_chat.id, done))
    try:
        reply = await asyncio.to_thread(answer, conversation(context),
                                        update.message.text)
    finally:
        done.set()
        await indicator
    await update.message.reply_text(reply[:LIMIT])


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    load_dotenv()
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        print("Нет TELEGRAM_BOT_TOKEN: создайте бота у @BotFather и впишите токен в .env")
        return
    model = settings()
    try:
        client = kino.client_for(model)
    except openai.OpenAIError as error:
        print(error)
        return
    app = Application.builder().token(token).build()
    app.bot_data.update(client=client, model=model, films=json.loads(
        kino.BIG_CATALOG.read_text(encoding="utf-8")))
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message))
    print(f"Бот запущен, модель {model}. Остановка: Ctrl+C")
    app.run_polling()


if __name__ == "__main__":
    main()
