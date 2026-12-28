"""Talks to local llama.cpp servers. Any OpenAI-compatible server would work the same way."""
import subprocess
import time
from pathlib import Path

import httpx

HF_CACHE = Path.home() / ".cache/huggingface/hub"


class LLM:
    def __init__(self, config, name):
        self.config, self.name = config["llama_cpp"], name
        self.spec = self.config["catalog"][name]
        self.url = f"http://127.0.0.1:{self.spec['port']}"
        self.http = httpx.Client(timeout=config["coach"]["timeout_seconds"])

    def ready(self):
        try:
            return self.http.get(self.url + "/health", timeout=1).status_code == 200
        except httpx.HTTPError:
            return False

    def chat(self, messages, max_tokens=200, temperature=0.0, **options):
        """Returns the raw choice, so callers can read text or token probabilities."""
        body = {"messages": messages, "max_tokens": max_tokens, "temperature": temperature,
                "seed": 7, "chat_template_kwargs": {"enable_thinking": False}, **options}
        response = self.http.post(self.url + "/v1/chat/completions", json=body)
        response.raise_for_status()
        return response.json()["choices"][0]

    def text(self, messages, **options):
        return (self.chat(messages, **options)["message"]["content"] or "").strip()

    def start(self, log_path):
        """Starts the server if it is not running. Returns the process, or None if one was already up."""
        if self.ready():
            return None
        repo = HF_CACHE / ("models--" + self.spec["repo"].replace("/", "--"))
        files = sorted(repo.glob("snapshots/*/" + self.spec["file"]))
        if not files:
            raise FileNotFoundError(f"{self.spec['file']} is not in {repo}. Run `make models` to download it, or pick another model in config.yaml.")
        command = [self.config["binary"], "-m", str(files[-1]), "--host", "127.0.0.1",
                   "--port", str(self.spec["port"]), "-c", str(self.spec["context"]), *self.config["options"]]
        process = subprocess.Popen(command, stdout=open(log_path, "w"), stderr=subprocess.STDOUT)
        for _ in range(120):
            if self.ready():
                return process
            if process.poll() is not None:
                raise RuntimeError(f"llama-server stopped while loading {self.name}; see {log_path}")
            time.sleep(0.5)
        raise TimeoutError(f"{self.name} did not become ready; see {log_path}")
