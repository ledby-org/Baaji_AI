"""Fills one scoring sheet with a local model as judge. It never sees which system wrote a reply.

    python evals/judge_local.py --model qwen3.5-9b [--seconds 90]     run again to continue

An AI judge is a stand-in. The submission promises to trust it only where it agrees with LedBy facilitators.
"""
import argparse
import csv
import re

from baaji.config import ROOT, load_config
from baaji.llm import LLM

from common import RESULTS, Resumable
from run_rubric import FOLDER, PARTS, RUBRIC, save_csv


def main(model, seconds):
    config = load_config()
    config["coach"]["timeout_seconds"] = 90
    llm = LLM(config, model)
    guide = "\n".join(f"{name}: {part['question']}\n" + "\n".join(f"  {i} = {level}" for i, level in enumerate(part["levels"]))
                      for name, part in RUBRIC["parts"].items())
    system = (ROOT / "prompts/judge.txt").read_text(encoding="utf-8").replace("{guide}", guide)
    grammar = "root ::= " + ' " " '.join(f'"{name} " [0-2]' for name in PARTS)
    with (FOLDER / "blind_sheet.csv").open(encoding="utf-8-sig") as f:
        sheet = [{"id": row["code"], **row} for row in csv.DictReader(f)]

    def judge(row):
        text = f"Her message: {row['her_message']}\nMeaning: {row['meaning']}\n\nReply:\n{row['reply']}\n\nSource: {row['playbook_entry'] or '(empty)'}\n\nScores:"
        answer = llm.text([{"role": "system", "content": system}, {"role": "user", "content": text}], max_tokens=40, grammar=grammar)
        return {name.strip(): int(score) for name, score in re.findall(r"(\w+) ([0-2])", answer)}

    log = Resumable(RESULTS / f"rubric/raw/judge-{model}.jsonl")
    if log.run(sheet, judge, seconds):
        save_csv(FOLDER / f"scores/{model}.csv", [{"code": code, **{p: row[p] for p in PARTS}, "comment": ""} for code, row in log.done.items()])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="qwen3.5-9b")
    parser.add_argument("--seconds", type=float)
    args = parser.parse_args()
    main(args.model, args.seconds)
