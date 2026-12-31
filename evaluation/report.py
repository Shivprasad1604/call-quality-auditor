"""Prepares saved evaluation files for the "How accurate is it" page. Never reads labels."""
import json

from auditor.config import ROOT
from evaluation.metrics import ratio

FILES = [("test_run_1", "Test calls, first run (never seen while building)"),
         ("test_run_2", "Test calls, later run (no longer fully unseen)"),
         ("dev_latest", "Practice calls (used while building, so expect these to look better)")]
MODES = {"both": "Code and small model together", "signals": "Code signals only", "model": "Small model only"}


def accuracy_pages():
    pages = []
    for name, title in FILES:
        path = ROOT / "results" / f"{name}.json"
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        main, stability = data["modes"]["both"], data.get("stability")
        pages.append({
            "title": title, "data": data, "main": main, "ratio": ratio,
            "modes": [(MODES[key], m["overall"], m) for key, m in data["modes"].items()],
            "stability": f"{stability['changed']} of {stability['decisions']} decisions changed over "
                         f"{stability['repeats']} repeats" if stability else "not measured"})
    return pages
