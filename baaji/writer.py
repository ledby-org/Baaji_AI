"""Optional: lets the model write Baaji's first words to her (coach.free_text: true).

Only the opening, which answers what she just said. The story after it is always the Playbook's own text: when the
model retold stories, it got them wrong or said there was none. An opening that fails the gate is replaced by the written one.
`plain` and `grounded` are the two baselines of the evaluation; the app does not use them.
"""
import re

from . import language as lang
from .config import ROOT

NAMES = {"en": "English", "hinglish": "Hinglish (Hindi written in Roman letters)", "hi": "Hindi in Devanagari", "ur": "Urdu in Urdu script"}


class Writer:
    def __init__(self, config, llm):
        self.config, self.llm = config["coach"], llm
        self.plain_prompt = (ROOT / "prompts/plain.txt").read_text(encoding="utf-8")
        self.opening_prompt = (ROOT / "prompts/opening.txt").read_text(encoding="utf-8")
        self.grounded_prompt = (ROOT / "prompts/grounded.txt").read_text(encoding="utf-8")

    def _write(self, system, message):
        return self.llm.text([{"role": "system", "content": system}, {"role": "user", "content": message}],
                             max_tokens=self.config["max_tokens"], temperature=self.config["temperature"])

    def plain(self, message):
        """The bare model: a short persona prompt, no Playbook. Used as the baseline in the evaluation."""
        return self._write(self.plain_prompt, message)

    def grounded(self, message, language, entry):
        """The same model, given the matching Playbook entry."""
        return self._write(self.grounded_prompt.format(language=NAMES[language], kind=entry["kind"],
                                                       story=entry["tell"][language], line=entry["say"][language]), message)

    def opening(self, message, language, trace):
        if not message or language not in self.config["free_text_languages"]:
            return None
        text = self._write(self.opening_prompt.format(language=NAMES[language]), message)
        problem = gate(text, message, language)
        trace["writer"] = {"draft": text, "rejected": problem}
        return None if problem else text


def gate(text, message, language):
    """Why an opening must not be shown, or None if it is fine."""
    words = re.findall(r"\w+", text.lower())
    if not 5 <= len(words) <= 60:
        return "too short or too long"
    if lang.detect(text, "en") != language:
        return "wrong language"
    if set(re.findall(r"\d+", text)) - set(re.findall(r"\d+", message)):
        return "contains a number she did not mention"
    if "?" in text or "؟" in text:
        return "asks a question"
    if STORY.search(text):
        return "talks about stories or cases"
    if MASCULINE.search(text):
        return "uses a man's verb forms"
    return None


STORY = re.compile(r"\b(stor(y|ies)|playbook|kahani\w*)\b|कहानी|कहानियाँ|کہانی", re.I)
MASCULINE = re.compile(   # Baaji about herself ("samajh gaya hoon"), or to her ("aap soch rahe hain")
    r"\b\w*(ta|ga|raha|gaya) (hoon|hun|hu)\b|(ता|रहा|गया) हू[ँं]|(تا|رہا|گیا) ہوں"
    r"|\baap [^.,!]{0,40}\b(rahe|gaye|\w+te) (hain|honge|hoge)\b|आप [^।,.!]{0,40}(रहे|गए|ते) (हैं|होंगे)"
    r"|آپ (?!ک[ےیا] |کو |سے |نے )[^۔،.!]{0,40}(رہے|گئے|تے) (ہیں|ہوں گے)", re.I)
