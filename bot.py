#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import json
import os
from datetime import datetime, timedelta
import pytz
from telegram import Update, KeyboardButton, ReplyKeyboardMarkup
from telegram.constants import ParseMode
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)
from flask import Flask, request

# === CONFIG ===
TOKEN = os.getenv("BOT_TOKEN")  # set this in Render Dashboard
DATA_FILE = "data.json"
ADMIN_IDS = [7124683213, 8125745106]  # Admin Telegram user IDs
GROUP_CHAT_ID = -4988127183  # 👈 Replace with your actual Telegram group ID

GROUP_ORDER = ["Group 1", "Group 2", "Group 3", "Group 5", "Group 6", "Group 7", "Group 9"]
DAILY_LIMITS = {
    "Group 1": 15,
    "Group 2": 10,
    "Group 3": 5,
    "Group 5": 15,
    "Group 6": 5,
    "Group 7": 5,
    "Group 9": 5,
}

KH_TZ = pytz.timezone("Asia/Phnom_Penh")

# === DATA HANDLING ===
def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"counts": {}, "next_index": 0, "last_reset": None}


def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def reset_data():
    data = {"counts": {}, "next_index": 0, "last_reset": datetime.now(KH_TZ).isoformat()}
    for g in GROUP_ORDER:
        data["counts"][g] = 0
    save_data(data)
    return data


def check_daily_reset(data):
    now = datetime.now(KH_TZ)
    if data.get("last_reset"):
        last_reset = datetime.fromisoformat(data["last_reset"])
        if (now - last_reset) >= timedelta(days=1):
            data = reset_data()
    else:
        data = reset_data()
    return data


# === KEYBOARD ===
def get_keyboard():
    buttons = [
        [KeyboardButton("Group 1"), KeyboardButton("Group 2"), KeyboardButton("Group 3")],
        [KeyboardButton("Group 5"), KeyboardButton("Group 6"), KeyboardButton("Group 7"), KeyboardButton("Group 9")],
    ]
    return ReplyKeyboardMarkup(buttons, resize_keyboard=True)


# === COMMAND HANDLERS ===
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.id != GROUP_CHAT_ID:
        await update.message.reply_text("❌ This bot only works in the authorized group.")
        return

    data = load_data()
    data = check_daily_reset(data)
    save_data(data)
    await update.message.reply_text(
        "✅ Bot is active.\nClick group buttons below step-by-step:\n👉 Group 1 → Group 2 → Group 3 → Group 5 → Group 6 → Group 7 → Group 9 → (repeat)",
        reply_markup=get_keyboard()
    )


async def reset_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.id != GROUP_CHAT_ID:
        return
    user_id = update.message.from_user.id
    if user_id not in ADMIN_IDS:
        await update.message.reply_text("អ្នកមិនមានសិទ្ធិប្រើពាក្យបញ្ជានេះទេ ❌")
        return

    reset_data()
    await update.message.reply_text("ទិន្នន័យត្រូវបានកំណត់ឡើងវិញដោយជោគជ័យ ✅", reply_markup=get_keyboard())


async def handle_click(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.id != GROUP_CHAT_ID:
        return

    data = load_data()
    data = check_daily_reset(data)

    user = update.message.from_user
    user_mention = f'<a href="tg://user?id={user.id}">{user.first_name}</a>'
    group_name = update.message.text.strip()

    if group_name not in GROUP_ORDER:
        return

    current_index = data.get("next_index", 0)
    expected_group = GROUP_ORDER[current_index]

    if group_name != expected_group:
        await update.message.reply_text(
            f"មិនអាចចុចក្រុមនេះឥឡូវបានទេ សូមរង់ចាំជំហានបន្ទាប់ ❌\n👉 បច្ចុប្បន្នត្រូវចុច: <b>{expected_group}</b>",
            parse_mode=ParseMode.HTML
        )
        return

    count = data["counts"].get(group_name, 0)
    limit = DAILY_LIMITS[group_name]
    if count >= limit:
        await update.message.reply_text(
            f"{user_mention}\n{group_name}: {count}/{limit} ❌\nអ្នកមិនអាចទម្លាក់ទៀតទេ",
            parse_mode=ParseMode.HTML
        )
        return

    data["counts"][group_name] = count + 1
    now = datetime.now(KH_TZ)
    timestamp = now.strftime("%d/%m %H:%M")

    data["next_index"] = (current_index + 1) % len(GROUP_ORDER)
    save_data(data)

    await update.message.reply_text(
        f"{user_mention}\n{group_name}: {count+1}/{limit} ✅\nអ្នកអាចទម្លាក់\n({timestamp})",
        parse_mode=ParseMode.HTML,
        reply_markup=get_keyboard()
    )


# === FLASK WEB SERVER (Render requirement) ===
app = Flask(__name__)
telegram_app = ApplicationBuilder().token(TOKEN).build()

telegram_app.add_handler(CommandHandler("start", start))
telegram_app.add_handler(CommandHandler("reset", reset_command))
telegram_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_click))


@app.route("/")
def index():
    return "🤖 Telegram bot running on Render!"


@app.route(f"/{TOKEN}", methods=["POST"])
def webhook():
    update = Update.de_json(request.get_json(force=True), telegram_app.bot)
    telegram_app.update_queue.put(update)
    return "OK", 200


if __name__ == "__main__":
    import asyncio
    from threading import Thread

    async def run_bot():
        await telegram_app.bot.set_webhook(f"https://{os.getenv('RENDER_EXTERNAL_URL')}/{TOKEN}")

    Thread(target=lambda: asyncio.run(run_bot())).start()
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 10000)))
