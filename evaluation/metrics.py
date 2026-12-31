"""Compares results with labels. All numbers in the README come from here."""
import statistics

SERIOUS = {"C2", "C3", "C4", "C6"}  # the critical items


def is_problem(status):
    return status in ("FAIL", "PARTIAL")


def item_table(pairs):
    """pairs = [(label row, ItemResult)]. One summary row per checklist item."""
    table = {}
    for item_id in sorted({row["item_id"] for row, _ in pairs}):
        group = [(row["expected_status"], result.status) for row, result in pairs if row["item_id"] == item_id]
        table[item_id] = summary(group)
    return table


def summary(group):
    """group = [(expected, answered)]. UNSURE is never counted as correct unless the label says UNSURE."""
    decided = [(e, a) for e, a in group if a != "UNSURE"]
    real = [(e, a) for e, a in group if is_problem(e)]
    flagged = [(e, a) for e, a in decided if is_problem(a)]
    hits = sum(is_problem(e) for e, _ in flagged)
    return {"examples": len(group), "correct": sum(e == a for e, a in group),
            "wrong": sum(e != a for e, a in decided),
            "unsure": sum(a == "UNSURE" and e != "UNSURE" for e, a in group),
            "real_problems": len(real), "flagged": len(flagged), "problems_found": hits,
            "problems_sent_to_person": sum(a == "UNSURE" for _, a in real)}


def compare(results, labels):
    """The full comparison for one run."""
    by_call = {r.call.call_id: r for r in results}
    pairs = [(row, next(i for i in by_call[row["call_id"]].items if i.item_id == row["item_id"]))
             for row in labels]
    serious, good = [], []
    for call_id, r in by_call.items():
        bad = any(row["expected_status"] in ("FAIL", "PARTIAL") and row["item_id"] in SERIOUS
                  for row in labels if row["call_id"] == call_id)
        (serious if bad else good).append(r)
    evidence = [(row, i) for row, i in pairs if is_problem(row["expected_status"]) and is_problem(i.status)
                and row["evidence_turns"]]
    matched = sum(bool({int(n) for n in row["evidence_turns"].split(";")} & {e.turn for e in i.evidence})
                  for row, i in evidence)
    languages = {}
    for language in sorted({r.call.language for r in results}):
        languages[language] = summary([(row["expected_status"], i.status) for row, i in pairs
                                       if by_call[row["call_id"]].call.language == language])
    seconds = [r.seconds for r in results]
    return {
        "calls": len(results), "overall": summary([(row["expected_status"], i.status) for row, i in pairs]),
        "items": item_table(pairs), "languages": languages,
        "serious_calls": len(serious),
        "serious_in_queue": sum(r.risk != "Low risk" for r in serious),
        "serious_missed": sorted(r.call.call_id for r in serious if r.risk == "Low risk"),
        "good_calls": len(good),
        "good_marked_high_risk": sorted(r.call.call_id for r in good if r.risk == "High risk"),
        "good_sent_to_review": sorted(r.call.call_id for r in good if r.risk == "Needs review"),
        "evidence_checked": len(evidence), "evidence_matched": matched,
        "seconds_mean": round(statistics.mean(seconds), 1),
        "seconds_median": round(statistics.median(seconds), 1), "seconds_slowest": round(max(seconds), 1),
        "model_calls": sum(r.model_calls for r in results),
        "prompt_tokens": sum(r.prompt_tokens for r in results),
        "output_tokens": sum(r.output_tokens for r in results),
        "errors": [{"call_id": row["call_id"], "item": row["item_id"], "expected": row["expected_status"],
                    "answered": i.status, "label_reason": row["reason"], "label_turns": row["evidence_turns"],
                    "system_reason": i.reason, "system_turns": [e.turn for e in i.evidence]}
                   for row, i in pairs if row["expected_status"] != i.status],
    }


def ratio(part, whole):
    return f"{part} of {whole}" + (f" ({100 * part / whole:.0f}%)" if whole else "")
