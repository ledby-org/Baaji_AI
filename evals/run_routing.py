"""Does Baaji pick the right conversation topic?

    python evals/run_routing.py --set dev    our own topic examples, each judged without seeing itself
    python evals/run_routing.py --set test   the 36 held-out coaching scenarios

Held-out labels are in sets/scenario_topics.json, made by someone who had not seen any model answer.
`best` is the one right topic (null = no topic fits, so Baaji should ask), `also_ok` would still make sense.
"""
import argparse
import json
import time

from baaji.config import load_config, load_yaml

from common import HERE, RESULTS, Resumable, percentile, read_jsonl, write_json


def load_set(name):
    """Rows with `accept`: the topics that count as right, best one first."""
    if name == "dev":
        return [{"id": f"{k}-{i}", "text": t, "accept": [k]} for k, v in load_yaml("data/topics.yaml").items() for i, t in enumerate(v["examples"])]
    labels = json.loads((HERE / "sets/scenario_topics.json").read_text(encoding="utf-8"))
    return [{"id": s["id"], "text": s["user_message"], "accept": [labels[s["id"]]["best"], *labels[s["id"]]["also_ok"]]}
            for s in read_jsonl(HERE / "sets/scenarios.jsonl") if s["arena"] != "scope"]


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
    from baaji.router import Router
    router = Router(config, LLM(config, model), Embedder(config), load_yaml("data/topics.yaml"))

    def work(item):
        started = time.time()
        topic, guesses = router.route(item["text"])
        return {"topic": topic, "guesses": guesses, "ms": round((time.time() - started) * 1000)}

    items = load_set(args.set)
    log = Resumable(RESULTS / f"routing/raw/{model}-{args.set}.jsonl")
    if log.run(items, work, args.seconds):
        rows = [(i, log.done[i["id"]]) for i in items]
        wrong = [(i, r) for i, r in rows if r["topic"] not in (None, *i["accept"])]
        asked = [(i, r) for i, r in rows if r["topic"] is None and i["accept"][0]]
        out = {"set": args.set, "model": model, "messages": len(rows),
               "best_topic": f"{sum(r['topic'] == i['accept'][0] for i, r in rows)}/{len(rows)}",
               "acceptable_topic": f"{sum(r['topic'] in i['accept'] for i, r in rows)}/{len(rows)}",
               "asked_her_to_choose": len(asked), "right_one_among_the_choices": sum(i["accept"][0] in r["guesses"] for i, r in asked),
               "wrong_topic": [f"{i['id']}: {i['accept'][0]} -> {r['topic']}" for i, r in wrong],
               "latency_ms": {"median": percentile([r["ms"] for _, r in rows], 0.5), "p95": percentile([r["ms"] for _, r in rows], 0.95)}}
        write_json(RESULTS / f"routing/{model}-{args.set}.json", out)
        print(json.dumps(out, ensure_ascii=False, indent=1))
