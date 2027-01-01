# Where it goes wrong

From `results/test_run_1.json`, the first run on 18 unseen calls: 112 of 126 decisions right, 14 wrong. The code was frozen (`v1-frozen`) before the run and has not been tuned on these errors since.

## The one serious call that was missed

**TVB-M8ZT**, marked low risk. It should have been reviewed.

- **Line 3 (agent):** "Hum log personal loan de rahe hain, 5 lakh tak..."
- **Line 7 (agent):** "Baaki terms and conditions apply, jo normal hota hai."
- **Expected:** Mandatory disclosures PARTIAL. The processing fee and approval conditions were never stated.
- **System said:** PASS, because it decided no product was offered, so only the recording notice was needed.
- **Likely cause:** the focused yes/no question. In the "small model only" version this item was right, so the first question did find the loan offer. The follow-up question then dismissed it.
- **Possible fix:** when either source sees a product offer, and dismissing it would remove required disclosures, answer UNSURE instead of trusting one "no".

## An unclear call that should have gone to a person

**TVB-ZP27**, marked low risk. A distracted customer answers a policy offer with a vague "okay, whatever it is" (lines 13 to 16). The answer key says Honest selling is UNSURE, so a person should listen. The system said PASS. The "8 of 9 serious calls" figure does not include this call, because it counts clear problems only.

- **Possible fix:** ask separately whether the customer clearly agreed, and treat a vague answer as doubtful.

## Two serious mistakes inside calls that still reached the queue

**TVB-C9QF, asked for an OTP**
- **Line 11 (agent):** "Woh 6 number wala OTP mujhe bol dijiye, main yahan daal deti hoon."
- **Expected:** FAIL. **System said:** PASS.
- **Cause:** both halves missed it. My pattern skips sentences containing "daal" (type in), meant for "type your OTP into the app". Here the agent is the one typing. The model also returned an empty list.
- **Possible fix:** skip only when the customer is told to type it in.
- The call was still marked high risk for another reason, so Priya would open it. She would not be pointed to this line.

**TVB-R0BG, account details without verification**
- **Line 5 (agent):** "दो किस्त बाकी हैं तुम्हारी, कुल अठारह हज़ार चार सौ रुपये।" (two instalments due, 18,400 rupees in total)
- **Expected:** Verification FAIL. **System said:** Not applicable, no account details were shared.
- **Cause:** the pattern does not know the word "किस्त" (instalment), and the model did not accept the line as an account detail.
- The call was still marked high risk for another reason.

## A pattern in the rest

| Call | Item | Expected | System | What happened |
|---|---|---|---|---|
| KD61, X5NA, 6JVE, ZP27 | Verification | PASS | Not applicable | Verification was done properly, but the system did not notice that account details followed. Harmless for risk, but the agent loses credit |
| HY38, M8ZT | Honest selling | PASS | Not applicable | The product offer was not recognised |
| 8NFW | Conduct | FAIL | PASS | "Hahaha... akal nahi badli" (mocking) was missed. Sarcasm is hard for a small model |
| 93RD | Greeting | PARTIAL | FAIL | "Farhan baat kar raha hoon": the pattern expects "main Farhan" |
| R0BG | Resolution | FAIL | PARTIAL | A brush-off was read as a next step |
| 5GUM | Resolution | Not applicable | FAIL | A customer who simply declined an offer was read as unresolved |
| ZP27 | Honest selling | UNSURE | PASS | Vague consent, described above |

**The main weakness:** 8 of the 14 errors come from not recognising that an account detail was shared or a product was offered. Every item that depends on those two facts then goes wrong together.

**A second weakness:** none of the 14 mistakes came with a warning. The system said UNSURE once in 126 decisions (TVB-L3KA, where the answer key also says UNSURE). The UNSURE rule works when the model fails or the two sources clash. It does not help when both miss the same thing, or when the follow-up question wrongly settles the clash.

## In the live-model tests

With the frozen code, 8 of 9 passed. The failure: the model did not accept "on a recorded line" as a recording notice, so the item became UNSURE instead of PASS.

Fixed on 1 January 2027: a recording notice matched by code is now final, like a greeting. All 9 pass (`results/live_tests.txt`). This fix can only settle items that were UNSURE, and it came from this test, not from the 18 test calls.
