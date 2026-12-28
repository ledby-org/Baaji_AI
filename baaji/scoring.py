"""Scores her rehearsal reply on the five parts of data/rubric.yaml (0, 1 or 2 each).

One call scores all five. A grammar forces the answer into the right shape, so it always parses.
"""
import re

from .config import ROOT, load_yaml
from .embeddings import Examples


class Scorer:
    def __init__(self, llm, embedder, shots=6):
        rubric = load_yaml("data/rubric.yaml")["her_reply"]
        self.llm, self.shots, self.parts, self.ready_at = llm, shots, rubric["parts"], rubric["ready_at"]
        guide = "\n".join(f"{name}: {part['question']}\n" + "\n".join(f"  {i} = {level}" for i, level in enumerate(part["levels"]))
                          for name, part in self.parts.items())
        self.system = (ROOT / "prompts/score_reply.txt").read_text(encoding="utf-8").replace("{guide}", guide)
        self.grammar = "root ::= " + ' " " '.join(f'"{name} " [0-2]' for name in self.parts)
        self.examples = Examples(embedder, [(self._answer(digits), exchange(said, reply))
                                            for digits, said, reply in load_yaml("data/reply_examples.yaml")])

    def _answer(self, digits):
        return " ".join(f"{name} {digit}" for name, digit in zip(self.parts, digits))

    def score(self, reply, objection):
        text = exchange(objection, reply)
        shown = "".join(f"{line}\nScores: {answer}\n\n" for answer, line in self.examples.nearest(text, self.shots))
        answer = self.llm.text([{"role": "system", "content": self.system},
                                {"role": "user", "content": f"{shown}{text}\nScores:"}],
                               max_tokens=40, grammar=self.grammar)
        return {name: int(level) for name, level in re.findall(r"(\w+) ([0-2])", answer)}


def exchange(said, reply):
    return f'They said: "{said}"\nShe replied: "{reply}"'
