"""Finds exact wording with patterns from config/signals.yaml. No model here."""
import re


def sentences(text):
    """Split a line into sentences, keeping the ? so rules can see a question."""
    return [s for s in re.split(r"(?<=[.?!।])\s+", text) if s.strip()]


def found(pattern, text):
    return re.search(pattern, text, re.IGNORECASE) is not None


def matches(rule, text):
    """True when every 'all' pattern is present and no 'none' pattern is."""
    parts = [text] if rule.get("whole_line") else sentences(text)
    return any(all(found(p, part) for p in rule["all"])
               and not any(found(p, part) for p in rule.get("none", []))
               for part in parts)


def find(rules, call, speaker="agent"):
    """Return sorted (label, turn) pairs for one group of rules."""
    return sorted({(rule["label"], t.turn) for t in call.turns if t.speaker == speaker
                   for rule in rules if matches(rule, t.text)}, key=lambda hit: hit[1])


def find_identity(rules, call):
    """Identifiers the customer gave after they were asked for them."""
    hits, look_back = [], rules["look_back"]
    for turn in call.turns:
        if turn.speaker != "customer":
            continue
        # The customer may also name the identifier themselves.
        before = " ".join(t.text for t in call.turns[max(0, turn.turn - 1 - look_back):turn.turn])
        for label, rule in rules.items():
            if label != "look_back" and found(rule["answer"], turn.text) and found(rule["asked"], before):
                hits.append((label, turn.turn))
    return hits


def all_signals(call, config):
    """Every exact signal in the call, grouped by fact name."""
    rules, signals = config.signals, {}
    for name in ["greeting", "exposure", "products", "disclosures", "mis_selling", "secrets", "conduct"]:
        signals[name] = find(rules[name], call)
    signals["identity"] = find_identity(rules["identity"], call)
    return signals
