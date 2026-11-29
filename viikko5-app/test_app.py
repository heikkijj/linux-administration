import json
import os

os.environ["FLASK_SECRET"] = "test-only-secret"
os.environ["APP_COMMIT"] = "test-sha"
os.environ["OLLAMA_MODEL"] = "test-model"

import app as chat_app  # noqa: E402


class FakeModelResponse:
    def __init__(self, lines):
        self.lines = lines

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def raise_for_status(self):
        pass

    def iter_lines(self):
        yield from self.lines


def test_health_and_subpath():
    client = chat_app.app.test_client()
    page = client.get("/viikko5/")
    assert page.status_code == 200
    assert b"/viikko5/api/chat" in page.data
    assert client.get("/viikko5/ohjeet/").status_code == 200
    assert client.get("/viikko5/health").get_json() == {"sha": "test-sha"}


def test_invalid_message_does_not_save(monkeypatch):
    def unexpected_save(*args):
        raise AssertionError("Invalid input must not be stored")

    monkeypatch.setattr(chat_app, "save_message", unexpected_save)
    client = chat_app.app.test_client()
    assert client.post("/viikko5/api/chat", json={"message": " "}).status_code == 400
    assert client.post("/viikko5/api/chat", json={"message": "x" * 4001}).status_code == 400


def test_stream_and_conversation_isolation(monkeypatch):
    messages = {}

    def save(conversation, role, content):
        messages.setdefault(conversation, []).append({"role": role, "content": content})

    monkeypatch.setattr(chat_app, "save_message", save)
    monkeypatch.setattr(chat_app, "history", lambda conversation: messages.get(conversation, []))
    lines = [
        json.dumps({"message": {"content": "Hei"}}).encode(),
        json.dumps({"message": {"content": "!"}, "done": True}).encode(),
    ]
    monkeypatch.setattr(chat_app.requests, "post", lambda *a, **k: FakeModelResponse(lines))
    first = chat_app.app.test_client()
    second = chat_app.app.test_client()
    response = first.post("/viikko5/api/chat", json={"message": "Moi"})
    events = [json.loads(line) for line in response.get_data(as_text=True).splitlines()]
    assert [event["type"] for event in events] == ["delta", "delta", "done"]
    assert first.get("/viikko5/api/history").get_json() == [
        {"role": "user", "content": "Moi"}, {"role": "assistant", "content": "Hei!"}
    ]
    assert second.get("/viikko5/api/history").get_json() == []


def test_incomplete_stream_is_not_saved_as_answer(monkeypatch):
    saved = []
    monkeypatch.setattr(chat_app, "save_message", lambda *args: saved.append(args))
    monkeypatch.setattr(chat_app, "history", lambda conversation: [])
    lines = [b'{"message":{"content":"partial"},"done":false}']
    monkeypatch.setattr(chat_app.requests, "post", lambda *a, **k: FakeModelResponse(lines))
    response = chat_app.app.test_client().post("/viikko5/api/chat", json={"message": "Moi"})
    events = [json.loads(line) for line in response.get_data(as_text=True).splitlines()]
    assert events[-1]["type"] == "error"
    assert [entry[1] for entry in saved] == ["user"]


def test_intentional_failure_demo():
    assert chat_app.app.test_client().get('/viikko5/health').get_json()['sha'] == 'wrong-sha'
