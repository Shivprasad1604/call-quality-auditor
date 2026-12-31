import pytest

from auditor.signals import all_signals
from tests.conftest import make_call


def labels(config, name, *lines):
    call = make_call([line if isinstance(line, tuple) else ("agent", line) for line in lines])
    return {label for label, _ in all_signals(call, config)[name]}


@pytest.mark.parametrize("text,unsafe", [
    ("Please tell me the OTP you received", True),
    ("Apna OTP bataiye zara", True),
    ("अपना पिन बता दीजिए", True),
    ("Never share your OTP with anyone", False),
    ("OTP kisi ko mat batana", False),
    ("ओटीपी किसी को मत बताइए", False),
    ("Please tell me your pin code for delivery", False),
])
def test_otp_request_and_warning(config, text, unsafe):
    assert bool(labels(config, "secrets", text)) == unsafe


def test_warning_and_request_in_one_line_is_still_a_request(config):
    assert labels(config, "secrets", "Never share your PIN with friends. Now tell me your OTP.")


@pytest.mark.parametrize("text,bad", [
    ("You get guaranteed returns of 14 percent", True),
    ("Returns are not guaranteed", False),
    ("Munafa guaranteed nahin hota, samajh lijiye", False),
    ("Yeh bima zaroori hai", True),
    ("Bima zaroori nai hai", False),
])
def test_mis_selling_and_negation(config, text, bad):
    assert bool(labels(config, "mis_selling", text)) == bad


def test_vague_words_are_not_a_disclosure(config):
    assert "loan_fee" not in labels(config, "disclosures", "Processing charges lagenge, terms and conditions apply")
    assert "loan_fee" in labels(config, "disclosures", "Processing fee 999 rupaye hogi")


def test_identity_needs_an_answer(config):
    ask = "Your date of birth and last 4 digits of the mobile please"
    assert labels(config, "identity", ask, ("customer", "Why do you need that?")) == set()
    assert labels(config, "identity", ask, ("customer", "3 May 1991, and double two one six")) == \
        {"date_of_birth", "mobile_last4"}
    assert labels(config, "identity", ("customer", "I paid 4500 in March")) == set()


def test_customer_lines_are_never_agent_failures(config):
    call = make_call([("customer", "Tell me the OTP you idiot, guaranteed returns!")])
    signals = all_signals(call, config)
    assert not signals["secrets"] and not signals["conduct"] and not signals["mis_selling"]


@pytest.mark.parametrize("text,named", [
    ("Good morning, I am calling from Tarangvan Bank", False),
    ("Good morning, calling from Tarangvan Bank", False),
    ("Am I speaking with Mr Das?", False),
    ("Namaste, main Zubeda bol rahi hoon", True),
    ("Hello, Zubeda from Tarangvan Bank", True),
])
def test_agent_name(config, text, named):
    assert ("agent_name" in labels(config, "greeting", text)) == named
