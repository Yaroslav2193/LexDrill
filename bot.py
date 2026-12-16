import asyncio
import json
import logging
import os
import random
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

# ==========================================
# НАСТРОЙКИ
# ==========================================
BOT_TOKEN = os.getenv("BOT_TOKEN", "ВСТАВЬ_СЮДА_ТОКЕН_БОТА")
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://your-domain.com/webapp.html")

SERVE_LOCAL_WEBAPP = os.getenv("SERVE_LOCAL_WEBAPP", "1") == "1"
WEBAPP_HOST = os.getenv("WEBAPP_HOST", "0.0.0.0")
WEBAPP_PORT = int(os.getenv("WEBAPP_PORT", "8080"))

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "data.json"

logging.basicConfig(level=logging.INFO)
router = Router()

with open(DATA_PATH, "r", encoding="utf-8") as f:
    DB: dict = json.load(f)

USER_STATE: dict[int, dict] = {}


def start_static_server() -> None:
    handler = partial(SimpleHTTPRequestHandler, directory=str(BASE_DIR))
    server = ThreadingHTTPServer((WEBAPP_HOST, WEBAPP_PORT), handler)
    logging.info("Локальный сервер WebApp запущен: http://%s:%s/webapp.html", WEBAPP_HOST, WEBAPP_PORT)
    server.serve_forever()


def main_reply_kb() -> ReplyKeyboardMarkup:
    rows = []
    if WEBAPP_URL.startswith("https://") and "your-domain.com" not in WEBAPP_URL:
        rows.append([KeyboardButton(text="🌸 Открыть тренажёр LexDrill", web_app=WebAppInfo(url=WEBAPP_URL))])
    rows.append([KeyboardButton(text="🎯 Быстрый вопрос в чате"), KeyboardButton(text="🔎 Найти слово")])
    rows.append([KeyboardButton(text="📊 Статистика базы"), KeyboardButton(text="🎬 Разбор Coca-Cola")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def webapp_inline_kb() -> InlineKeyboardMarkup | None:
    if WEBAPP_URL.startswith("https://") and "your-domain.com" not in WEBAPP_URL:
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🌸 Запустить WebApp LexDrill", web_app=WebAppInfo(url=WEBAPP_URL))]
            ]
        )
    return None


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    total = (
        len(DB.get("vocab", []))
        + len(DB.get("idioms", []))
        + len(DB.get("mcq", []))
        + len(DB.get("definitions_quiz", []))
        + len(DB.get("idioms_gap", []))
        + len(DB.get("idioms_context", []))
        + len(DB.get("prepositions", []))
        + len(DB.get("synonyms_antonyms", []))
        + len(DB.get("translations", []))
    )
    text = (
        "🌸 <b>LexDrill — Полный тренажёр лексики и идиом</b>\n\n"
        f"В единой базе <code>data.json</code> собрано <b>{total}</b> карточек и заданий:\n"
        f"• Слова и выражения: <b>{len(DB.get('vocab', []))}</b>\n"
        f"• Идиомы (с примерами и списками): <b>{len(DB.get('idioms', []))}</b>\n"
        f"• Тесты MCQ (4 блока): <b>{len(DB.get('mcq', []))}</b>\n"
        f"• Определения и таблица: <b>{len(DB.get('definitions_quiz', []))}</b>\n"
        f"• Идиомы с пропуском: <b>{len(DB.get('idioms_gap', []))}</b>\n"
        f"• Идиомы в контексте: <b>{len(DB.get('idioms_context', []))}</b>\n"
        f"• Предлоги: <b>{len(DB.get('prepositions', []))}</b>\n"
        f"• Синонимы и антонимы: <b>{len(DB.get('synonyms_antonyms', []))}</b>\n"
        f"• Перевод предложений: <b>{len(DB.get('translations', []))}</b>\n"
        "+ Разбор рекламы <b>Coca-Cola</b> и фразы для анализа рекламы."
    )
    await message.answer(text, parse_mode="HTML", reply_markup=main_reply_kb())
    ikb = webapp_inline_kb()
    if ikb:
        await message.answer("Открыть интерактивное приложение:", reply_markup=ikb)


@router.message(Command("stats"))
@router.message(F.text == "📊 Статистика базы")
async def cmd_stats(message: Message) -> None:
    lines = [
        "📊 <b>Состав полной базы data.json:</b>",
        f"• Слова и выражения: <b>{len(DB.get('vocab', []))}</b>",
        f"• Идиомы: <b>{len(DB.get('idioms', []))}</b>",
        f"• Тесты MCQ: <b>{len(DB.get('mcq', []))}</b>",
        f"• Определения и таблица: <b>{len(DB.get('definitions_quiz', []))}</b>",
        f"• Идиомы с пропуском: <b>{len(DB.get('idioms_gap', []))}</b>",
        f"• Идиомы в контексте: <b>{len(DB.get('idioms_context', []))}</b>",
        f"• Предлоги: <b>{len(DB.get('prepositions', []))}</b>",
        f"• Синонимы и антонимы: <b>{len(DB.get('synonyms_antonyms', []))}</b>",
        f"• Перевод предложений: <b>{len(DB.get('translations', []))}</b>",
    ]
    await message.answer("\n".join(lines), parse_mode="HTML")


@router.message(F.text == "🎬 Разбор Coca-Cola")
async def cmd_cocacola(message: Message) -> None:
    coca = DB.get("coca_cola", "")
    if not coca:
        await message.answer("Текст разбора Coca-Cola не найден.")
        return
    await message.answer(f"🎬 <b>Разбор рекламы: Coca-Cola</b>\n\n{coca}", parse_mode="HTML")


@router.message(Command("quiz"))
@router.message(F.text == "🎯 Быстрый вопрос в чате")
async def cmd_quiz(message: Message) -> None:
    mode = random.choice(["mcq", "idiom_gap", "prep", "synant"])
    user_id = message.from_user.id

    if mode == "mcq" and DB.get("mcq"):
        item = random.choice(DB["mcq"])
        raw_options = item.get("options", [])
        if isinstance(raw_options, dict):
            option_pairs = sorted(raw_options.items())
            answer_key = str(item.get("answer", "")).strip().lower()
            if answer_key not in raw_options:
                raise ValueError(f"Вопрос MCQ №{item.get('num', '?')}: отсутствует вариант {answer_key}")
            random.shuffle(option_pairs)
            options = [value for _, value in option_pairs]
            correct_idx = next(i for i, (key, _) in enumerate(option_pairs) if key == answer_key)
            correct_answer = raw_options[answer_key]
        else:
            options = list(raw_options)
            random.shuffle(options)
            correct_answer = item["answer"]
            correct_idx = options.index(correct_answer)
        prompt = f"📝 <b>{item.get('block', 'MCQ')}</b>\\n\\n{item['sentence']}"
        explanation = f"Правильный ответ: <b>{correct_answer}</b>"

    elif mode == "idiom_gap":
        item = random.choice(DB["idioms_gap"])
        options = list(item["options"])
        random.shuffle(options)
        correct_idx = options.index(item["answer"])
        prompt = f"🧩 <b>Пропуск в идиоме</b>\n\n{item['sentence']}\n<i>{item['ru']}</i>"
        explanation = f"Ответ: <b>{item['answer']}</b> — {item['ru']}"

    elif mode == "prep":
        item = random.choice(DB["prepositions"])
        options = list(item["options"])
        random.shuffle(options)
        correct_idx = options.index(item["answer"])
        prompt = f"🔗 <b>Предлоги</b>\n\n{item['q']}\n<i>Значение: {item['ru']}</i>"
        explanation = f"Предлог: <b>{item['answer']}</b> — {item['ru']}"

    else:
        item = random.choice(DB["synonyms_antonyms"])
        options = list(item["options"])
        random.shuffle(options)
        correct_idx = options.index(item["answer"])
        prompt = f"🔄 <b>{item['mode']}</b>\n\nК слову/фразе: <b>{item['word']}</b>\n<i>Ориентир: {item['ru']}</i>"
        explanation = f"{item['mode']} для <b>{item['word']}</b>: <b>{item['answer']}</b> ({item['ru']})"

    USER_STATE[user_id] = {"correct_idx": correct_idx, "explanation": explanation}
    letters = ["A", "B", "C", "D"]
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"{letters[i]}. {opt}", callback_data=f"ans:{i}")]
            for i, opt in enumerate(options[:4])
        ]
    )
    await message.answer(prompt, parse_mode="HTML", reply_markup=kb)


@router.callback_query(F.data.startswith("ans:"))
async def on_quiz_answer(callback: CallbackQuery) -> None:
    user_id = callback.from_user.id
    chosen = int(callback.data.split(":")[1])
    st = USER_STATE.get(user_id)
    if not st:
        await callback.answer("Нажми «Быстрый вопрос в чате» для нового задания.", show_alert=True)
        return

    is_ok = chosen == st["correct_idx"]
    verdict = "✅ <b>Верно!</b>" if is_ok else "❌ <b>Неверно.</b>"
    next_kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="➡️ Следующий вопрос", callback_data="next_q")]]
    )
    await callback.message.edit_text(
        f"{callback.message.html_text}\n\n{verdict} {st['explanation']}",
        parse_mode="HTML",
        reply_markup=next_kb,
    )
    await callback.answer()


@router.callback_query(F.data == "next_q")
async def on_next_q(callback: CallbackQuery) -> None:
    await callback.answer()
    await cmd_quiz(callback.message)


@router.message(F.text == "🔎 Найти слово")
async def ask_search(message: Message) -> None:
    await message.answer("Напиши любое слово или перевод на русском/английском, и я найду его в <code>data.json</code>:", parse_mode="HTML")


@router.message(F.text)
async def search_in_db(message: Message) -> None:
    q = (message.text or "").strip().lower()
    if not q or q.startswith("/"):
        return

    matches = []
    for v in DB.get("vocab", []):
        if q in v["term"].lower() or q in v["ru"].lower():
            ipa = f" <code>{v['ipa']}</code>" if v.get("ipa") else ""
            matches.append(f"• <b>{v['term']}</b>{ipa} — {v['ru']} <i>({v.get('topic', '')})</i>")
            if len(matches) >= 12:
                break

    for idi in DB.get("idioms", []):
        if len(matches) >= 15:
            break
        if q in idi["term"].lower() or q in idi["ru"].lower():
            matches.append(f"• <b>{idi['term']}</b> — {idi['ru']} <i>(Идиома)</i>")

    if not matches:
        await message.answer("Ничего не найдено в базе. Попробуй другой запрос.")
        return

    await message.answer("🔎 <b>Результаты поиска:</b>\n\n" + "\n".join(matches), parse_mode="HTML")


async def main() -> None:
    if BOT_TOKEN == "ВСТАВЬ_СЮДА_ТОКЕН_БОТА":
        raise RuntimeError("Укажи токен бота в переменной окружения BOT_TOKEN или в файле bot.py")

    if SERVE_LOCAL_WEBAPP:
        t = Thread(target=start_static_server, daemon=True)
        t.start()

    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
