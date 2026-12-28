"""What is waiting for a LedBy facilitator: shared stories (names already removed) and requests for an advisor.

    python scripts/review_queue.py

It only prints. A story enters the Playbook when a facilitator writes it into data/playbook.yaml.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from baaji.config import load_config  # noqa: E402
from baaji.store import Store  # noqa: E402


def day(seconds):
    return time.strftime("%d %b %Y, %H:%M", time.localtime(seconds))


store = Store(load_config())
print("Stories to read")
for row in store.rows("review_queue"):
    print(f"  {day(row['created'])}  {row['topic']}  ({row['outcome']})\n    {row['story']}")
print("\nWomen who asked for an advisor")
for row in store.rows("tickets"):
    print(f"  {day(row['created'])}  {row['reason'].replace('_', ' ')}  ({row['status']})")
