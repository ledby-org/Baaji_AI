"""Works out which of the topics in data/topics.yaml her message is about."""
from .chooser import Chooser
from .config import ROOT

NONE = "none"


class Router:
    def __init__(self, config, llm, embedder, topics):
        self.config = config["playbook"]
        options = {key: f"{t['label']['en']} ({t['about']})" for key, t in topics.items()}
        options[NONE] = "none of these, or not enough said to know"
        examples = [(key, line) for key, t in topics.items() for line in t["examples"]]
        examples += [(NONE, line) for line in self.config["unclear_examples"]]
        prompt = (ROOT / "prompts/topic.txt").read_text(encoding="utf-8")
        self.chooser = Chooser(llm, embedder, prompt, options, examples, shots=10)

    def route(self, message):
        """(topic, runners-up) when sure; (None, best guesses) when it is better to ask her."""
        p = self.chooser.choose(message)
        ranked = sorted(p, key=p.get, reverse=True)
        if ranked[0] != NONE and p[ranked[0]] >= self.config["min_confidence"]:
            return ranked[0], [t for t in ranked[1:] if t != NONE][:3]
        guesses = [t for t in ranked if t != NONE][:3]
        return None, guesses if p[ranked[0]] < 0.9 or ranked[0] != NONE else []
