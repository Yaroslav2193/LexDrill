import json
import os
import random
import threading
import time
import urllib.request
from datetime import date, timedelta
from flask import Flask
import telebot
from telebot import types

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
if not BOT_TOKEN:
    raise RuntimeError("Не задана переменная окружения BOT_TOKEN!")

DATA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.json")
with open(DATA_PATH, "r", encoding="utf-8") as f:
    DATA = json.load(f)

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

USER_STATS = {}
ACTIVE_QUESTIONS = {}
WAITING_TRANSLATION = set()
WAITING_SEARCH = set()


def get_stats(user_id: int) -> dict:
    today = date.today().isoformat()
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    if user_id not in USER_STATS:
        USER_STATS[user_id] = {
            "xp": 0,
            "streak": 1,
            "last_active": today,
            "correct": 0,
            "total": 0,
            "session_done": 0,
            "session_goal": 10,
        }
    st = USER_STATS[user_id]
    if st["last_active"] != today:
        if st["last_active"] == yesterday:
            st["streak"] += 1
        else:
            st["streak"] = 1
        st["last_active"] = today
        st["session_done"] = 0
    return st


def progress_bar(done: int, goal: int, length: int = 10) -> str:
    ratio = min(max(done / max(goal, 1), 0.0), 1.0)
    filled = int(round(ratio * length))
    return "🟩" * filled + "⬜" * (length - filled) + f" {done}/{goal}"


def main_menu_keyboard() -> types.ReplyKeyboardMarkup:
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.add(
        types.KeyboardButton("📖 Слово ↔ Определение"),
        types.KeyboardButton("💬 Идиомы в контексте"),
    )
    kb.add(
        types.KeyboardButton("🔄 Перевод предложений"),
        types.KeyboardButton("⚖️ Синонимы и Антонимы"),
    )
    kb.add(
        types.KeyboardButton("🧩 Предлоги"),
        types.KeyboardButton("🔎 Поиск по базе"),
    )
    kb.add(types.KeyboardButton("📊 Мой прогресс"))
    return kb


def render_header(user_id: int) -> str:
    st = get_stats(user_id)
    acc = int((st["correct"] / st["total"]) * 100) if st["total"] else 0
    return (
        f"🔥 Серия: <b>{st['streak']} дн.</b>  |  "
        f"⚡ XP: <b>{st['xp']}</b>  |  "
        f"🎯 Точность: <b>{acc}%</b>\n"
        f"Цель урока: {progress_bar(st['session_done'], st['session_goal'])}"
    )


def send_mc_question(chat_id: int, user_id: int, q_type: str, prompt_text: str, options: list, correct_idx: int, explanation: str):
    q_id = f"{user_id}_{int(time.time() * 1000)}_{random.randint(100, 999)}"
    ACTIVE_QUESTIONS[q_id] = {
        "user_id": user_id,
        "q_type": q_type,
        "options": options,
        "correct_idx": correct_idx,
        "explanation": explanation,
        "answered": False,
    }
    kb = types.InlineKeyboardMarkup(row_width=1)
    letters = ["A", "B", "C", "D"]
    for idx, opt in enumerate(options):
        label = f"{letters[idx]}. {opt}"
        kb.add(types.InlineKeyboardButton(label, callback_data=f"ans|{q_id}|{idx}"))
    bot.send_message(chat_id, prompt_text, reply_markup=kb)


def ask_definition_question(chat_id: int, user_id: int):
    pool = DATA["definitions_quiz"]
    item = random.choice(pool)
    distractors = random.sample([x for x in pool if x["term"] != item["term"]], 3)
    choices = [item] + distractors
    random.shuffle(choices)
    correct_idx = choices.index(item)
    options = [c["def"] for c in choices]

    text = (
        f"{render_header(user_id)}\n\n"
        f"📖 <b>Слово / выражение:</b> <code>{item['term']}</code>\n"
        f"<i>Перевод: {item['ru']}</i>\n\n"
        f"Выбери точное определение на английском:"
    )
    send_mc_question(chat_id, user_id, "def", text, options, correct_idx, f"<b>{item['term']}</b> — {item['def']} ({item['ru']})")


def ask_idiom_question(chat_id: int, user_id: int):
    use_context = random.random() < 0.35 and len(DATA["idioms_context"]) > 0
    if use_context:
        item = random.choice(DATA["idioms_context"])
        options = list(item["options"])
        random.shuffle(options)
        correct_idx = options.index(item["answer"])
        text = (
            f"{render_header(user_id)}\n\n"
            f"💬 <b>Идиома по смыслу:</b>\n"
            f"«{item['sentence'].replace('______', '<b>______</b>')}»\n\n"
            f"Подсказка: <i>{item['ru']}</i>"
        )
        expl = f"Правильно: <b>{item['answer']}</b> — {item['ru']}"
        send_mc_question(chat_id, user_id, "idiom", text, options, correct_idx, expl)
    else:
        item = random.choice(DATA["idioms_gap"])
        options = list(item["options"])
        random.shuffle(options)
        correct_idx = options.index(item["answer"])
        text = (
            f"{render_header(user_id)}\n\n"
            f"💬 <b>Вставь слово в идиому:</b>\n"
            f"«{item['sentence'].replace('______', '<b>______</b>')}»\n\n"
            f"Смысл: <i>{item['ru']}</i>"
        )
        expl = f"Пропущенное слово: <b>{item['answer']}</b> ({item['ru']})"
        send_mc_question(chat_id, user_id, "idiom", text, options, correct_idx, expl)


def ask_preposition_question(chat_id: int, user_id: int):
    item = random.choice(DATA["prepositions"])
    options = list(item["options"])
    random.shuffle(options)
    correct_idx = options.index(item["answer"])
    text = (
        f"{render_header(user_id)}\n\n"
        f"🧩 <b>Выбери предлог / частицу:</b>\n"
        f"«{item['q'].replace('___', '<b>___</b>')}»\n\n"
        f"Контекст: <i>{item['ru']}</i>"
    )
    expl = f"Верный вариант: <b>{item['answer']}</b> — {item['ru']}"
    send_mc_question(chat_id, user_id, "prep", text, options, correct_idx, expl)


def ask_syn_ant_question(chat_id: int, user_id: int):
    item = random.choice(DATA["synonyms_antonyms"])
    options = list(item["options"])
    random.shuffle(options)
    correct_idx = options.index(item["answer"])
    badge = "🟢 СИНОНИМ" if item["mode"] == "Синоним" else "🔴 АНТОНИМ"
    text = (
        f"{render_header(user_id)}\n\n"
        f"⚖️ <b>{badge}:</b>\n"
        f"Подбери пару к слову/фразе: <b>{item['word']}</b>\n"
        f"<i>Ориентир: {item['ru']}</i>"
    )
    expl = f"{item['mode']} для <b>{item['word']}</b> → <b>{item['answer']}</b> ({item['ru']})"
    send_mc_question(chat_id, user_id, "synant", text, options, correct_idx, expl)


def ask_translation_question(chat_id: int, user_id: int):
    item = random.choice(DATA["translations"])
    WAITING_TRANSLATION.add(user_id)
    ACTIVE_QUESTIONS[f"tr_{user_id}"] = item
    key_hints = ", ".join(item["key_terms"])
    text = (
        f"{render_header(user_id)}\n\n"
        f"🔄 <b>Переведи предложение на английский:</b>\n"
        f"«{item['ru']}»\n\n"
        f"🔑 Опорная лексика: <code>{key_hints}</code>\n"
        f"Напиши свой перевод следующим сообщением (или отправь <code>пропустить</code>, чтобы посмотреть эталон)."
    )
    bot.send_message(chat_id, text)


@bot.message_handler(commands=["start", "help"])
def handle_start(message):
    get_stats(message.from_user.id)
    WAITING_TRANSLATION.discard(message.from_user.id)
    WAITING_SEARCH.discard(message.from_user.id)
    welcome = (
        f"Привет, <b>{message.from_user.first_name or 'друг'}</b>! Добро пожаловать в <b>LexDrill</b> 🚀\n\n"
        f"Здесь собраны слова, идиомы, определения, предлоги и экзаменационные задания по всем твоим материалам — "
        f"в формате коротких заходов как в Duolingo.\n\n"
        f"{render_header(message.from_user.id)}\n\n"
        f"Выбирай режим в меню ниже и погнали готовиться к экзамену!"
    )
    bot.send_message(message.chat.id, welcome, reply_markup=main_menu_keyboard())


@bot.message_handler(func=lambda m: m.text == "📊 Мой прогресс")
def handle_stats(message):
    uid = message.from_user.id
    st = get_stats(uid)
    acc = int((st["correct"] / st["total"]) * 100) if st["total"] else 0
    msg = (
        f"📊 <b>Твоя статистика в LexDrill</b>\n\n"
        f"🔥 Серия дней подряд: <b>{st['streak']}</b>\n"
        f"⚡ Набрано XP: <b>{st['xp']}</b>\n"
        f"✅ Верных ответов: <b>{st['correct']} из {st['total']}</b> ({acc}%)\n"
        f"🎯 Прогресс текущей цели: {progress_bar(st['session_done'], st['session_goal'])}\n\n"
        f"В базе сейчас:\n"
        f"• Слова и выражения: <b>{len(DATA['vocab'])}</b>\n"
        f"• Идиомы: <b>{len(DATA['idioms'])}</b>\n"
        f"• Определения: <b>{len(DATA['definitions_quiz'])}</b>\n"
        f"• Заданий с идиомами: <b>{len(DATA['idioms_gap']) + len(DATA['idioms_context'])}</b>\n"
        f"• Заданий на предлоги: <b>{len(DATA['prepositions'])}</b>\n"
        f"• Предложений для перевода: <b>{len(DATA['translations'])}</b>\n"
        f"• Пар синонимов и антонимов: <b>{len(DATA['synonyms_antonyms'])}</b>"
    )
    bot.send_message(message.chat.id, msg, reply_markup=main_menu_keyboard())


@bot.message_handler(func=lambda m: m.text == "📖 Слово ↔ Определение")
def handle_def_mode(message):
    WAITING_TRANSLATION.discard(message.from_user.id)
    WAITING_SEARCH.discard(message.from_user.id)
    ask_definition_question(message.chat.id, message.from_user.id)


@bot.message_handler(func=lambda m: m.text == "💬 Идиомы в контексте")
def handle_idiom_mode(message):
    WAITING_TRANSLATION.discard(message.from_user.id)
    WAITING_SEARCH.discard(message.from_user.id)
    ask_idiom_question(message.chat.id, message.from_user.id)


@bot.message_handler(func=lambda m: m.text == "🧩 Предлоги")
def handle_prep_mode(message):
    WAITING_TRANSLATION.discard(message.from_user.id)
    WAITING_SEARCH.discard(message.from_user.id)
    ask_preposition_question(message.chat.id, message.from_user.id)


@bot.message_handler(func=lambda m: m.text == "⚖️ Синонимы и Антонимы")
def handle_synant_mode(message):
    WAITING_TRANSLATION.discard(message.from_user.id)
    WAITING_SEARCH.discard(message.from_user.id)
    ask_syn_ant_question(message.chat.id, message.from_user.id)


@bot.message_handler(func=lambda m: m.text == "🔄 Перевод предложений")
def handle_translation_mode(message):
    WAITING_SEARCH.discard(message.from_user.id)
    ask_translation_question(message.chat.id, message.from_user.id)


@bot.message_handler(func=lambda m: m.text == "🔎 Поиск по базе")
def handle_search_prompt(message):
    WAITING_TRANSLATION.discard(message.from_user.id)
    WAITING_SEARCH.add(message.from_user.id)
    bot.send_message(
        message.chat.id,
        "🔎 Введи слово или идиому на английском или русском:",
    )


@bot.callback_query_handler(func=lambda call: call.data.startswith("ans|"))
def handle_answer_callback(call):
    _, q_id, chosen_str = call.data.split("|", 2)
    q = ACTIVE_QUESTIONS.get(q_id)
    if not q:
        bot.answer_callback_query(call.id, "Вопрос устарел, выбери режим заново.")
        return
    if q["answered"]:
        bot.answer_callback_query(call.id, "Уже отвечено!")
        return

    q["answered"] = True
    chosen_idx = int(chosen_str)
    uid = call.from_user.id
    st = get_stats(uid)
    st["total"] += 1
    st["session_done"] += 1

    is_correct = chosen_idx == q["correct_idx"]
    if is_correct:
        st["correct"] += 1
        st["xp"] += 15
        verdict = f"🎉 <b>Красава! +15 XP</b>\n{q['explanation']}"
    else:
        chosen_text = q["options"][chosen_idx]
        verdict = (
            f"😅 <b>Мимо!</b> Ты выбрал: <i>{chosen_text}</i>\n"
            f"Разбор: {q['explanation']}"
        )

    if st["session_done"] >= st["session_goal"]:
        st["xp"] += 30
        st["session_done"] = 0
        verdict += "\n\n🏆 <b>Цель урока выполнена! Бонус +30 XP!</b>"

    try:
        bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
    except Exception:
        pass

    bot.answer_callback_query(call.id, "Верно! +15 XP" if is_correct else "Есть над чем подумать")
    bot.send_message(call.message.chat.id, verdict)

    q_type = q["q_type"]
    if q_type == "def":
        ask_definition_question(call.message.chat.id, uid)
    elif q_type == "idiom":
        ask_idiom_question(call.message.chat.id, uid)
    elif q_type == "prep":
        ask_preposition_question(call.message.chat.id, uid)
    elif q_type == "synant":
        ask_syn_ant_question(call.message.chat.id, uid)


@bot.message_handler(func=lambda m: True)
def handle_free_text(message):
    uid = message.from_user.id
    text = (message.text or "").strip()

    if uid in WAITING_SEARCH:
        WAITING_SEARCH.discard(uid)
        needle = text.lower()
        matches = []
        for v in DATA["vocab"]:
            if needle in v["term"].lower() or needle in v["ru"].lower():
                ipa_part = f" <code>{v['ipa']}</code>" if v.get("ipa") else ""
                matches.append(f"• <b>{v['term']}</b>{ipa_part} — {v['ru']} <i>({v['topic']})</i>")
                if len(matches) >= 12:
                    break
        for idx_i, idi in enumerate(DATA["idioms"]):
            if len(matches) >= 12:
                break
            if needle in idi["term"].lower() or needle in idi["ru"].lower():
                matches.append(f"• 💬 <b>{idi['term']}</b> — {idi['ru']}")
        if matches:
            bot.send_message(message.chat.id, "🔎 <b>Найдено в базе:</b>\n\n" + "\n".join(matches))
        else:
            bot.send_message(message.chat.id, "Ничего не нашёл по этому запросу. Попробуй другое слово.")
        return

    if uid in WAITING_TRANSLATION:
        item = ACTIVE_QUESTIONS.get(f"tr_{uid}")
        if not item:
            WAITING_TRANSLATION.discard(uid)
            return
        st = get_stats(uid)
        st["total"] += 1
        st["session_done"] += 1

        if text.lower() in ("пропустить", "skip", "не знаю"):
            WAITING_TRANSLATION.discard(uid)
            reply = (
                f"💡 <b>Эталонный перевод:</b>\n"
                f"<code>{item['en_model']}</code>\n\n"
                f"Ключевые выражения: <b>{', '.join(item['key_terms'])}</b>"
            )
            bot.send_message(message.chat.id, reply)
            ask_translation_question(message.chat.id, uid)
            return

        user_low = text.lower()
        matched_terms = [t for t in item["key_terms"] if any(w.lower() in user_low for w in t.split() if len(w) > 3)]
        score_ratio = len(matched_terms) / max(len(item["key_terms"]), 1)

        WAITING_TRANSLATION.discard(uid)
        if score_ratio >= 0.4:
            st["correct"] += 1
            st["xp"] += 25
            verdict = f"🔥 <b>Отличный перевод! +25 XP</b>\n"
        else:
            st["xp"] += 5
            verdict = f"📝 <b>Принято! +5 XP</b> (сверься с эталоном, чтобы закрепить лексику)\n"

        reply = (
            f"{verdict}\n"
            f"<b>Твой вариант:</b> <i>{text}</i>\n"
            f"<b>Эталонный вариант:</b>\n<code>{item['en_model']}</code>\n\n"
            f"Опорная лексика: <b>{', '.join(item['key_terms'])}</b>"
        )
        bot.send_message(message.chat.id, reply)
        ask_translation_question(message.chat.id, uid)
        return

    bot.send_message(message.chat.id, "Выбери режим в меню ниже 👇", reply_markup=main_menu_keyboard())


app = Flask(__name__)


@app.route("/")
@app.route("/ping")
def ping():
    return "LexDrill alive", 200


def run_flask():
    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)


def keep_alive_loop():
    target_url = os.environ.get("KEEPALIVE_URL") or os.environ.get("RENDER_EXTERNAL_URL")
    if not target_url:
        port = int(os.environ.get("PORT", "10000"))
        target_url = f"http://127.0.0.1:{port}/ping"
    elif not target_url.endswith("/ping"):
        target_url = target_url.rstrip("/") + "/ping"

    while True:
        time.sleep(600)
        try:
            with urllib.request.urlopen(target_url, timeout=15) as resp:
                _ = resp.read()
        except Exception:
            pass


if __name__ == "__main__":
    threading.Thread(target=run_flask, daemon=True).start()
    threading.Thread(target=keep_alive_loop, daemon=True).start()
    bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=25)
