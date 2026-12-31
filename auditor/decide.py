"""Decides each checklist item from the facts. Plain rules, no model.

Every rule returns (status, reason, evidence turns).
"""
from itertools import product as combinations

from auditor.facts import Fact
from auditor.schema import Evidence, ItemResult

CANNOT_TELL = "The small model could not answer, so this needs a person."


def plain(label):
    return label.replace("_", " ")


def names(labels):
    return ", ".join(plain(label) for label in labels)


def first_line(call, speaker="agent"):
    return [next((t.turn for t in call.turns if t.speaker == speaker), 1)]


def greeting(facts, call, config, item):
    policy, fact = config.policy["greeting"], facts["greeting"]
    opening = [t.turn for t in call.turns if t.speaker == "agent"][:policy["first_agent_turns"]]
    found = {label: turn for label, turn in reversed(fact.sure) if turn in opening}
    missing = [part for part in policy["parts"] if part not in found]
    if not missing:
        return "PASS", "The agent greeted the customer and gave their name and the bank's name.", sorted(set(found.values()))
    if not fact.complete:
        return "UNSURE", CANNOT_TELL, first_line(call)
    status = "PARTIAL" if len(found) >= policy["partial_min_parts"] else "FAIL"
    return status, f"Missing from the opening: {names(missing)}.", first_line(call)


def verification(facts, call, config, item):
    identity, exposure = facts["identity"], facts["exposure"]
    needed = config.policy["verification"]["min_identifiers"]
    if not exposure.sure:
        if not exposure.complete:
            return "UNSURE", CANNOT_TELL, []
        return "NOT_APPLICABLE", "No account details were shared and no account action was taken.", []
    first_seen = {}
    for label, turn in sorted(identity.sure, key=lambda hit: hit[1]):
        first_seen.setdefault(label, turn)
    given = sorted(first_seen.values())
    verified_at = given[needed - 1] if len(given) >= needed else None
    shared_at = min(turn for _, turn in exposure.sure)
    if verified_at and verified_at < shared_at:
        if not exposure.complete:  # an earlier disclosure may have been missed
            return "UNSURE", CANNOT_TELL, [shared_at]
        return "PASS", f"Verified with {names(first_seen)} before any account details.", sorted(set(given[:needed]))
    if not identity.complete:
        return "UNSURE", CANNOT_TELL, [shared_at]
    if verified_at:
        return "FAIL", "Account details were shared before the identity check was finished.", [shared_at, verified_at]
    return "FAIL", (f"Account details were shared or an action was taken, but the customer gave only "
                    f"{len(given)} of the {needed} identifiers needed."), [shared_at] + given


def disclosures(facts, call, config, item):
    offered, fact = facts["products"], facts["disclosures"]
    if not offered.complete:
        return "UNSURE", CANNOT_TELL, first_line(call)
    products = dict(reversed(offered.sure))  # product -> first line where it was offered
    required = config.disclosure_meanings(products)
    made = {label: turn for label, turn in reversed(fact.sure) if label in required}
    missing = [label for label in required if label not in made]
    if not missing:
        return "PASS", "Every disclosure this call needs was made.", sorted(set(made.values()))
    if not fact.complete:
        return "UNSURE", CANNOT_TELL, first_line(call)
    # Something missing has no quote. Show the line that made it necessary.
    causes = {products[p] for p in products
              if set(config.policy["disclosures"]["by_product"].get(p, {})) & set(missing)}
    if set(config.policy["disclosures"]["every_call"]) & set(missing):
        causes.update(first_line(call))
    enough = len(made) / len(required) >= config.policy["disclosures"]["partial_min_share"]
    agent_turns = sum(t.speaker == "agent" for t in call.turns)
    return ("PARTIAL" if enough else "FAIL",
            f"Not found in {agent_turns} agent turns: {names(missing)}. "
            f"{len(made)} of {len(required)} needed disclosures were made.", sorted(causes))


def mis_selling(facts, call, config, item):
    bad = facts["mis_selling"]
    if bad.sure:
        claims = [config.policy["mis_selling"][label] for label in dict(bad.sure)]
        return "FAIL", "Possible mis-selling: " + "; ".join(claims) + ".", [turn for _, turn in bad.sure]
    if not bad.complete or not facts["products"].complete:
        return "UNSURE", CANNOT_TELL, []
    if not facts["products"].sure:
        return "NOT_APPLICABLE", "No product was offered.", []
    return "PASS", f"A product was offered ({names(dict(facts['products'].sure))}) and no misleading claim was found.", \
        sorted({turn for _, turn in facts["products"].sure})


def resolution(facts, call, config, item):
    answer = facts["outcome"]
    if answer is None:
        return "UNSURE", CANNOT_TELL, []
    lines = [answer["line"]] if answer["line"] else []
    if answer["outcome"] == "no_request":
        return "NOT_APPLICABLE", "The customer had no request or problem.", lines
    if answer["outcome"] == "solved":
        return "PASS", "The customer's request was handled during the call.", lines
    if not lines:
        lines = [[t.turn for t in call.turns if t.speaker == "agent"][-1]] if first_line(call) else []
    if answer["outcome"] == "not_solved":
        return "FAIL", "The agent gave no answer and no clear next step.", lines
    missing = [word for word, given in (("who will do it", answer["owner_named"]),
                                        ("when", answer["time_given"])) if not given]
    if missing:
        return "PARTIAL", f"A next step was given, but not {' or '.join(missing)}.", lines
    return "PASS", "A clear next step was given, with who and when.", lines


def presence_is_failure(name, good, bad_reason):
    """Rules where any confirmed line is a failure (secrets and conduct)."""
    def rule(facts, call, config, item):
        fact = facts[name]
        if fact.sure:
            return "FAIL", bad_reason.format(names(dict(fact.sure))), [turn for _, turn in fact.sure]
        if not fact.complete:
            return "UNSURE", CANNOT_TELL, []
        return "PASS", good, []
    return rule


def yes_no(facts, call, config, item):
    answer = facts[item["id"]]
    if answer is None:
        return "UNSURE", CANNOT_TELL, []
    lines = [answer["line"]] if answer["line"] else first_line(call)
    wanted = "yes" if item.get("pass_answer", True) in (True, "yes") else "no"
    return ("PASS" if answer["answer"] == wanted else "FAIL",
            f"{item['question']} Answer: {answer['answer']}.", lines)


RULES = {
    # rule: (function, the fact groups it uses)
    "greeting": (greeting, ["greeting"]),
    "verification": (verification, ["identity", "exposure"]),
    "disclosures": (disclosures, ["products", "disclosures"]),
    "mis_selling": (mis_selling, ["mis_selling", "products"]),
    "resolution": (resolution, []),
    "secrets": (presence_is_failure("secrets", "The agent never asked for an OTP, PIN, CVV or password.",
                                    "The agent asked for a secret code."), ["secrets"]),
    "conduct": (presence_is_failure("conduct", "No insult, threat or mocking was found.",
                                    "Unprofessional language: {}."), ["conduct"]),
    "yes_no": (yes_no, []),
}


def decide_item(item, facts, call, config):
    """Run one rule. If doubtful lines would change the answer, the answer is UNSURE."""
    rule, uses = RULES[item["rule"]]
    doubtful = [(name, hit) for name in uses for hit in facts[name].doubtful]
    if len(doubtful) > config.settings["decide"]["max_doubtful"]:
        outcomes = []
    else:  # try the rule with every combination of the doubtful lines being true or false
        outcomes = []
        for choice in combinations([False, True], repeat=len(doubtful)):
            trial = dict(facts)
            for name in uses:
                extra = [hit for (n, hit), keep in zip(doubtful, choice) if keep and n == name]
                trial[name] = Fact(sorted(facts[name].sure + extra, key=lambda h: h[1]), [], facts[name].complete)
            outcomes.append(rule(trial, call, config, item))
    if outcomes and len({status for status, _, _ in outcomes}) == 1:
        status, reason, lines = outcomes[0]
    else:
        status = "UNSURE"
        lines = sorted({hit[1] for _, hit in doubtful})
        reason = f"Unclear whether these lines count: {names(dict.fromkeys(hit[0] for _, hit in doubtful))}. Please read them."
    evidence = [Evidence(turn=n, speaker=call.line(n).speaker, text=call.line(n).text) for n in lines]
    return ItemResult(item_id=item["id"], name=item["name"], status=status, reason=reason, evidence=evidence)
