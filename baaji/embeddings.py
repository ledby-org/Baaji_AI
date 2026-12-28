"""Multilingual sentence vectors (e5-small, about 120 MB, runs on the CPU) and nearest-example lookup."""
from functools import lru_cache

import numpy as np


class Embedder:
    def __init__(self, config):
        self.config, self.model = config["embeddings"], None

    def encode(self, texts):
        if self.model is None:
            from sentence_transformers import SentenceTransformer
            self.model = SentenceTransformer(self.config["model"], device=self.config["device"])
        return self.model.encode([f"query: {t}" for t in texts], normalize_embeddings=True, show_progress_bar=False)

    @lru_cache(maxsize=512)
    def one(self, text) -> np.ndarray:
        """Several parts look at the same message, so its vector is kept."""
        return self.encode([text])[0]


class Examples:
    """Labelled lines. The ones closest to a message are shown to the model as worked examples."""

    def __init__(self, embedder, pairs):
        self.embedder, self.pairs = embedder, list(pairs)   # [(label, text)]
        self.vectors = embedder.encode([text for _, text in self.pairs])

    def nearest(self, text, count, per_label=None):
        """[(label, text)], closest one last. The message itself is never its own example."""
        picked, used = [], {}
        for i in np.argsort(-(self.vectors @ self.embedder.one(text))):
            label, line = self.pairs[i]
            if line != text and used.get(label, 0) < (per_label or count):
                picked.append((label, line))
                used[label] = used.get(label, 0) + 1
            if len(picked) == count:
                break
        return picked[::-1]
