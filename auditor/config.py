"""Loads the YAML files. Change behaviour there, not in Python."""
import hashlib
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FILES = ["policy", "checklist", "signals", "settings"]
RULES = ["greeting", "verification", "disclosures", "mis_selling", "resolution", "secrets", "conduct", "yes_no"]


def load_env(path=ROOT / ".env"):
    """Read simple NAME=value lines from .env. Real environment variables win."""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            name, equals, value = line.partition("=")
            if equals and not name.strip().startswith("#"):
                os.environ.setdefault(name.strip(), value.strip())


load_env()


class Config:
    def __init__(self, folder=ROOT / "config"):
        texts = {name: (Path(folder) / f"{name}.yaml").read_text(encoding="utf-8") for name in FILES}
        self.version = hashlib.sha256("".join(texts.values()).encode()).hexdigest()[:12]
        self.policy, self.checklist, self.signals, self.settings = (
            yaml.safe_load(texts[name]) for name in FILES)
        for rule in self.signals["greeting"]:  # the bank name lives in one place: policy.yaml
            rule["all"] = [p.replace("{bank_name}", self.policy["bank_name"]) for p in rule["all"]]
        self.items = self.checklist["items"]
        self.check()

    def check(self):
        """Fail early, with a clear message, if the YAML was edited wrongly."""
        ids = [item["id"] for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("checklist.yaml: two items have the same id")
        for item in self.items:
            if item["rule"] not in RULES:
                raise ValueError(f"checklist.yaml: {item['id']} has an unknown rule '{item['rule']}'")
            if item["weight"] <= 0:
                raise ValueError(f"checklist.yaml: {item['id']} needs a weight above 0")
            if item["rule"] == "yes_no" and not {"question", "speaker"} <= item.keys():
                raise ValueError(f"checklist.yaml: {item['id']} needs a question and a speaker")

    def disclosure_meanings(self, products):
        """The disclosures a call needs: the ones for every call plus each product's."""
        needed = dict(self.policy["disclosures"]["every_call"])
        for product in products:
            needed.update(self.policy["disclosures"]["by_product"].get(product, {}))
        return needed
