"""
Risk-based decision engine.

Combines the Eidos result with the app's own checks and returns one of:
  PASS      - all required checks passed; the service may proceed
  RETRY     - poor audio or a small slip; ask the person to try again
  FALLBACK  - we could not confirm by voice; offer OTP or staff help
  FLAG      - signs of synthetic audio; no automatic approval, human review

Principle: a failed voice check never means "benefit denied". It always
leads to a next step (retry, OTP, or a staff member).

A score is evidence, not proof. We never apply our own threshold to the
similarity value; Eidos returns the match decision in result.decision.
"""

AUDIO_RETRY_CODES = {
    "insufficient_speech": "We could not hear enough clear speech. Please speak a little louder and closer to the microphone.",
    "audio_too_short": "The recording was too short. Please keep speaking until the timer finishes.",
    "audio_too_long": "The recording was too long. Please try again and stop after the numbers.",
    "silent_audio": "The recording was silent. Please check the microphone and try again.",
    "corrupt_audio": "The recording could not be read. Please try again.",
    "unsupported_format": "That audio format is not supported. Please record again.",
    # Live stream ended before Eidos decided (it needs >= 3 s of speech on a call; live test 25 Nov)
    "no_verification_result": "The call was too short for the voice check. Please say your name and all five numbers, then stay on the line for a moment.",
}

MAX_SOFT_FAILURES = 2  # after this many retries, offer a fallback instead

HEADLINES = {
    "PASS": {"en": "Verified. Thank you.", "hi": "पहचान हो गई। धन्यवाद।", "kn": "ಗುರುತು ದೃಢಪಟ್ಟಿದೆ. ಧನ್ಯವಾದಗಳು."},
    "RETRY": {"en": "Let's try once more.", "hi": "कृपया एक बार फिर कोशिश करें।", "kn": "ದಯವಿಟ್ಟು ಇನ್ನೊಮ್ಮೆ ಪ್ರಯತ್ನಿಸಿ."},
    "FALLBACK": {"en": "We will verify you another way.", "hi": "हम आपकी पहचान दूसरे तरीके से करेंगे।",
                 "kn": "ನಾವು ನಿಮ್ಮ ಗುರುತನ್ನು ಬೇರೆ ರೀತಿಯಲ್ಲಿ ದೃಢಪಡಿಸುತ್ತೇವೆ."},
    "FLAG": {"en": "A staff member will help you complete this.", "hi": "एक कर्मचारी आपकी मदद करेंगे।",
             "kn": "ಸಿಬ್ಬಂದಿ ನಿಮಗೆ ಸಹಾಯ ಮಾಡುತ್ತಾರೆ."},
}


def _check(name, status, detail):
    return {"name": name, "status": status, "detail": detail}


def decide(*, challenge_problem, challenge_status, heard_digits, source, staff_confirmed,
           api_error_code, eidos, deepfake_requested, high_value, prior_soft_failures, language="en", response_s=None):
    from challenges import RESPONSE_WINDOW_S, UPLOAD_GRACE_S
    win = f"{RESPONSE_WINDOW_S:g}"
    checks = []
    reasons = []

    def result(outcome, message, next_step):
        return {
            "outcome": outcome,
            "headline": HEADLINES[outcome].get(language, HEADLINES[outcome]["en"]),
            "headline_en": HEADLINES[outcome]["en"],
            "message": message,
            "next_step": next_step,
            "checks": checks,
            "reasons": reasons,
        }

    # 1. Fresh challenge ----------------------------------------------------
    if challenge_problem:
        text = {
            "expired": "The code expired. Codes last two minutes.",
            "reused": "This code was already used. Each code works only once.",
            "unknown": "We did not recognise this code.",
            "wrong_speaker": "This code was issued for a different person.",
            "captcha_required": "The picture check (CAPTCHA) was not solved, so this code was never shown.",
            "too_slow": f"The answer came too late. You have {win} seconds after the code appears; "
                        "this short window protects you against voice-cloning tools.",
        }.get(challenge_problem, "The code is not valid.")
        name = "Answered within the time limit" if challenge_problem == "too_slow" else "Fresh one-time code"
        checks.append(_check(name, "fail", text))
        reasons.append(f"challenge_{challenge_problem}")
        return result("RETRY", text, "Get a new code and say it as soon as it appears.")
    checks.append(_check("Fresh one-time code", "pass", "Code issued for this attempt, shown after the picture check, used once."))
    if response_s is not None:
        checks.append(_check("Answered within the time limit", "pass",
                             f"Answer arrived {response_s:g} s after the code appeared ({win} s to speak, "
                             f"plus {UPLOAD_GRACE_S:g} s to send). A cloning tool would have to produce the cloned speech inside this window."))

    # 2. Audio problems reported by Eidos -----------------------------------
    if api_error_code in AUDIO_RETRY_CODES:
        msg = AUDIO_RETRY_CODES[api_error_code]
        checks.append(_check("Audio quality", "fail", msg))
        reasons.append(f"audio_{api_error_code}")
        if prior_soft_failures >= MAX_SOFT_FAILURES:
            return result("FALLBACK", msg + " We will not keep asking; let's verify another way.",
                          "Use an OTP or ask a staff member.")
        return result("RETRY", msg, "Record again.")
    if api_error_code:
        checks.append(_check("Eidos service", "fail", f"Service error: {api_error_code}"))
        reasons.append(f"service_{api_error_code}")
        return result("FALLBACK", "The voice service could not complete the check.",
                      "Use an OTP or ask a staff member. You will not lose access.")
    checks.append(_check("Audio quality", "pass", "Eidos accepted the recording."))

    # 3. Speaker match (Eidos) -----------------------------------------------
    res = eidos.get("result", {})
    decision = res.get("decision")
    sim = res.get("similarity")
    sim_txt = f"similarity {sim:.2f} (higher = more alike, not a percentage)" if isinstance(sim, (int, float)) else ""
    if decision == "match":
        checks.append(_check("Voice matches enrolled person (Eidos)", "pass", f"Eidos decision: match, {sim_txt}"))
    else:
        checks.append(_check("Voice matches enrolled person (Eidos)", "fail", f"Eidos decision: no match, {sim_txt}"))
        reasons.append("speaker_no_match")

    # 4. Synthetic speech (optional, via Eidos verify detect_deepfake) -------
    df = eidos.get("deepfake")
    df_state = "skip"
    if not deepfake_requested:
        checks.append(_check("AI-voice (deepfake) check", "skip", "Not requested for this low-value action."))
    elif not df or "error" in df:
        df_state = "warn"
        why = (df or {}).get("error", {}).get("message", "No result returned.") if df else "No result returned."
        checks.append(_check("AI-voice (deepfake) check", "warn", f"Check unavailable: {why}"))
        reasons.append("deepfake_unavailable")
    elif df.get("verdict") == "fake":
        df_state = "fail"
        checks.append(_check("AI-voice (deepfake) check", "fail",
                             f"Signs of AI-generated speech (score {df.get('score', 0):.2f}). Evidence, not proof."))
        reasons.append("deepfake_suspected")
    else:
        df_state = "pass"
        checks.append(_check("AI-voice (deepfake) check", "pass", f"No signs of AI-generated speech (score {df.get('score', 0):.2f})."))

    # 5. Did they say today's code? -----------------------------------------
    heard = " ".join(str(d) for d in heard_digits) if heard_digits else "no digits recognised"
    if challenge_status == "passed":
        ch_state = "pass"
        checks.append(_check("Said today's code", "pass", f"Checked on our server from the same recording. Heard: {heard}"))
    elif challenge_status == "passed_tolerant":
        ch_state = "pass"
        checks.append(_check("Said today's code", "pass",
                             f"Heard: {heard}. One digit differed, which we allow (a slip or a mishearing); "
                             "an old recording would differ in almost every digit."))
        reasons.append("challenge_one_digit_off")
    elif challenge_status == "failed":
        ch_state = "fail"
        checks.append(_check("Said today's code", "fail", f"Today's code was not heard. Heard: {heard}"))
        reasons.append("challenge_wrong_words")
    elif staff_confirmed:
        ch_state = "pass"
        checks.append(_check("Said today's code", "pass",
                             "Speech check unavailable; confirmed by the staff member present."))
    else:
        ch_state = "warn"
        checks.append(_check("Said today's code", "warn",
                             "Speech check unavailable right now (network or service), so we could not confirm the code."))
        reasons.append("challenge_unchecked")

    # 6. Live microphone vs uploaded file -----------------------------------
    if source == "upload":
        checks.append(_check("Spoken live", "warn", "Uploaded file: we cannot tell if it was spoken just now."))
        reasons.append("uploaded_audio")
    elif source == "phone":
        checks.append(_check("Spoken live", "pass", "Streamed live as a phone call (8 kHz) while you spoke; "
                                                     "the result was fetched by our server from DetectifAI."))
    else:
        checks.append(_check("Spoken live", "pass", "Recorded live from the microphone in this session."))

    # ---------------------------------------------------------------- decide
    if df_state == "fail":
        return result("FLAG", "This recording shows signs of an AI-generated voice, so we will not approve it automatically.",
                      "A staff member will review it. If this is really you, they will help you finish.")

    if decision != "match":
        if prior_soft_failures >= MAX_SOFT_FAILURES:
            return result("FALLBACK", "We could not confirm your voice after a few tries. This often happens with "
                          "background noise or a cold.", "Use an OTP or ask a staff member. You will not lose access.")
        return result("RETRY", "Your voice did not match clearly this time.", "Move somewhere quieter and try again.")

    if ch_state == "fail":
        if prior_soft_failures >= MAX_SOFT_FAILURES:
            return result("FALLBACK", "We could not hear the code clearly.", "Use an OTP or ask a staff member.")
        return result("RETRY", "We heard your voice but not the code we asked for.", "Get a new code and say it slowly.")

    if source == "upload" or ch_state == "warn":
        return result("FALLBACK", "Your voice matched, but we could not confirm it was spoken live with today's code.",
                      "Confirm with an OTP or a staff member.")

    if high_value and df_state != "pass":
        return result("FALLBACK", "This is a high-value action and the AI-voice check could not be completed.",
                      "Confirm with an OTP or a staff member.")

    return result("PASS", "Your voice matched and you said today's code.", "You can continue.")
