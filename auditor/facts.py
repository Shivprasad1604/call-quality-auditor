"""Collects facts about a call by combining exact signals with the small model.

A fact is a (label, turn) pair, such as ("date_of_birth", 4). Each group of
facts is split into:
  sure      signals and model agree, or a focused question settled it
  doubtful  still unclear after the focused question
  complete  False when the model could not answer, so "not found" proves nothing
"""
from dataclasses import dataclass, field

from auditor import questions
from auditor.model_client import ModelError

BY_LABEL = ("greeting", "identity", "products", "disclosures")  # one line per category is enough
BY_LINE = ("exposure", "mis_selling", "secrets", "conduct")      # every line matters

# Patterns for these are precise, and a wrong "no" would hide a problem or accuse an agent
# unfairly. So the model alone may not dismiss exact wording that code found. A person decides.
PRECISE = ("identity", "disclosures", "mis_selling", "secrets", "conduct")


@dataclass
class Fact:
    sure: list = field(default_factory=list)
    doubtful: list = field(default_factory=list)
    complete: bool = True


def meanings_for(name, policy):
    """The plain-word meaning of each category, from policy.yaml, plus a hint for the model."""
    meanings = {
        "greeting": policy["greeting"]["parts"],
        "identity": {k: f"the customer gives their {v}" for k, v in policy["verification"]["identifiers"].items()},
        "exposure": policy["verification"]["exposure"],
        "products": {k: f"the agent offers or tries to sell {v}" for k, v in policy["products"].items()},
        "mis_selling": policy["mis_selling"], "secrets": policy["secrets"], "conduct": policy["conduct"],
    }[name]
    return {label: text + (f" ({questions.HINTS[label]})" if label in questions.HINTS else "")
            for label, text in meanings.items()}


class Collector:
    """mode is "both", "signals" (code only) or "model" (small model only)."""

    def __init__(self, call, config, signals, client, mode="both"):
        self.call, self.config, self.signals, self.client = call, config, signals, client
        self.mode, self.errors = mode, []
        self.windows = questions.windows(call, config.settings["windows"])

    def ask(self, function, *args):
        """Ask the model, and turn any failure into None (= no answer)."""
        if self.mode == "signals" or self.client is None:
            return None
        try:
            return function(self.client, *args)
        except ModelError as error:
            if str(error) not in self.errors:
                self.errors.append(str(error))
            self.client = None  # do not keep waiting for a model that is down
            return None

    def model_hits(self, name, meanings):
        """Ask about each window and join the answers. None if any window failed."""
        function = questions.ask_labels if name in BY_LABEL else questions.ask_lines
        parts = self.windows[:1] if name == "greeting" else self.windows
        answers = [self.ask(function, turns, name, meanings) for turns in parts]
        if None in answers:
            return None
        return sorted({hit for answer in answers for hit in answer}, key=lambda hit: hit[1])

    def combine(self, name, meanings, model):
        """Join what the signals found with the model's answer for one group of facts."""
        signals = [hit for hit in self.signals[name] if hit[0] in meanings]
        if self.mode == "signals":
            return Fact(sure=signals)
        if self.mode == "model":
            return Fact(sure=model or [], complete=model is not None)
        if model is None:  # keep what code found, but remember that we could not look properly
            return Fact(sure=signals, complete=False)

        # Two hits agree if they share the category (or the line, when every line matters).
        key = (lambda hit: hit[0]) if name in BY_LABEL else (lambda hit: hit[1])
        both = {key(h) for h in signals} & {key(h) for h in model}
        if name == "greeting":  # introductions use fixed phrases, so code's finding stands
            both = {key(h) for h in signals}
        if name == "disclosures":  # so does a recording notice, such as "on a recorded line"
            both |= {label for label, _ in signals if label == "recording"}
        result = Fact(sure=[hit for hit in signals if key(hit) in both])
        for hit in dict.fromkeys(h for h in signals + model if key(h) not in both):
            if name in BY_LABEL and any(hit[0] == label for label, _ in result.sure):
                continue  # this category is already settled
            answer = self.ask(questions.ask_confirm, self.call, hit[1], meanings[hit[0]],
                              self.config.settings["confirm"]["neighbours"])
            if answer == "yes":
                result.sure.append(hit)
            elif answer is None or (name in PRECISE and hit in signals):
                result.doubtful.append(hit)
        result.sure.sort(key=lambda hit: hit[1])
        return result

    def collect(self):
        # 1. Ask every question about the whole call first. Ollama reuses its reading of the
        #    transcript between them, so this order is several times faster.
        meanings = {name: meanings_for(name, self.config.policy) for name in
                    ("greeting", "identity", "exposure", "products", "mis_selling", "secrets", "conduct")}
        model = {name: self.model_hits(name, meaning) for name, meaning in meanings.items()}
        # Only ask about the disclosures this call might need.
        products = {label for label, _ in self.signals["products"] + (model["products"] or [])}
        meanings["disclosures"] = self.config.disclosure_meanings(sorted(products))
        model["disclosures"] = self.model_hits("disclosures", meanings["disclosures"])
        facts = {"outcome": self.ask(questions.ask_outcome, self.windows[-1])}
        for item in self.config.items:
            if item["rule"] == "yes_no":
                facts[item["id"]] = self.yes_no(item)
        # 2. Then settle disagreements with short, focused questions.
        for name, meaning in meanings.items():
            facts[name] = self.combine(name, meaning, model[name])
        return facts

    def yes_no(self, item):
        """A custom item: 'yes' in any window is yes; 'no' needs every window to say no."""
        answers = [self.ask(questions.ask_yes_no, turns, item["question"], item["speaker"])
                   for turns in self.windows]
        yes = [a for a in answers if a and a["answer"] == "yes"]
        if yes:
            return yes[0]
        if all(a and a["answer"] == "no" for a in answers):
            return answers[0]
        return None
