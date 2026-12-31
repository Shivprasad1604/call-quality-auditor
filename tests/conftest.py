"""Shared helpers. The sentences here are invented for the tests only."""
import pytest

from auditor import questions
from auditor.config import Config
from auditor.loader import build_call
from auditor.pipeline import audit_call
from auditor.signals import all_signals

GOOD_CALL = [
    ("agent", "Hello, this is Nisha from Tarangvan Bank. The call is recorded."),
    ("customer", "I want to know why money went out of my account."),
    ("agent", "Please tell me your date of birth and customer ID."),
    ("customer", "It is 5 June 1990 and the ID is 99887766."),
    ("agent", "Thank you. Your account shows a debit of 210 rupees for SMS alerts."),
    ("customer", "Fine, I understand now."),
]


def make_call(lines, **extra):
    return build_call([{"speaker": s, "text": t} for s, t in lines], call_id=extra.pop("call_id", "T-1"), **extra)


@pytest.fixture(scope="session")
def config():
    return Config()


@pytest.fixture
def good_lines():
    return list(GOOD_CALL)


class FakeClient:
    """Stands in for Ollama."""
    model, cached, calls, prompt_tokens, output_tokens = "fake-model", 0, 0, 0, 0

    def reset_counts(self):
        pass


@pytest.fixture
def fake_audit(config, monkeypatch):
    """Audit with a fake model that sees what the signals see, unless a test overrides it.

    model={"secrets": [("secret_request", 3)]} replaces the model's answer for one fact.
    model={"secrets": None} means the model gave no usable answer.
    """
    def run(call, model=None, confirm="yes", outcome="solved", mode="both", cfg=config):
        model, seen = model or {}, all_signals(call, cfg)

        def hits(client, turns, name, meanings):
            if name in model and model[name] is None:
                return None
            numbers = {t.turn for t in turns}
            return [h for h in model.get(name, seen[name]) if h[0] in meanings and h[1] in numbers]

        last = max((t.turn for t in call.turns if t.speaker == "agent"), default=0)
        monkeypatch.setattr(questions, "ask_labels", hits)
        monkeypatch.setattr(questions, "ask_lines", hits)
        monkeypatch.setattr(questions, "ask_confirm", lambda *a: confirm)
        monkeypatch.setattr(questions, "ask_outcome", lambda *a: outcome and {
            "outcome": outcome, "line": last, "owner_named": False, "time_given": True})
        monkeypatch.setattr(questions, "ask_yes_no", lambda *a: {"answer": "yes", "line": last})
        return audit_call(call, cfg, FakeClient(), mode)
    return run


def status(result, item_id):
    return next(i.status for i in result.items if i.item_id == item_id)
