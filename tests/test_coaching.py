from auditor.coaching import agent_facts, template, write_note
from tests.conftest import make_call


class Says:
    """A fake model that always writes the same note."""
    def __init__(self, note):
        self.note = note

    def ask(self, system, prompt, schema, validate):
        try:
            return validate({"note": self.note})
        except ValueError:
            return None


def one_agent(fake_audit, good_lines, config):
    bad = good_lines[1:] + [("agent", "Tell me the OTP.")]
    return agent_facts([fake_audit(make_call(bad, call_id=str(n), agent_id="A-9")) for n in range(3)], config)[0]


def test_code_puts_the_critical_problem_first(fake_audit, good_lines, config):
    row = one_agent(fake_audit, good_lines, config)
    assert row["problems"][0]["critical"] and "3 of the 3" in template(row)


def test_notes_with_numbers_or_the_wrong_topic_are_rejected(fake_audit, good_lines, config):
    row = one_agent(fake_audit, good_lines, config)
    top = row["problems"][0]["name"]
    assert write_note(row, Says(f"Please work on {top} first. Pause before you speak."))
    assert write_note(row, Says(f"You had {top} trouble in 7 calls this week, please improve.")) is None
    assert write_note(row, Says("Please smile more on the phone, it helps customers.")) is None


def test_two_calls_are_not_a_pattern(fake_audit, good_lines, config):
    rows = agent_facts([fake_audit(make_call(good_lines, agent_id="A-9"))], config)
    assert "not enough data" in template(rows[0])
