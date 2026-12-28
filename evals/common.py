"""Shared by the evaluation scripts: loading sets, saving results, and simple statistics."""
import json
import math
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
RESULTS = HERE / "results"


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path, rows):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def write_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def interval(hits, n, z=1.96):
    """95% Wilson interval for a proportion, as [low, high]."""
    if not n:
        return [0.0, 1.0]
    p, d = hits / n, 1 + z * z / n
    middle, half = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(middle - half, 0), 3), round(min(middle + half, 1), 3)]


def compare(before, after):
    """Paired scores for the same messages: how often `after` was better, and the two-sided sign-test p value."""
    better, worse = sum(b > a for a, b in zip(before, after)), sum(b < a for a, b in zip(before, after))
    n, k = better + worse, max(better, worse)
    p = min(1.0, 2 * sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n) if n else 1.0
    return {"better": better, "same": len(before) - n, "worse": worse, "p": round(p, 4)}


def percentile(values, q):
    values = sorted(values)
    return values[min(math.ceil(q * len(values)) - 1, len(values) - 1)] if values else None


class Resumable:
    """Appends each result as it is made, so a long run can be stopped, resumed or split into parts."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.done = {r["id"]: r for r in read_jsonl(path)} if self.path.exists() else {}

    def run(self, items, work, seconds=None):
        """Calls work(item) for items not done yet, for at most `seconds`. Returns True when all are done."""
        started = time.time()
        for item in items:
            if item["id"] in self.done:
                continue
            if seconds and time.time() - started > seconds:
                break
            row = {"id": item["id"], **work(item)}
            self.done[row["id"]] = row
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        left = sum(item["id"] not in self.done for item in items)
        print(f"{self.path.name}: {len(items) - left} of {len(items)} done")
        return not left
