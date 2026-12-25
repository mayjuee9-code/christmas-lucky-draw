
import os
import sqlite3
import requests
from flask import Flask, request

app = Flask(__name__)

TOKEN = os.environ.get("BOT_TOKEN")
ADMIN_ID = os.environ.get("ADMIN_ID")
API = f"https://api.telegram.org/bot{TOKEN}"
DB_PATH = os.environ.get("DATABASE_PATH", "/var/data/lucky_draw.db")

os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)


def db():
    return sqlite3.connect(DB_PATH)


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS picks (
                number INTEGER PRIMARY KEY,
                user_id INTEGER UNIQUE,
                username TEXT,
                winner INTEGER DEFAULT 0
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS wins (
                number INTEGER PRIMARY KEY
            )
        """)


def send(chat_id, text, keyboard=None):
    payload = {"chat_id": chat_id, "text": text}
    if keyboard:
        payload["reply_markup"] = keyboard
    requests.post(API + "/sendMessage", json=payload, timeout=15)


def answer(callback_id, text, alert=False):
    requests.post(
        API + "/answerCallbackQuery",
        json={
            "callback_query_id": callback_id,
            "text": text,
            "show_alert": alert
        },
        timeout=15
    )


def get_taken():
    with db() as conn:
        rows = conn.execute(
            "SELECT number FROM picks"
        ).fetchall()
    return {row[0] for row in rows}


def make_keyboard():
    taken = get_taken()
    keyboard = []

    for i in range(1, 51, 5):
        row = []
        for n in range(i, min(i + 5, 51)):
            if n in taken:
                row.append({
                    "text": f"🔒 {n}",
                    "callback_data": "taken"
                })
            else:
                row.append({
                    "text": f"🎁 {n}",
                    "callback_data": f"pick_{n}"
                })
        keyboard.append(row)

    return {"inline_keyboard": keyboard}


def set_winning_numbers(numbers):
    with db() as conn:
        if conn.execute("SELECT COUNT(*) FROM picks").fetchone()[0] > 0:
            return False

        conn.execute("DELETE FROM wins")
        conn.executemany(
            "INSERT INTO wins(number) VALUES(?)",
            [(n,) for n in numbers]
        )
    return True


@app.route("/", methods=["GET"])
def home():
    return "Christmas Lucky Draw Bot is running!"


@app.route("/webhook", methods=["POST"])
def webhook():
    data = request.json or {}

    message = data.get("message")
    if message:
        chat_id = message["chat"]["id"]
        text = message.get("text", "").strip()
        user_id = message["from"]["id"]

        if text == "/id":
            send(chat_id, f"Your Telegram ID: {user_id}")
            return "OK"

        if text.startswith("/setwins"):
            if not ADMIN_ID or str(user_id) != ADMIN_ID:
                send(chat_id, "⛔ Admin only!")
                return "OK"

            try:
                raw = text.split(maxsplit=1)[1]
                numbers = [int(x.strip()) for x in raw.split(",")]

                if len(numbers) != 10:
                    raise ValueError()

                if len(set(numbers)) != 10:
                    raise ValueError()

                if any(n < 1 or n > 50 for n in numbers):
                    raise ValueError()

                if not set_winning_numbers(numbers):
                    send(chat_id,
                         "⚠️ Draw has already started. Cannot change numbers.")
                    return "OK"

                send(chat_id,
                     "🎄 Winning numbers saved successfully!\n"
                     "🔒 Only admin can see these numbers.")
            except (ValueError, IndexError):
                send(
                    chat_id,
                    "Use this format:\n"
                    "/setwins 3,7,12,18,22,29,31,36,42,49"
                )
            return "OK"

        if text == "/start":
            with db() as conn:
                count = conn.execute(
                    "SELECT COUNT(*) FROM wins"
                ).fetchone()[0]

            if count != 10:
                send(chat_id,
                     "🎄 Christmas Lucky Draw 🎁\n"
                     "Admin needs to set 10 winning numbers first.")
                return "OK"

            send(
                chat_id,
                "🎄 CHRISTMAS LUCKY DRAW 2026 🎅\n\n"
                "🎁 Choose ONE lucky number!\n"
                "🔒 Each number can only be selected once.\n\n"
                "✨ Good luck everyone! ✨",
                make_keyboard()
            )

    callback = data.get("callback_query")

    if callback:
        callback_id = callback["id"]
        choice = callback.get("data", "")
        user = callback["from"]
        user_id = user["id"]
        chat_id = callback["message"]["chat"]["id"]

        if choice == "taken":
            answer(callback_id, "🔒 This number is already taken!", True)
            return "OK"

        if not choice.startswith("pick_"):
            answer(callback_id, "Invalid selection!", True)
            return "OK"

        try:
            number = int(choice.replace("pick_", ""))
        except ValueError:
            answer(callback_id, "Invalid number!", True)
            return "OK"

        if number < 1 or number > 50:
            answer(callback_id, "Invalid number!", True)
            return "OK"

        username = user.get("username")
        display_name = "@" + username if username else user.get(
            "first_name", "Player"
        )

        try:
            with db() as conn:
                conn.execute("BEGIN IMMEDIATE")

                existing = conn.execute(
                    "SELECT number FROM picks WHERE user_id = ?",
                    (user_id,)
                ).fetchone()

                if existing:
                    answer(
                        callback_id,
                        f"You already selected number {existing[0]}!",
                        True
                    )
                    return "OK"

                winning = conn.execute(
                    "SELECT number FROM wins WHERE number = ?",
                    (number,)
                ).fetchone()

                conn.execute(
                    "INSERT INTO picks(number, user_id, username, winner) "
                    "VALUES (?, ?, ?, ?)",
                    (number, user_id, display_name, 1 if winning else 0)
                )

        except sqlite3.IntegrityError:
            answer(callback_id, "🔒 This number is already taken!", True)
            return "OK"

        if winning:
            answer(callback_id, "🎉 YOU ARE A WINNER!", True)
            send(
                chat_id,
                f"🎄🎉 CONGRATULATIONS! 🎉🎄\n\n"
                f"🏆 {display_name}\n"
                f"🎁 Lucky Number: {number}\n\n"
                f"✨ ကံထူးပါသည်! ✨\n"
                f"🎅 Merry Christmas!"
            )
        else:
            answer(callback_id, "💣 BOOM! Better luck next time!", True)
            send(
                chat_id,
                f"💣 BOOM! 💣\n\n"
                f"👤 {display_name}\n"
                f"🎁 Selected Number: {number}\n\n"
                f"🥺 ကံမထူးပါပေါ့!\n"
                f"🎄 နောက်တစ်ကြိမ် ကံစမ်းကြည့်ပါ။"
            )

        requests.post(
            API + "/editMessageReplyMarkup",
            json={
                "chat_id": chat_id,
                "message_id": callback["message"]["message_id"],
                "reply_markup": make_keyboard()
            },
            timeout=15
        )

    return "OK"


init_db()

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
