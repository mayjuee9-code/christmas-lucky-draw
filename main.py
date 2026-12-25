
import os
import random
import requests
from flask import Flask, request

app = Flask(__name__)

TOKEN = os.environ.get("BOT_TOKEN")
API = f"https://api.telegram.org/bot{TOKEN}"

@app.route("/", methods=["GET"])
def home():
    return "Christmas Lucky Draw Bot is running!"

@app.route("/webhook", methods=["POST"])
def webhook():
    data = request.json or {}
    message = data.get("message", {})
    chat = message.get("chat", {})
    text = message.get("text", "")

    if text == "/start":
        keyboard = []
        for i in range(1, 51, 5):
            keyboard.append([
                {"text": str(n), "callback_data": f"pick_{n}"}
                for n in range(i, min(i + 5, 51))
            ])

        send(chat["id"],
             "🎄 Christmas Lucky Draw 2026 🎁\n\nChoose your lucky number!",
             {"inline_keyboard": keyboard})

    for item in data.get("callback_query", []) if isinstance(data.get("callback_query"), list) else [data.get("callback_query")] if data.get("callback_query") else []:
        pass

    callback = data.get("callback_query")
    if callback:
        number = int(callback["data"].replace("pick_", ""))
        user = callback["from"]
        name = user.get("username") or user.get("first_name", "Player")
        answer(callback["id"], f"Your number is {number}!")
        send(callback["message"]["chat"]["id"],
             f"🎁 @{name} selected number {number}")

    return "OK"

def send(chat_id, text, keyboard=None):
    payload = {"chat_id": chat_id, "text": text}
    if keyboard:
        payload["reply_markup"] = keyboard
    requests.post(API + "/sendMessage", json=payload)

def answer(callback_id, text):
    requests.post(API + "/answerCallbackQuery",
                  json={"callback_query_id": callback_id, "text": text})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
