"""The light half: pages, conversation logic, sentence model and voice. It asks an engine for everything heavy."""
import os
import tempfile
import threading
from pathlib import Path

import httpx
from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

from baaji import speech
from baaji.app import build_coach, create_app, visitor
from baaji.config import ROOT
from baaji.llm import LLM
from baaji.speech import Transcript

from .engine import server_config
from .keep import Keeper
from .voice import KokoroTTS

HERE = Path(__file__).parent
MAX_AUDIO = 1_900_000   # Modal stores larger uploads in the United States
NOTICE = ("What you write goes to a server in India, where the hosting company deletes it within 7 days. Your chats are kept only in this browser, "
          "until you delete them. In this test version, shared stories and advisor requests reach nobody.")


class EngineTransport(httpx.BaseTransport):
    """Lets baaji/llm.py talk to an engine in another container as if it were on this computer."""

    def __init__(self, engine):
        self.engine = engine

    def handle_request(self, request):
        try:
            status, body = self.engine.post(request.url.path, request.read())
        except Exception as error:   # app.py turns this into "Baaji's model is not answering"
            raise httpx.ConnectError(type(error).__name__) from error
        return httpx.Response(status, content=body, headers={"Content-Type": "application/json"})


class EngineASR:
    def __init__(self, engine):
        self.engine = engine

    def transcribe(self, audio, language=None):
        if len(audio) > MAX_AUDIO:
            raise ValueError("too long")
        return Transcript(*self.engine.transcribe(audio, language))


class Kept(BaseModel):
    sealed: str = Field("", max_length=1_900_000)
    forget: list[str] = []


def create_web(engine):
    """engine: anything with post(path, body) and transcribe(audio, language)."""
    config = server_config()
    config["app"] |= {"shared": True, "where": NOTICE, "database": str(Path(tempfile.gettempdir()) / "baaji.db")}
    config["speech"] = {"asr": {"provider": "engine"}, "tts": {"provider": "kokoro", "say_as": config["speech"]["tts"]["say_as"]}}
    speech.ASR["engine"], speech.TTS["kokoro"] = lambda cfg: EngineASR(engine), KokoroTTS
    llm = LLM(config, config["models"]["coach"])
    llm.http = httpx.Client(transport=EngineTransport(engine))
    coach = build_coach(config, llm=llm)
    keeper, page = Keeper(coach.store, os.environ["BAAJI_KEEP_KEY"]), (ROOT / "web/index.html").read_text(encoding="utf-8")
    page = page.replace('<script src="app.js"', '<script src="keep.js"></script>\n<script src="app.js"')

    def wake():
        """Starts the engine while she is still typing her first message, and has it read the long prompts once."""
        try:
            coach.safety.check("Hello")
            coach.router.route("Hello")
        except httpx.HTTPError:
            pass   # her own message will try again, and tell her if it fails

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def wake_on_new_chat(request, call_next):
        if request.method == "POST" and request.url.path == "/api/sessions":
            threading.Thread(target=wake, daemon=True).start()
        return await call_next(request)

    @app.get("/")
    def home():
        return HTMLResponse(page)

    @app.get("/keep.js")
    def keep_script():
        return FileResponse(HERE / "keep.js")

    @app.get("/robots.txt")
    def robots():
        return HTMLResponse("User-agent: *\nDisallow: /\n", media_type="text/plain")

    @app.post("/api/keep")
    def keep(body: Kept, owner: str = Depends(visitor)):
        restored = keeper.restore(owner, body.sealed, body.forget) if body.sealed else 0
        return {"sealed": keeper.seal(owner), "restored": restored}

    app.mount("/", create_app(config, coach))
    return app
