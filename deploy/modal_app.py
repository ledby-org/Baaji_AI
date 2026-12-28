"""Baaji on Modal, in India only, at no cost while nobody uses it.   make deploy

Two containers, both started by a visit and stopped soon after:
  Web     small, no GPU: pages, conversation logic, voice. Opening the page starts only this one.
  Engine  Qwen and Whisper. Starts with a new chat.
"""
import os
import tempfile
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parent.parent
GPU = os.environ.get("BAAJI_GPU", "")   # "" = CPU only; "T4" = faster, dearer, needs a card on the Modal account
INDIA = {"region": "in", "routing_region": "ap-south"}   # where it runs, and where requests enter Modal (Mumbai)

app = modal.App("baaji")


def build_image():
    """The slow part of the Dockerfile (packages and models, about 3 minutes, only when it changes), then the code."""
    slow_part = Path(tempfile.mkdtemp()) / "Dockerfile"
    slow_part.write_text((ROOT / "deploy/Dockerfile").read_text().split("# ---- code ----")[0])
    needs = ["config.yaml", "baaji/__init__.py", "baaji/config.py", "baaji/llm.py", "scripts/download_models.py", "deploy/requirements.txt"]
    image = modal.Image.from_dockerfile(slow_part, context_dir=ROOT, build_args={"TORCH": "cu128" if GPU else "cpu"},
                                        ignore=~modal.FilePatternMatcher(*needs))
    never = modal.FilePatternMatcher.from_file(ROOT / "deploy/Dockerfile.dockerignore")   # above all data/local, her chats on this computer
    for folder in ("baaji", "prompts", "data", "web", "deploy"):
        image = image.add_local_dir(ROOT / folder, f"/srv/baaji/{folder}", copy=True, ignore=lambda path, folder=folder: never(Path(folder) / path))
    return image


image = build_image() if modal.is_local() else None


def threads(count):
    """Modal would otherwise allow only as many threads as the cores we reserve; we reserve few and borrow more while working."""
    return {"OMP_NUM_THREADS": str(count), "MKL_NUM_THREADS": str(count), "BAAJI_THREADS": str(count), "BAAJI_GPU": GPU}


@app.cls(image=image, gpu=GPU or None, cpu=(1, 16), memory=4096 if GPU else 6144, env=threads(4 if GPU else 16),
         max_containers=1, scaledown_window=90 if GPU else 240, timeout=150, startup_timeout=300, **INDIA)
@modal.concurrent(max_inputs=8)
class Engine:
    @modal.enter()
    def start(self):
        from deploy.engine import Engine as Models
        self.models = Models()

    @modal.method()
    def post(self, path: str, body: bytes):
        return self.models.post(path, body)

    @modal.method()
    def transcribe(self, audio: bytes, language: str | None):
        return self.models.transcribe(audio, language)


class RemoteEngine:
    """The engine container, as the web container sees it."""

    def post(self, path, body):
        return Engine().post.remote(path, body)

    def transcribe(self, audio, language):
        return Engine().transcribe.remote(audio, language)


@app.cls(image=image, cpu=(0.25, 8), memory=2048, env=threads(8), secrets=[modal.Secret.from_name("baaji")],
         max_containers=1, scaledown_window=240, timeout=150, startup_timeout=300, enable_memory_snapshot=True, **INDIA)
@modal.concurrent(max_inputs=100)
class Web:
    @modal.enter(snap=True)   # done once, then every start continues from this point
    def build(self):
        from deploy.web import create_web
        self.app = create_web(RemoteEngine())

    @modal.asgi_app(label="baaji")
    def serve(self):
        return self.app
