"""Locks the test set, so nobody can quietly change it after the exam is written.

python -m evaluation.lock --write    make data/labels/test.lock
python -m evaluation.lock            check that nothing changed

The "reviewed_by_human" column is left out on purpose: a person may confirm a
label later without breaking the lock, but changing an answer does break it.
"""
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEST_DIR = ROOT / "data" / "test"
LABELS = ROOT / "data" / "labels" / "test.csv"
LOCK = ROOT / "data" / "labels" / "test.lock"
LOCKED_COLUMNS = ["call_id", "item_id", "expected_status", "evidence_turns", "reason", "labelled_by"]


def sha(text):
    """Hash text. Windows line endings are normalised so every machine agrees."""
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def current_hashes():
    hashes = {}
    for path in sorted(TEST_DIR.iterdir()):
        hashes[path.name] = sha(path.read_text(encoding="utf-8"))
    with open(LABELS, encoding="utf-8", newline="") as f:
        rows = [[row[c] for c in LOCKED_COLUMNS] for row in csv.DictReader(f)]
    hashes["labels/test.csv"] = sha(json.dumps(rows, ensure_ascii=False))
    return hashes


def check():
    """Return a list of problems. An empty list means the test set is untouched."""
    if not LOCK.exists():
        return ["data/labels/test.lock is missing"]
    saved, now = json.loads(LOCK.read_text(encoding="utf-8")), current_hashes()
    return [f"changed, added or removed: {name}"
            for name in sorted(saved.keys() | now.keys()) if saved.get(name) != now.get(name)]


if __name__ == "__main__":
    if "--write" in sys.argv:
        LOCK.write_text(json.dumps(current_hashes(), indent=2) + "\n", encoding="utf-8")
        print("Wrote", LOCK.relative_to(ROOT))
    else:
        problems = check()
        print("\n".join(problems) or "Test set matches its lock.")
        sys.exit(1 if problems else 0)
