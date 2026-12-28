"""The Index: read-only numbers about where women get stuck. It never writes anything.

Any group smaller than k is hidden, so no single woman can be recognised.
"""
import json

from .config import ROOT


def load_index(config):
    settings = config["index"]
    data = json.loads((ROOT / settings["sources"]).read_text(encoding="utf-8"))
    return {"k_anonymity": settings["k_anonymity"], **data,
            "sections": [hide_small_groups(s, settings["k_anonymity"]) for s in data["sections"]]}


def hide_small_groups(section, k):
    rows = [row for row in section["rows"] if row.get("n", k) >= k]
    return {**section, "rows": rows, "hidden": section.get("hidden", 0) + len(section["rows"]) - len(rows)}
