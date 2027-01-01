"""Prepares data for the dashboard pages. Counting and sizes happen here, so the
templates only display and the browser script only animates."""
from statistics import median

from auditor.config import ROOT
from auditor.score import common_problems

PROBLEMS = ("FAIL", "PARTIAL", "UNSURE")  # most serious first
RISKS = ["High risk", "Needs review", "Low risk"]
WORDS = {"PASS": "Pass", "PARTIAL": "Partly done", "FAIL": "Fail",
         "UNSURE": "Needs a person", "NOT_APPLICABLE": "Not applicable"}


def asset_version():
    """Changes when a style or script file changes, so browsers never show an old one."""
    return max(int(p.stat().st_mtime) for p in (ROOT / "static").rglob("*") if p.is_file())


def signal(result):
    """The signature strip of a finished call."""
    return strip(result.call, result.items)


def strip(call, results=()):
    """One bar per transcript line: height = text length, colour = the worst problem quoting it.
    This is a picture of the transcript. It is not audio."""
    longest = max((len(t.text) for t in call.turns), default=1) or 1
    marks = {}  # line number -> [(status, item)]
    for item in results:
        if item.status in PROBLEMS:
            for evidence in item.evidence:
                marks.setdefault(evidence.turn, []).append(item)
    bars = []
    for turn in call.turns:
        items = sorted(marks.get(turn.turn, []), key=lambda i: PROBLEMS.index(i.status))
        bars.append({"turn": turn.turn, "speaker": turn.speaker, "text": turn.text, "items": items,
                     "height": max(12, round(100 * len(turn.text) / longest)),
                     "status": items[0].status if items else ""})
    return bars


def problems_of(result):
    """The items a person should look at, most serious first, the main one on top."""
    found = [i for i in result.items if i.status in PROBLEMS]
    return sorted(found, key=lambda i: (i.item_id != result.main_item, PROBLEMS.index(i.status)))


def overview(results):
    """Headline counts and the score chart: each call is one dot in its score band."""
    scores = [r.score for r in results if r.score is not None]
    bands = [{"from": low, "to": low + 10 if low < 90 else 100, "calls": []} for low in range(0, 100, 10)]
    for r in sorted((r for r in results if r.score is not None), key=lambda r: (RISKS.index(r.risk), r.score)):
        bands[min(int(r.score // 10), 9)]["calls"].append(r)
    counts = [(risk, sum(r.risk == risk for r in results)) for risk in RISKS]
    agents = sorted({r.call.agent_id for r in results if r.call.agent_id})
    ring, start = [], 0  # donut slices, as percentages of the circle
    for risk, count in counts:
        share = 100 * count / len(results) if results else 0
        ring.append({"risk": risk, "count": count, "share": share, "start": start})
        start += share
    return {"counts": counts, "ring": ring, "scores": sorted(scores),
            "by_agent": {risk: [(a, sum(r.risk == risk and r.call.agent_id == a for r in results)) for a in agents]
                         for risk in RISKS},
            "median": median(scores) if scores else None, "bands": bands, "not_scored": len(results) - len(scores)}


def insights(results, config, slug):
    """Common problems, each with the calls behind the number."""
    rows = common_problems(results, config)
    for row in rows:
        row["count"] = row["failed"] + row["partial"]
        found = [(slug(r), r, i) for r in results for i in r.items if i.item_id == row["id"] and i.status in PROBLEMS]
        row["examples"] = sorted(found, key=lambda x: (PROBLEMS.index(x[2].status), x[1].call.call_id))
    return rows


def heatmap(results, config):
    """One cell per agent and check: problems out of the calls where the check applies."""
    rows = []
    for agent in sorted({r.call.agent_id for r in results if r.call.agent_id}):
        by_id = {p["id"]: p for p in common_problems([r for r in results if r.call.agent_id == agent], config)}
        rows.append({"agent": agent, "cells": [{**by_id[i["id"]], "count": by_id[i["id"]]["failed"] + by_id[i["id"]]["partial"]}
                                               for i in config.items]})
    return rows
