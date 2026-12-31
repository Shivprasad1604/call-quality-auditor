"""Connects the steps: signals -> model -> decisions -> score."""
import time
from datetime import datetime, timezone

from auditor.decide import decide_item
from auditor.facts import Collector
from auditor.model_client import ModelClient, ModelError
from auditor.schema import AuditResult
from auditor.score import risk_and_reason, score_call
from auditor.signals import all_signals, found


def connect(config, use_cache=True, model=None):
    """Return (client, error message). The client is None when Ollama cannot be used."""
    client = ModelClient(config, use_cache, model)
    try:
        client.check()
        return client, ""
    except ModelError as error:
        return None, str(error)


def add_notes(items, call, config):
    """The customer reading out a code is not an agent failure, but a reviewer should know."""
    pattern = config.signals["customer_reads_code"]
    lines = [t.turn for t in call.turns if t.speaker == "customer" and found(pattern, t.text)]
    for item, setting in zip(items, config.items):
        if setting["rule"] == "secrets" and lines:
            item.note = f"The customer read out a secret code (line {lines[0]})."


def finish(result, config):
    """Work out score, range, risk and reason from the item results."""
    result.score, result.score_low, result.score_high = score_call(result.items, config)
    result.risk, result.main_reason, result.main_item = risk_and_reason(
        result.items, result.score, result.score_low, config)
    return result


def audit_call(call, config, client, mode="both"):
    started = time.perf_counter()
    if client:
        client.reset_counts()
    collector = Collector(call, config, all_signals(call, config), client, mode)
    facts = collector.collect()
    items = [decide_item(item, facts, call, config) for item in config.items]
    add_notes(items, call, config)
    result = AuditResult(
        call=call, items=items, mode=mode, model=client.model if client else "none (code checks only)",
        source="saved" if client and client.cached else "live",
        audited_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        seconds=round(time.perf_counter() - started, 2), errors=collector.errors,
        model_calls=client.calls if client else 0, prompt_tokens=client.prompt_tokens if client else 0,
        output_tokens=client.output_tokens if client else 0)
    return finish(result, config)
