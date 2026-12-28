"""Uses a deployed Baaji the way a visitor would, and prints how long each step takes.   python deploy/check.py https://..."""
import sys
import time

import httpx

web = httpx.Client(base_url=sys.argv[1], timeout=300, follow_redirects=True)


def step(name, method, path, **options):
    started = time.time()
    response = web.request(method, path, **options)
    print(f"{time.time() - started:6.1f} s  {name}", flush=True)
    response.raise_for_status()
    return response


def say(text, **body):
    reply = step(text or body["choice"], "POST", f"/api/sessions/{chat}/messages", json={"text": text, **body}).json()
    took = " ".join(f"{k[:-3]} {v} ms" for k, v in reply["trace"].items() if k.endswith("_ms"))
    print(f"          -> {reply['stage']}, {', '.join(m['kind'] for m in reply['messages'])}   {took}")
    return reply


assert "keep.js" in step("open the page", "GET", "/").text
assert "India" in step("settings", "GET", "/api/config").json()["where"]
chat = step("start a chat", "POST", "/api/sessions", json={"name": "Test", "consent": {"use_coach": True}}).json()["session"]
assert say("Mujhe Hyderabad mein achhi job mili hai par Abbu keh rahe hain ghar se itni door nahi jaana")["stage"] == "story"
assert say("", choice="practise")["stage"] == "rehearse"
assert say("Abbu, main har roz phone karungi aur company ka hostel safe hai. Kya hum teen mahine try kar sakte hain?")["stage"] == "rehearse"
sealed = step("keep the chats", "POST", "/api/keep", json={}).json()["sealed"]
step("delete the chat", "DELETE", f"/api/sessions/{chat}")
assert step("bring it back", "POST", "/api/keep", json={"sealed": sealed}).json()["restored"] == 1
assert "safety" in [m["kind"] for m in say("My brother hit me when I told him about the job.")["messages"]]
for language, text in {"en": "How do I ask my manager for more salary?", "hi": "मुझे हैदराबाद में नौकरी मिली है पर अब्बू मना कर रहे हैं"}.items():
    sound = step(f"speak ({language})", "POST", "/api/speak", json={"text": text, "language": language}).content
    heard = step("hear it again", "POST", "/api/transcribe", params={"language": language}, files={"audio": sound}).json()
    print(f"          said {text!r}\n          heard {heard['text']!r} ({heard['seconds']} s of sound)")
step("delete everything", "DELETE", "/api/sessions")
print("All steps worked.")
