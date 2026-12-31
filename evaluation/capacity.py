"""Plans for 20,000 calls a day from measured numbers. Every assumption is printed.

python -m auditor.cli capacity
"""
import argparse
import json
import math
import sys

from auditor.config import ROOT

ASSUMPTIONS = {
    "calls_per_day": 20_000,
    "utilisation": 0.7,             # keep 30% spare for busy hours and retries
    "human_minutes_per_review": 6,  # reading the marked lines and deciding
    "human_hours_per_day": 6,
    "watts_per_worker": 120,        # a small GPU machine under load
    "rupees_per_kwh": 8,
}


def plan(report, bytes_per_call, a=ASSUMPTIONS):
    m = report["modes"]["both"]
    # The mean decides throughput. The median would hide the slow calls.
    seconds = m.get("seconds_mean", m["seconds_median"])
    rate = a["calls_per_day"] / 86_400
    review_share = (m["serious_in_queue"] + len(m["good_marked_high_risk"]) + len(m["good_sent_to_review"])) / m["calls"]
    reviews = a["calls_per_day"] * review_share
    kwh = a["calls_per_day"] * seconds / 3600 * a["watts_per_worker"] / 1000
    return {
        "measured_on": report["hardware"], "model": report["model"], "source_split": report["split"],
        "assumptions": a, "seconds_per_call": seconds, "calls_per_second_needed": round(rate, 3),
        "workers": math.ceil(rate * seconds / a["utilisation"]),
        "model_requests_per_call": round(m["model_calls"] / m["calls"], 1),
        "tokens_per_call": round((m["prompt_tokens"] + m["output_tokens"]) / m["calls"]),
        "storage_gb_per_year": round(bytes_per_call * a["calls_per_day"] * 365 / 1e9, 1),
        "electricity_rupees_per_day": round(kwh * a["rupees_per_kwh"]),
        "electricity_rupees_per_call": round(kwh * a["rupees_per_kwh"] / a["calls_per_day"], 4),
        "share_sent_to_people": round(review_share, 2), "reviews_per_day": round(reviews),
        "reviewers_needed_to_open_all": math.ceil(
            reviews * a["human_minutes_per_review"] / 60 / a["human_hours_per_day"]),
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="test_run_1", help="evaluation file to take the measured time from")
    args = parser.parse_args()
    path = ROOT / "results" / f"{args.source}.json"
    if not path.exists():
        sys.exit(f"{path.name} does not exist yet. Run an evaluation first.")
    files = list((ROOT / "results" / "public" / "calls").glob("*.json"))
    size = sum(f.stat().st_size for f in files) / len(files) if files else 0
    result = plan(json.loads(path.read_text(encoding="utf-8")), size)
    for key, value in result.items():
        print(f"{key}: {value}")
    print("\nworkers = calls per second x seconds per call / utilisation, rounded up")
    print("These workers are this laptop's speed. A server GPU will differ: not measured.")
    (ROOT / "results" / "capacity.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
