"""The tests use tiny fakes instead of models, so they run in about a second."""
import copy
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from baaji.coach import Coach  # noqa: E402
from baaji.config import load_config, load_yaml  # noqa: E402
from baaji.playbook import Playbook  # noqa: E402
from baaji.safety import Safety  # noqa: E402
from baaji.store import Store  # noqa: E402


class FakeEmbedder:
    def encode(self, texts):
        return np.eye(1, 8).repeat(len(texts), axis=0)

    def one(self, text):
        return np.eye(1, 8)[0]


class FakeRouter:
    def route(self, message):
        return ("hijab_interview", ["clothing_remark", "religion_questions"]) if "hijab" in message.lower() else (None, ["job_other_city", "salary_offer"])


class FakeScorer:
    def __init__(self):
        rubric = load_yaml("data/rubric.yaml")["her_reply"]
        self.parts, self.ready_at = rubric["parts"], rubric["ready_at"]

    def score(self, reply, objection):
        level = 2 if len(reply) > 40 else 0
        return {"worry": level, "proof": level, "ask": 2, "options": level, "calm": 2}


@pytest.fixture
def config(tmp_path):
    settings = copy.deepcopy(load_config())
    settings["app"]["database"] = str(tmp_path / "test.db")
    settings["safety"]["model"] = False   # clear phrases only
    return settings


@pytest.fixture
def coach(config):
    embedder = FakeEmbedder()
    return Coach(config, Store(config), Safety(config, None, embedder), Playbook(config, embedder), FakeRouter(), FakeScorer())
