"""Command line.

python -m auditor.cli audit data/dev          check calls and save the results
python -m auditor.cli rescore                 apply new weights to saved results, without the model
python -m auditor.cli evaluate --split dev    compare with the labels
python -m auditor.cli compare                 compare models on dev calls only
python -m auditor.cli capacity                plan for 20,000 calls a day
python -m auditor.cli coach                   write coaching notes for each agent
python -m auditor.cli export                  copy masked results to the public dashboard
"""
import argparse
import subprocess
import sys

from auditor import storage
from auditor.coaching import save_notes
from auditor.config import Config
from auditor.loader import load_path
from auditor.pipeline import audit_call, connect, finish
from auditor.score import review_order


def show_result(r):
    score = "Not scored" if r.score is None else f"{r.score:g}"
    if r.score is not None and r.score_low != r.score_high:
        score += f" (range {r.score_low:g} to {r.score_high:g})"
    print(f"\n{r.call.call_id}  score {score}  {r.risk}  [{r.source}, {r.seconds}s]")
    for item in r.items:
        print(f"  {item.item_id} {item.status:<15}{item.reason}" + (f" NOTE: {item.note}" if item.note else ""))
        if item.status in ("FAIL", "PARTIAL", "UNSURE"):
            for e in item.evidence:
                print(f"       line {e.turn} ({e.speaker}): {e.text}")


def audit(args):
    config = Config()
    calls, errors = load_path(args.path)
    client, problem = connect(config, use_cache=not args.no_cache)
    if problem:
        print("WARNING:", problem, "\nOnly code checks will run. Everything else becomes UNSURE.")
    results = []
    for call in calls:
        result = audit_call(call, config, client)
        storage.save(result)
        results.append(result)
        print(f"checked {call.call_id} in {result.seconds}s", flush=True)
    for result in sorted(results, key=lambda r: review_order(r, config)):
        show_result(result)
    for error in errors:
        print("PROBLEM:", error)
    return 0 if results else 1


def rescore(args):
    config = Config()
    ids = {item["id"] for item in config.items}
    for result in storage.load_all():
        if {i.item_id for i in result.items} != ids:
            print(f"{result.call.call_id}: the checklist items changed, so audit this call again")
            continue
        storage.save(finish(result, config))
        print(f"{result.call.call_id}: {result.score}  {result.risk}")


def coach(args):
    config = Config()
    client, problem = connect(config)
    print(problem or f"Wrote {save_notes(config, client)} coaching notes")
    return 1 if problem else 0


def run_tool(module):
    """Evaluation tools run as a separate program, so the auditor can never see the labels."""
    return lambda args: subprocess.call([sys.executable, "-m", module, *args.rest])


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles and Hindi
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(required=True)
    p = commands.add_parser("audit")
    p.add_argument("path")
    p.add_argument("--no-cache", action="store_true")
    p.set_defaults(run=audit)
    commands.add_parser("rescore").set_defaults(run=rescore)
    commands.add_parser("coach").set_defaults(run=coach)
    commands.add_parser("export").set_defaults(run=lambda a: print("Exported", storage.export_public(), "calls"))
    for name, module in (("evaluate", "evaluation.evaluate"), ("compare", "evaluation.compare_models"),
                         ("capacity", "evaluation.capacity")):
        commands.add_parser(name, add_help=False).set_defaults(run=run_tool(module))
    args, rest = parser.parse_known_args()
    args.rest = rest
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
