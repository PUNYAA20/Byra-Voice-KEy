# Reddit post draft (r/speechtech or r/developersIndia)
Rewrite this in your own words before posting (the guide requires it). Replace every [bracket] with your real results
and add a demo clip. Don't quote the synthetic-voice numbers as accuracy on real people.

**Title:** We built a voice login for people whose fingerprints don't scan, then tried to break it ourselves

At biometric counters, elderly people and manual workers often fail fingerprint scans because years of work have
worn their fingerprints down. When that happens, collecting a pension turns into repeat visits.

For the CMRIT × DetectifAI hackathon we built **BYRA VoiceKey** on DetectifAI's **Eidos** (speaker verification) and
**Aletheia** (AI-voice detection):
- Enrolment: ~20 s of reading in Kannada, Hindi or English, once, at a service centre, with consent. No raw audio kept.
- Verification: say your name and a 5-digit one-time code. Eidos checks the voice; Aletheia checks the same audio for
  signs of AI generation; our server transcribes the recording to confirm today's code was said.
- It also works as a **basic phone call**: 8 kHz audio streamed live to DetectifAI, which gives an early voice decision
  while the person is still speaking.
- A risk engine turns everything into PASS / RETRY / FALLBACK / FLAG and explains each check in plain words.
- If voice doesn't work, the person uses an OTP or a staff member. Nobody is refused because of a score.

**Things we got wrong first and fixed:**
- Our first version let the *browser* report what was said. Anyone could send the right digits with one request. We
  moved the check to the server, on the same recording Eidos sees.
- The speech recogniser often dropped the last digit when the recording stopped right after it (4 of 8 English test
  clips). Auto-stopping ~1 s after the person goes quiet fixed it.
- Allowing one misheard digit took our code-check pass rate from 90% to 98% on test clips in three languages, while an
  old recording with a different code still fails ~99.9% of the time (and must still pass Eidos).
- We tried audio fingerprinting to catch replays. It caught re-uploaded files but **not** the same audio played
  through a speaker, so we dropped it.

**Real results with our own voices:** a teammate enrolled with four readings and then verified through the app with
a fresh code: PASS, similarity 0.74 (Eidos's own threshold is 0.53), AI-voice check "real", all five digits heard
correctly, about 1.6 s. Over a simulated 8 kHz phone line, a public-domain test speaker still matched (0.66, down from
0.88), but Eidos waited for about 10 s of speech before deciding. [add: impostor result, Kannada result, phone call with
your own voice]
**What didn't work:** [fill in honestly]
**What we learnt:** a random code stops a simple replay but not a live voice clone, so voice is one layer of security,
never proof on its own.

Demo: [video link] · Code: [repo link] · Built on platform.detectif.ai
