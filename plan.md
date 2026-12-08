# BYRA VoiceKey (formerly EIDOS VoiceKey): build plan (smoke-tested)

Track 02 *Voice as a Key* · CMRIT × DetectifAI · Round 1 at **4:00 PM today (25 Nov)**, final round tomorrow 9:00 AM.
Base: `eidos-voicekey.zip` (Flask, Eidos enrol/verify, one-time spoken code, risk engine, OTP/staff fallback, admin).

> Rule used for this document: an approach goes into the plan only after a smoke test on **this laptop** with
> labelled audio. Untested ideas are listed separately with the reason they weren't tested. All test audio is either
> stock Microsoft neural TTS voices (not clones of anyone) or public-domain LibriSpeech read speech, and is labelled
> as such. No team member's voice was used. **Synthetic test voices are stand-ins: re-run on teammates' real voices
> before quoting any number.**

---

## Status (updated 25 Nov, build session 1)

| Item | State | Evidence |
|---|---|---|
| Server-side spoken-code check (A2) + tolerant match (A6) + auto-stop (A7) | **Built** | 17/17 flow tests; 4/4 live STT clips; clean-venv install from `requirements.txt` OK |
| Phone-call mode on DetectifAI live stream (C2) | **Built**, demo-mode tested | E2E in headless Edge 4/4 (app PASS kn, replay RETRY hi, phone PASS en, phone AI-voice FLAG kn). WebSocket reachable from this network (2 s connect, browser Origin accepted, bad token → documented 4401). **Live accuracy at 8 kHz still untested (needs key)** |
| Controlled voiceprint refresh (D2) | **Built**, mock-tested | refresh rules test: PASS → allowed once; OTP-only → 403; staff in-person → allowed |
| Dashboard: speech-check by language × channel, similarity trend + drift hint | **Built** | admin test |
| README / DEMO_SCRIPT / REDDIT draft | **Updated** | real numbers from this plan; placeholders left for real-voice results |
| Live DetectifAI smoke test, **core** (enrol + C1 + C2 + B3 on genuine) | **Done** (session 2, 25 Nov 14:03). 1,258 credits; **3,742 left** | C1 REST verify: match 0.88 (thr 0.53), Aletheia real 0.006. **C2 8 kHz stream: match 0.66, decided at 10.2 s speech (early=true), Aletheia real 0.014, 535 credits.** Real `/v1/streams` record shape = what `stream_to_eidos` reads. Impostor / standalone Aletheia / Noesis skipped to save stage credits (`--core`). Raw: `research/live_exp/api_smoke.json` |
| Real teammate enrolled + first real-voice check | **Done** (14:27–14:31) | "KING", English, 4 samples (800 credits). App check: **PASS**, match 0.74 (thr 0.53), Aletheia real 0.06, digits heard right, 1.6 s. **2,422 credits left = 4 live attempts on stage**; rehearse in DEMO MODE from now |
| Credit balance at startup | **Done** (session 2) | live start prints "3742 available (~7 app checks or ~6 phone calls)", warns under 1,100 |
| Submission zip (no git) | **Done** (session 2) | `BYRA_VoiceKey_submission.zip`: 45 files, 0.6 MB; no `.env`, venv, db or test audio; key scan clean |
| App listens on this laptop only | **Done** (session 2) | `app.py` binds `HOST` (default `127.0.0.1`); LAN address refused in test; warns at startup if `ADMIN_PIN` is `1234` or `HOST` isn't local. 17/17 flow, E2E 4/4 |
| Phone-mode fix from live test | **Done** | Docs (`/docs/live-call-streams/`): verify reads from 3 s, every 2 s, decides early only when clear, else at 15 s or at hang-up with ≥ 3 s speech. App now won't auto-hang-up before 3.5 s of voice; `no_verification_result` → RETRY with a plain tip. 17/17 flow tests |
| Project venv | **Done** (session 2) | `eidos-voicekey\venv` from `requirements.txt`; 17/17 flow + 4/4 live STT re-run and passing |
| `.env` hidden from Claude | **Done** (session 2) | `.claude/settings.json` denies Read/Edit of `.env`, `.env.local`, `.env.*.local` |
| Round 1 slides (12) | **Drafted** (session 2) | https://claude.ai/artifact/756CXdZD5ynGyp5HAX469R. Placeholders: team name/members, live-results row |
| Git repo | **Blocked: git not installed** | `winget install Git.Git`, then `git init` in `eidos-voicekey` |

Run the app: `cd eidos-voicekey && python app.py` (DEMO MODE until `.env` has a key).

## 0. TL;DR: what to build

1. **Move the spoken-code check to the server** (browser records 16 kHz WAV → server STT → tolerant digit match).
   Today the browser sends its own transcript, so anyone can POST the right digits and the "fresh code" check is
   cosmetic. Tested end to end in Edge on this laptop. *(Score 74/100, the highest of all STT options.)*
2. **Tolerant digit matching (edit distance ≤ 1).** 90% → 98% pass on en/hi/kn; replay risk goes from 0.001% to 0.12%
   and the clip must still pass Eidos voice match.
3. **Keep the second of trailing silence** in recordings. Without it, the recogniser dropped the last digit in 4/8
   English clips.
4. Live-call **phone mode** on DetectifAI's `/v1/stream` (8 kHz G.711, Eidos early verdict + Aletheia on one stream)
   as the feature-phone story. Built and E2E-tested in demo mode; **live 8 kHz accuracy pending the API key**.
5. Controlled voiceprint refresh (voice PASS or staff in person only, never OTP alone).
6. Don't build: audio-fingerprint replay detection (misses real speaker→mic replay), Vosk, IndicConformer, a real IVR.

---

## 1. Constraints found while testing (these shape everything)

| Constraint | Evidence | Consequence |
|---|---|---|
| **Smart App Control is enforcing** on this laptop | `scipy` DLL: *"An Application Control policy has blocked this file"*. `numpy`, `soundfile`, `aiohttp`, `ctranslate2`, `onnxruntime`, `av`, `tokenizers` load fine | No scipy. Audio maths in numpy only (see `research/audio_utils.py`). Test every new native package with `research/probe.py` before relying on it |
| **Slow network**: ~0.5 MB/s (5 MB in 10.5 s) | measured | No multi-GB model downloads at the venue. Whisper-small (480 MB) ≈ 16 min. Pre-download anything big tonight |
| **Only Edge is installed** (no Chrome) | filesystem | The base README assumes Chrome's speech recogniser. Edge's recogniser returned nothing in a headless probe (inconclusive). Another reason to move STT to the server |
| Python 3.14.7 | `python --version` | Base app passes **11/11** of its own tests on 3.14 (mock mode) |
| **DetectifAI credits are expensive** | pricing page: verify 500, enrol 200, deepfake 2/s (min 20). New account 5,000 | ≈10 verifies per 5,000 credits. Rehearse in DEMO MODE; save live calls for judging |
| MCP "free trial without an account" **does not work** | `platform.detectif.ai/mcp` → `missing_api_key` | Every API call needs the key; budget it |
| Aletheia "works best on English and Hindi" | deepfake docs | Don't oversell the AI-voice check on Kannada; show it as evidence, not proof |
| Eidos has no numeric threshold; similarity −1…1, not a percentage | speaker docs | Base already does this right: decide on `result.decision` only |
| Enrol needs 15–60 s (≥10 s speech); verify needs 3–60 s (≥2 s speech); max 5 samples/speaker | docs | Base limits already match |

---

## 2. How approaches are scored

Each approach is rated 0–5 on the hackathon's own criteria, weighted the same way the judges weight them:

| Criterion | Weight |
|---|---|
| Good use of Aletheia/Eidos | 30 |
| Real-world usefulness | 30 |
| Works live in the demo (incl. this laptop/network) | 25 |
| Clear, honest results | 15 |

`score = Σ(rating × weight) / 5` → 0–100. "Smoke result" is what actually happened; "Cost" is build time today.

---

## 3. Tested approaches and scores

### A. Checking that the person said today's code (STT)

| # | Approach | Smoke result | Use | Real | Live | Honest | **Score** | Cost | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| A1 | **Browser Web Speech API** (current base) | Edge headless: API present, recognition started, **0 text in en/hi/kn** (inconclusive). Transcript is supplied by the client, so it **can be forged with one POST** | 2 | 2 | 2 | 2 | **40** | 0 h | Replace |
| A2 | **Server STT (Google Web Speech via `SpeechRecognition`) + browser 16 kHz WAV** | Synthetic en/hi/kn, clean and 8 kHz phone line: **43/48 exact (90%)**, ~1.0–1.6 s/clip. E2E in Edge with fake mic → WAV → Flask → STT: **2/3 exact, 3/3 tolerant** (I picked the hardest clips on purpose) | 3 | 4 | 4 | 4 | **74** | 1.5 h | **Build** |
| A3 | Server STT, **faster-whisper small** (offline, CPU) | Stack installs and loads under Smart App Control (ctranslate2, onnxruntime, av OK). **Model download stalled at 192/480 MB** twice (HF xet backend, then plain HTTP) on this network. Not measured | – | 3 | 1 | – | – | 1 h + download | **Reject for the venue**; revisit only if pre-downloaded at home (Whisper is also known-weak on Kannada) |
| A8 | **DetectifAI Noesis transcript** as the code checker (more DetectifAI use) | Docs: en/hi/Hinglish only (**no Kannada**), result takes ≈ the clip's length (replayed in real time), 100 credits per started minute. One Hindi probe queued in `api_smoke.py` | 4 | 2 | 2 | 4 | ~56 (docs) | 1 h | Probe only; likely not adopted (fails the Kannada user) |
| A4 | Vosk offline | not run: **no Kannada model** exists | – | – | – | – | – | – | Reject |
| A5 | AI4Bharat IndicConformer | not run: NeMo/torch stack (GBs) at 0.5 MB/s is 1 h+ just to download | – | – | – | – | – | – | Roadmap |
| A6 | **Tolerant matcher** (edit distance ≤ 1 over the 5 digits), on top of A2 | **47/48 (98%)** vs 43/48 exact. en 16/16, hi 15/16, kn 16/16. Chance a clip with some *other* random code passes: 0.001% → **0.12%** (and it must still pass Eidos) | 3 | 5 | 5 | 4 | **84** | 0.3 h | **Build** |
| A7 | **Trailing-silence padding** (keep recording ~1 s after the last digit) | Without it, English exact pass was **4/8** (last digit dropped); with it **8/8** | – | 4 | 5 | 3 | (fix) | 0.1 h | **Build** (set min record time / auto-stop on 1 s silence) |

Details: Google failures were always one digit duplicated or dropped (e.g. `9 9 3 5 1` heard as `9 3 5 1`; `7 5 2 9 1`
heard as `7 5 5 2 9 1` on the phone line). The "free" Google endpoint is the Chromium developer key: fine for a
hackathon demo, rate-limited and not for production. Say so in the README.

### B. Replay and splice defence

| # | Approach | Smoke result | Use | Real | Live | Honest | **Score** | Cost | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| B1 | **One-time 5-digit code, 2-min TTL, single use** (base) | Base tests pass (reuse → RETRY, wrong digits → RETRY). Only meaningful once A2 makes the check server-side | 3 | 4 | 5 | 4 | **78** (with A2) | 0 h | Keep |
| B2 | **Landmark audio fingerprint store** of past attempts (hashes only, no audio) | Exact digital re-submit: score **1.01–1.08** ✔. Digital splice from 3 old clips: **0.49–0.83** ✔. Same clip played **speaker→mic: 0.08–0.17** ✘ (same as genuine 0.05–0.50). Over phone: ✘ | 1 | 2 | 3 | 3 | **42** | 1 h | **Reject**: only stops digital injection, which A2+B1 already block for whole clips |
| B3 | Aletheia via `detect_deepfake=true` on verify | *pending live API test* | | | | | | | |
| B4 | Loudspeaker-replay heuristics (low-freq roll-off, reverb) | not run: with simulated replay I'd only be testing my own simulator | – | – | – | – | – | – | Reject |

### C. Channel / feature-phone

| # | Approach | Smoke result | Score | Verdict |
|---|---|---|---|---|
| C1 | Browser mic → REST `/v1/speakers/verify` (base) | *pending live API test* | | |
| C2 | **Phone simulator**: browser → 8 kHz G.711 μ-law → `wss://…/v1/stream?checks=deepfake,verify` with a single-use stream token (key never leaves the server); **server fetches `GET /v1/streams/{id}` for the decision** and checks the stream's `reference` = this challenge | Free tests: WS reachable, browser Origin accepted, invalid token → `invalid_stream_token` / 4401 as documented. JS G.711 encoder vs reference `audioop`: 65,155/65,536 identical, 381 near-full-scale values off by one step (16-bit vs 14-bit clip; inaudible). Server STT on the browser's 8 kHz capture heard the code correctly in E2E. Demo-mode E2E 4/4. *Live Eidos accuracy at 8 kHz: pending key* | 5·4·4·4 → **84** (provisional) | **Built** |
| C3 | Real IVR (Twilio/Exotel) | not run: needs a public URL, a provider account and (for Indian numbers) KYC. Not doable by 4 PM | – | Roadmap; C2 uses the exact same stream protocol |

### D. Eidos usage patterns (pending live API test)

| # | Approach | Smoke result | Score | Verdict |
|---|---|---|---|---|
| D1 | Enrol 2–3 samples from different sessions/devices (docs recommend) | pending | | |
| D2 | Controlled adaptive update | Design changed by testing against API limits: a verify clip (5–15 s) **cannot** be enrolled (enrol needs 15–60 s), so the person re-reads the passage. Allowed only within 10 min of a **voice PASS or in-person staff approval**, once per confirmation; **OTP-only is refused** (a stolen OTP must not enrol a new voice). Mock-tested; live enrol untested | 4·4·4·4 → **80** (provisional) | **Built** |

### E. Findings made while building (each changed the code)

| Finding | How found | Change |
|---|---|---|
| Tolerance on a 3-digit code lets almost anything pass (`4 2 7` matched `4 7 2`) | existing unit test failed | tolerance only for codes of ≥ 5 digits (app always issues 5) |
| My own smoke test sent "continuous μ-law" instead of real G.711 bytes; the paid stream test would have wasted ~500 credits on garbled audio | reviewing the stream protocol before spending credits | `g711_ulaw_bytes()` via `audioop.lin2ulaw`; 36.5 dB round-trip SNR |
| Google heard ಎಂಟು (eight) as ಎಂದು ("that") on the 8 kHz line | E2E phone scenario | added to known mishearings |
| STT and the Eidos call are independent | design | run in parallel: STT (~1.5 s) hides behind the Eidos round trip |
| Headless Edge's Web Speech API returns nothing | probe | confirms the decision to move STT to the server (A1 → A2) |

---

## 4. Build order (timeboxed to Round 1)

| # | Task | State |
|---|---|---|
| 1 | Browser 16 kHz WAV recorder with auto-stop on silence (verify path) | done |
| 2 | `stt.py` server check + tolerant matcher; client transcript ignored; parallel with Eidos | done |
| 3 | Server's "heard" text in the result and checks list | done |
| 4 | Phone-call mode (stream token, G.711 in browser, server-fetched result, demo-mode stand-in) | done |
| 5 | Controlled voiceprint refresh + drift hint + speech fairness table | done |
| 6 | Tests: 17 flow, 4 live STT, 4 E2E-in-Edge | done |
| 7 | **Live API smoke test** → fill B3/C1/C2/D1 rows; adjust demo script if 8 kHz verification is weak | **needs `.env`** |
| 8 | At the venue: enrol real teammates (2–3 samples), rehearse DEMO_SCRIPT, record the 2-min video, post on Reddit | team |

---

## 5. Reproduce the tests

```
python -m venv venv && venv\Scripts\pip install numpy soundfile requests websockets edge-tts SpeechRecognition flask python-dotenv
python -I research/gen_audio.py <out>/audio <base_app_dir>          # synthetic en/hi/kn clips + labels.json
python -I research/stt_bench.py <out>/audio <base_app_dir> google   # A2
python -I research/tolerant_match.py <out>/stt_google.json          # A6
python -I research/replay_fp.py <out>/audio                         # B2
python -I research/browser_sr/run_wav.py <out> <base_app_dir>       # A2 end-to-end in Edge
python -I research/get_human.py <out>/human                         # LibriSpeech public-domain human clips
python -I research/api_smoke.py <out> .env --budget 2000            # live DetectifAI (spends credits)
```
Raw results: `research/results/*.json`.
