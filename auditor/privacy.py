"""Hides long numbers and secret codes before anything is shown or published."""
import re

SECRET_WORDS = re.compile(r"\b(otp|pin|cvv|password|passcode)\b|ओटीपी|पिन|सीवीवी|पासवर्ड", re.IGNORECASE)
LONG_NUMBER = re.compile(r"(?<![\d.,₹])\d(?:[ -]?\d){7,}(?![\d,])")
SHORT_CODE = re.compile(r"(?<![\d.,₹])\d(?:[ -]?\d){2,7}(?![\d,]| ?(?:rupees|rupaye|rs|रुपये))", re.IGNORECASE)


def mask_call(call):
    """Return a copy of the call with sensitive numbers hidden."""
    copy, previous = call.model_copy(deep=True), ""
    for turn in copy.turns:
        original = turn.text
        # A code usually sits in the same line as the word OTP, or in the reply to it.
        if SECRET_WORDS.search(original) or (SECRET_WORDS.search(previous) and turn.speaker == "customer"):
            turn.text = SHORT_CODE.sub("****", turn.text)
        turn.text = LONG_NUMBER.sub(lambda m: "XXXX" + re.sub(r"\D", "", m[0])[-4:], turn.text)
        previous = original
    return copy


def mask_result(result):
    """Mask the transcript, then copy every evidence line again from the masked version."""
    copy = result.model_copy(deep=True)
    copy.call = mask_call(result.call)
    for item in copy.items:
        for evidence in item.evidence:
            evidence.text = copy.call.line(evidence.turn).text
    return copy
