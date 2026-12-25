
import os
import sqlite3
import requests
from contextlib import closing
from flask import Flask, request

app = Flask(__name__)

TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = os.environ.get("ADMIN_ID", "")
API = f"https://api.telegram.org/bot{TOKEN}"
DB_PATH = "/tmp/lucky_draw.db"


def db():
    return sqlite3.connect(DB_PATH, timeout=20)


def init_db():
    with closing(db()) as conn:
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
        conn.commit()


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


def is_admin(user_id):
    return ADMIN_ID and str(user_id) == str(ADMIN_ID)


def make_keyboard():
    with closing(db()) as conn:
        rows = conn.execute("SELECT number FROM picks").fetchall()

    taken = {row[0] for row in rows}
    keyboard = []

    for i in range(1, 51, 5):
        row = []
        for n in range(i, min(i + 5, 51)):
            if n in taken:
                row.append({
                    "text": f"🔒 {n}",
                    "callback_data": f"taken_{n}"
                })
            else:
                row.append({
                    "text": f"🎁 {n}",
                    "callback_data": f"pick_{n}"
                })
        keyboard.append(row)

    return {"inline_keyboard": keyboard}


def set_winning_numbers(numbers):
    with closing(db()) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM picks"
        ).fetchone()[0]

        if count > 0:
            return False

        conn.execute("DELETE FROM wins")
        conn.executemany(
            "INSERT INTO wins(number) VALUES(?)",
            [(n,) for n in numbers]
        )
        conn.commit()

    return True


@app.route("/", methods=["GET"])
def home():
    return "🎄 Christmas Lucky Draw Bot is running!"


@app.route("/webhook", methods=["POST"])
def webhook():
    data = request.get_json(silent=True) or {}
    message = data.get("message")

    if message:
        chat_id = message["chat"]["id"]
        text = message.get("text", "").strip()
        user_id = message["from"]["id"]

        # Show Telegram ID
        if text == "/id":
            send(chat_id, f"Your Telegram ID: {user_id}")
            return "OK"

        # Admin commands
        if text == "/reset":
            if not is_admin(user_id):
                send(chat_id, "⛔ Admin only!")
                return "OK"

            with closing(db()) as conn:
                conn.execute("DELETE FROM picks")
                conn.execute("DELETE FROM wins")
                conn.commit()

            send(
                chat_id,
                "♻️ DRAW RESET SUCCESSFUL! 🎄\n\n"
                "All selected numbers and winning numbers have been cleared.\n\n"
                "Now set new winning numbers using /setwins."
            )
            return "OK"

        if text.startswith("/setwins"):
            if not is_admin(user_id):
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
                    send(chat_id, "⚠️ Draw already started. Use /reset first.")
                    return "OK"

                send(
                    chat_id,
                    "🎄 10 Winning Numbers Saved Successfully! 🎁\n\n"
                    "🔒 Winning numbers are hidden from players.\n"
                    "✨ Players can now use /start"
                )

            except (ValueError, IndexError):
                send(
                    chat_id,
                    "❌ Wrong format!\n\n"
                    "Example:\n"
                    "/setwins 3,7,12,18,22,29,31,36,42,49"
                )

            return "OK"

        if text == "/winners":
            if not is_admin(user_id):
                send(chat_id, "⛔ Admin only!")
                return "OK"

            with closing(db()) as conn:
                rows = conn.execute(
                    "SELECT number FROM wins ORDER BY number"
                ).fetchall()

            if not rows:
                send(chat_id, "No winning numbers set yet.")
            else:
                nums = ", ".join(str(r[0]) for r in rows)
                send(chat_id, f"🔒 ADMIN ONLY - Winning Numbers:\n\n🎁 {nums}")

            return "OK"

        if text == "/status":
            if not is_admin(user_id):
                send(chat_id, "⛔ Admin only!")
                return "OK"

            with closing(db()) as conn:
                picked = conn.execute(
                    "SELECT COUNT(*) FROM picks"
                ).fetchone()[0]
                winners = conn.execute(
                    "SELECT COUNT(*) FROM wins"
                ).fetchone()[0]
                win_count = conn.execute(
                    "SELECT COUNT(*) FROM picks WHERE winner=1"
                ).fetchone()[0]

            send(
                chat_id,
                "📊 DRAW STATUS 🎄\n\n"
                f"🎁 Winning numbers set: {winners}/10\n"
                f"🔒 Numbers selected: {picked}/50\n"
                f"🏆 Winners so far: {win_count}\n"
                f"🎄 Numbers remaining: {50-picked}"
            )
            return "OK"

        if text == "/start":
            with closing(db()) as conn:
                count = conn.execute(
                    "SELECT COUNT(*) FROM wins"
                ).fetchone()[0]

            if count != 10:
                send(
                    chat_id,
                    "🎄 CHRISTMAS LUCKY DRAW 🎁\n\n"
                    "⏳ Admin is preparing the lucky numbers.\n"
                    "Please try again later!"
                )
                return "OK"

            send(
                chat_id,
                "🎄🎅 CHRISTMAS LUCKY DRAW 2026 🎅🎄\n\n"
                "🎁 Choose your lucky number!\n"
                "🔒 One number per person.\n"
                "💣 Result appears immediately!\n\n"
                "✨ GOOD LUCK! ✨",
                make_keyboard()
            )
            return "OK"

    callback = data.get("callback_query")

    if callback:
        callback_id = callback["id"]
        choice = callback.get("data", "")
        user = callback["from"]
        user_id = user["id"]
        chat_id = callback["message"]["chat"]["id"]
        message_id = callback["message"]["message_id"]

        if choice.startswith("taken_"):
            answer(callback_id, "🔒 This number is already taken!", True)
            return "OK"

        if not choice.startswith("pick_"):
            answer(callback_id, "Invalid selection!", True)
            return "OK"

        try:
            number = int(choice.replace("pick_", ""))
            if number < 1 or number > 50:
                raise ValueError()
        except ValueError:
            answer(callback_id, "Invalid number!", True)
            return "OK"

        username = user.get("username")
        display_name = (
            "@" + username if username
            else user.get("first_name", "Player")
        )

        try:
            with closing(db()) as conn:
                conn.execute("BEGIN IMMEDIATE")

                existing = conn.execute(
                    "SELECT number FROM picks WHERE user_id=?",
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
                    "SELECT number FROM wins WHERE number=?",
                    (number,)
                ).fetchone()

                conn.execute(
                    """
                    INSERT INTO picks
                    (number, user_id, username, winner)
                    VALUES (?, ?, ?, ?)
                    """,
                    (number, user_id, display_name, 1 if winning else 0)
                )
                conn.commit()

        except sqlite3.IntegrityError:
            answer(callback_id, "🔒 This number is already taken!", True)
            return "OK"

        try:
            requests.post(
                API + "/editMessageReplyMarkup",
                json={
                    "chat_id": chat_id,
                    "message_id": message_id,
                    "reply_markup": make_keyboard()
                },
                timeout=15
            )
        except requests.RequestException:
            pass

        if winning:
            answer(callback_id, "🎉 CONGRATULATIONS! YOU WIN!", True)
            send(
                chat_id,
                "🎄🎉🏆 CONGRATULATIONS! 🏆🎉🎄\n\n"
                f"👤 {display_name}\n"
                f"🎁 Lucky Number: {number}\n\n"
                "✨ ကံထူးပါသည်! ✨\n\n"
                "🎅 MERRY CHRISTMAS! 🎄"
            )
        else:
            answer(callback_id, "💣 BOOM! Better luck next time!", True)
            send(
                chat_id,
                "💣🎄 BOOM! 🎄💣\n\n"
                f"👤 {display_name}\n"
                f"🎁 Selected Number: {number}\n\n"
                "🥺 ကံမထူးပါပေါ့!\n\n"
                "🎅 နောက်တစ်ကြိမ် ကံစမ်းကြည့်ပါ။"
            )

    return "OK"


init_db()


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
