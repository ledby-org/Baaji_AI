"""A small OpenAI-compatible adapter, so Open WebUI (or any similar chat) can talk to Baaji.

Open WebUI sends the whole conversation each time. Baaji keeps the state, so a conversation is
recognised by its messages so far; if it is unknown (say, after a restart) it is replayed.
"""
import hashlib
import json
import time

from fastapi import Form, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

MODEL = "baaji"


class Chat(BaseModel):
    messages: list[dict]
    stream: bool = False


class Speech(BaseModel):
    input: str


def add_openai_routes(app, config, coach, asr, tts, lock):
    known = {}   # fingerprint of her messages so far -> session id

    def conversation(texts):
        for done in range(len(texts), -1, -1):
            session = known.get(fingerprint(texts[:done]))
            if session and coach.store.load_session(session):
                break
        else:
            session, done = coach.start(config["app"]["demo_user"])["session"], 0
        reply = None
        for i in range(done, len(texts)):
            reply = coach.reply(session, texts[i])
            known[fingerprint(texts[:i + 1])] = session
        return reply or coach.reply(session, texts[-1])

    @app.get("/v1/models")
    def models():
        return {"object": "list", "data": [{"id": MODEL, "object": "model", "owned_by": "ledby"}]}

    @app.post("/v1/chat/completions")
    def chat(body: Chat):
        texts = [plain(m["content"]) for m in body.messages if m["role"] == "user"]
        if texts and texts[-1].startswith("### Task:"):
            answer = "{}"   # Open WebUI also asks for titles and tags; Baaji has none to give
        else:
            with lock:
                answer = as_markdown(conversation(texts))
        base = {"id": f"baaji-{time.time_ns()}", "created": int(time.time()), "model": MODEL}
        if not body.stream:
            return {**base, "object": "chat.completion", "choices": [
                {"index": 0, "message": {"role": "assistant", "content": answer}, "finish_reason": "stop"}]}
        chunks = [{"role": "assistant", "content": answer}, {}]
        lines = [json.dumps({**base, "object": "chat.completion.chunk", "choices": [
            {"index": 0, "delta": d, "finish_reason": None if d else "stop"}]}, ensure_ascii=False) for d in chunks]
        return StreamingResponse((f"data: {line}\n\n" for line in [*lines, "[DONE]"]), media_type="text/event-stream")

    @app.post("/v1/audio/transcriptions")
    def transcriptions(file: UploadFile, language: str = Form(None)):
        with lock:
            return {"text": asr.transcribe(file.file.read(), language if language in ("en", "hi", "ur") else None).text}

    @app.post("/v1/audio/speech")
    def speech(body: Speech):
        from .language import detect
        sound, mime = tts.speak(body.input, detect(body.input))
        return Response(sound, media_type=mime)


def fingerprint(texts):
    return hashlib.sha256("\x1f".join(texts).encode()).hexdigest()


def plain(content):
    return content if isinstance(content, str) else " ".join(p.get("text", "") for p in content)


def as_markdown(reply):
    """Open WebUI has no cards or meters, so they become plain text."""
    parts = []
    for m in reply["messages"]:
        meta = m["meta"]
        if m["role"] == "persona":
            parts.append(f"**{meta['persona']}:** {m['text']}")
        elif m["kind"] == "line":
            parts.append(f"{meta['title']}\n> {m['text']}")
        elif m["kind"] == "meter":
            bars = "\n".join(f"- {b['label']}: {round(b['value'] * 10)}/10" for b in meta["bars"])
            parts.append(f"{m['text']}\n{bars}")
        elif m["kind"] == "script":
            parts.append(f"**{m['text']}**\n" + "\n".join(f"- *{r['title']}*: {r['text']}" for r in meta["rows"]))
        elif m["kind"] == "safety":
            parts.append(m["text"] + "".join(f"\n- **{h['number']}** {h['name']}" for h in meta["helplines"]))
        elif m["kind"] == "contacts":
            parts.append(m["text"] + "".join(f"\n- **{c['name']}** ({', '.join(filter(None, [*c['tags'], c.get('match')]))}): {c['about']} "
                                             + " · ".join(f"[{link['label']}]({link['url']})" for link in c["links"]) for c in meta["contacts"]))
        else:
            parts.append(m["text"])
    if reply["choices"]:
        parts.append("\n".join(f"{i}. {c['label']}" for i, c in enumerate(reply["choices"], 1)))
    return "\n\n".join(parts)
