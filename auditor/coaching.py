"""Coaching summary per agent. Code finds the facts and the priority; the model only phrases them."""
import json
import re

from auditor import storage
from auditor.score import common_problems

MIN_CALLS = 3
SYSTEM = ("You write short, kind coaching notes for call-centre agents. Use only the facts given. "
          "Do not write any numbers, and do not say the agent is doing well overall.")
NUMBER = re.compile(r"\d|\b(two|three|four|five|six|seven|eight|nine|ten)\b", re.IGNORECASE)


def agent_facts(results, config):
    """One row per agent: calls checked, repeated problems and example lines."""
    rows = []
    for agent in sorted({r.call.agent_id for r in results if r.call.agent_id}):
        mine = [r for r in results if r.call.agent_id == agent]
        problems = [p for p in common_problems(mine, config) if p["failed"] + p["partial"]]
        for problem in problems:
            problem["count"] = problem["failed"] + problem["partial"]
            problem["examples"] = [(r, i) for r in mine for i in r.items
                                   if i.item_id == problem["id"] and i.status in ("FAIL", "PARTIAL")][:3]
        # Code chooses what to work on first: critical items, then the most repeated.
        problems.sort(key=lambda p: (not p["critical"], -p["count"]))
        rows.append({"agent": agent, "calls": len(mine), "enough": len(mine) >= MIN_CALLS, "problems": problems,
                     "high_risk": sum(r.risk == "High risk" for r in mine)})
    return rows


def facts_text(row):
    lines = [f"Agent {row['agent']}: {row['calls']} calls checked."]
    if row["problems"]:
        lines.append(f"Work on first: {row['problems'][0]['name']}.")
    lines += [f"{p['name']}: a problem in {p['count']} of {p['applies']} calls." for p in row["problems"]]
    return " ".join(lines if row["problems"] else lines + ["No problems found."])


def template(row):
    """The plain summary, used whenever the model's text is missing or not trustworthy."""
    if not row["enough"]:
        return f"Only {row['calls']} call(s) checked. That is not enough data for a pattern."
    if not row["problems"]:
        return f"No problems found in {row['calls']} calls. Keep going."
    top = row["problems"][0]
    return (f"Work on {top['name'].lower()} first: a problem in {top['count']} of the {top['applies']} calls where it applies. "
            "Read the example lines together and agree one change for the next calls.")


def write_note(row, client):
    """Ask the model for 2-3 sentences about the item code chose. Reject anything with numbers."""
    top = row["problems"][0]["name"]
    schema = {"type": "object", "required": ["note"], "properties": {"note": {"type": "string"}}}

    def validate(answer):
        note = answer["note"].strip()
        if NUMBER.search(note) or top.lower() not in note.lower() or not 20 < len(note) < 500:
            raise ValueError(f"write 2 or 3 sentences, use the words '{top}', and use no numbers")
        return note

    return client.ask(SYSTEM, f"FACTS\nThe agent needs to work on: {top}.\nWhat went wrong: "
                              f"{row['problems'][0]['examples'][0][1].reason}\n\nWrite 2 or 3 friendly sentences to "
                              f"the agent: work on '{top}' first, and one practical habit that helps.", schema, validate)


def save_notes(config, client):
    """Write notes for every agent with enough calls. Each note remembers the facts it came from."""
    notes = {}
    for row in agent_facts(storage.load_all(), config):
        note = write_note(row, client) if row["enough"] and row["problems"] else None
        if note:
            notes[facts_text(row)] = note
    storage.PUBLIC.mkdir(parents=True, exist_ok=True)
    (storage.PUBLIC / "coaching.json").write_text(json.dumps(notes, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(notes)


def summaries(results, config):
    """Facts plus text for the Agents page. A note is used only if its facts still match."""
    path = storage.PUBLIC / "coaching.json"
    notes = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    rows = agent_facts(results, config)
    for row in rows:
        note = notes.get(facts_text(row))
        row["text"], row["by_model"] = note or template(row), bool(note)
    return rows
