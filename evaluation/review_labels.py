"""Lets a person check the proposed labels, one call at a time.

python -m evaluation.review_labels --split dev

Press Enter to agree, type a new status to change it, s to skip, q to stop.
Only this tool sets reviewed_by_human to "yes".
"""
import argparse
import csv
import json
from datetime import date

from evaluation import lock

ROOT = lock.ROOT
COLUMNS = lock.LOCKED_COLUMNS + ["reviewed_by_human"]
STATUSES = ["PASS", "PARTIAL", "FAIL", "NOT_APPLICABLE", "UNSURE"]


def read_labels(split):
    with open(ROOT / "data" / "labels" / f"{split}.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_labels(split, rows):
    with open(ROOT / "data" / "labels" / f"{split}.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def log_change(split, row, old, why):
    with open(ROOT / "docs" / "LABEL_CHANGES.md", "a", encoding="utf-8") as f:
        f.write(f"| {date.today()} | {split} | {row['call_id']} | {row['item_id']} "
                f"| {old} | {row['expected_status']} | {why} |\n")


def review(split):
    rows = read_labels(split)
    waiting = [r for r in rows if r["reviewed_by_human"] != "yes"]
    for call_id in dict.fromkeys(r["call_id"] for r in waiting):
        call = json.loads((ROOT / "data" / split / f"{call_id}.json").read_text(encoding="utf-8"))
        print("\n" + "=" * 70 + f"\nCALL {call_id}\n")
        for turn in call["turns"]:
            print(f"{turn['turn']:>3} {turn['speaker'].upper():<9}{turn['text']}")
        for row in [r for r in waiting if r["call_id"] == call_id]:
            print(f"\n{row['item_id']}: {row['expected_status']}  lines {row['evidence_turns'] or '-'}")
            print("   ", row["reason"])
            answer = input("Enter = agree, or new status, s = skip, q = stop: ").strip().upper()
            if answer == "Q":
                return
            if answer == "S" or (answer and answer not in STATUSES):
                print("Skipped.")
                continue
            if answer and answer != row["expected_status"]:
                old, row["expected_status"] = row["expected_status"], answer
                row["evidence_turns"] = input("Evidence line numbers, separated by ; : ").strip()
                row["reason"] = input("Why is this the right answer? ").strip()
                log_change(split, row, old, row["reason"])
            row["reviewed_by_human"] = "yes"
            write_labels(split, rows)
            if split == "test":
                lock.LOCK.write_text(json.dumps(lock.current_hashes(), indent=2) + "\n", encoding="utf-8")
    print("\nNothing left to review.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    review(parser.parse_args().split)
