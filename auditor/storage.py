"""Saves and reads results as plain JSON files.

results/local/   full results on this computer (ignored by git)
results/published/  masked copies for the public dashboard
"""
import hashlib
import json
import re
from datetime import datetime, timezone

from auditor.config import ROOT
from auditor.privacy import mask_result
from auditor.schema import AuditResult

LOCAL, PUBLIC = ROOT / "results" / "local", ROOT / "results" / "published"


def file_name(call_id):
    """A safe file name for any call ID, including ones with slashes or Hindi."""
    safe = re.sub(r"[^A-Za-z0-9-]", "_", call_id)[:40]
    return f"{safe}-{hashlib.sha256(call_id.encode()).hexdigest()[:6]}.json"


def save(result, folder=None):
    folder = folder or LOCAL
    (folder / "calls").mkdir(parents=True, exist_ok=True)
    (folder / "calls" / file_name(result.call.call_id)).write_text(
        result.model_dump_json(indent=1) + "\n", encoding="utf-8")


def load_all(folder=None):
    folder, results = folder or LOCAL, []
    for path in sorted((folder / "calls").glob("*.json")):
        try:
            result = AuditResult.model_validate_json(path.read_text(encoding="utf-8"))
        except ValueError:
            continue  # a damaged file must not stop the dashboard
        result.source = "saved"
        results.append(result)
    return results


def export_public():
    """Copy masked results to the public folder, replacing what was there."""
    results = load_all(LOCAL)
    for old in (PUBLIC / "calls").glob("*.json"):
        old.unlink()
    for result in results:
        save(mask_result(result), PUBLIC)
    return len(results)


def read_decisions():
    path = LOCAL / "decisions.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_decision(call_id, item_id, status, note):
    """Keep the person's decision in its own file. The system's answer is never changed."""
    decisions = read_decisions()
    decisions.setdefault(call_id, {})[item_id] = {
        "status": status, "note": note, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    LOCAL.mkdir(parents=True, exist_ok=True)
    (LOCAL / "decisions.json").write_text(json.dumps(decisions, indent=1, ensure_ascii=False), encoding="utf-8")
