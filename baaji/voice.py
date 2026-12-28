"""Turns a line from the data files into a chat message in her language."""


class Voice:
    """Every line exists in four languages, so a message can carry three useful versions of itself:
    text (her language), english (for the 'show English' switch) and speak (what is read aloud).
    Urdu and Hinglish are read from the Hindi version: the words are the same, and the local
    Indian voices cannot read Urdu script and mispronounce Roman Hindi."""

    def __init__(self, phrases):
        self.phrases = phrases

    def pick(self, line, language, **values):
        """`line` is a phrase name or a {en, hinglish, hi, ur} dict; so may each value be."""
        line = self.phrases[line] if isinstance(line, str) else line
        chosen = {k: v.get(language, v["en"]) if isinstance(v, dict) else v for k, v in values.items()}
        return line[language].format(**chosen) if chosen else line[language]

    def message(self, line, language, role="baaji", kind="text", meta=None, **values):
        spoken = "en" if language == "en" else "hi"
        return {"role": role, "kind": kind, "text": self.pick(line, language, **values),
                "english": self.pick(line, "en", **values) if language != "en" else None,
                "speak": {"text": self.pick(line, spoken, **values), "language": spoken}, "meta": meta or {}}

    def choices(self, language, *names):
        return [{"id": n, "label": self.phrases["buttons"][n][language]} for n in names]
