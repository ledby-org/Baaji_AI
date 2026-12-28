"""Does the rehearsal scorer agree with the labels on 80 held-out replies?

    python evals/run_scorer.py [--set dev|test] [--model NAME] [--seconds 60]
"""
import argparse
import json
import time

from baaji.config import load_config, load_yaml

from common import HERE, RESULTS, Resumable, percentile, read_jsonl, write_json

PARTS = ["worry", "proof", "ask", "options", "calm"]


def load_set(name):
    if name == "dev":
        return [{"id": f"dev-{i}", "objection": said, "reply": reply, "scores": dict(zip(PARTS, map(int, digits)))}
                for i, (digits, said, reply) in enumerate(load_yaml("data/reply_examples.yaml"))]
    return read_jsonl(HERE / "sets/replies.jsonl")


def kappa(pairs):
    """Quadratic-weighted Cohen's kappa for scores 0, 1, 2: 1 = perfect, 0 = chance."""
    n = len(pairs)
    a, b = [[sum(p[side] == s for p in pairs) / n for s in range(3)] for side in (0, 1)]
    seen = sum((x - y) ** 2 for x, y in pairs) / n
    chance = sum(a[i] * b[j] * (i - j) ** 2 for i in range(3) for j in range(3))
    return round(1 - seen / chance, 2) if chance else 1.0


def report(name, model, items, rows, ready_at):
    pairs = {p: [(i["scores"][p], rows[i["id"]]["scores"][p]) for i in items] for p in PARTS}
    totals = [(sum(i["scores"].values()), sum(rows[i["id"]]["scores"].values())) for i in items]
    out = {"set": name, "model": model, "replies": len(items),
           "exact": {p: round(sum(a == b for a, b in v) / len(v), 2) for p, v in pairs.items()},
           "off_by_two": {p: round(sum(abs(a - b) == 2 for a, b in v) / len(v), 2) for p, v in pairs.items()},
           "kappa": {p: kappa(v) for p, v in pairs.items()},
           "total_mean_error": round(sum(abs(a - b) for a, b in totals) / len(totals), 2),
           "ready_agreement": round(sum((a >= ready_at) == (b >= ready_at) for a, b in totals) / len(totals), 2),
           "latency_ms": {"median": percentile([r["ms"] for r in rows.values()], 0.5), "p95": percentile([r["ms"] for r in rows.values()], 0.95)}}
    write_json(RESULTS / f"scorer/{model}-{name}.json", out)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", choices=["dev", "test"], default="test")
    parser.add_argument("--model")
    parser.add_argument("--seconds", type=float)
    args = parser.parse_args()
    config = load_config()
    model = config["models"]["coach"] = args.model or config["models"]["coach"]
    config["coach"]["timeout_seconds"] = 60
    from baaji.embeddings import Embedder
    from baaji.llm import LLM
    from baaji.scoring import Scorer
    scorer = Scorer(LLM(config, model), Embedder(config))

    def work(item):
        started = time.time()
        return {"scores": scorer.score(item["reply"], item["objection"]), "ms": round((time.time() - started) * 1000)}

    items = load_set(args.set)
    log = Resumable(RESULTS / f"scorer/raw/{model}-{args.set}.jsonl")
    if log.run(items, work, args.seconds):
        report(args.set, model, items, log.done, scorer.ready_at)
