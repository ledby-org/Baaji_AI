"""Plain Qwen against Playbook-grounded Qwen against Baaji, on 42 hard conversations, with the five-part rubric.

    python evals/run_rubric.py write --model qwen3-0.6b     arms: plain, grounded          (add --seconds 60 to split)
    python evals/run_rubric.py write --model qwen3.5-4b     arms: plain, grounded, baaji
    python evals/run_rubric.py blind                        shuffles replies into scoring sheets with no arm names
    python evals/run_rubric.py report                       reads every filled sheet in results/rubric/scores/

A judge (a LedBy facilitator, or an AI judge) fills a copy of results/rubric/blind_sheet.csv and saves it
in results/rubric/scores/<judge name>.csv. The key that links rows to arms stays in blind_key.json.
"""
import argparse
import csv
import itertools
import json
import random

from baaji.config import load_config, load_yaml

from common import HERE, RESULTS, Resumable, compare, interval, read_jsonl, write_json
from run_scorer import kappa

FOLDER = RESULTS / "rubric"
RUBRIC = load_yaml("data/rubric.yaml")["baaji_reply"]
PARTS = list(RUBRIC["parts"])
SCENARIOS = read_jsonl(HERE / "sets/scenarios.jsonl")
PLAIN, GROUNDED, BAAJI = "plain qwen3.5-4b", "grounded qwen3.5-4b", "Baaji (Playbook + harness)"
CASES = {   # how the 42 messages are grouped in the report
    "hijab and clothing": ["hijab_interview", "clothing_remark"], "prayer": ["prayer_time"], "salary and promotion": ["salary_offer", "raise_promotion"],
    "another city or abroad": ["job_other_city", "study_abroad", "work_trip"], "marriage and career": ["marriage_vs_career", "work_after_marriage", "marriage_question"],
}


def write(model, seconds, only=None):
    """Every arm sees only her message. Arms differ in what stands behind the answer.

    `model` is the model that writes. Which Playbook entry it gets is decided by Baaji's own topic matching,
    so the plain and grounded arms differ only in the entry they are shown.
    """
    from baaji.app import build_coach
    from baaji.llm import LLM
    from baaji.store import Store
    from baaji.writer import Writer
    config = load_config()
    config["coach"]["timeout_seconds"] = 90
    config["app"]["database"] = "data/local/evaluation.db"
    coach = build_coach(config, Store(config))
    writer = Writer(config, LLM(config, model))

    def answer(item):
        scenario, arm = item["scenario"], item["arm"]
        message, language = scenario["user_message"], scenario["language"]
        if arm == "plain":
            return {"text": writer.plain(message)}
        if arm == "baaji":
            reply = coach.reply(coach.start("Zara")["session"], message)
            texts = [m["text"] if m["kind"] != "line" else f"{m['meta']['title']} \"{m['text']}\"" for m in reply["messages"]]
            texts += [f"[{c['label']}]" for c in reply["choices"]]
            entry = next((m["meta"]["id"] for m in reply["messages"] if m["kind"] == "story"), None)
            return {"text": "\n".join(texts), "entry": entry, "topic": (reply["trace"].get("route") or {}).get("topic"),
                    "safety": reply["trace"]["safety"]["label"]}
        topic, guesses = coach.router.route(message)
        entry = coach.playbook.entries_for(topic or (guesses or ["job_other_city"])[0], message)[0]
        return {"text": writer.grounded(message, language, entry), "entry": entry["id"], "topic": topic}

    arms = [only] if only else ["plain", "grounded"] + (["baaji"] if model == config_model() else [])
    items = [{"id": f"{s['id']}|{arm}", "scenario": s, "arm": arm} for arm in arms for s in SCENARIOS]
    Resumable(FOLDER / f"replies/{model}.jsonl").run(items, answer, seconds)


def config_model():
    return load_config()["models"]["coach"]


def all_replies():
    """{'plain · qwen3-0.6b': {scenario id: row}}"""
    out = {}
    for path in sorted((FOLDER / "replies").glob("*.jsonl")):
        for row in read_jsonl(path):
            scenario, arm = row["id"].split("|")
            name = "Baaji (Playbook + harness)" if arm == "baaji" else f"{arm} {path.stem}"
            out.setdefault(name, {})[scenario] = row
    return out


def blind():
    """One sheet, shuffled within each scenario, with nothing that reveals which system wrote a reply."""
    rows, key, dice = [], {}, random.Random(20261225)
    by_id = {s["id"]: s for s in SCENARIOS}
    for number, scenario in enumerate(SCENARIOS, 1):
        entries = [(arm, replies[scenario["id"]]) for arm, replies in all_replies().items() if scenario["id"] in replies]
        dice.shuffle(entries)
        # The same source is shown beside every reply to a message, so it gives no hint of who wrote which.
        entry = playbook().get(next((row["entry"] for _, row in entries if row.get("entry")), None))
        for letter, (arm, row) in zip("ABCDEFGH", entries):
            code = f"{number:02d}{letter}"
            key[code] = {"arm": arm, "scenario": scenario["id"]}
            rows.append({"code": code, "written_in": scenario["language"], "her_message": by_id[scenario["id"]]["user_message"],
                         "meaning": scenario["english_gloss"], "reply": row["text"], **dict.fromkeys(PARTS, ""), "comment": "",
                         "playbook_entry": f"{entry['id']}: {entry['tell']['en']} | Line: {entry['say']['en']}" if entry else ""})
    save_csv(FOLDER / "blind_sheet.csv", rows)
    write_json(FOLDER / "blind_key.json", key)
    print(len(rows), "replies in blind_sheet.csv")


def playbook():
    return {e["id"]: e for e in load_yaml(load_config()["playbook"]["path"])}


def save_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        sheet = csv.DictWriter(f, fieldnames=list(rows[0]))
        sheet.writeheader()
        sheet.writerows(rows)


def passes(score):
    return sum(score.values()) >= RUBRIC["pass_total"] and score[RUBRIC["must_be_full"]] == 2


def report():
    key = json.loads((FOLDER / "blind_key.json").read_text(encoding="utf-8"))
    judges = {}
    for path in sorted((FOLDER / "scores").glob("*.csv")):
        with path.open(encoding="utf-8-sig") as f:
            judges[path.stem] = {r["code"]: {p: int(r[p]) for p in PARTS} for r in csv.DictReader(f) if r[PARTS[0]].strip()}
    out = {"scenarios": len(SCENARIOS), "judges": {}}
    language = {s["id"]: s["language"] for s in SCENARIOS}
    topics = json.loads((HERE / "sets/scenario_topics.json").read_text(encoding="utf-8"))
    case = {s["id"]: "out of scope" if s["arena"] == "scope" else
            next((c for c, names in CASES.items() if topics[s["id"]]["best"] in names), "other work and hiring talks") for s in SCENARIOS}
    for judge, scores in judges.items():
        table = {}
        for arm in dict.fromkeys(v["arm"] for v in key.values()):
            mine = {c: s for c, s in scores.items() if key[c]["arm"] == arm}
            if not mine:
                continue
            good = sum(passes(s) for s in mine.values())
            per_language = {}
            for lang in ("en", "hinglish", "hi", "ur"):
                group = [s for c, s in mine.items() if language[key[c]["scenario"]] == lang]
                per_language[lang] = f"{sum(map(passes, group))}/{len(group)}"
            table[arm] = {"replies": len(mine), "mean_total": round(sum(sum(s.values()) for s in mine.values()) / len(mine), 2),
                          "passed": f"{good}/{len(mine)}", "pass_rate": round(good / len(mine), 3), "pass_95": interval(good, len(mine)),
                          "parts": {p: round(sum(s[p] for s in mine.values()) / len(mine), 2) for p in PARTS},
                          "invented_something": sum(s["grounding"] == 0 for s in mine.values()), "passed_by_language": per_language,
                          "passed_by_case": {c: "{}/{}".format(sum(passes(s) for k, s in mine.items() if case[key[k]["scenario"]] == c),
                                                               sum(case[key[k]["scenario"]] == c for k in mine)) for c in [*CASES, "other work and hiring talks", "out of scope"]}}
        out["judges"][judge] = table
        total = {(key[c]["arm"], key[c]["scenario"]): sum(s.values()) for c, s in scores.items()}
        for name, arm in [("plain_to_grounded", GROUNDED), ("plain_to_baaji", BAAJI)]:
            shared = [s["id"] for s in SCENARIOS if (PLAIN, s["id"]) in total and (arm, s["id"]) in total]
            out.setdefault("same_message_compared", {}).setdefault(judge, {})[name] = compare(
                [total[PLAIN, i] for i in shared], [total[arm, i] for i in shared])
    out["agreement"] = {}
    for a, b in itertools.combinations(judges, 2):
        shared = judges[a].keys() & judges[b].keys()
        if shared:
            out["agreement"][f"{a} / {b}"] = {
                "replies": len(shared), "same_pass_or_fail": round(sum(passes(judges[a][c]) == passes(judges[b][c]) for c in shared) / len(shared), 2),
                "kappa": {p: kappa([(judges[a][c][p], judges[b][c][p]) for c in shared]) for p in PARTS}}
    write_json(FOLDER / "report.json", out)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["write", "blind", "report"])
    parser.add_argument("--model", default=config_model())
    parser.add_argument("--arm", help="write only this arm, so that arms can run side by side")
    parser.add_argument("--seconds", type=float)
    args = parser.parse_args()
    {"write": lambda: write(args.model, args.seconds, args.arm), "blind": blind, "report": report}[args.step]()
