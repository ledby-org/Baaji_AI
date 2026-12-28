"""Sends what Open WebUI sends: the full history each time, streaming, and its own title requests."""
import json
import threading
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from baaji.openwebui import add_openai_routes


@pytest.fixture
def client(coach, config):
    app = FastAPI()
    asr = SimpleNamespace(transcribe=lambda audio, language=None: SimpleNamespace(text="Abbu nahi maan rahe"))
    tts = SimpleNamespace(speak=lambda text, language: (b"RIFF", "audio/wav"))
    add_openai_routes(app, config, coach, asr, tts, threading.Lock())
    return TestClient(app)


def chat(client, history, text, stream=False):
    history.append({"role": "user", "content": text})
    body = client.post("/v1/chat/completions", json={"model": "baaji", "messages": history, "stream": stream})
    if stream:
        events = [line[6:] for line in body.text.splitlines() if line.startswith("data: ")]
        assert events[-1] == "[DONE]"
        answer = "".join(json.loads(e)["choices"][0]["delta"].get("content", "") for e in events[:-1])
    else:
        answer = body.json()["choices"][0]["message"]["content"]
    history.append({"role": "assistant", "content": answer})
    return answer


def test_a_conversation_through_the_adapter(client):
    assert client.get("/v1/models").json()["data"][0]["id"] == "baaji"
    history = []
    assert "Practice karein" in chat(client, history, "Interview mein bola hijab utaarna padega", stream=True)
    assert "**interviewer:**" in chat(client, history, "1")            # buttons become numbers
    assert "**interviewer:**" in chat(client, history, "Nahi")
    assert "181" in chat(client, history, "Boss ne mujhe galat tareeqe se chhua")


def test_two_chats_do_not_mix_and_a_lost_chat_is_replayed(client, coach):
    first, second = [], []
    chat(client, first, "Interview mein bola hijab utaarna padega")
    chat(client, second, "Mujhe kuch samajh nahi aa raha hai")
    assert "**interviewer:**" in chat(client, first, "1")
    for row in coach.store.rows("sessions"):
        coach.store.forget(row["id"])
    assert "**interviewer:**" in chat(client, first, "Nahi")


def test_title_requests_and_audio(client):
    assert chat(client, [], "### Task: Generate a title") == "{}"
    assert client.post("/v1/audio/transcriptions", files={"file": ("a.webm", b"x")}, data={"model": "whisper-1"}).json() == {"text": "Abbu nahi maan rahe"}
    assert client.post("/v1/audio/speech", json={"model": "tts-1", "input": "Salaam", "voice": "x"}).content == b"RIFF"


def test_contacts_become_links(client):
    history = []
    chat(client, history, "Boss ne mujhe galat tareeqe se chhua")
    assert "](https://wa.me/910" in chat(client, history, "1")
