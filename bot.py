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
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler,
                          ContextTypes, MessageHandler, filters)

import dialog
import kino

HELLO = """Привет! Я помогу выбрать фильм на вечер 🎬

Напишите, что хочется посмотреть, своими словами, по-русски или по-казахски.
Под ответом будет кнопка «Ещё варианты». Если фильм уже видели, просто скажите, \
и я его больше не предложу.

/reset начать заново"""
MORE_BUTTON = InlineKeyboardMarkup(
    [[InlineKeyboardButton("Ещё варианты", callback_data="more")]])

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


def locked(step, *args):
    with LOCK:
        return step(*args)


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
    await update.message.reply_text("Начнём сначала. Что хотите посмотреть?")


async def respond(update, context, step, *args):
    """Подбор в отдельном потоке со значком «печатает…»; под ответом с
    фильмами кнопка «Ещё варианты»."""
    chat = conversation(context)
    done = asyncio.Event()
    indicator = asyncio.create_task(typing(context.bot, update.effective_chat.id, done))
    try:
        reply = await asyncio.to_thread(locked, step, *args)
    finally:
        done.set()
        await indicator
    await update.effective_chat.send_message(
        reply[:LIMIT], reply_markup=MORE_BUTTON if chat.found else None)


async def message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = conversation(context)
    await respond(update, context, chat.handle, update.message.text)


async def more(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Нажата кнопка «Ещё варианты»: то же, что сообщение «ещё»."""
    query = update.callback_query
    await query.answer()
    # кнопка остаётся только под последним ответом
    await query.edit_message_reply_markup(reply_markup=None)
    await respond(update, context, conversation(context).more)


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
    app.add_handler(CallbackQueryHandler(more, pattern="^more$"))
    print(f"Бот запущен, модель {model}. Остановка: Ctrl+C")
    app.run_polling()


if __name__ == "__main__":
    main()
