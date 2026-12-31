import yaml

from auditor.config import ROOT, Config
from evaluation.capacity import plan
from evaluation.metrics import compare, summary
from tests.conftest import make_call


def test_unsure_is_never_counted_as_correct():
    s = summary([("FAIL", "UNSURE"), ("FAIL", "FAIL"), ("PASS", "FAIL"), ("PASS", "PASS")])
    assert (s["correct"], s["wrong"], s["unsure"]) == (2, 1, 1)
    assert (s["real_problems"], s["problems_found"], s["flagged"]) == (2, 1, 2)


def test_missed_serious_call_is_reported(fake_audit, good_lines):
    result = fake_audit(make_call(good_lines))
    labels = [{"call_id": "T-1", "item_id": i.item_id, "expected_status": i.status, "evidence_turns": "5", "reason": ""}
              for i in result.items]
    assert compare([result], labels)["serious_missed"] == []
    labels[1]["expected_status"] = "FAIL"
    m = compare([result], labels)
    assert m["serious_missed"] == ["T-1"] and m["overall"]["wrong"] == 1


def test_capacity_arithmetic():
    mode = {"seconds_median": 30, "seconds_mean": 43.2, "calls": 10, "serious_in_queue": 4, "good_marked_high_risk": [],
            "good_sent_to_review": ["x"], "model_calls": 100, "prompt_tokens": 900, "output_tokens": 100}
    result = plan({"modes": {"both": mode}, "hardware": "h", "model": "m", "split": "dev"}, 5000)
    assert result["workers"] == 15  # 20000/86400 x 43.2 / 0.7 = 14.3
    assert result["reviews_per_day"] == 10_000


def test_docker_downloads_the_configured_model():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    assert compose["services"]["get-model"]["entrypoint"][-1] == Config().settings["model"]["name"]
