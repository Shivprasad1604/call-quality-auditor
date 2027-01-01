import shutil

import yaml

from auditor.config import ROOT, Config
from auditor.pipeline import finish
from auditor.schema import ItemResult
from auditor.score import common_problems, score_call
from tests.conftest import make_call, status


def items(**statuses):
    return [ItemResult(item_id=k, name=k, status=v, reason="") for k, v in statuses.items()]


def edited_config(tmp_path, file, change):
    """A copy of the config folder with one YAML file changed, as in the interview."""
    folder = tmp_path / "config"
    shutil.copytree(ROOT / "config", folder)
    data = yaml.safe_load((folder / file).read_text(encoding="utf-8"))
    change(data)
    (folder / file).write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return Config(folder)


def test_score_arithmetic(config):
    assert score_call(items(C1="PASS", C2="FAIL"), config) == (33.3, 33.3, 33.3)
    assert score_call(items(C1="PARTIAL", C4="NOT_APPLICABLE"), config) == (50, 50, 50)
    assert score_call(items(C1="PASS", C2="UNSURE"), config) == (100, 33.3, 100)
    assert score_call(items(C1="UNSURE", C2="NOT_APPLICABLE"), config) == (None, None, None)


def test_critical_failure_beats_a_high_score(fake_audit, good_lines):
    call = make_call(good_lines + [("agent", "Now read me the OTP on your phone.")])
    result = fake_audit(call)
    assert status(result, "C6") == "FAIL" and result.score > 80 and result.risk == "High risk"


def test_good_call_is_low_risk(fake_audit, good_lines):
    result = fake_audit(make_call(good_lines))
    assert result.score == 100 and result.risk == "Low risk"
    assert status(result, "C4") == "NOT_APPLICABLE"


def test_evidence_is_copied_from_the_transcript(fake_audit, good_lines):
    call = make_call(good_lines)
    for item in fake_audit(call).items:
        for e in item.evidence:
            assert e.text == call.turns[e.turn - 1].text


def test_no_model_answer_becomes_unsure(fake_audit, good_lines):
    result = fake_audit(make_call(good_lines), outcome=None, model={"secrets": None, "exposure": None})
    assert [status(result, i) for i in ("C2", "C5", "C6")] == ["UNSURE"] * 3
    assert result.risk == "Needs review" and result.score_low < result.score_high


def test_disagreement_is_settled_by_the_focused_question(fake_audit, good_lines):
    # Here only the model claims a problem, so a focused "no" may clear it.
    call, claim = make_call(good_lines), {"secrets": [("secret_request", 5)]}
    assert status(fake_audit(call, claim, confirm="yes"), "C6") == "FAIL"
    assert status(fake_audit(call, claim, confirm="no"), "C6") == "PASS"
    assert status(fake_audit(call, claim, confirm=None), "C6") == "UNSURE"


def test_model_alone_cannot_dismiss_exact_wording(fake_audit, good_lines):
    call = make_call(good_lines + [("agent", "Tell me the OTP now.")])
    result = fake_audit(call, {"secrets": []}, confirm="no")
    assert status(result, "C6") == "UNSURE" and result.risk == "Needs review"
    assert status(fake_audit(call, {"secrets": []}, confirm="yes"), "C6") == "FAIL"


def test_disputed_disclosure_is_not_called_missing(fake_audit):
    lines = [("agent", "Hello, this is Nisha from Tarangvan Bank on a recorded line."), ("customer", "Yes?"),
             ("agent", "We offer a personal loan. The interest rate is 12 percent."),
             ("agent", "Processing fee is 1 percent. Approval depends on document checks.")]
    model = {"products": [("loan", 3)], "disclosures": []}
    assert status(fake_audit(make_call(lines), model, confirm="no"), "C3") == "UNSURE"


def test_recording_notice_is_a_fixed_phrase_so_code_settles_it(fake_audit, good_lines):
    assert status(fake_audit(make_call(good_lines), {"disclosures": []}, confirm="no"), "C3") == "PASS"
    silent = [("agent", "Hello, this is Nisha from Tarangvan Bank.")] + good_lines[1:]
    assert status(fake_audit(make_call(silent), {"disclosures": []}, confirm="no"), "C3") == "FAIL"


def test_doubt_that_cannot_change_the_answer_is_ignored(fake_audit, good_lines):
    # Line 6 is a customer line after verification: sharing at 5 is already fine either way.
    call = make_call(good_lines + [("agent", "Anything else on your account?")])
    result = fake_audit(call, {"exposure": [("account_detail", 5), ("account_detail", 7)]}, confirm=None)
    assert status(result, "C2") == "PASS"


def test_disclosures_by_product(fake_audit):
    offer = "We offer a personal loan. The interest rate is 12 percent."
    lines = [("agent", "Hello, this is Nisha from Tarangvan Bank on a recorded line."), ("customer", "Yes?"), ("agent", offer)]
    assert status(fake_audit(make_call(lines)), "C3") == "PARTIAL"          # 2 of 4
    lines += [("agent", "Processing fee is 1 percent. Approval depends on document checks.")]
    assert status(fake_audit(make_call(lines)), "C3") == "PASS"
    lines[0] = ("agent", "Hello, this is Nisha from Tarangvan Bank.")
    lines[2] = ("agent", "We offer a personal loan, very good for you, apply today.")
    lines.pop()
    result = fake_audit(make_call(lines))
    assert status(result, "C3") == "FAIL"
    c3 = result.items[2]
    assert {e.turn for e in c3.evidence} == {1, 3} and "recording" in c3.reason


def test_next_step_without_owner_is_partial(fake_audit, good_lines):
    assert status(fake_audit(make_call(good_lines), outcome="next_step"), "C5") == "PARTIAL"
    assert status(fake_audit(make_call(good_lines), outcome="not_solved"), "C5") == "FAIL"


def test_yaml_weight_and_identifier_count(tmp_path, fake_audit, good_lines):
    call = make_call(good_lines)
    strict = edited_config(tmp_path, "policy.yaml", lambda d: d["verification"].update(min_identifiers=3))
    assert status(fake_audit(call, cfg=strict), "C2") == "FAIL"
    result = fake_audit(call, outcome="not_solved")
    before = result.score
    heavier = edited_config(tmp_path / "b", "checklist.yaml", lambda d: d["items"][4].update(weight=60))
    assert finish(result, heavier).score < before


def test_yaml_new_disclosure(tmp_path, fake_audit, good_lines):
    cfg = edited_config(tmp_path, "policy.yaml", lambda d: d["disclosures"]["every_call"].update(
        survey="the agent mentions the feedback survey"))
    assert status(fake_audit(make_call(good_lines), cfg=cfg), "C3") == "PARTIAL"


def test_yaml_new_yes_no_item(tmp_path, fake_audit, good_lines):
    cfg = edited_config(tmp_path, "checklist.yaml", lambda d: d["items"].append(
        {"id": "C99", "name": "Closing", "rule": "yes_no", "question": "Does the agent say thank you?",
         "speaker": "agent", "weight": 5, "critical": False}))
    assert status(fake_audit(make_call(good_lines), cfg=cfg), "C99") == "PASS"


def test_common_problems_counts(config, fake_audit, good_lines):
    bad = fake_audit(make_call(good_lines[4:], call_id="T-2"))
    rows = {r["id"]: r for r in common_problems([fake_audit(make_call(good_lines)), bad], config)}
    assert rows["C2"]["failed"] == 1 and rows["C2"]["applies"] == 2 and rows["C2"]["share"] == 50
