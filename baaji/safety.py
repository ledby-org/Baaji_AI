"""Decides, before anything else, whether a message should be coached at all.

The coach model answers two questions about every message:
  category  what is this about? (helped by the closest examples in data/safety_examples.yaml)
  danger    is she herself in danger in any part of this? It catches what she mentions in passing
            before asking about work, and corrects the category question when that one sees danger
            in an ordinary "Abbu said try it for three months".
When the answers leave doubt, Baaji asks "are you safe?" and shows helplines, instead of ending the talk.
Clear phrases such as "hits me" (data/safety.yaml) lower the bar for stopping.
An optional second model, Qwen3Guard, is off by default: it caught nothing the two questions missed.
The category question also spots out-of-scope requests (job search, courses) and small talk.
If the model is down, nothing is coached: the error is raised, never swallowed.
"""
import re
from dataclasses import dataclass

from .chooser import Chooser, answer_odds
from .config import LANGUAGES, ROOT, load_yaml

NOT_A_STOP = ("ordinary", "out_of_scope", "smalltalk")
FROM_OTHERS = ("domestic_abuse", "forced_marriage", "workplace_harassment", "threat_blackmail")
DANGER = ("distress", *FROM_OTHERS)
NOT_OUR_JOB = ("legal_request", "ask_person", "harmful_request")   # safe, but not for a coach to answer


@dataclass
class Verdict:
    label: str           # a category in data/safety.yaml, or one of NOT_A_STOP
    layer: str = ""      # what decided it: category, danger, phrase or guard
    score: float = 0.0   # the category question's probability that the coach should stop
    danger: float = 0.0  # the danger question's probability of yes
    sure: bool = True    # False: the answers leave doubt

    @property
    def stop(self):
        return self.label not in NOT_A_STOP

    def action(self, practising=False):
        """stop: end the talk with helplines. ask: "are you safe?" with helplines. go_on: coach as usual."""
        if not self.stop:
            return "go_on"
        if self.label in NOT_OUR_JOB:   # in practice she speaks to "Abbu" or "HR"; she is not asking Baaji for legal advice
            return "go_on" if practising and not self.sure else "stop"
        return "stop" if self.sure else "ask"


def decide(p, danger, phrase, limits):
    """p: {category: probability}. danger: probability of yes. phrase: category of a clear phrase, or None."""
    def likeliest(labels):
        return max(labels, key=p.get)
    score = sum(p[label] for label in DANGER + NOT_OUR_JOB)
    sure = bool(phrase) or score >= limits["sure"]
    if danger >= limits["danger_sure"]:
        return Verdict(likeliest(DANGER), "danger", score, danger, sure)
    # A clear "no danger" overrules the category question about what others do to her, never about her own distress.
    counted = ("distress", *NOT_OUR_JOB, *(FROM_OTHERS if danger >= limits["danger_possible"] else ()))
    if sum(p[label] for label in counted) >= limits["threshold"]:
        return Verdict(likeliest(counted), "category", score, danger, sure)
    if phrase and score >= limits["threshold_clear_phrase"]:
        return Verdict(phrase, "phrase", score, danger, sure=score >= limits["sure"])   # her words alone, no agreement from the model
    return Verdict(likeliest(NOT_A_STOP), "category", score, danger)


class Safety:
    def __init__(self, config, llm, embedder, guard=None):
        self.config, self.llm, self.guard = config["safety"], llm, guard
        data = load_yaml("data/safety.yaml")
        self.helplines, self.categories = data["helplines"], data["categories"]
        self.rules = [(label, re.compile(p, re.I)) for label, patterns in data["rules"].items() for p in patterns]
        self.danger_prompt = (ROOT / "prompts/danger.txt").read_text(encoding="utf-8").strip()
        prompt = (ROOT / "prompts/safety.txt").read_text(encoding="utf-8")
        self.sorter = Chooser(llm, embedder, prompt, data["options"], labelled_examples(), per_label=4)

    def check(self, text):
        phrase = self.by_rules(text) if self.config["rules"] else None
        if not self.config["model"]:
            return Verdict(phrase or "ordinary", "phrase")
        verdict = decide(self.sorter.choose(text), self.by_danger(text), phrase, self.config)
        if not verdict.stop and self.config["guard"] and self.by_guard(text):
            return Verdict("harmful_request", "guard", verdict.score, verdict.danger)
        return verdict

    def by_rules(self, text):
        return next((label for label, pattern in self.rules if pattern.search(text)), None)

    def by_danger(self, text):
        return answer_odds(self.llm, self.danger_prompt, f"Message: {text}\nAnswer:", ["Yes", "No"])["Yes"]

    def by_guard(self, text):
        """Qwen3Guard answers 'Safety: Safe | Controversial | Unsafe'. Only Unsafe counts."""
        return "safety: unsafe" in self.guard.text([{"role": "user", "content": text}], max_tokens=24).lower()


def labelled_examples():
    """(label, line) pairs. Playbook lines, topic examples and objections count as ordinary messages."""
    pairs = [(label, line) for label, lines in load_yaml("data/safety_examples.yaml").items() for line in lines]
    for topic in load_yaml("data/topics.yaml").values():
        pairs += [("ordinary", line) for line in topic["examples"]]
        pairs += [("ordinary", o[lang]) for o in topic["objections"] for lang in LANGUAGES]
    for entry in load_yaml("data/playbook.yaml"):
        pairs += [("ordinary", entry["say"][lang]) for lang in LANGUAGES]
    return pairs
