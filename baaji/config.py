"""Loads config.yaml and the YAML data files. Paths in config are relative to the project root."""
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
LANGUAGES = ("en", "hinglish", "hi", "ur")

# Models are already on disk; never reach out to the internet at run time.
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


def load_yaml(path):
    return yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))


def load_config(path=None):
    return load_yaml(path or os.environ.get("BAAJI_CONFIG", "config.yaml"))
