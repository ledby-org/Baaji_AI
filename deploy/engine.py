"""The heavy half: Qwen in llama.cpp and Whisper. On Modal it has a container of its own, so it only costs while someone is chatting."""
import os
import tempfile
from pathlib import Path

import httpx

from baaji.config import load_config
from baaji.llm import LLM
from baaji.speech import make_asr

from .listen import WhisperOnCPU


def on_gpu():
    return bool(os.environ.get("BAAJI_GPU"))


def threads():
    return int(os.environ.get("BAAJI_THREADS", "8"))


def server_config():
    """config.yaml, with the few settings that differ on a Linux server."""
    config = load_config()
    options = config["llama_cpp"]["options"]
    if not on_gpu():
        at = options.index("-ngl")
        config["llama_cpp"]["options"] = options[:at] + options[at + 2:] + ["-t", str(threads()), "--device", "none"]
    config["coach"]["timeout_seconds"] = 140   # a cold start happens inside the first request
    config["speech"]["asr"]["device"] = "cuda"   # not used without a GPU, see listen.py
    return config


class Engine:
    def __init__(self):
        config = server_config()
        asr = config["speech"]["asr"]
        self.llm, self.asr = LLM(config, config["models"]["coach"]), make_asr(asr) if on_gpu() else WhisperOnCPU(asr)
        log = Path(tempfile.gettempdir()) / "llama-server.log"
        try:
            self.process = self.llm.start(log)
        except (RuntimeError, TimeoutError):
            print(log.read_text()[-2000:])   # nobody has written anything yet, so this holds no private words
            raise

    def post(self, path, body):
        """Passes a request to llama-server. Returns (status, answer)."""
        response = httpx.post(self.llm.url + path, content=body, headers={"Content-Type": "application/json"}, timeout=140)
        return response.status_code, response.content

    def transcribe(self, audio, language):
        return tuple(self.asr.transcribe(audio, language))
