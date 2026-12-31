import json

import pytest

from auditor import questions
from auditor.config import Config
from auditor.model_client import ModelClient, ModelError, estimate_tokens
from auditor.pipeline import audit_call
from auditor.privacy import mask_call
from tests.conftest import make_call


class ScriptedClient(ModelClient):
    """The real client with only the network replaced."""

    def __init__(self, config, *replies):
        super().__init__(config, use_cache=False)
        self.replies, self.bodies = list(replies), []

    def request(self, path, body=None, timeout=10):
        self.bodies.append(body)
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return {"message": {"content": reply}, "prompt_eval_count": 10, "eval_count": 5}


def ask_secrets(client, call):
    return questions.ask_lines(client, call.turns, "secrets", {"secret_request": "asks for a code"})


def found(line):
    return json.dumps({"found": [{"line": line, "type": "secret_request"}]})


def test_invalid_output_is_retried_once_then_gives_up(config, good_lines):
    call = make_call(good_lines)
    client = ScriptedClient(config, "not json", found(1))
    assert ask_secrets(client, call) == [("secret_request", 1)]
    client = ScriptedClient(config, "not json")
    assert ask_secrets(client, call) is None and len(client.bodies) == 2


@pytest.mark.parametrize("line", [99, 0, -1, "3", 2])  # 2 is a customer line
def test_invented_turns_and_wrong_speakers_are_rejected(config, good_lines, line):
    assert ask_secrets(ScriptedClient(config, found(line)), make_call(good_lines)) is None


def test_model_switched_off(config, good_lines):
    client = ScriptedClient(config, ModelError("Ollama did not answer"))
    result = audit_call(make_call(good_lines), config, client)
    assert "Ollama did not answer" in result.errors[0]
    assert result.items[4].status == "UNSURE" and result.risk == "Needs review"


def test_garbage_from_the_model_never_passes_a_critical_item(config, good_lines):
    result = audit_call(make_call(good_lines), config, ScriptedClient(config, "{}"))
    assert {i.status for i in result.items if i.item_id in ("C3", "C4", "C6")} <= {"UNSURE"}


def test_cache_key_changes_with_question_config_and_model(config):
    client = ModelClient(config)
    client.digest = "a"
    first = client.cache_path({"q": 1})
    assert client.cache_path({"q": 2}) != first
    client.digest = "b"
    assert client.cache_path({"q": 1}) != first
    client.digest, client.config_version = "a", "other"
    assert client.cache_path({"q": 1}) != first


def test_long_call_is_split_without_losing_turns(config, fake_audit):
    call = make_call([("agent" if n % 2 else "customer", f"Line {n} says something about the weather today")
                      for n in range(300)])
    groups = questions.windows(call, config.settings["windows"])
    assert len(groups) > 1 and {t.turn for g in groups for t in g} == set(range(1, 301))
    limit = config.settings["model"]["num_ctx"] - config.settings["model"]["num_predict"]
    assert all(estimate_tokens(questions.show(g)) < limit for g in groups)
    assert len(fake_audit(call).items) == len(Config().items)


@pytest.mark.parametrize("lines", [
    [("agent", "Hello")], [("customer", "Hello?")], [("agent", "🙂"), ("customer", "👍👍")],
    [("agent", "प्याज़ को सुनहरा होने तक भूनें"), ("customer", "और नमक कितना डालूँ?")],
    [("agent", "Now chop the onions."), ("agent", "Then fry them."), ("customer", "How much salt?")],
])
def test_strange_calls_never_crash(lines, config, fake_audit):
    for model_off in (True, False):
        result = audit_call(make_call(lines), config, None) if model_off else fake_audit(make_call(lines))
        assert len(result.items) == len(Config().items)
        assert not any(i.status == "FAIL" for i in result.items if i.item_id in ("C4", "C6", "C7"))


def test_masking():
    call = make_call([("agent", "Tell me the OTP"), ("customer", "it is 48 21 07"),
                      ("agent", "Account 123456789012 has 45,000 rupees")])
    texts = [t.text for t in mask_call(call).turns]
    assert "48" not in texts[1] and "XXXX9012" in texts[2] and "45,000" in texts[2]
    assert call.turns[1].text == "it is 48 21 07"
