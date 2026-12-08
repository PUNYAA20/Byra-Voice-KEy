"""
BYRA VoiceKey - voice as a key for people that fingerprint biometrics leave out.
Track 02 (Voice as a Key), CMRIT x DetectifAI Hackathon. Built on DetectifAI's Eidos.

Run:  python app.py      then open http://localhost:5000
"""
import os
import re
import secrets
import time
from collections import defaultdict

from flask import Flask, jsonify, request, send_from_directory

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from concurrent.futures import ThreadPoolExecutor

import db
import risk_engine
import stt
from challenges import LANGUAGES, PASSAGES, ChallengeStore, check_transcript, make_passage
from detectif_client import DetectifClient, DetectifError

HIGH_VALUE_INR = int(os.environ.get("HIGH_VALUE_INR", "10000"))
ADMIN_PIN = os.environ.get("ADMIN_PIN", "1234")
# Routine voiceprint renewal: a person may update their own voiceprint once every 2 years (after a voice PASS).
# Earlier updates (illness, ageing) need a staff member, in person. Every change is recorded in voice_updates.
RENEWAL_DAYS = float(os.environ.get("VOICE_RENEWAL_DAYS", "730"))
MAX_UPLOAD_MB = 25

app = Flask(__name__, static_folder="static")
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024
client = DetectifClient()
challenges = ChallengeStore()
_pool = ThreadPoolExecutor(max_workers=4)
db.init()


def err(msg, status=400, code=None):
    return jsonify({"error": {"message": msg, "code": code}}), status


def valid_id(sid):
    import re
    return bool(sid) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", sid) is not None


def admin_ok():
    return request.headers.get("X-Admin-Pin") == ADMIN_PIN


# ---------------------------------------------------------------- pages
@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/config")
def config():
    return jsonify({
        "demo_mode": client.mock,
        "languages": LANGUAGES,
        "high_value_inr": HIGH_VALUE_INR,
    })


@app.get("/api/passage")
def passage():
    lang = request.args.get("lang", "en")
    # A different text for every enrolment and every extra sample (see challenges.make_passage).
    return jsonify({"text": make_passage(lang, avoid=request.args.get("avoid"))})


# ---------------------------------------------------------------- enrolment
@app.post("/api/enroll")
def enroll():
    sid = (request.form.get("speaker_id") or "").strip()
    name = (request.form.get("display_name") or "").strip()
    lang = request.form.get("language", "en")
    if request.form.get("consent") != "yes":
        return err("Consent is required before we collect a voice sample.", code="consent_required")
    if not valid_id(sid):
        return err("Use 1–64 letters, digits or the characters _ . : - for the ID.", code="invalid_speaker_id")
    f = request.files.get("file")
    if not f:
        return err("No audio received.", code="missing_file")
    audio = f.read()
    try:
        resp = client.enroll(sid, audio, f.filename or "enroll.webm", display_name=name or None)
    except DetectifError as e:
        return err(friendly_error(e), e.status if e.status < 500 else 502, e.code)
    sp = resp.get("speaker", {})
    existing = db.get_user(sid)
    first = voice_status(sid)["enrolled_at"] if existing else None
    db.upsert_user(sid, name, lang, sp.get("samples", 1))
    # Samples added on the day of first enrolment are part of enrolment; a sample added at the counter later is a
    # staff-assisted update (in person), recorded and counted like any other update.
    later = bool(first and time.time() - first > 86400)
    db.log_voice_update(sid, "staff_update" if later else "enrolment", "staff_in_person" if later else "service_centre",
                        samples=sp.get("samples"))
    return jsonify({
        "ok": True,
        "speaker": sp,
        "quality": resp.get("quality"),
        "demo_mode": client.mock,
        "message": f"Sample {sp.get('samples', 1)} saved. "
                   + ("Add one or two more samples for better results." if sp.get("samples", 1) < 3 else
                      "Enrolment is complete."),
    })


def friendly_error(e):
    return {
        "speaker_not_found": "This person is not enrolled yet. Please enrol first at a service centre.",
        "too_many_samples": "This person already has 5 samples. Delete and re-enrol to start over.",
        "insufficient_speech": "Not enough clear speech. Please read the full passage, close to the microphone.",
        "audio_too_short": "Too short. Enrolment needs 15–60 seconds of recording.",
        "audio_too_long": "Too long. Please keep it under 60 seconds.",
        "silent_audio": "The recording was silent. Please check the microphone.",
        "rate_limited": "Too many requests. Wait a few seconds and try again.",
        "invalid_api_key": "API key rejected. Check DETECTIF_API_KEY in .env.",
    }.get(e.code, e.message)


# ---------------------------------------------------------------- verification
@app.post("/api/challenge")
def new_challenge():
    body = request.get_json(force=True, silent=True) or {}
    sid = (body.get("speaker_id") or "").strip()
    if not valid_id(sid):
        return err("Enter a valid ID.", code="invalid_speaker_id")
    user = db.get_user(sid)
    lang = body.get("language") or (user or {}).get("language") or "en"
    ch = challenges.create(sid, lang)  # the digits stay on the server until the CAPTCHA is solved
    ch["known_user"] = bool(user)
    ch["display_name"] = (user or {}).get("display_name")
    return jsonify(ch)


@app.post("/api/challenge/captcha")
def challenge_new_captcha():
    body = request.get_json(force=True, silent=True) or {}
    out, problem = challenges.new_captcha(body.get("challenge_id", ""), (body.get("speaker_id") or "").strip())
    if problem:
        return err("This code is no longer valid. Please get a new code.", 410, problem)
    return jsonify(out)


@app.post("/api/challenge/reveal")
def challenge_reveal():
    """Solve the CAPTCHA to see the code. From this moment the person has RESPONSE_WINDOW_S seconds to say it."""
    body = request.get_json(force=True, silent=True) or {}
    out, problem = challenges.reveal(body.get("challenge_id", ""), (body.get("speaker_id") or "").strip(), body.get("answer", ""))
    if problem == "captcha_wrong":
        return jsonify({"error": {"message": f"That doesn’t match the picture. Please try again ({out['captcha_tries_left']} "
                                             f"{'try' if out['captcha_tries_left'] == 1 else 'tries'} left).", "code": problem}, **out}), 400
    if problem == "captcha_locked":
        return err("Too many wrong answers. This code is cancelled; please get a new code.", 403, problem)
    if problem:
        return err("This code is no longer valid. Please get a new code.", 410, problem)
    return jsonify(out)


@app.post("/api/verify")
def verify():
    form = request.form
    sid = (form.get("speaker_id") or "").strip()
    if not valid_id(sid):
        return err("Enter a valid ID.", code="invalid_speaker_id")
    f = request.files.get("file")
    if not f:
        return err("No audio received.", code="missing_file")

    purpose = form.get("purpose", "pension")
    try:
        amount = max(0, int(form.get("amount") or 0))
    except ValueError:
        amount = 0
    high_value = purpose == "transfer" and amount >= HIGH_VALUE_INR
    source = "upload" if form.get("source") == "upload" else "mic"
    staff_confirmed = form.get("staff_confirmed") == "yes"
    want_deepfake = form.get("detect_deepfake", "yes") == "yes" or high_value
    mock_outcome = form.get("mock_outcome") if client.mock else None

    ch, problem = challenges.consume(form.get("challenge_id", ""), sid)
    language = (ch or {}).get("language") or form.get("language", "en")
    ch_status, heard, stt_info = ("unchecked", [], None)

    eidos, api_code = {}, None
    t0 = time.time()
    if not problem:
        audio = f.read()
        # The spoken code is checked on the SERVER, from the same audio Eidos receives. Any transcript the
        # browser sends is ignored (it could be forged). STT runs in parallel with the Eidos call.
        stt_future = _pool.submit(stt.transcribe, audio, language) if source == "mic" else None
        try:
            eidos = client.verify(sid, audio, f.filename or "verify.wav",
                                  detect_deepfake=want_deepfake, mock_outcome=mock_outcome)
        except DetectifError as e:
            if want_deepfake and e.status == 403:
                # Key may lack the deepfake:detect scope; verify the speaker anyway.
                try:
                    eidos = client.verify(sid, audio, f.filename or "verify.webm", detect_deepfake=False)
                    eidos["deepfake"] = {"error": {"message": "API key lacks the deepfake:detect scope."}}
                except DetectifError as e2:
                    api_code = e2.code
            elif e.code == "speaker_not_found":
                return err(friendly_error(e), 404, e.code)
            elif e.code in ("invalid_api_key", "unauthorized", "authentication_error") or e.status == 401:
                return err(friendly_error(e), 502, e.code)
            else:
                api_code = e.code
        if stt_future is not None:
            stt_info = stt_future.result(timeout=30)
            if stt_info.get("text") is not None:
                ch_status, heard = check_transcript(ch["digits"], stt_info["text"])
    latency = (time.time() - t0) * 1000

    decision = risk_engine.decide(
        challenge_problem=problem,
        challenge_status=ch_status,
        heard_digits=heard,
        source=source,
        staff_confirmed=staff_confirmed,
        api_error_code=api_code,
        eidos=eidos,
        deepfake_requested=want_deepfake,
        high_value=high_value,
        prior_soft_failures=db.recent_soft_failures(sid),
        language=language,
        response_s=(ch or {}).get("response_s"),
    )

    res = eidos.get("result", {}) if eidos else {}
    df = (eidos or {}).get("deepfake") or {}
    aid = db.log_attempt(
        speaker_id=sid, language=language, purpose=purpose, amount=amount, source=source,
        decision=res.get("decision"), similarity=res.get("similarity"),
        deepfake_verdict=df.get("verdict"), deepfake_score=df.get("score"),
        challenge_status=ch_status, outcome=decision["outcome"], reasons=decision["reasons"],
        checks=decision["checks"], latency_ms=round(latency, 1), demo_mode=int(client.mock),
        resolution="pending_review" if decision["outcome"] == "FLAG" else None,
    )
    decision.update({
        "attempt_id": aid,
        "demo_mode": client.mock,
        "speech": {
            "heard_text": (stt_info or {}).get("text"),
            "heard_digits": heard,
            "expected_digits": (ch or {}).get("digits") or [],
            "status": ch_status,
            "engine": (stt_info or {}).get("engine"),
            "error": (stt_info or {}).get("error"),
            "seconds": (stt_info or {}).get("seconds"),
        },
        "high_value": high_value,
        "deepfake_requested": want_deepfake,
        "eidos": {
            "decision": res.get("decision"),
            "similarity": res.get("similarity"),
            "threshold": res.get("threshold"),  # Eidos's own decision threshold (we never set one)
            "similarity_semantics": res.get("similarity_semantics"),
            "deepfake": df or None,
            "model": (eidos or {}).get("model"),
            "request_id": (eidos or {}).get("request_id"),
        },
    })
    if decision["outcome"] == "PASS" and db.get_user(sid):
        decision["voiceprint"] = public_status(voice_status(sid))
    return jsonify(decision)


# ---------------------------------------------------------------- phone call (live stream)
# "No smartphone needed": the same stream protocol a phone line (Twilio/Exotel/Telnyx) uses. The browser plays the
# caller: it sends 8 kHz G.711 mu-law to DetectifAI with a single-use token. The decision is NOT taken from
# what the browser relays: the server fetches the stream record from DetectifAI itself (GET /v1/streams/{id}).
PHONE = {}  # challenge_id -> {speaker_id, stream_ok}


@app.post("/api/phone/start")
def phone_start():
    body = request.get_json(force=True, silent=True) or {}
    sid = (body.get("speaker_id") or "").strip()
    if not valid_id(sid):
        return err("Enter a valid ID.", code="invalid_speaker_id")
    user = db.get_user(sid)
    lang = body.get("language") or (user or {}).get("language") or "en"
    ch = challenges.create(sid, lang, with_captcha=False)  # phone path (hidden in the UI) keeps its own flow
    try:
        tok = client.create_stream_token()["token"]
    except DetectifError as e:
        return err(friendly_error(e), e.status if e.status < 500 else 502, e.code)
    if client.mock:
        import mock_stream
        mock_stream.OUTCOMES[tok] = body.get("mock_outcome") or "match"
    PHONE[ch["challenge_id"]] = {"speaker_id": sid}
    ch.update({"ws_url": client.stream_url(tok, sid, ch["challenge_id"]), "known_user": bool(user),
               "display_name": (user or {}).get("display_name"), "demo_mode": client.mock})
    return jsonify(ch)


def stream_to_eidos(rec):
    """Map a /v1/streams record onto the shape the risk engine reads from /v1/speakers/verify."""
    res = rec.get("results") or {}
    ver = res.get("verification") or res.get("verify") or {}
    df = res.get("deepfake") or {}
    out = {"result": ver.get("result") or {}, "model": {"name": "Eidos+Aletheia live stream"},
           "request_id": rec.get("stream_id"), "stream": {k: rec.get(k) for k in ("stream_id", "status", "ended_by", "seconds", "speech_seconds", "credits_charged")}}
    if df.get("result"):
        out["deepfake"] = df["result"]
    elif df.get("error"):
        out["deepfake"] = {"error": df["error"]}
    err_code = (ver.get("error") or {}).get("code") if not ver.get("result") else None
    return out, err_code


@app.post("/api/phone/finish")
def phone_finish():
    form = request.form
    sid = (form.get("speaker_id") or "").strip()
    cid = form.get("challenge_id", "")
    stream_id = form.get("stream_id", "")
    if not valid_id(sid) or not re.fullmatch(r"[A-Za-z0-9_]{1,80}", stream_id or ""):
        return err("Missing call details.", code="invalid_request")
    purpose = form.get("purpose", "pension")
    try:
        amount = max(0, int(form.get("amount") or 0))
    except ValueError:
        amount = 0
    high_value = purpose == "transfer" and amount >= HIGH_VALUE_INR
    ch, problem = challenges.consume(cid, sid)
    language = (ch or {}).get("language") or form.get("language", "en")
    f = request.files.get("file")
    stt_future = _pool.submit(stt.transcribe, f.read(), language) if (f and not problem) else None
    t0 = time.time()
    eidos, api_code = {}, None
    if not problem:
        rec = None
        for _ in range(12):  # the record is written when the stream completes; allow a few seconds
            try:
                rec = client.get_stream(stream_id)
            except DetectifError as e:
                if e.status != 404:
                    api_code = e.code
                    break
            if rec and rec.get("status") not in ("running", "open", "active", None):
                break
            time.sleep(0.5)
        if rec is None and not api_code:
            api_code = "stream_not_found"
        elif rec is not None:
            # The stream must be the one opened for THIS challenge and THIS person.
            if rec.get("reference") not in (None, cid) or (rec.get("speaker_id") not in (None, sid)):
                return err("This call does not belong to this verification.", 400, "stream_mismatch")
            eidos, api_code = stream_to_eidos(rec)
            if api_code is None and not eidos.get("result"):
                api_code = "no_verification_result"
    ch_status, heard, stt_info = "unchecked", [], None
    if stt_future is not None:
        stt_info = stt_future.result(timeout=30)
        if stt_info.get("text") is not None:
            ch_status, heard = check_transcript(ch["digits"], stt_info["text"])
    PHONE.pop(cid, None)
    latency = (time.time() - t0) * 1000
    decision = risk_engine.decide(
        challenge_problem=problem, challenge_status=ch_status, heard_digits=heard, source="phone",
        staff_confirmed=False, api_error_code=api_code, eidos=eidos, deepfake_requested=True,
        high_value=high_value, prior_soft_failures=db.recent_soft_failures(sid), language=language)
    res = eidos.get("result", {}) if eidos else {}
    df = (eidos or {}).get("deepfake") or {}
    aid = db.log_attempt(
        speaker_id=sid, language=language, purpose=purpose, amount=amount, source="phone",
        decision=res.get("decision"), similarity=res.get("similarity"),
        deepfake_verdict=df.get("verdict"), deepfake_score=df.get("score"),
        challenge_status=ch_status, outcome=decision["outcome"], reasons=decision["reasons"],
        checks=decision["checks"], latency_ms=round(latency, 1), demo_mode=int(client.mock),
        resolution="pending_review" if decision["outcome"] == "FLAG" else None)
    decision.update({
        "attempt_id": aid, "demo_mode": client.mock, "high_value": high_value, "deepfake_requested": True,
        "speech": {"heard_text": (stt_info or {}).get("text"), "heard_digits": heard, "status": ch_status,
                   "engine": (stt_info or {}).get("engine"), "error": (stt_info or {}).get("error")},
        "eidos": {"decision": res.get("decision"), "similarity": res.get("similarity"),
                  "deepfake": df or None, "model": eidos.get("model"), "stream": eidos.get("stream")},
    })
    return jsonify(decision)


# ---------------------------------------------------------------- fallback
@app.post("/api/fallback/otp")
def fallback_otp():
    aid = (request.get_json(force=True, silent=True) or {}).get("attempt_id")
    a = db.get_attempt(aid)
    if not a or a["outcome"] not in ("FALLBACK", "RETRY"):
        return err("OTP is offered only after an unsuccessful voice check.")
    otp = f"{secrets.randbelow(10**6):06d}"
    db.update_attempt(aid, otp=otp)
    # A real deployment sends this by SMS to the registered number. Here we show it
    # on screen as an SMS simulator so the demo works without a phone gateway.
    return jsonify({"sent": True, "sms_simulator": otp})


@app.post("/api/fallback/otp/verify")
def fallback_otp_verify():
    body = request.get_json(force=True, silent=True) or {}
    a = db.get_attempt(body.get("attempt_id"))
    if not a or not a.get("otp"):
        return err("Request an OTP first.")
    if str(body.get("otp", "")).strip() != a["otp"]:
        return err("That OTP is not correct.", code="otp_wrong")
    db.update_attempt(a["id"], resolution="otp_verified", resolved_by="otp", resolved_at=time.time(), otp=None)
    return jsonify({"ok": True, "message": "Verified by OTP. You can continue."})


@app.post("/api/fallback/staff")
def fallback_staff():
    aid = (request.get_json(force=True, silent=True) or {}).get("attempt_id")
    a = db.get_attempt(aid)
    if not a:
        return err("Unknown attempt.")
    db.update_attempt(aid, resolution="pending_review")
    return jsonify({"ok": True, "message": "A staff member has been asked to help. Please wait at the counter."})


# ---------------------------------------------------------------- controlled voiceprint refresh
# Voices change (age, illness). We never update a voiceprint automatically from one attempt: an attacker could
# drift the profile towards their own voice. A refresh is allowed only right after the person was confirmed
# by VOICE (PASS) or IN PERSON by staff, and it adds a full 15-60 s reading (Eidos's enrolment rule).
# An OTP alone does NOT unlock a refresh: a stolen OTP must not let someone enrol their own voice.
REFRESH_WINDOW_S = 600


@app.post("/api/voiceprint/refresh")
def voiceprint_refresh():
    sid = (request.form.get("speaker_id") or "").strip()
    try:
        aid = int(request.form.get("attempt_id") or 0)
    except ValueError:
        aid = 0
    a = db.get_attempt(aid)
    if not a or a["speaker_id"] != sid:
        return err("Unknown attempt.", 404, "unknown_attempt")
    confirmed = a["outcome"] == "PASS" or a["resolution"] == "staff_approved"
    if not confirmed:
        return err("A voiceprint can only be updated after the person is confirmed by voice or by a staff member "
                   "in person (an OTP alone is not enough).", 403, "not_confirmed")
    if a.get("refresh_used"):
        return err("This confirmation was already used to update the voiceprint.", 409, "refresh_used")
    if time.time() - (a["resolved_at"] or a["ts"]) > REFRESH_WINDOW_S:
        return err("Too long since the confirmation. Please verify again first.", 403, "refresh_expired")
    # Once every 2 years on your own; earlier only with a staff member (in person now, or approved on the dashboard).
    st = voice_status(sid)
    via = "voice_pass" if a["outcome"] == "PASS" else "staff_in_person"
    if st["is_due"]:
        kind = "renewal"
    elif via == "staff_in_person" or st["early_update_allowed"]:
        kind = "early_update"
    else:
        return err(f"Voice updates are allowed once every {fmt_period(RENEWAL_DAYS)}. Your next update is due on "
                   f"{fmt_date(st['next_due_at'])}. If your voice has changed (for example after an illness), a staff "
                   "member can approve an early update.", 403, "renewal_not_due")
    f = request.files.get("file")
    if not f:
        return err("No audio received.", code="missing_file")
    try:
        resp = client.enroll(sid, f.read(), f.filename or "refresh.webm")
    except DetectifError as e:
        if e.code == "too_many_samples":
            return err("This voiceprint already has 5 recordings. A staff member can delete it and re-enrol the person.",
                       409, e.code)
        return err(friendly_error(e), e.status if e.status < 500 else 502, e.code)
    db.update_attempt(aid, refresh_used=1)
    sp = resp.get("speaker", {})
    user = db.get_user(sid) or {}
    db.upsert_user(sid, user.get("display_name"), user.get("language"), sp.get("samples", 1))
    db.log_voice_update(sid, kind, via, attempt_id=aid, samples=sp.get("samples"),
                        note="staff approval used" if (kind == "early_update" and st["early_update_allowed"]) else None)
    if kind == "early_update" and st["early_update_allowed"]:
        db.set_early_update_allowed(sid, False)  # a staff approval is good for one update
    st2 = voice_status(sid)
    return jsonify({"ok": True, "samples": sp.get("samples"), "demo_mode": client.mock, "kind": kind,
                    "voiceprint": public_status(st2),
                    "message": f"Voiceprint updated ({'2-yearly renewal' if kind == 'renewal' else 'early update'}): it now has "
                               f"{sp.get('samples')} recordings. Next routine update: {fmt_date(st2['next_due_at'])}."})


# ---------------------------------------------------------------- voiceprint status helpers
def voice_status(sid):
    return db.voice_summary(sid, RENEWAL_DAYS)


def fmt_date(ts):
    return time.strftime("%d %b %Y", time.localtime(ts)) if ts else "–"


def fmt_period(days):
    return f"{days / 365:g} years" if days >= 365 else f"{days:g} days"


def public_status(st):
    """What the person may see about their own voiceprint (no history details)."""
    return {"last_update": fmt_date(st["last_update_at"]), "next_due": fmt_date(st["next_due_at"]),
            "is_due": st["is_due"], "early_update_allowed": st["early_update_allowed"],
            "can_self_update": st["is_due"] or st["early_update_allowed"],
            "updates_this_year": st["updates_this_year"], "updates_total": st["updates_total"],
            "period": fmt_period(RENEWAL_DAYS)}


@app.get("/api/attempt/<int:aid>")
def attempt_status(aid):
    a = db.get_attempt(aid)
    if not a:
        return err("Unknown attempt.", 404)
    out = {"id": aid, "outcome": a["outcome"], "resolution": a["resolution"]}
    if db.get_user(a["speaker_id"]):
        out["voiceprint"] = public_status(voice_status(a["speaker_id"]))
    return jsonify(out)


# ---------------------------------------------------------------- signed proof-of-life certificate
# After a confirmed attempt the person (or the pension office) gets a certificate with an ID and a verification
# code: an HMAC-SHA256 over the attempt's key facts with a server secret. Anyone can check a certificate at
# /api/certificate/verify; changing any detail (name, date, outcome) makes the code invalid.
import hashlib  # noqa: E402
import hmac  # noqa: E402


def _cert_secret():
    s = os.environ.get("CERT_SECRET") or db.meta_get("cert_secret")
    if not s:
        s = secrets.token_hex(32)
        db.meta_set("cert_secret", s)
    return s.encode()


def _cert_facts(a):
    user = db.get_user(a["speaker_id"]) or {}
    method = "voice" if a["outcome"] == "PASS" else {"otp_verified": "otp", "staff_approved": "staff_in_person"}.get(a["resolution"])
    if not method:
        return None
    return {"certificate_id": f"BYRA-{a['id']:06d}", "speaker_id": a["speaker_id"], "name": user.get("display_name") or "",
            "purpose": a["purpose"], "amount": a["amount"] or 0, "method": method,
            "confirmed_at": time.strftime("%Y-%m-%d %H:%M", time.localtime(a["resolved_at"] or a["ts"])),
            "language": a["language"], "demo_mode": bool(a["demo_mode"])}


def _cert_code(facts):
    msg = "|".join(f"{k}={facts[k]}" for k in sorted(facts)).encode()
    return hmac.new(_cert_secret(), msg, hashlib.sha256).hexdigest()[:20].upper()


@app.get("/api/attempt/<int:aid>/certificate")
def certificate(aid):
    a = db.get_attempt(aid)
    facts = _cert_facts(a) if a else None
    if not facts:
        return err("A certificate is issued only after the person is confirmed (voice, OTP or staff).", 403, "not_confirmed")
    code = _cert_code(facts)
    return jsonify({"facts": facts, "code": "-".join(code[i:i + 4] for i in range(0, 20, 4))})


@app.post("/api/certificate/verify")
def certificate_verify():
    body = request.get_json(force=True, silent=True) or {}
    m = re.fullmatch(r"BYRA-(\d{1,9})", (body.get("certificate_id") or "").strip().upper())
    code = re.sub(r"[^0-9A-F]", "", (body.get("code") or "").upper())
    a = db.get_attempt(int(m.group(1))) if m else None
    facts = _cert_facts(a) if a else None
    valid = bool(facts and len(code) == 20 and hmac.compare_digest(_cert_code(facts), code))
    return jsonify({"valid": valid, "facts": facts if valid else None})


# ---------------------------------------------------------------- fraud analytics
def fraud_signals(rows, now=None):
    """Suspicious patterns for staff, from the attempt log only (no audio).
    - AI voice: Aletheia flagged the attempt.
    - Possible replay: the voice matched but today's code was NOT heard (an old recording of the right person).
    - Possible impostor: 2+ "no match" on the same ID within 15 minutes.
    - Burst: 4+ attempts on one ID within 10 minutes.
    Each ID also gets a simple risk score (3 per AI-voice flag, 2 per replay, 1 per no-match) to rank who to look at."""
    now = now or time.time()
    per_id = defaultdict(list)
    for r in rows:
        per_id[r["speaker_id"]].append(r)
    alerts, risk = [], []
    for sid, rs in per_id.items():
        flags = [r for r in rs if r["outcome"] == "FLAG" or r["deepfake_verdict"] == "fake"]
        replays = [r for r in rs if r["decision"] == "match" and r["challenge_status"] == "failed"]
        nomatch = [r for r in rs if r["decision"] == "no_match"]
        recent_nm = [r for r in nomatch if now - r["ts"] <= 900]
        recent = [r for r in rs if now - r["ts"] <= 600]
        if flags:
            alerts.append({"severity": "high", "kind": "AI voice", "speaker_id": sid, "count": len(flags),
                           "last_ts": max(r["ts"] for r in flags),
                           "text": "Aletheia found signs of AI-generated speech. No automatic approval."})
        if replays:
            alerts.append({"severity": "high", "kind": "Possible replay", "speaker_id": sid, "count": len(replays),
                           "last_ts": max(r["ts"] for r in replays),
                           "text": "Right voice, wrong code: looks like an old recording of this person."})
        if len(recent_nm) >= 2:
            alerts.append({"severity": "medium", "kind": "Possible impostor", "speaker_id": sid, "count": len(recent_nm),
                           "last_ts": max(r["ts"] for r in recent_nm),
                           "text": "Several voices that didn’t match this person in the last 15 minutes."})
        if len(recent) >= 4:
            alerts.append({"severity": "medium", "kind": "Burst", "speaker_id": sid, "count": len(recent),
                           "last_ts": max(r["ts"] for r in recent),
                           "text": "Many attempts on one ID in 10 minutes."})
        score = 3 * len(flags) + 2 * len(replays) + len(nomatch)
        if score:
            risk.append({"speaker_id": sid, "score": score, "flags": len(flags), "replays": len(replays),
                         "no_match": len(nomatch), "attempts": len(rs)})
    alerts.sort(key=lambda a: (a["severity"] != "high", -a["last_ts"]))
    risk.sort(key=lambda x: -x["score"])
    # Outcomes over time: 5-minute buckets when the activity is recent and short (a demo), else hourly.
    timeline = []
    if rows:
        first = min(r["ts"] for r in rows)
        step = 300 if now - first <= 3 * 3600 else 3600
        n = 12
        start = (int(now // step) - n + 1) * step
        buckets = [{"t": start + i * step, "PASS": 0, "RETRY": 0, "FALLBACK": 0, "FLAG": 0} for i in range(n)]
        for r in rows:
            i = int((r["ts"] - start) // step)
            if 0 <= i < n and r["outcome"] in buckets[i]:
                buckets[i][r["outcome"]] += 1
        timeline = {"step_s": step, "buckets": buckets}
    return {"alerts": alerts[:12], "risk": risk[:6], "timeline": timeline}


# ---------------------------------------------------------------- admin
@app.get("/api/admin/stats")
def admin_stats():
    if not admin_ok():
        return err("Wrong admin PIN.", 401)
    rows = db.attempts(1000)
    by_outcome = defaultdict(int)
    by_lang = defaultdict(lambda: defaultdict(int))
    sims = {"match": [], "no_match": []}
    latencies = []
    for r in rows:
        by_outcome[r["outcome"]] += 1
        L = by_lang[r["language"] or "?"]
        L["total"] += 1
        L[r["outcome"]] += 1
        if r["similarity"] is not None and r["decision"] in sims:
            sims[r["decision"]].append(r["similarity"])
        if r["latency_ms"]:
            latencies.append(r["latency_ms"])
    resolved = defaultdict(int)
    for r in rows:
        if r["resolution"]:
            resolved[r["resolution"]] += 1
    users = db.list_users()
    for u in users:
        h = db.similarity_history(u["speaker_id"])
        u["similarity_history"] = h
        m = [x["similarity"] for x in h if x["decision"] == "match"]
        # Hint only: matched attempts drifting down suggests asking for a voiceprint refresh at the next visit.
        u["drift_hint"] = len(m) >= 4 and (sum(m[:2]) / 2 - sum(m[-2:]) / 2) > 0.08
        st = voice_status(u["speaker_id"])
        u["voiceprint"] = {**public_status(st), "by_year": st["by_year"],
                           "history": [{"date": fmt_date(h["ts"]), "kind": h["kind"], "via": h["via"],
                                        "samples": h["samples"], "note": h["note"]} for h in st["history"]]}
    by_speech = defaultdict(lambda: defaultdict(int))
    for r in rows:
        by_speech[f"{r['language']}/{r['source']}"][r["challenge_status"] or "?"] += 1
    return jsonify({
        "demo_mode": client.mock,
        "fraud": fraud_signals(rows),
        "users": users,
        "speech_by_lang_channel": {k: dict(v) for k, v in by_speech.items()},
        "total_attempts": len(rows),
        "by_outcome": by_outcome,
        "by_language": {k: dict(v) for k, v in by_lang.items()},
        "similarity": sims,
        "avg_latency_ms": round(sum(latencies) / len(latencies)) if latencies else None,
        "resolutions": resolved,
        "attempts": rows[:50],
        "queue": [r for r in rows if r["resolution"] == "pending_review"],
    })


@app.post("/api/admin/speakers/<sid>/early-update")
def admin_early_update(sid):
    """Staff approve ONE early voiceprint update (e.g. after illness); the person completes it after their next voice PASS."""
    if not admin_ok():
        return err("Wrong admin PIN.", 401)
    if not db.get_user(sid):
        return err("Unknown person.", 404)
    allow = (request.get_json(force=True, silent=True) or {}).get("allow", True)
    db.set_early_update_allowed(sid, bool(allow))
    return jsonify({"ok": True, "voiceprint": public_status(voice_status(sid))})


@app.get("/api/admin/export/<what>.csv")
def admin_export(what):
    """Audit record as CSV: voice updates (who updated their voiceprint, when, how) or all attempts. No audio."""
    if not admin_ok():
        return err("Wrong admin PIN.", 401)
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf)
    if what == "voice-updates":
        names = {u["speaker_id"]: u.get("display_name") for u in db.list_users()}
        w.writerow(["date", "time", "person_id", "name", "kind", "via", "samples_after", "attempt_id", "note"])
        for h in db.all_voice_updates():
            w.writerow([time.strftime("%Y-%m-%d", time.localtime(h["ts"])), time.strftime("%H:%M", time.localtime(h["ts"])),
                        h["speaker_id"], names.get(h["speaker_id"], ""), h["kind"], h["via"], h["samples"], h["attempt_id"], h["note"] or ""])
    elif what == "attempts":
        w.writerow(["id", "date", "time", "person_id", "language", "purpose", "amount", "eidos_decision", "similarity",
                    "ai_voice", "code_check", "outcome", "resolution", "latency_ms", "demo_mode"])
        for r in reversed(db.attempts(100000)):
            w.writerow([r["id"], time.strftime("%Y-%m-%d", time.localtime(r["ts"])), time.strftime("%H:%M:%S", time.localtime(r["ts"])),
                        r["speaker_id"], r["language"], r["purpose"], r["amount"], r["decision"], r["similarity"],
                        r["deepfake_verdict"], r["challenge_status"], r["outcome"], r["resolution"], r["latency_ms"], r["demo_mode"]])
    else:
        return err("Unknown export.", 404)
    return app.response_class(buf.getvalue(), mimetype="text/csv",
                              headers={"Content-Disposition": f'attachment; filename="byra-{what}.csv"'})


@app.post("/api/admin/review")
def admin_review():
    if not admin_ok():
        return err("Wrong admin PIN.", 401)
    body = request.get_json(force=True, silent=True) or {}
    action = body.get("action")
    if action not in ("approve", "reject"):
        return err("The action must be “approve” or “reject”.")
    db.update_attempt(int(body.get("attempt_id")), resolution=f"staff_{action}d",
                      resolved_by="staff", resolved_at=time.time())
    return jsonify({"ok": True})


@app.delete("/api/admin/speakers/<sid>")
def admin_delete(sid):
    """Consent withdrawal / re-enrolment: delete the voiceprint at DetectifAI and locally."""
    if not admin_ok():
        return err("Wrong admin PIN.", 401)
    try:
        client.delete_speaker(sid)
    except DetectifError as e:
        if e.code != "speaker_not_found":
            return err(friendly_error(e), 502, e.code)
    db.delete_user(sid)
    return jsonify({"ok": True})


@app.errorhandler(413)
def too_big(_):
    return err(f"File too large (max {MAX_UPLOAD_MB} MB).", 413, "file_too_large")


if __name__ == "__main__":
    if client.mock:
        import mock_stream
        mock_stream.start(5001)  # simulated live-call stream for the phone screen
    mode = "DEMO MODE (simulated, no API key)" if client.mock else "LIVE - DetectifAI Eidos"
    print(f"\n  BYRA VoiceKey running in {mode}\n  Open http://localhost:5000\n")
    if not client.mock:
        try:
            c = client.credits()
            if c.get("unlimited"):
                print("  Credits: unlimited\n")
            else:
                av = int(c.get("available") or 0)
                p = c.get("prices") or {}
                print(f"  Credits: {av} available  (~{av // (p.get('verify', 500) + 20)} app checks or"
                      f" ~{av // (p.get('verify', 500) + 35)} phone calls; enrol {p.get('enroll', 200)} per sample)\n")
                if av < 1100:
                    print("  WARNING: fewer than 2 live checks left. Use DEMO MODE (DETECTIF_MOCK=1) for rehearsal.\n")
        except Exception as e:  # never block startup on this
            print(f"  Credits: could not check ({type(e).__name__}: {str(e)[:80]})\n")
    if ADMIN_PIN == "1234":
        print("  WARNING: ADMIN_PIN is the default 1234. Set your own in .env before the demo.\n")
    # This laptop only by default (the mic needs localhost anyway). HOST=0.0.0.0 in .env exposes it to the network.
    host = os.environ.get("HOST", "127.0.0.1")
    if host != "127.0.0.1":
        print(f"  WARNING: listening on {host}: anyone on this network can reach the app and the staff login.\n")
    app.run(host=host, port=int(os.environ.get("PORT", 5000)), debug=False)
