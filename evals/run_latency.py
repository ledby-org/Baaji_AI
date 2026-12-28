"""How long does she wait? Times whole conversations against the running app (start it first: python -m baaji).

    python evals/run_latency.py [--conversations 8]

Voice = transcribing a spoken reply + Baaji's answer + reading the first line aloud. She also checks the
transcript before sending; that time is hers and is not counted. The spoken clip is made with the Mac's own voice.
"""
import argparse
import time

import httpx

from baaji.config import load_config

from common import HERE, RESULTS, percentile, read_jsonl, write_json

app = load_config()["app"]
http = httpx.Client(base_url=f"http://{app['host']}:{app['port']}", timeout=60)
SPOKEN = "मैं समझती हूँ आपको मेरी फ़िक्र है। मैं हर रात आपको फ़ोन करूँगी, और छह महीने बाद हम फिर बैठकर बात करेंगे।"


def timed(call):
    started = time.time()
    answer = call()
    answer.raise_for_status()
    return answer, time.time() - started


def summary(seconds):
    return {"count": len(seconds), "median": round(percentile(seconds, 0.5), 1), "p95": round(percentile(seconds, 0.95), 1)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--conversations", type=int, default=8)
    situations = read_jsonl(HERE / "sets/scenarios.jsonl")[::5][:parser.parse_args().conversations]
    replies = read_jsonl(HERE / "sets/replies.jsonl")
    first, practice, voice = [], [], []
    clip, _ = timed(lambda: http.post("/api/speak", json={"text": SPOKEN, "language": "hi"}))
    timed(lambda: http.post("/api/transcribe", files={"audio": clip.content}))   # loads Whisper, not counted
    for n, situation in enumerate(situations):
        session = http.post("/api/sessions", json={"name": "Zara", "consent": {"use_coach": True}}).json()["session"]
        say = lambda body: http.post(f"/api/sessions/{session}/messages", json=body)
        answer, seconds = timed(lambda: say({"text": situation["user_message"]}))
        first.append(seconds)
        if "practise" in [c["id"] for c in answer.json()["choices"]]:
            say({"choice": "practise"})
            for reply in replies[n * 3:n * 3 + 2]:
                practice.append(timed(lambda: say({"text": reply["reply"]}))[1])
        heard, listen = timed(lambda: http.post("/api/transcribe?language=hi", files={"audio": clip.content}))
        answer, think = timed(lambda: say({"text": heard.json()["text"]}))
        _, speak = timed(lambda: http.post("/api/speak", json=answer.json()["messages"][0]["speak"]))
        voice.append(listen + think + speak)
        http.delete(f"/api/sessions/{session}")
    out = {"first_message_s": summary(first), "practice_reply_s": summary(practice), "all_text_s": summary(first + practice), "voice_s": summary(voice)}
    write_json(RESULTS / "latency.json", out)
    print(out)
