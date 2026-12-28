"""python -m baaji : starts the local models it needs, then the web app. Ctrl+C stops everything it started.
python -m baaji --share : the same, plus a public https address that anyone with the link can open."""
import argparse
import os
import signal
import subprocess
import sys

import uvicorn

from .app import create_app
from .config import ROOT, load_config
from .llm import LLM
from .share import open_tunnel


def main():
    options = argparse.ArgumentParser(prog="baaji")
    options.add_argument("--share", action="store_true", help="open a public https address through Cloudflare")
    config, started = load_config(), []
    config["app"]["shared"] = options.parse_args().share
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))   # so that `kill` also reaches the clean-up below
    logs = ROOT / "data/local"
    logs.mkdir(parents=True, exist_ok=True)
    try:
        for name in [config["models"]["coach"]] + [config["models"]["guard"]] * config["safety"]["guard"]:
            print(f"Loading {name} ...")
            started.append(LLM(config, name).start(logs / f"{name}.log"))
        host, port = config["app"]["host"], config["app"]["port"]
        app = create_app(config)
        print(f"\n  Chat    http://{host}:{port}\n  Index   http://{host}:{port}/index\n")
        if config["app"]["shared"]:
            started.append(subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())]))   # an idle Mac would sleep
            tunnel, address = open_tunnel(port, logs / "tunnel.log")
            started.append(tunnel)
            print(f"  Public  {address}\n\n  Anyone with this address can use Baaji until you press Ctrl+C.\n", flush=True)
        uvicorn.run(app, host=host, port=port, log_level="warning")
    finally:
        for process in filter(None, started):
            process.terminate()


if __name__ == "__main__":
    main()
