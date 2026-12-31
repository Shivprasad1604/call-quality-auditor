"""Turns JSON, CSV or TXT into Call objects.

One bad file never stops a batch: load_folder returns the good calls and a
list of clear error messages.
"""
import csv
import hashlib
import io
import json
import re
from pathlib import Path

from auditor.schema import Call, Turn

SPEAKERS = {
    "agent": "agent", "executive": "agent", "rep": "agent", "representative": "agent",
    "advisor": "agent", "operator": "agent", "एजेंट": "agent",
    "customer": "customer", "caller": "customer", "client": "customer", "cust": "customer",
    "user": "customer", "ग्राहक": "customer",
}
SPEAKER_KEYS = ["speaker", "role"]
TEXT_KEYS = ["text", "utterance", "content"]
CALL_ID_KEYS = ["call_id", "callid", "id", "conversation_id"]
# Common Hindi words written in Roman letters. Used only to label the language.
HINDI_WORDS = set("hai hain nahi nahin nai kya aap aapka apka aapke mein main ka ki ke ko se ji haan "
                  "mera mere meri kar karo raha rahi hoon hun toh bhi aur yeh woh kab ho gaya".split())


class LoadError(ValueError):
    """The file cannot be used. The message is written for a person."""


class UnknownSpeakers(LoadError):
    """Speaker names were not recognised, so the user must map them."""

    def __init__(self, names):
        self.names = names
        super().__init__("Speakers not recognised: " + ", ".join(names)
                         + ". Please say which one is the agent and which is the customer.")


def first(row, keys):
    """Return the first non-empty value among several possible key names."""
    for key in keys:
        if row.get(key) not in (None, ""):
            return row[key]
    return None


def detect_language(turns):
    """Label a call English, Hinglish, Hindi or Mixed by counting letters and words."""
    text = " ".join(t.text for t in turns)
    devanagari = len(re.findall(r"[\u0900-\u097F]", text))
    roman = len(re.findall(r"[A-Za-z]", text))
    if devanagari + roman == 0:
        return "unknown"
    if devanagari / (devanagari + roman) > 0.8:
        return "Hindi"
    if devanagari / (devanagari + roman) > 0.02:
        return "Mixed"
    words = re.findall(r"[a-z]+", text.lower())
    hindi = sum(word in HINDI_WORDS for word in words)
    return "Hinglish" if hindi / len(words) > 0.08 else "English"


def to_seconds(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def build_call(rows, call_id=None, agent_id=None, channel=None, speaker_map=None):
    """Make one Call from a list of {speaker, text} rows. Turns are renumbered 1, 2, 3 ..."""
    names = {**SPEAKERS, **{k.strip().lower(): v for k, v in (speaker_map or {}).items()}}
    turns, unknown = [], []
    for row in rows:
        if not isinstance(row, dict):
            raise LoadError("Each turn must have a speaker and some text.")
        text = str(first(row, TEXT_KEYS) or "").strip()
        if not text:
            continue
        name = str(first(row, SPEAKER_KEYS) or "").strip()
        speaker = names.get(name.lower())
        if speaker is None:
            unknown.append(name or "(blank)")
        turns.append(Turn(turn=len(turns) + 1, speaker=speaker or "unknown", text=text,
                          start=to_seconds(row.get("start"))))
    if not turns:
        raise LoadError("No spoken lines were found.")
    if unknown:
        raise UnknownSpeakers(list(dict.fromkeys(unknown)))
    if not call_id:  # no ID given: make a stable one from the words
        call_id = "call-" + hashlib.sha256(" ".join(t.text for t in turns).encode()).hexdigest()[:8]
    channel = str(channel or "").lower()
    return Call(call_id=str(call_id), agent_id=str(agent_id) if agent_id else None,
                channel=channel if channel in ("inbound", "outbound") else "unknown",
                language=detect_language(turns), turns=turns)


def decode(raw):
    """Turn bytes into text, trying the encodings we are likely to meet."""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", errors="replace")


def parse_json(text, speaker_map):
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise LoadError(f"This is not valid JSON (line {error.lineno}).") from error
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list) or not data or not all(isinstance(d, dict) for d in data):
        raise LoadError("Expected one call, a list of calls, or a list of turns.")
    if not any(isinstance(d.get("turns"), list) for d in data):
        data = [{"turns": data}]  # a bare list of turns is one call
    calls, errors = [], []
    for d in data:
        try:
            if not isinstance(d.get("turns"), list):
                raise LoadError("This call has no list of turns.")
            calls.append(build_call(d["turns"], first(d, CALL_ID_KEYS), d.get("agent_id"),
                                    d.get("channel"), speaker_map))
        except LoadError as error:
            if len(data) == 1:
                raise
            errors.append(f"{first(d, CALL_ID_KEYS) or 'a call without an ID'}: {error}")
    return calls, errors


def parse_csv(text, speaker_map):
    rows = [{(k or "").strip().lower(): v for k, v in row.items()}
            for row in csv.DictReader(io.StringIO(text))]
    if not rows or not any(k in rows[0] for k in TEXT_KEYS):
        raise LoadError("The CSV needs a speaker column and a text column.")
    groups = {}
    for row in rows:
        groups.setdefault(first(row, CALL_ID_KEYS), []).append(row)
    calls, errors = [], []
    for call_id, group in groups.items():
        try:
            calls.append(build_call(group, call_id, group[0].get("agent_id"),
                                    group[0].get("channel"), speaker_map))
        except LoadError as error:
            if len(groups) == 1:
                raise
            errors.append(f"{call_id}: {error}")
    return calls, errors


def parse_txt(text, speaker_map):
    rows = []
    for line in text.splitlines():
        match = re.match(r"\s*(?:\[[\d:.]+\]\s*)?([^:：]{1,30})[:：]\s*(.*)", line)
        if match:
            rows.append({"speaker": match[1], "text": match[2]})
        elif line.strip() and rows:
            rows[-1]["text"] += " " + line.strip()  # a wrapped line belongs to the last speaker
        elif line.strip():
            raise LoadError("Each line should look like 'Agent: ...' or 'Customer: ...'.")
    return [build_call(rows, speaker_map=speaker_map)], []


def load_bytes(raw, filename="", speaker_map=None):
    """Read one uploaded or saved file. Returns (calls, error messages)."""
    text = decode(raw).strip()
    if not text:
        raise LoadError("The file is empty.")
    if filename.lower().endswith(".csv"):
        return parse_csv(text, speaker_map)
    if filename.lower().endswith(".json") or text[0] in "[{" and not re.match(r"\[[\d:.]+\]", text):
        return parse_json(text, speaker_map)
    return parse_txt(text, speaker_map)


def load_path(path):
    """Load one file or every file in a folder. Returns (calls, error messages)."""
    path = Path(path)
    if not path.exists():
        return [], [f"{path}: not found"]
    files = [path] if path.is_file() else sorted(p for p in path.iterdir() if p.is_file())
    calls, errors, seen = [], [], set()
    for file in files:
        try:
            found, problems = load_bytes(file.read_bytes(), file.name)
            errors += [f"{file.name}: {p}" for p in problems]
        except (LoadError, OSError, csv.Error) as error:
            errors.append(f"{file.name}: {error}")
            continue
        for call in found:
            original, copy = call.call_id, 2
            while call.call_id in seen:  # keep both calls, and say so
                call.call_id, copy = f"{original}-{copy}", copy + 1
            if call.call_id != original:
                errors.append(f"{file.name}: call ID {original} was already used, "
                              f"so this one is shown as {call.call_id}")
            seen.add(call.call_id)
            calls.append(call)
    return calls, errors
