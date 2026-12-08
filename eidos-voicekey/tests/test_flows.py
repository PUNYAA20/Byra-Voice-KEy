"""Run:  python -m pytest -q   (or  python tests/test_flows.py)"""
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["EIDOS_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["DETECTIF_MOCK"] = "1"
os.environ["ADMIN_PIN"] = "1234"
os.environ["CAPTCHA_TEST_ANSWER"] = "TEST7"  # tests can't read the picture

import app as appmod  # noqa: E402
from challenges import check_transcript, extract_digits  # noqa: E402

c = appmod.app.test_client()
AUDIO = b"RIFF....fake-audio"

# Server-side STT is faked here so the tests run offline. HEARD["text"] is what the "server" hears.
HEARD = {"text": None}
appmod.stt.transcribe = lambda audio, lang: {"text": HEARD["text"], "engine": "fake", "error": None if HEARD["text"] is not None else "offline", "seconds": 0.0}


def enrol(sid="PEN-1"):
    r = c.post("/api/enroll", data={"speaker_id": sid, "display_name": "Lakshmamma", "language": "kn",
                                     "consent": "yes", "file": (io.BytesIO(AUDIO), "a.webm")},
               content_type="multipart/form-data")
    assert r.status_code == 200, r.json
    return r.json


def new_code(sid, lang="kn"):
    """Get a code the way the app does: create it, then solve the CAPTCHA to see the digits."""
    ch = c.post("/api/challenge", json={"speaker_id": sid, "language": lang}).json
    ch.update(c.post("/api/challenge/reveal", json={"challenge_id": ch["challenge_id"], "speaker_id": sid, "answer": "TEST7"}).json)
    return ch


def verify(sid, mock, said=True, source="mic", purpose="pension", amount=0, cid=None, transcript=None,
           client_transcript=None, staff=False):
    ch = c.post("/api/challenge", json={"speaker_id": sid, "language": "kn"}).json
    assert "digits" not in ch and ch["captcha"].startswith("data:image/svg+xml")  # code hidden until the CAPTCHA
    rv = c.post("/api/challenge/reveal", json={"challenge_id": ch["challenge_id"], "speaker_id": sid, "answer": "test7"}).json
    ch.update(rv)
    digits = rv["digits"].replace(" ", "")
    if transcript is None:
        transcript = f"ನನ್ನ ಹೆಸರು ಲಕ್ಷ್ಮಮ್ಮ {' '.join(digits)}" if said else "ನನ್ನ ಹೆಸರು 1 1 1"
    HEARD["text"] = transcript
    data = {"speaker_id": sid, "challenge_id": cid or ch["challenge_id"], "language": "kn", "purpose": purpose,
            "amount": str(amount), "source": source, "detect_deepfake": "yes", "mock_outcome": mock,
            "staff_confirmed": "yes" if staff else "no", "file": (io.BytesIO(AUDIO), "v.wav")}
    if client_transcript is not None:
        data["transcript"] = client_transcript  # old API field: must be ignored now
    r = c.post("/api/verify", data=data, content_type="multipart/form-data")
    return r.status_code, r.json, ch


def test_consent_required():
    r = c.post("/api/enroll", data={"speaker_id": "X1", "consent": "no", "file": (io.BytesIO(AUDIO), "a.webm")},
               content_type="multipart/form-data")
    assert r.status_code == 400 and r.json["error"]["code"] == "consent_required"


def test_digit_parsing():
    assert extract_digits("four 7 ನಾಲ್ಕು ९ ೩, दो") == [4, 7, 4, 9, 3, 2]
    assert extract_digits("47291") == [4, 7, 2, 9, 1]
    assert check_transcript([4, 7, 2], "my name is Ravi 4 7 2")[0] == "passed"
    assert check_transcript([4, 7, 2], "4 2 7")[0] == "failed"
    assert check_transcript([4, 7, 2], None)[0] == "unchecked"
    assert check_transcript([4, 7, 2], "")[0] == "failed"
    # tolerant: one digit dropped / doubled / misheard (real Google STT slips from our smoke test)
    assert check_transcript([9, 9, 3, 5, 1], "मेरा नाम लक्ष्मी है जो 9351")[0] == "passed_tolerant"
    assert check_transcript([7, 5, 2, 9, 1], "ಏಳು ಐದು ಐದು ಎರಡು 91")[0] == "passed_tolerant"
    assert check_transcript([5, 2, 6, 0, 1], "5 2 8 0 1")[0] == "passed_tolerant"
    assert check_transcript([5, 2, 6, 0, 1], "5 2 8 0 7")[0] == "failed"
    assert check_transcript([5, 2, 6, 0, 1], "9 3 1 4 8")[0] == "failed"


def test_demo1_genuine_pass():
    enrol("PEN-1")
    s, r, _ = verify("PEN-1", "match")
    assert s == 200 and r["outcome"] == "PASS", r


def test_demo2_replay_upload_not_auto_approved():
    enrol("PEN-2")
    s, r, _ = verify("PEN-2", "match", source="upload")
    assert r["outcome"] == "FALLBACK", r
    # wrong digits spoken (old recording played back) -> RETRY
    s, r, _ = verify("PEN-2", "match", said=False)
    assert r["outcome"] == "RETRY", r


def test_challenge_single_use():
    enrol("PEN-3")
    s, r, ch = verify("PEN-3", "match")
    s, r2, _ = verify("PEN-3", "match", cid=ch["challenge_id"])
    assert r2["outcome"] == "RETRY" and "challenge_reused" in r2["reasons"], r2


def test_demo3_imposter_retry_then_fallback():
    enrol("PEN-4")
    outs = [verify("PEN-4", "no_match")[1]["outcome"] for _ in range(3)]
    assert outs == ["RETRY", "RETRY", "FALLBACK"], outs


def test_demo4_noise_retry():
    enrol("PEN-5")
    s, r, _ = verify("PEN-5", "insufficient_speech")
    assert r["outcome"] == "RETRY", r


def test_deepfake_flag_and_staff_review():
    enrol("PEN-6")
    s, r, _ = verify("PEN-6", "deepfake", purpose="transfer", amount=50000)
    assert r["outcome"] == "FLAG", r
    q = c.get("/api/admin/stats", headers={"X-Admin-Pin": "1234"}).json["queue"]
    assert any(a["id"] == r["attempt_id"] for a in q)
    assert c.post("/api/admin/review", json={"attempt_id": r["attempt_id"], "action": "approve"},
                  headers={"X-Admin-Pin": "1234"}).status_code == 200
    assert c.get(f"/api/attempt/{r['attempt_id']}").json["resolution"] == "staff_approved"


def test_demo5_otp_fallback():
    enrol("PEN-7")
    s, r, _ = verify("PEN-7", "match", source="upload")
    otp = c.post("/api/fallback/otp", json={"attempt_id": r["attempt_id"]}).json["sms_simulator"]
    assert c.post("/api/fallback/otp/verify", json={"attempt_id": r["attempt_id"], "otp": "000000" if otp != "000000" else "111111"}).status_code == 400
    assert c.post("/api/fallback/otp/verify", json={"attempt_id": r["attempt_id"], "otp": otp}).status_code == 200


def test_admin_requires_pin():
    assert c.get("/api/admin/stats").status_code == 401
    s = c.get("/api/admin/stats", headers={"X-Admin-Pin": "1234"}).json
    assert s["total_attempts"] > 0 and "kn" in s["by_language"]


def test_forged_client_transcript_is_ignored():
    """The browser used to send its own transcript. Sending the right digits must no longer help."""
    enrol("PEN-8")
    ch = new_code("PEN-8")
    HEARD["text"] = "1 1 1 1 1"  # what the server actually hears (an old recording)
    r = c.post("/api/verify", data={"speaker_id": "PEN-8", "challenge_id": ch["challenge_id"], "source": "mic",
                                    "mock_outcome": "match", "transcript": ch["digits"],
                                    "file": (io.BytesIO(AUDIO), "v.wav")}, content_type="multipart/form-data").json
    assert r["outcome"] == "RETRY" and "challenge_wrong_words" in r["reasons"], r


def test_one_digit_slip_still_passes():
    enrol("PEN-9")
    ch = new_code("PEN-9")
    d = ch["digits"].split()
    HEARD["text"] = " ".join(d[:2] + d[3:])  # middle digit dropped
    r = c.post("/api/verify", data={"speaker_id": "PEN-9", "challenge_id": ch["challenge_id"], "source": "mic",
                                    "mock_outcome": "match", "file": (io.BytesIO(AUDIO), "v.wav")},
               content_type="multipart/form-data").json
    assert r["outcome"] == "PASS" and "challenge_one_digit_off" in r["reasons"], r
    assert r["speech"]["status"] == "passed_tolerant"


def test_stt_unavailable_falls_back_or_staff():
    enrol("PEN-10")
    s, r, _ = verify("PEN-10", "match", transcript=None)
    HEARD["text"] = None
    ch = new_code("PEN-10")
    base = {"speaker_id": "PEN-10", "source": "mic", "mock_outcome": "match"}
    r = c.post("/api/verify", data={**base, "challenge_id": ch["challenge_id"], "file": (io.BytesIO(AUDIO), "v.wav")},
               content_type="multipart/form-data").json
    assert r["outcome"] == "FALLBACK" and "challenge_unchecked" in r["reasons"], r
    ch = new_code("PEN-10")
    r = c.post("/api/verify", data={**base, "challenge_id": ch["challenge_id"], "staff_confirmed": "yes",
                                    "file": (io.BytesIO(AUDIO), "v.wav")}, content_type="multipart/form-data").json
    assert r["outcome"] == "PASS", r


def _refresh(sid, aid):
    return c.post("/api/voiceprint/refresh", data={"speaker_id": sid, "attempt_id": str(aid),
                                                   "file": (io.BytesIO(AUDIO), "r.webm")}, content_type="multipart/form-data")


def test_voiceprint_refresh_rules():
    PIN = {"X-Admin-Pin": "1234"}
    enrol("PEN-11")
    s, r, _ = verify("PEN-11", "match")
    assert r["outcome"] == "PASS" and r["voiceprint"]["can_self_update"] is False, r.get("voiceprint")
    no = _refresh("PEN-11", r["attempt_id"])                                # not 2 years yet: refused
    assert no.status_code == 403 and no.json["error"]["code"] == "renewal_not_due", no.json
    c.post("/api/admin/speakers/PEN-11/early-update", json={"allow": True}, headers=PIN)  # staff approve one early update
    ok = _refresh("PEN-11", r["attempt_id"])
    assert ok.status_code == 200 and ok.json["samples"] == 2 and ok.json["kind"] == "early_update", ok.json
    assert ok.json["voiceprint"]["early_update_allowed"] is False           # the approval is used up
    assert _refresh("PEN-11", r["attempt_id"]).status_code == 409          # one refresh per confirmation
    assert _refresh("PEN-X", r["attempt_id"]).status_code == 404           # someone else's attempt
    # Voice failed, then verified by OTP only: must NOT allow enrolling a (possibly different) voice
    s, r, _ = verify("PEN-11", "match", source="upload")
    otp = c.post("/api/fallback/otp", json={"attempt_id": r["attempt_id"]}).json["sms_simulator"]
    c.post("/api/fallback/otp/verify", json={"attempt_id": r["attempt_id"], "otp": otp})
    no = _refresh("PEN-11", r["attempt_id"])
    assert no.status_code == 403 and no.json["error"]["code"] == "not_confirmed", no.json
    # Staff confirmed in person: allowed
    c.post("/api/admin/review", json={"attempt_id": r["attempt_id"], "action": "approve"}, headers={"X-Admin-Pin": "1234"})
    staff = _refresh("PEN-11", r["attempt_id"])
    assert staff.status_code == 200 and staff.json["kind"] == "early_update", staff.json
    # Two years later a voice PASS alone is enough: the routine renewal
    appmod.RENEWAL_DAYS = 0
    try:
        s, r, _ = verify("PEN-11", "match")
        assert r["voiceprint"]["can_self_update"] is True
        ren = _refresh("PEN-11", r["attempt_id"])
        assert ren.status_code == 200 and ren.json["kind"] == "renewal", ren.json
    finally:
        appmod.RENEWAL_DAYS = 730
    # The record: enrolment + 3 updates, all counted for this year
    u = [u for u in c.get("/api/admin/stats", headers=PIN).json["users"] if u["speaker_id"] == "PEN-11"][0]
    assert [h["kind"] for h in u["voiceprint"]["history"]] == ["enrolment", "early_update", "early_update", "renewal"], u["voiceprint"]
    assert u["voiceprint"]["updates_this_year"] == 3 and u["voiceprint"]["updates_total"] == 3
    csv_text = c.get("/api/admin/export/voice-updates.csv", headers=PIN).get_data(as_text=True)
    assert csv_text.count("PEN-11") == 4 and "renewal" in csv_text


def test_certificate_signed_and_tamper_evident():
    enrol("PEN-CERT")
    s, r, _ = verify("PEN-CERT", "match")
    cert = c.get(f"/api/attempt/{r['attempt_id']}/certificate").json
    cid, code = cert["facts"]["certificate_id"], cert["code"]
    assert c.post("/api/certificate/verify", json={"certificate_id": cid, "code": code}).json["valid"] is True
    bad = code[:-1] + ("0" if code[-1] != "0" else "1")
    assert c.post("/api/certificate/verify", json={"certificate_id": cid, "code": bad}).json["valid"] is False
    s, r2, _ = verify("PEN-CERT", "no_match")                               # not confirmed: no certificate
    assert c.get(f"/api/attempt/{r2['attempt_id']}/certificate").status_code == 403


def test_admin_has_speech_and_drift_fields():
    s = c.get("/api/admin/stats", headers={"X-Admin-Pin": "1234"}).json
    assert "speech_by_lang_channel" in s and any("kn/mic" == k for k in s["speech_by_lang_channel"])
    assert all("drift_hint" in u for u in s["users"])


def test_phone_result_comes_from_server_record():
    import mock_stream
    enrol("PEN-12")
    ch = c.post("/api/phone/start", json={"speaker_id": "PEN-12", "language": "kn"}).json
    assert ch["ws_url"].startswith("ws://localhost:5001/v1/stream?") and "token=stk_demo_" in ch["ws_url"]
    rec = {"stream_id": "str_t1", "reference": ch["challenge_id"], "speaker_id": "PEN-12", "status": "completed",
           "results": {"verification": {"result": {"decision": "match", "similarity": 0.7}},
                       "deepfake": {"result": {"verdict": "real", "score": 0.05}}}}
    mock_stream.RECORDS["str_t1"] = rec
    HEARD["text"] = " ".join(ch["digits"].split())
    r = c.post("/api/phone/finish", data={"speaker_id": "PEN-12", "challenge_id": ch["challenge_id"], "stream_id": "str_t1",
                                          "file": (io.BytesIO(AUDIO), "c.wav")}, content_type="multipart/form-data").json
    assert r["outcome"] == "PASS" and r["eidos"]["decision"] == "match", r
    # A stream opened for another challenge cannot be replayed into this one
    ch2 = c.post("/api/phone/start", json={"speaker_id": "PEN-12", "language": "kn"}).json
    r = c.post("/api/phone/finish", data={"speaker_id": "PEN-12", "challenge_id": ch2["challenge_id"], "stream_id": "str_t1",
                                          "file": (io.BytesIO(AUDIO), "c.wav")}, content_type="multipart/form-data")
    assert r.status_code == 400 and r.json["error"]["code"] == "stream_mismatch", r.json


def test_unknown_speaker():
    s, r, _ = verify("NOBODY", "match")
    assert s == 404


def test_fraud_signals_rules():
    now = 1_000_000.0
    row = lambda sid, dec, cs, out, ago, df="real": {"speaker_id": sid, "decision": dec, "challenge_status": cs, "outcome": out,
                                                    "deepfake_verdict": df, "ts": now - ago}
    rows = [row("A", "match", "failed", "RETRY", 60),                       # right voice, wrong code -> replay
            row("B", "match", "passed", "FLAG", 30, df="fake"),             # AI voice
            row("C", "no_match", "passed", "RETRY", 200), row("C", "no_match", "passed", "RETRY", 100),  # impostor
            row("D", "match", "passed", "PASS", 50), row("D", "no_match", "passed", "RETRY", 5000)]      # old mismatch: no alert
    f = appmod.fraud_signals(rows, now=now)
    kinds = {(a["kind"], a["speaker_id"]) for a in f["alerts"]}
    assert ("Possible replay", "A") in kinds and ("AI voice", "B") in kinds and ("Possible impostor", "C") in kinds, kinds
    assert not any(a["speaker_id"] == "D" for a in f["alerts"]), f["alerts"]
    assert f["alerts"][0]["severity"] == "high"
    assert [r["speaker_id"] for r in f["risk"]][:2] == ["B", "A"]  # 3 per AI flag beats 2 per replay
    assert sum(sum(b[k] for k in ("PASS", "RETRY", "FALLBACK", "FLAG")) for b in f["timeline"]["buckets"]) == 5  # 5000 s ago is outside 1 h


def _post_verify(sid, cid, mock="match"):
    HEARD["text"] = "1 2 3 4 5"
    return c.post("/api/verify", data={"speaker_id": sid, "challenge_id": cid, "language": "kn", "purpose": "pension",
                                       "amount": "0", "source": "mic", "detect_deepfake": "yes", "mock_outcome": mock,
                                       "file": (io.BytesIO(AUDIO), "v.wav")}, content_type="multipart/form-data").json


def test_captcha_required_before_code():
    enrol("PEN-CAP")
    ch = c.post("/api/challenge", json={"speaker_id": "PEN-CAP", "language": "kn"}).json
    r = _post_verify("PEN-CAP", ch["challenge_id"])               # skipped the CAPTCHA (e.g. a script)
    assert r["outcome"] == "RETRY" and "challenge_captcha_required" in r["reasons"], r
    assert c.post("/api/challenge/reveal", json={"challenge_id": ch["challenge_id"], "speaker_id": "PEN-CAP",
                                                 "answer": "TEST7"}).status_code == 410   # burnt by that attempt


def test_captcha_wrong_then_locked():
    ch = c.post("/api/challenge", json={"speaker_id": "PEN-CAP", "language": "en"}).json
    body = {"challenge_id": ch["challenge_id"], "speaker_id": "PEN-CAP", "answer": "WRONG"}
    r1 = c.post("/api/challenge/reveal", json=body)
    assert r1.status_code == 400 and r1.json["captcha_tries_left"] == 2 and "digits" not in r1.json
    assert c.post("/api/challenge/reveal", json=body).status_code == 400
    r3 = c.post("/api/challenge/reveal", json=body)
    assert r3.status_code == 403 and r3.json["error"]["code"] == "captcha_locked"
    r4 = c.post("/api/challenge/reveal", json={**body, "answer": "TEST7"})   # right answer, but the code is burnt
    assert r4.status_code == 410
    np_ = c.post("/api/challenge/captcha", json={"challenge_id": ch["challenge_id"], "speaker_id": "PEN-CAP"})
    assert np_.status_code == 410


def test_answer_after_window_is_too_slow():
    import challenges as chmod
    ch = c.post("/api/challenge", json={"speaker_id": "PEN-CAP", "language": "en"}).json
    c.post("/api/challenge/reveal", json={"challenge_id": ch["challenge_id"], "speaker_id": "PEN-CAP", "answer": "TEST7"})
    appmod.challenges._items[ch["challenge_id"]]["revealed_at"] -= chmod.RESPONSE_WINDOW_S + chmod.UPLOAD_GRACE_S + 1
    r = _post_verify("PEN-CAP", ch["challenge_id"])
    assert r["outcome"] == "RETRY" and "challenge_too_slow" in r["reasons"], r
    assert any(x["name"] == "Answered within the time limit" and x["status"] == "fail" for x in r["checks"])
    s, ok, _ = verify("PEN-CAP", "match")                           # answered at once: passes, with the timing check
    assert ok["outcome"] == "PASS" and any(x["name"] == "Answered within the time limit" and x["status"] == "pass"
                                           for x in ok["checks"]), ok["checks"]


def test_verify_returns_threshold_and_expected_digits():
    enrol("PEN-XAI")
    s, r, ch = verify("PEN-XAI", "match")
    assert r["eidos"]["threshold"] == 0.53 and len(r["speech"]["expected_digits"]) == 5, r


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok ", name)
