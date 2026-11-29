import json
import logging
import os
import uuid

import pymysql
import requests
from flask import Flask, Response, jsonify, render_template, request, session

app = Flask(__name__)
app.secret_key = os.environ["FLASK_SECRET"]
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
log = logging.getLogger(__name__)


def conversation_id():
    if "conversation_id" not in session:
        session["conversation_id"] = uuid.uuid4().hex
    return session["conversation_id"]


def connect_db():
    return pymysql.connect(
        unix_socket="/run/mysqld/mysqld.sock",
        user="viikko5_app",
        password=os.environ["DB_PASSWORD"],
        database="viikko5_chat",
        charset="utf8mb4",
        autocommit=True,
        cursorclass=pymysql.cursors.DictCursor,
    )


def history(conversation):
    with connect_db() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT role, content FROM messages WHERE conversation_id=%s ORDER BY id",
                (conversation,),
            )
            return cursor.fetchall()


def save_message(conversation, role, content):
    with connect_db() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO messages (conversation_id, role, content) VALUES (%s, %s, %s)",
                (conversation, role, content),
            )


@app.get("/viikko5/")
def index():
    return render_template("index.html")


@app.get("/viikko5/ohjeet/")
def documentation():
    return render_template("ohjeet.html")


@app.get("/viikko5/health")
def health():
    response = jsonify(sha=os.environ["APP_COMMIT"])
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/viikko5/api/history")
def get_history():
    return jsonify(history(conversation_id()))


@app.post("/viikko5/api/chat")
def chat():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get("message"), str):
        return jsonify(error="Viesti puuttuu."), 400
    text = body["message"].strip()
    if not text or len(text) > 4000:
        return jsonify(error="Viesti on tyhjä tai yli 4000 merkkiä."), 400
    conversation = conversation_id()
    save_message(conversation, "user", text)
    messages = history(conversation)[-10:]

    def generate():
        answer = []
        try:
            with requests.post(
                "http://127.0.0.1:11434/api/chat",
                json={"model": os.environ["OLLAMA_MODEL"], "messages": messages, "stream": True},
                stream=True,
                timeout=(5, 180),
            ) as response:
                response.raise_for_status()
                complete = False
                for line in response.iter_lines():
                    if not line:
                        continue
                    item = json.loads(line)
                    if item.get("error"):
                        raise ValueError(item["error"])
                    token = item.get("message", {}).get("content", "")
                    if token:
                        answer.append(token)
                        yield json.dumps({"type": "delta", "text": token}) + "\n"
                    if item.get("done"):
                        complete = True
                        break
                if not complete or not answer:
                    raise ValueError("Malli ei palauttanut valmista vastausta")
            save_message(conversation, "assistant", "".join(answer))
            yield json.dumps({"type": "done"}) + "\n"
        except (requests.RequestException, ValueError, KeyError, pymysql.MySQLError):
            log.exception("Mallin vastaus tai sen tallennus epäonnistui")
            yield json.dumps({"type": "error", "message": "Vastaus epäonnistui; yritä uudelleen."}) + "\n"

    return Response(generate(), mimetype="application/x-ndjson",
                    headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"})
