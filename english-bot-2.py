import os
import anthropic
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
TELEGRAM_TOKEN   = os.environ.get("TELEGRAM_TOKEN")

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

LEVELS = ["A0","A1","A2","B1","B2","C1","C2"]
LEVEL_XP = [0, 100, 300, 600, 1000, 1500, 2100]

TOPICS = {
    "grammar":       "📚 Грамматика",
    "words":         "📝 Слова",
    "phrases":       "💬 Фразы",
    "pronunciation": "🗣️ Произношение",
    "test":          "🎯 Тест",
}

SYSTEM = {
    "grammar": """Ты учитель английского. Объясняй грамматику по-русски, очень просто, с примерами и эмодзи.
После объяснения дай 1 упражнение. В конце напиши: ANSWER: [правильный ответ]""",

    "words": """Ты учитель английского. Давай 3-5 новых слов: слово, транскрипция, перевод, пример.
После слов задай мини-тест. В конце напиши: ANSWER: [правильный ответ]""",

    "phrases": """Ты учитель разговорного английского. Давай 3-4 полезные фразы с переводом и примером.
После — попроси перевести фразу. В конце напиши: ANSWER: [правильный ответ]""",

    "pronunciation": """Ты учитель произношения. Объясняй звуки через сравнение с русским, используй транскрипцию.
Задай вопрос на проверку. В конце напиши: ANSWER: [правильный ответ]""",

    "test": """Создай тест по английскому. Задай вопрос с вариантами A, B, C, D.
Формат:
❓ Вопрос

A) ...
B) ...
C) ...
D) ...

ANSWER: [правильная буква) объяснение]""",
}

# --- user data helpers ---
def get_user(context):
    if "xp" not in context.user_data:
        context.user_data["xp"] = 0
        context.user_data["topic"] = None
        context.user_data["answer"] = None
        context.user_data["history"] = []
    return context.user_data

def get_level(xp):
    lvl = 0
    for i, x in enumerate(LEVEL_XP):
        if xp >= x:
            lvl = i
    return lvl

def xp_bar(xp):
    lvl = get_level(xp)
    cur_xp = LEVEL_XP[lvl]
    next_xp = LEVEL_XP[lvl+1] if lvl+1 < len(LEVEL_XP) else cur_xp + 500
    pct = int((xp - cur_xp) / (next_xp - cur_xp) * 10)
    bar = "🟦" * pct + "⬜" * (10 - pct)
    return f"{bar} {LEVELS[lvl]}"

def level_row(xp):
    lvl = get_level(xp)
    parts = []
    for i, l in enumerate(LEVELS):
        if i < lvl:   parts.append(f"✅{l}")
        elif i == lvl: parts.append(f"▶️{l}")
        else:          parts.append(f"🔒{l}")
    return " │ ".join(parts)

def extract_answer(text):
    import re
    m = re.search(r'ANSWER:\s*(.+)', text, re.IGNORECASE)
    return m.group(1).strip() if m else None

def check_answer(user_ans, correct):
    u = user_ans.lower().strip()
    c = correct.lower()
    import re
    m = re.match(r'^([a-d])\)', c)
    if m:
        return u.startswith(m.group(1)) or u == m.group(1)
    c_words = [w for w in c.split() if len(w) > 2]
    if not c_words:
        return u in c or c in u
    matches = sum(1 for w in c_words if w in u)
    return matches >= max(1, len(c_words) * 0.5)

async def ask_claude(system, user_msg, history):
    messages = history[-6:] + [{"role": "user", "content": user_msg}]
    resp = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=800,
        system=system,
        messages=messages,
    )
    return resp.content[0].text

def main_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📚 Грамматика", callback_data="topic_grammar"),
         InlineKeyboardButton("📝 Слова",      callback_data="topic_words")],
        [InlineKeyboardButton("💬 Фразы",       callback_data="topic_phrases"),
         InlineKeyboardButton("🗣️ Произношение",callback_data="topic_pronunciation")],
        [InlineKeyboardButton("🎯 Тест",        callback_data="topic_test"),
         InlineKeyboardButton("📊 Мой уровень", callback_data="my_level")],
    ])

def answer_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💡 Подсказка",  callback_data="hint"),
         InlineKeyboardButton("⏭ Пропустить", callback_data="skip"),
         InlineKeyboardButton("🏠 Меню",       callback_data="menu")],
    ])

# --- handlers ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ud = get_user(context)
    await update.message.reply_text(
        f"✈️ *EnglishBot* — твой личный учитель английского!\n\n"
        f"{level_row(ud['xp'])}\n"
        f"{xp_bar(ud['xp'])}\n\n"
        f"Выбери раздел:",
        parse_mode="Markdown",
        reply_markup=main_keyboard()
    )

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    ud = get_user(context)
    data = query.data

    if data == "menu":
        ud["answer"] = None
        ud["topic"] = None
        await query.message.reply_text(
            f"{level_row(ud['xp'])}\n{xp_bar(ud['xp'])}\n\nВыбери раздел:",
            reply_markup=main_keyboard()
        )

    elif data == "my_level":
        lvl = get_level(ud["xp"])
        await query.message.reply_text(
            f"📊 *Твой уровень:* {LEVELS[lvl]}\n\n"
            f"{level_row(ud['xp'])}\n"
            f"{xp_bar(ud['xp'])}\n\n"
            f"⭐ XP: *{ud['xp']}*",
            parse_mode="Markdown",
            reply_markup=main_keyboard()
        )

    elif data.startswith("topic_"):
        key = data.replace("topic_", "")
        ud["topic"] = key
        ud["history"] = []
        ud["answer"] = None
        lvl_id = LEVELS[get_level(ud["xp"])]
        await query.message.reply_text(f"⏳ Готовлю урок по теме: *{TOPICS[key]}*...", parse_mode="Markdown")
        try:
            reply = await ask_claude(
                SYSTEM[key] + f"\nУровень студента: {lvl_id}",
                f"Начни урок. Мой уровень: {lvl_id}",
                ud["history"]
            )
            ans = extract_answer(reply)
            display = reply.split("ANSWER:")[0].strip() if ans else reply
            ud["answer"] = ans
            ud["history"].append({"role":"user","content":"Начни урок"})
            ud["history"].append({"role":"assistant","content":reply})
            await query.message.reply_text(
                display,
                reply_markup=answer_keyboard() if ans else main_keyboard()
            )
        except Exception as e:
            await query.message.reply_text(f"❌ Ошибка: {e}")

    elif data == "hint":
        await query.message.reply_text(
            "💡 Подумай внимательно и перечитай объяснение выше!",
            reply_markup=answer_keyboard()
        )

    elif data == "skip":
        ud["answer"] = None
        await query.message.reply_text("⏭ Пропускаем! Выбери следующую тему:", reply_markup=main_keyboard())

    elif data == "next":
        await query.message.reply_text("Выбери следующую тему:", reply_markup=main_keyboard())

async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ud = get_user(context)
    text = update.message.text.strip()

    if not ud.get("answer"):
        await update.message.reply_text("Выбери тему для урока:", reply_markup=main_keyboard())
        return

    correct = check_answer(text, ud["answer"])
    correct_ans = ud["answer"]
    ud["answer"] = None

    if correct:
        ud["xp"] += 10
        prev_lvl = get_level(ud["xp"] - 10)
        new_lvl  = get_level(ud["xp"])
        msg = f"✅ *Правильно!* 🌟 +10 XP\n\n{level_row(ud['xp'])}\n{xp_bar(ud['xp'])}"
        if new_lvl > prev_lvl:
            msg += f"\n\n🎊 *Новый уровень: {LEVELS[new_lvl]}!*"
    else:
        ud["xp"] += 2
        msg = f"❌ Не совсем.\nПравильный ответ: *{correct_ans}*\n\n+2 XP за участие\n{xp_bar(ud['xp'])}"

    await update.message.reply_text(msg, parse_mode="Markdown",
                                    reply_markup=InlineKeyboardMarkup([[
                                        InlineKeyboardButton("▶️ Следующая тема", callback_data="next")
                                    ]]))

def main():
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))
    print("✈️ EnglishBot запущен!")
    app.run_polling()

if __name__ == "__main__":
    main()
