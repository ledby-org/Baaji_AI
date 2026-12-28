"""The Playbook on disk: topics to rehearse, and the entries that go with each topic."""
from .config import load_yaml

KIND_ORDER = {"story": 0, "theme": 1, "technique": 2}


class Playbook:
    def __init__(self, config, embedder):
        self.embedder = embedder
        self.entries = [e for e in load_yaml(config["playbook"]["path"]) if e["kind"] in config["playbook"]["include_kinds"]]
        covered = {e["topic"] for e in self.entries}   # a topic with no entry left is not offered at all
        self.topics = {key: t for key, t in load_yaml("data/topics.yaml").items() if key in covered}
        self.vectors = dict(zip((e["id"] for e in self.entries), embedder.encode([e["situation"] for e in self.entries])))

    def entries_for(self, topic, message):
        """Real stories first, then interview themes, then methods; the closest first within each kind."""
        vector = self.embedder.one(message)
        found = [e for e in self.entries if e["topic"] == topic]
        return sorted(found, key=lambda e: (KIND_ORDER[e["kind"]], -float(self.vectors[e["id"]] @ vector)))

    def get(self, entry_id):
        return next(e for e in self.entries if e["id"] == entry_id)
