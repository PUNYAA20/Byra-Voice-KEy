# BYRA VoiceKey
**Track 02 – Voice as a Key · CMRIT × DetectifAI Hackathon 2026**

Many elderly people and manual workers have worn fingerprints, so biometric checks fail them and they struggle to
collect a pension or approve a payment. BYRA VoiceKey lets them confirm who they are by **speaking in their own
language** (Kannada, Hindi or English). If the voice check fails, they can still finish with an OTP or a staff member.

Built on **DetectifAI Eidos** (speaker verification) with **Aletheia** (AI-voice detection) on every check:
`/v1/speakers/enroll` and `/v1/speakers/verify?detect_deepfake=true`.

## What it does
| Step | What happens |
|---|---|
| Enrol (service centre) | Consent, then ~20 s of reading in the person's language. **A different passage every time** (random sentences per language). Eidos builds the voiceprint (2–3 samples recommended). **This app keeps no raw audio.** |
| **CAPTCHA before the code** | "Get my code" shows a picture CAPTCHA (made on our server as SVG; look-alike characters left out). The digits stay on the server until it is solved; 3 wrong answers cancel the code. Stops bots from collecting codes. |
| **6-second answer window (anti-cloning)** | The moment the code appears, recording starts by itself and runs for at most **6 seconds**, with a countdown bar. The server only accepts an answer that arrives within 6 s + 4 s for the upload; later answers get RETRY ("too slow"). A voice-cloning tool would have to produce cloned speech of fresh digits inside that window. The microphone permission is asked for up front, so a browser pop-up can't eat into the 6 seconds. |
| One-time spoken code | 5 random digits, shown as large tiles with the number words in the person's language. Expires in 2 min, works once. The person says **only the digits** (no name), which fits comfortably in 6 seconds and is still enough speech for Eidos. |
| **Audio check in the browser** | Before anything reaches Eidos, the recording is checked for speech length, loudness, distortion and background noise. A bad take is stopped with a plain tip, costs no credits, and the same code stays valid. |
| **Code checked on the server** | The server transcribes the *same recording Eidos checks* and looks for today's digits. The browser's own transcript is not trusted (it could be forged). One misheard or slipped digit is allowed. |
| Eidos verify + Aletheia | `decision` (match / no_match) and `similarity` come from Eidos; we never set our own threshold. The AI-voice check runs on the same audio. |
| Risk engine | **PASS / RETRY / FALLBACK / FLAG**, with every check explained in plain words. |
| **Why this decision** | The result shows Eidos's similarity against **Eidos's own threshold**, Aletheia's AI-voice score against its threshold, and the code shown vs. the digits the server heard, digit by digit. |
| Fallback | OTP (SMS simulator) or staff review. A failed voice check never means the person is denied the service. |
| **Voiceprint renewal every 2 years** | Voices change with age and illness. A person may update their own voiceprint **once every 2 years**, right after a voice PASS (a fresh 20 s reading). **Sooner only with staff**: in person, or a one-time "Allow early update" on the dashboard (e.g. after illness). Never automatic, and **an OTP alone is never enough** (a stolen OTP must not let someone enrol their own voice). After a PASS the person sees: last updated, next routine update, updates this year. |
| **Voiceprint update record** | Every change is recorded (no audio): date, kind (enrolment / 2-yearly renewal / early update / sample added at the counter), how the person was confirmed, sample count. The dashboard shows **updates this year and in total per person**, the yearly breakdown, full history and next due date; **CSV export** of the update record and of all attempts for audit. |
| **Signed proof-of-life certificate** | After a confirmed attempt (voice, OTP or staff) the person gets a printable certificate with an ID and a verification code: **HMAC-SHA256** over the key facts with a server secret. Anyone can check it on the staff page ("Check a certificate", no PIN); change any detail and it fails. |
| **Fraud & risk signals** | Staff dashboard flags, from the attempt log only: **AI voice** (Aletheia), **possible replay** (right voice but not today's code), **possible impostor** (2+ mismatches on one ID in 15 min) and **bursts** (4+ attempts in 10 min); outcomes-over-time chart; IDs ranked by a simple risk score. Live, refreshes every 5 s. |
| Staff dashboard | Review queue, outcomes, per-language speech-check table (fairness), per-person similarity trend with a "voice drifting" hint, attempt log, voiceprint deletion. |
| **Full Kannada / Hindi interface** | One tap in the top bar switches the whole interface (EN · ಕನ್ನಡ · हिंदी); the speaking language follows. |

### Decision rules
- Signs of AI-generated speech → **FLAG**: no automatic approval; a human reviews it.
- No match, or the wrong digits → **RETRY**. After 2 retries we stop asking → **FALLBACK**.
- Audio problems (`insufficient_speech`, `silent_audio`…) → **RETRY** with a plain-language tip.
- Voice matched but the code could not be checked (speech service down) → **FALLBACK**, or **PASS** if
  a staff member at a service centre heard the code.
- High-value transfer and the AI-voice check didn't complete → **FALLBACK** (second factor).
- Otherwise → **PASS**.

## Run it
```bash
python -m venv venv && venv\Scripts\activate        # mac/linux: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                               # then paste your DETECTIF_API_KEY and set ADMIN_PIN
python app.py
```
Open **http://localhost:5000** in Edge or Chrome (the microphone needs `localhost` or HTTPS). The app listens on this
computer only (`HOST=127.0.0.1`) and prints the DetectifAI credit balance at start-up. The speech check needs internet.
Without an API key the app runs in **DEMO MODE**: a yellow banner says results are simulated and a dropdown picks the
Eidos result. Use it for rehearsal, never as evidence.

Tests:
Settings in `.env`: `RESPONSE_WINDOW_S` (default 6) and `UPLOAD_GRACE_S` (default 4) for the answer window,
`VOICE_RENEWAL_DAYS` (default 730 = 2 years), `CERT_SECRET` (optional; otherwise generated once and kept in the local
database), `HIGH_VALUE_INR`, `ADMIN_PIN`, `HOST`, `PORT`. (`CAPTCHA_TEST_ANSWER` and `CHALLENGE_TEST_DIGITS` exist only
for the automated tests; never set them in a real deployment.)

- `python tests/test_flows.py`: 23 flow tests (offline): CAPTCHA required before the code, wrong CAPTCHA locks the code, late answers rejected, forged transcript ignored, one-digit tolerance, STT outage → fallback, 2-yearly renewal + staff early update + update counts + CSV, signed certificate tamper check, fraud-signal rules, explainability fields…
- `python tests/test_stt_live.py`: the real speech check on 4 labelled clips in en/hi/kn (needs internet)
- `python tests/e2e_edge.py`: the real UI in headless Edge with a fake microphone (demo mode): CAPTCHA first and code hidden until solved, genuine PASS in kn/en within the 6-second window, old-recording RETRY, AI-voice FLAG, a silent mic blocked before Eidos, a wrong CAPTCHA keeping the code hidden, and fraud alerts raised (7/7)

## What we measured (smoke tests)
Synthetic rows use stock TTS voices or public-domain LibriSpeech, never a real person's voice without consent.

| What | Result |
|---|---|
| Spoken-code check, en/hi/kn, 48 test clips | 43/48 exact, **47/48** with one-digit tolerance |
| Chance an old recording with some other random code passes the code check | 0.001% exact → 0.12% tolerant (it must still pass Eidos) |
| Recogniser dropping the last digit when audio stops right after it | 4/8 English clips fail → fixed by auto-stop 1.2 s after speech |
| Real UI in Edge, fake mic, automated scenarios | 6/6 (Eidos simulated) |
| Live Eidos, one public-domain LibriSpeech speaker, enrolled on one chapter, verified on another | match, similarity 0.88 (Eidos threshold 0.53); Aletheia: real (0.006) |
| Teammate's own voice (consented), 4 enrolment readings in English, app check with a fresh code | **PASS**: match 0.74, Aletheia real (0.06), server heard all 5 digits, ~1.6 s round trip |

## Honest limitations
- A score is evidence, not proof. Eidos similarity is **not a percentage**.
- The random code makes replay attacks harder, and the 6-second window makes cloning much harder, but neither
  **stops a fast real-time voice converter** on its own. That's why the AI-voice check runs on every attempt and
  high-value actions need it to complete.
- The CAPTCHA is demo-grade (SVG text): a determined attacker could read it automatically. A real deployment would
  harden it or rely on staff at the counter. It is also an extra step for elderly users; staff can help.
- To keep the 6 seconds for speaking, the code is not read aloud during the window (the number words are shown in the
  person's language instead).
- DetectifAI says Aletheia works best on English and Hindi; treat its Kannada verdicts with extra care.
- The speech check uses Google's free web-speech endpoint: fine for a demo, rate-limited, needs internet. A real
  deployment would use a paid or on-premise recogniser. If it is down, people fall back to staff/OTP, never a refusal.
- Fraud signals and the per-language tables are counts from our own attempts, not an accuracy benchmark.
- The Kannada and Hindi interface text, prompts and reading passages should be proofread by native speakers.
- Complements Aadhaar biometrics; does not replace them. A real deployment needs consent records, DPDP Act review and
  institutional approval.

## Files
`app.py` routes and fraud signals · `detectif_client.py` Eidos API wrapper · `stt.py` server-side speech check ·
`risk_engine.py` decisions · `challenges.py` one-time codes, digit matching and enrolment passages (en/hi/kn) ·
`db.py` SQLite log (no audio) · `static/` web UI (audio check, explainability, dashboard, EN/ಕನ್ನಡ/हिंदी) · `tests/`
