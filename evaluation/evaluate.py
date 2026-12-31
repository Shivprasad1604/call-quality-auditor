"""Runs the auditor on labelled calls and measures it. The only code that reads labels.

python -m evaluation.evaluate --split dev
python -m evaluation.evaluate --split test --repeats 3 --name test_run_1
"""
import argparse
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone

from auditor import storage
from auditor.config import ROOT, Config
from auditor.loader import load_path
from auditor.pipeline import audit_call, connect
from evaluation import lock
from evaluation.metrics import compare, ratio
from evaluation.review_labels import read_labels


def hardware():
    """Name the machine, because speed means nothing without it."""
    try:
        gpu = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
                             capture_output=True, text=True).stdout.strip()
    except OSError:
        gpu = ""
    return f"{platform.processor()}, GPU: {gpu or 'none found'}"


def git_version():
    run = subprocess.run(["git", "describe", "--always", "--dirty", "--tags"], cwd=ROOT, capture_output=True, text=True)
    return run.stdout.strip()


def changed_decisions(runs):
    """How many item decisions were not the same in every repeat."""
    answers = [{(r.call.call_id, i.item_id): i.status for r in run for i in r.items} for run in runs]
    changed = [key for key in answers[0] if len({a[key] for a in answers}) > 1]
    return {"repeats": len(runs), "decisions": len(answers[0]), "changed": len(changed)}


def print_report(name, m):
    o = m["overall"]
    print(f"\n== {name}: {m['calls']} calls, {o['examples']} decisions ==")
    print(f"correct {ratio(o['correct'], o['examples'])}, wrong {o['wrong']}, sent to a person {o['unsure']}")
    for item, s in m["items"].items():
        print(f"  {item}: correct {ratio(s['correct'], s['examples'])}, wrong {s['wrong']}, unsure {s['unsure']} | "
              f"found {ratio(s['problems_found'], s['real_problems'])} of real problems, "
              f"{ratio(s['problems_found'], s['flagged'])} of flags were right")
    print(f"serious calls in review queue: {ratio(m['serious_in_queue'], m['serious_calls'])}, missed: {m['serious_missed']}")
    print(f"good calls marked high risk: {ratio(len(m['good_marked_high_risk']), m['good_calls'])}, "
          f"sent to review: {len(m['good_sent_to_review'])}")
    print(f"evidence line matches: {ratio(m['evidence_matched'], m['evidence_checked'])}")
    print(f"seconds per call: median {m['seconds_median']}, slowest {m['seconds_slowest']}")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--repeats", type=int, default=1, help="runs without cache, to see if answers change")
    parser.add_argument("--modes", nargs="+", default=["both"], choices=["both", "signals", "model"])
    parser.add_argument("--name", help="file name for the saved result")
    parser.add_argument("--save-calls", action="store_true", help="also show these calls in the dashboard")
    parser.add_argument("--cache", action="store_true", help="reuse saved model answers (for quick dev checks)")
    args = parser.parse_args()

    if args.split == "test":
        problems = lock.check()
        if problems:
            sys.exit("The test set does not match its lock:\n" + "\n".join(problems))
    out = ROOT / "results" / f"{args.name or args.split + '_latest'}.json"
    if args.split == "test" and out.exists():
        sys.exit(f"{out.name} already exists. The first test result is never overwritten; use another --name.")

    config = Config()
    calls, errors = load_path(ROOT / "data" / args.split)
    labels = read_labels(args.split)
    client, problem = connect(config, use_cache=args.cache)
    if problem:
        sys.exit(problem)
    report = {"split": args.split, "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "model": client.model, "model_digest": client.digest, "config_version": config.version,
              "code_version": git_version(), "hardware": hardware(), "used_cache": args.cache,
              "labels_reviewed_by_human": sum(r["reviewed_by_human"] == "yes" for r in labels),
              "labels_total": len(labels), "load_errors": errors, "modes": {}}
    for mode in args.modes:
        runs = []
        for number in range(args.repeats if mode == "both" else 1):
            runs.append([])
            for call in calls:
                runs[-1].append(audit_call(call, config, None if mode == "signals" else client, mode))
                print(".", end="", flush=True)
        report["modes"][mode] = compare(runs[0], labels)
        if len(runs) > 1:
            report["stability"] = changed_decisions(runs)
        print_report(mode, report["modes"][mode])
        if mode == "both" and args.save_calls:
            for result in runs[0]:
                storage.save(result)
    print("\nstability:", report.get("stability", "not measured"))
    out.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Saved", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
