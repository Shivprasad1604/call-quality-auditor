"""Scores, risk bands and review order. All arithmetic lives here."""


def score_call(items, config):
    """Return (score, lowest possible, highest possible). None means not scored."""
    points = config.checklist["scoring"]["points"]
    weights = {item["id"]: item["weight"] for item in config.items}
    earned = decided = unsure = 0
    for item in items:
        weight = weights[item.item_id]
        if item.status == "UNSURE":
            unsure += weight
        elif item.status != "NOT_APPLICABLE":
            earned += weight * points[item.status]
            decided += weight
    if decided == 0:
        return None, None, None
    total = decided + unsure
    return (round(100 * earned / decided, 1), round(100 * earned / total, 1),
            round(100 * (earned + unsure) / total, 1))


def risk_and_reason(items, score, low, config):
    """Return (risk band, one-line reason for the review list, the item behind it)."""
    critical = {item["id"] for item in config.items if item["critical"]}
    for status, band in (("FAIL", "High risk"), ("UNSURE", "Needs review"), ("PARTIAL", "Needs review")):
        hits = [i for i in items if i.item_id in critical and i.status == status]
        if hits:
            others = f" (+{len(hits) - 1} more)" if len(hits) > 1 else ""
            return band, f"{hits[0].name}: {hits[0].reason}{others}", hits[0].item_id
    if score is None:
        return "Needs review", "Nothing could be decided, so this call was not scored.", ""
    worst = next((i for status in ("FAIL", "PARTIAL", "UNSURE") for i in items if i.status == status), None)
    reason = f"{worst.name}: {worst.reason}" if worst else "No problem found."
    return ("Needs review" if low < config.checklist["risk"]["review_below_score"] else "Low risk"), reason, worst.item_id if worst else ""


def review_order(result, config):
    """Sort key: critical failures, then unsure critical items, then the lowest score."""
    critical = {item["id"] for item in config.items if item["critical"]}
    def count(status):
        return sum(i.item_id in critical and i.status == status for i in result.items)
    lowest = result.score_low if result.score_low is not None else -1
    return -count("FAIL"), -count("UNSURE"), -count("PARTIAL"), lowest, result.call.call_id


def common_problems(results, config):
    """Failures per item, as a count and as a share of the calls where it applies."""
    rows = []
    for item in config.items:
        found = [i for r in results for i in r.items if i.item_id == item["id"]]
        applies = [i for i in found if i.status != "NOT_APPLICABLE"]
        failed = sum(i.status == "FAIL" for i in applies)
        partial = sum(i.status == "PARTIAL" for i in applies)
        rows.append({"id": item["id"], "name": item["name"], "critical": item["critical"], "failed": failed,
                     "partial": partial, "unsure": sum(i.status == "UNSURE" for i in applies),
                     "applies": len(applies),
                     "share": round(100 * (failed + partial) / len(applies)) if applies else 0})
    return sorted(rows, key=lambda row: (-row["failed"] - row["partial"], -row["share"]))
