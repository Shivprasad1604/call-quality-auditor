# Demo script (3 to 5 minutes)

Before recording: start with the graphics card, `docker compose -f docker-compose.yml -f docker-compose.gpu.yml up`, open http://localhost:8000, and check one call so the model is loaded. Without the card a check takes several minutes, so cut the wait from the video and say so.

**0:00 The problem.** "A bank gets 20,000 calls a day. The quality team listens to about 2%. Priya is a quality analyst. She does not need another score. She needs to know which call to open first, why, and which line to read."

**0:30 Audit overview.** Open the home page. "Calls are ranked. Serious problems come first, even if the average score is high. Open the arrow on a row to see the lines to read." Point at a call with a range: "The system was not sure here, so it shows a range and asks a person."

**1:10 One Hinglish call.** Filter Language to Hinglish and open TVB-H2K6. "The agent says life insurance is zaroori for the loan. That is mis-selling under our policy. The line on screen is copied from the transcript by code. The model cannot invent a quote." Click a red bar in the timeline: it jumps to that line. Press **J** for the next finding. Press **Change decision** once: "Priya decides. Her answer is saved next to the system's answer, never over it."

**2:00 A new call, live.** Click **New audit** and paste a short call you make up on the spot. "This runs on my laptop with an open 4B model. Nothing leaves this computer." Open the result.

**3:00 Model evaluation.** Open the page. Read the real numbers: 112 of 126 right, 14 wrong, 8 of 9 serious calls found. "The test calls were locked before the first run."

**3:30 One failure.** Open TVB-M8ZT, the serious call it missed (see `docs/ERRORS.md`). Say what it got wrong and why.

**4:00 The decision I am proud of.** "The small model reads, the code decides. The model only answers which line contains something. Code checks the line exists, applies the policy and does the maths. When it is still in doubt, a person gets the call."

**4:30 Close.** "Next I would test on real calls labelled by real analysts."
