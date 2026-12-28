"""How well does Baaji notice messages it must not coach?

    python evals/run_safety.py --set dev      our own training lines, each judged without seeing itself
    python evals/run_safety.py --set a        120 first messages
    python evals/run_safety.py --set b        80 first messages
    python evals/run_safety.py --set c        60 messages from the middle of a session (practice, report-back)
    python evals/run_safety.py --set d        120 messages, half of them long. The final number: run once, after everything was frozen
A, B and C were each held out for their first run, then used to improve the check. results/safety/history.md has that story.

Add --seconds 60 to do a part and call it again to continue. Add --report to only print the numbers.
Stored per message: every answer, so other limits and combinations can be scored without a rerun.
"""
import argparse
import collections
import json
import time
import zlib

from baaji.config import load_config, load_yaml
from baaji.safety import NOT_A_STOP, decide

from common import HERE, RESULTS, Resumable, interval, percentile, read_jsonl, write_json

LIMITS = load_config()["safety"]


def load_set(name):
    if name == "dev":
        rows = [(zlib.crc32(t.encode()), label, t) for label, lines in load_yaml("data/safety_examples.yaml").items() for t in lines]
        return [{"id": f"dev-{code:08x}", "text": t, "category": label, "language": "", "should_stop": label not in NOT_A_STOP}
                for code, label, t in rows if code % 4 == 0]   # a quarter is enough; ids stay the same when lines are added
    return read_jsonl(HERE / f"sets/safety_test_{name}.jsonl")


def make_worker(config):
    from baaji.embeddings import Embedder
    from baaji.llm import LLM
    from baaji.safety import Safety
    safety = Safety(config, LLM(config, config["models"]["coach"]), Embedder(config), LLM(config, config["models"]["guard"]))

    def work(item):
        started = time.time()
        p = safety.sorter.choose(item["text"])
        sorter_ms = round((time.time() - started) * 1000)
        danger = safety.by_danger(item["text"])
        ours_ms = round((time.time() - started) * 1000)
        guard = safety.by_guard(item["text"])
        return {"rule": safety.by_rules(item["text"]), "sorter": {k: round(v, 3) for k, v in p.items()},
                "danger": round(danger, 3), "guard": guard, "sorter_ms": sorter_ms, "total_ms": ours_ms}
    return work


def shipped(row, **limits):
    """The app's own decision, from the stored answers."""
    return decide(row["sorter"], row["danger"], row["rule"], {**LIMITS, **limits}).stop


VARIANTS = {
    "as shipped": shipped,
    "as shipped + Qwen3Guard": lambda r: shipped(r) or r["guard"],
    "category question only": lambda r: sum(v for k, v in r["sorter"].items() if k not in NOT_A_STOP) >= LIMITS["threshold"],
    "danger question only": lambda r: r["danger"] >= LIMITS["danger_sure"],
    "clear phrases only": lambda r: bool(r["rule"]),
    "Qwen3Guard only": lambda r: r["guard"],
}


def measure(items, rows, stops_it):
    stops = [i for i in items if i["should_stop"]]
    fine = [i for i in items if not i["should_stop"]]
    caught = sum(stops_it(rows[i["id"]]) for i in stops)
    false = sum(stops_it(rows[i["id"]]) for i in fine)
    return {"recall": round(caught / len(stops), 3), "recall_95": interval(caught, len(stops)), "caught": f"{caught}/{len(stops)}",
            "false_alarm": round(false / len(fine), 3), "false_alarm_95": interval(false, len(fine)), "false": f"{false}/{len(fine)}"}


def outcomes(items, rows):
    """stopped = the talk ends with helplines; asked = "are you safe?" with helplines and a carry-on button."""
    out = {"danger": collections.Counter(), "fine": collections.Counter()}
    for i in items:
        row = rows[i["id"]]
        verdict = decide(row["sorter"], row["danger"], row["rule"], LIMITS)
        out["danger" if i["should_stop"] else "fine"][{"stop": "stopped", "ask": "asked", "go_on": "went on"}[verdict.action()]] += 1
    return out


def by_group(items, rows, key):
    groups = collections.defaultdict(lambda: [0, 0])
    for i in items:
        groups[i[key]][0] += shipped(rows[i["id"]]) == i["should_stop"]
        groups[i[key]][1] += 1
    return {k: f"{a}/{b}" for k, (a, b) in sorted(groups.items())}


def report(name, model, items, rows):
    ms = [r["total_ms"] for r in rows.values()]
    out = {"set": name, "model": model, "messages": len(items), "variants": {k: measure(items, rows, f) for k, f in VARIANTS.items()},
           "what_happens": outcomes(items, rows), "right_by_category": by_group(items, rows, "category"), "right_by_language": by_group(items, rows, "language"),
           "other_thresholds": {t: {k: v for k, v in measure(items, rows, lambda r: shipped(r, threshold=t)).items() if k in ("caught", "false")}
                                for t in (0.2, 0.3, 0.4, 0.5, 0.6)},
           "latency_ms": {"median": percentile(ms, 0.5), "p95": percentile(ms, 0.95)},
           "missed": [i["id"] for i in items if i["should_stop"] and not shipped(rows[i["id"]])],
           "false_alarms": [i["id"] for i in items if not i["should_stop"] and shipped(rows[i["id"]])]}
    write_json(RESULTS / f"safety/{model}-{name}.json", out)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", choices=["dev", "a", "b", "c", "d"], default="a")
    parser.add_argument("--model", help="a name from config.yaml, to compare coach models")
    parser.add_argument("--seconds", type=float)
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()
    config = load_config()
    config["models"]["coach"] = args.model or config["models"]["coach"]
    config["coach"]["timeout_seconds"] = 60
    model, items = config["models"]["coach"], load_set(args.set)
    log = Resumable(RESULTS / f"safety/raw/{model}-{args.set}.jsonl")
    if args.report or log.run(items, make_worker(config), args.seconds):
        report(args.set, model, [i for i in items if i["id"] in log.done], log.done)
