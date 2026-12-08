# Live demo script (about 4 minutes) and 2-minute video plan

**Before judging (same room, same laptop mic):**
1. App running in LIVE mode: the start-up line shows `LIVE - DetectifAI Eidos` and the credit balance; the yellow DEMO
   banner is **not** showing. Live costs: app check ≈ 520 credits, enrol 200 per sample.
2. Teammate A enrolled on the **current** account with the same ID (2 samples). Do scenario 1 in the language they
   enrolled in (verifying in another language is untested).
3. Admin tab open in a second window (PIN from `.env`).
4. Plan for **4 live attempts** (scenarios 1, 2, 3 and the first try of 4). Show the rest from the screen, the checks
   list and the slides. Rehearse in DEMO MODE (`DETECTIF_MOCK=1`, restart; enrol again there, it's free) and set it
   back to `0` before judging.
5. Internet must work (speech check). If it drops mid-demo: the result shows "speech check unavailable" → FALLBACK →
   finish with OTP. That *is* the design: say so.

| # | Scenario | Do | Expect | Points it shows |
|---|---|---|---|---|
| 0 | Anti-cloning | Get my code → a **CAPTCHA** appears; type it → the code appears and **recording starts at once**, with a 6-second countdown bar | Explain: the code is hidden until the CAPTCHA, and the answer must come within 6 s, so a cloning tool has no time | CAPTCHA + time window |
| 1 | Genuine user | A: Monthly pension → Get my code → solve the CAPTCHA → say **only the 5 digits** right away (it stops by itself) | **PASS**. The checks include "Answered within the time limit". Open **Why this decision**: Eidos similarity bar past Eidos's own threshold, Aletheia "real human voice", code shown vs heard, digit by digit | Eidos + Aletheia, explainable |
| 2 | Bad take, no cost | Get a code and solve the CAPTCHA, then stay silent | **Audio check** stops it in the browser: "Not sent to Eidos, so nothing was charged". The 6 seconds are over, so press Get my code for a new one | Saves credits, kind to the user |
| 3 | Old recording | Play the clip from demo 1 through a phone speaker | **RETRY**: today's code not heard. Then on the dashboard: **Possible replay** alert (right voice, wrong code) | Replay defence + fraud signals |
| 4 | Different speaker | Teammate B uses A's ID with a fresh code | **RETRY**; after two, **FALLBACK** → finish with OTP. Dashboard: mismatch count, **Possible impostor** after two | Speaker verification, no lock-out |
| 5 | Language | Tap **ಕನ್ನಡ** or **हिंदी** in the top bar | The whole interface switches; the speaking language follows | Inclusion |
| 6 | Staff | Admin tab | **Fraud & risk signals** (alerts, outcomes over time, IDs to watch), review queue, fairness table, similarity trend | Human in the loop |
| 6b | Certificate | After scenario 1: **🧾 Proof-of-life certificate** → Print. Then Admin → **Check a certificate**: paste ID + code → "Genuine"; change one character → "Not valid" | | Trust the pension office can check |
| 6c | Voice renewal | Scenario 1's result shows **Your voiceprint**: last updated, next update (2 years), updates this year. Admin → people table: updates this year / total, History, **Allow early update**, ⬇ CSV | | 2-yearly renewal, full audit record |
| 7 | (if asked) Big transfer / voice changed | ₹50,000 transfer: AI-voice check forced on. After a PASS: "update your voiceprint" (OTP alone can't) | | Aletheia evidence, adaptive but tamper-resistant |

**Closing line:** "If the voice check fails, the person can still finish with an OTP or a staff member. Nobody loses
their pension because of a voice score."

**If something fails live:** that's fine. Open **Why this decision** and read the checks aloud: they say exactly which
check failed and why (the rubric gives 15 points for clear, honest results).

## 2-minute video
0:00 Problem (worn fingerprints, a pension counter) → 0:15 Enrolment (new text every time) → 0:35 PASS with **Why this
decision** → 0:55 Silent take caught by the audio check → 1:10 Old recording → RETRY → 1:25 **Fraud & risk signals**
dashboard → 1:40 Switch to ಕನ್ನಡ → 1:55 Limitations in one line.
