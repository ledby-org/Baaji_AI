"""The harness that makes a small model dependable: do not ask it to write, ask it to choose.

It sees the options and the labelled examples closest to this message, and answers with one letter.
We read the probability of every letter, so the caller can set its own threshold.
"""
import math

from .embeddings import Examples


class Chooser:
    def __init__(self, llm, embedder, prompt, options, examples, shots=8, per_label=2):
        """options: {label: description}; examples: [(label, text)]."""
        self.llm, self.shots, self.per_label = llm, shots, per_label
        self.examples = Examples(embedder, examples)
        self.letters = {label: chr(ord("A") + i) for i, label in enumerate(options)}
        self.system = prompt.strip() + "\n\n" + "\n".join(f"{self.letters[k]}. {v}" for k, v in options.items())

    def choose(self, text):
        """{label: probability}, summing to 1."""
        shown = "".join(f"Message: {line}\nLetter: {self.letters[label]}\n\n"
                        for label, line in self.examples.nearest(text, self.shots, self.per_label))
        found = answer_odds(self.llm, self.system, f"{shown}Message: {text}\nLetter:", self.letters.values())
        return {label: found[letter] for label, letter in self.letters.items()}


def answer_odds(llm, system, question, answers):
    """{answer: probability} for one-token answers such as A, B or Yes, No."""
    choice = llm.chat([{"role": "system", "content": system}, {"role": "user", "content": question}],
                      max_tokens=1, logprobs=True, top_logprobs=20)
    found = dict.fromkeys(answers, 0.0)
    for token in choice["logprobs"]["content"][0]["top_logprobs"]:
        answer = token["token"].strip()
        if answer in found:
            found[answer] += math.exp(token["logprob"])
    total = sum(found.values()) or 1.0
    return {answer: p / total for answer, p in found.items()}
