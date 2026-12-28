"""Puts the pieces together and serves the web chat, the Index page and the Open WebUI adapter."""
import secrets
import threading

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .coach import Coach
from .config import ROOT, load_config
from .embeddings import Embedder
from .index import load_index
from .llm import LLM
from .playbook import Playbook
from .router import Router
from .safety import Safety
from .scoring import Scorer
from .speech import make_asr, make_tts
from .store import Store
from .writer import Writer

MAX_AUDIO = 8_000_000   # bytes, several minutes of a phone recording


def build_coach(config, store=None, llm=None):
    """Every part is a small class; swap one by passing another object with the same methods."""
    embedder = Embedder(config)
    llm, guard = llm or LLM(config, config["models"]["coach"]), LLM(config, config["models"]["guard"]) if config["safety"]["guard"] else None
    playbook = Playbook(config, embedder)
    return Coach(config, store or Store(config),
                 safety=Safety(config, llm, embedder, guard),
                 playbook=playbook,
                 router=Router(config, llm, embedder, playbook.topics),
                 scorer=Scorer(llm, embedder),
                 writer=Writer(config, llm) if config["coach"]["free_text"] else None)


class Start(BaseModel):
    name: str = Field(max_length=40)
    language: str | None = None
    consent: dict = {}


class Say(BaseModel):
    text: str = Field("", max_length=4000)
    choice: str = ""


class Speak(BaseModel):
    text: str = Field(max_length=4000)
    language: str


def visitor(request: Request, response: Response):
    """Who is asking: a random id kept in this browser's cookie. There are no accounts."""
    owner = request.cookies.get("baaji_visitor")
    if not owner:
        owner = secrets.token_urlsafe(24)
        response.set_cookie("baaji_visitor", owner, max_age=90 * 24 * 3600, httponly=True, samesite="lax",
                            secure=request.url.scheme == "https")
    return owner


def create_app(config=None, coach=None):
    from .openwebui import add_openai_routes
    config = config or load_config()
    shared = config["app"].get("shared", False)   # set by `python -m baaji --share`
    app = FastAPI(title="Baaji prototype", **({"docs_url": None, "redoc_url": None, "openapi_url": None} if shared else {}))
    coach = coach or build_coach(config)
    asr, tts = make_asr(config["speech"]["asr"]), make_tts(config["speech"]["tts"])
    one_at_a_time = threading.Lock()   # one laptop, one model, one request

    def own_chat(session_id: str, owner: str = Depends(visitor)):
        """Someone else's chat gets the same answer as one that does not exist."""
        session = coach.store.load_session(session_id)
        if not session or session.get("owner", "") != owner:
            raise HTTPException(404, "This chat no longer exists.")
        return session_id

    @app.get("/api/config", dependencies=[Depends(visitor)])
    def settings():
        return {"name": "" if shared else config["app"]["demo_user"], "shared": shared, "where": config["app"].get("where"), "coach_model": config["models"]["coach"],
                "free_text": config["coach"]["free_text"], "check_in_hours": config["coach"]["check_in_hours"]}

    @app.get("/api/sessions")
    def chats(owner: str = Depends(visitor)):
        return coach.chats(owner)

    @app.get("/api/sessions/{session_id}")
    def open_chat(session_id: str = Depends(own_chat)):
        return coach.open_chat(session_id)

    @app.post("/api/sessions")
    def start(body: Start, owner: str = Depends(visitor)):
        if not body.consent.get("use_coach"):
            raise HTTPException(400, "Consent to use the coach is needed before we start.")
        return coach.start(body.name, body.language, body.consent, owner=owner)

    @app.post("/api/sessions/{session_id}/messages")
    def message(body: Say, session_id: str = Depends(own_chat)):
        if not body.choice and not body.text.strip():
            raise HTTPException(400, "The message is empty.")
        try:
            with one_at_a_time:
                return coach.choose(session_id, body.choice) if body.choice else coach.reply(session_id, body.text)
        except ValueError as error:
            raise HTTPException(400, str(error))
        except httpx.HTTPError:   # no model means no safety check, so no answer
            raise HTTPException(503, "Baaji's model is not answering.")

    @app.post("/api/sessions/{session_id}/check-in")
    def check_in(session_id: str = Depends(own_chat)):
        return coach.check_in(session_id)

    @app.delete("/api/sessions")
    def forget_all(owner: str = Depends(visitor)):
        coach.store.forget_all(owner)
        return {"deleted": True}

    @app.delete("/api/sessions/{session_id}")
    def forget(session_id: str = Depends(own_chat)):
        coach.store.forget(session_id)
        return {"deleted": True}

    @app.post("/api/transcribe")
    def transcribe(audio: UploadFile, language: str | None = None):
        if audio.size > MAX_AUDIO:
            raise HTTPException(413, "This recording is too long. Please keep it to a few minutes.")
        try:
            with one_at_a_time:
                heard = asr.transcribe(audio.file.read(), language or None)   # the audio itself is never saved
        except ValueError:
            raise HTTPException(400, "This recording could not be read.")
        return {"text": heard.text, "language": heard.language, "seconds": round(heard.seconds, 1)}

    @app.post("/api/speak")
    def speak(body: Speak):
        sound, mime = tts.speak(body.text, body.language)
        return Response(sound, media_type=mime)

    @app.get("/api/index")
    def index_data():
        return load_index(config)

    @app.get("/index")
    def index_page():
        return FileResponse(ROOT / "web/index-dashboard.html")

    if not shared:   # the adapter recognises a chat by its words, so strangers could land in the same one
        add_openai_routes(app, config, coach, asr, tts, one_at_a_time)
    app.mount("/", StaticFiles(directory=ROOT / "web", html=True))
    return app
