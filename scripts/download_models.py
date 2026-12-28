"""Downloads the models named in config.yaml into the Hugging Face cache. Files already there are not fetched again.

    python scripts/download_models.py            what the app needs, about 6.5 GB
    python scripts/download_models.py --evals    also the models used only by the tests in evals/
    python scripts/download_models.py --check    downloads nothing; says what is missing (exit code 1 if anything is)
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
CHECK = "--check" in sys.argv
os.environ["HF_HUB_OFFLINE"] = "1" if CHECK else "0"   # baaji.config would switch downloads off

from huggingface_hub import hf_hub_download, snapshot_download  # noqa: E402

from baaji.config import load_config  # noqa: E402
from baaji.llm import HF_CACHE  # noqa: E402

# Only what the app loads. The same weights in other formats would make Whisper 24 GB instead of 3.
NEEDED = ["*.json", "*.txt", "*.model", "*.safetensors"]
OTHER_FORMATS = ["*fp32*", "onnx/*", "openvino/*"]
EVAL_MODELS = ["qwen3-0.6b", "qwen3.5-9b", "qwen3guard-0.6b"]   # weak baseline, local judge, second safety opinion


def wanted(config, evals):
    """[(name, function that finds or downloads it)]"""
    names = [config["models"]["coach"]] + [config["models"]["guard"]] * config["safety"]["guard"] + EVAL_MODELS * evals
    for name in dict.fromkeys(names):
        spec = config["llama_cpp"]["catalog"][name]
        yield f"{name} ({spec['file']})", lambda spec=spec: hf_hub_download(spec["repo"], spec["file"], cache_dir=HF_CACHE)
    for repo in (config["embeddings"]["model"], config["speech"]["asr"]["model"]):
        yield repo, lambda repo=repo: find_weights(snapshot_download(repo, allow_patterns=NEEDED, ignore_patterns=OTHER_FORMATS))


def find_weights(folder):
    """A half-finished download leaves a folder without weights; that does not count as present."""
    if not list(Path(folder).glob("*.safetensors")):
        raise FileNotFoundError(f"no weights in {folder}")


def main():
    options = argparse.ArgumentParser()
    options.add_argument("--evals", action="store_true", help="also the models that only the evaluations use")
    options.add_argument("--check", action="store_true", help="download nothing, list what is missing")
    options = options.parse_args()
    missing = 0
    for name, get in wanted(load_config(), options.evals):
        if not options.check:
            print(f"Getting {name}", flush=True)
            get()
            continue
        try:
            get()
            print(f"  ok       {name}")
        except FileNotFoundError:   # LocalEntryNotFoundError is one too
            missing += 1
            print(f"  MISSING  {name}   (make models)")
    sys.exit(bool(missing))


if __name__ == "__main__":
    main()
