"""Rebuilds data/index_sources.json from LedBy's own files. Run by staff, never by the app.

    python scripts/build_index.py /path/to/pragati_ai_baaji_docs

Only counts leave this script: no names, contacts, quotes or single rows.
"""
import collections
import json
import re
import sys
from pathlib import Path

import openpyxl
import yaml

ROOT = Path(__file__).resolve().parent.parent
STATE, CHALLENGES, DISCRIMINATION = 8, 45, 64   # column positions in the interview sheet
SMALLEST_GROUP = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))["index"]["k_anonymity"]


def sheet(path):
    rows = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0].iter_rows(values_only=True)
    header, *body = rows
    return [str(h or "") for h in header], [r for r in body if any(r)]


def rows_of(counter):
    return [{"label": label, "n": n} for label, n in counter.most_common()]


def state_name(raw):
    """Undoes the two ways the form was filled in wrongly: 'City,State,India' and one misspelling."""
    name = re.sub(r"\s+", " ", str(raw)).strip().title().replace("Maharastra", "Maharashtra").replace(" And ", " and ")
    parts = name.split(",")
    return parts[1].strip() if len(parts) == 3 else name


def without_small_groups(section):
    """Groups too small to stay anonymous never reach the file; only how many were left out."""
    kept = [r for r in section["rows"] if r["n"] >= SMALLEST_GROUP]
    return {**section, "rows": kept, "hidden": len(section["rows"]) - len(kept)}


def interviews(docs):
    _, rows = sheet(docs / "Deliverables-Grid view.xlsx")
    picked = [str(r[CHALLENGES]) for r in rows if r[CHALLENGES]]
    names = {"Financial issues": "Financial", "Lack of mentorship": "mentorship", "Lack of network": "network",
             "Family or home responsibilities": "Family|Responsib", "Lack of information": "information",
             "Lack of opportunities": "opportunities", "Lack of experience": "experience",
             "Lack of confidence": "confidence", "Health issues": "Health"}
    challenges = collections.Counter({label: sum(bool(re.search(p, c)) for c in picked) for label, p in names.items()})
    states = collections.Counter(state_name(r[STATE]) for r in rows if r[STATE])
    answers = [str(r[DISCRIMINATION]).strip().lower() for r in rows if r[DISCRIMINATION]]
    return len(rows), len(picked), challenges, states, sum(a.startswith("yes") for a in answers), len(answers)


def low_confidence(path):
    """Share of graduates who rated themselves 3 or less out of 5, per skill."""
    header, rows = sheet(path)
    skills = {"onflict": "Handling conflict", "nterview readiness": "Interviews",
              "convince family": "Convincing family", "search and apply": "Searching and applying"}
    out = []
    for column, title in enumerate(header):
        skill = re.search(r"\[(.*?)\]", title)
        name = next((v for k, v in skills.items() if skill and k in title), None)
        scores = [int(m.group(1)) for r in rows if column < len(r) and (m := re.match(r"\s*(\d)", str(r[column] or "")))]
        if name and scores:
            low = sum(s <= 3 for s in scores)
            out.append({"label": name, "n": low, "of": len(scores), "percent": round(100 * low / len(scores))})
    return out


def main(docs):
    total, picked, challenges, states, yes, answered = interviews(docs)
    themes = yaml.safe_load((ROOT / "data/theme_coding.yaml").read_text(encoding="utf-8"))
    graduates = low_confidence(next(docs.glob("EOPR/*2026 (Responses).xlsx")))
    sections = [
        {"id": "challenges", "title": "What holds women back", "unit": "women",
         "note": f"{picked:,} women chose their challenges in LedBy interviews; each could choose several.", "rows": rows_of(challenges)},
        {"id": "themes", "title": "Conversations that go wrong", "unit": "women",
         "note": "Counted by reading open answers. Minimum counts: many women were never asked about these.",
         "rows": sorted(({"label": t["label"], "n": len(t["rows"])} for t in themes.values()), key=lambda r: -r["n"])},
        {"id": "graduates", "title": "Still unsure after the programme", "unit": "%",
         "note": "Share of 2026 graduates who rated themselves 3 or less out of 5.", "rows": graduates},
        {"id": "states", "title": "Where these women live", "unit": "women",
         "note": "Women interviewed, by home state as written in the form.", "rows": rows_of(states)},
    ]
    headline = [
        {"label": "LedBy interview records", "value": f"{total:,}", "note": "some women appear more than once"},
        {"label": "said they faced discrimination", "value": f"{100 * yes / answered:.0f}%", "note": f"{yes} of {answered:,} who answered"},
        {"label": "callbacks for a Muslim name, against 20.8% for a Hindu name", "value": "10.3%",
         "note": "LedBy Hiring Bias study, 2022"},
    ]
    target = ROOT / "data/index_sources.json"
    target.write_text(json.dumps({"headline": headline, "sections": [without_small_groups(s) for s in sections]}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Wrote {target.name}:", {s["id"]: len(s["rows"]) for s in sections})


if __name__ == "__main__":
    main(Path(sys.argv[1]))
