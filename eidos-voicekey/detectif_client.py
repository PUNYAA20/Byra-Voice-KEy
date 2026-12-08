"""
Thin wrapper around DetectifAI's Eidos speaker-verification API.

Endpoints used (docs: https://platform.detectif.ai/docs/speaker-verification/):
  POST   /v1/speakers/enroll   multipart: file, speaker_id, display_name?
  POST   /v1/speakers/verify   multipart: file, speaker_id, detect_deepfake?
  GET    /v1/speakers
  GET    /v1/speakers/{speaker_id}
  DELETE /v1/speakers/{speaker_id}

If DETECTIF_API_KEY is not set (or DETECTIF_MOCK=1), the client runs in
DEMO MODE and returns clearly-labelled simulated responses so the UI can be
developed offline. Never present demo-mode numbers as real model results.
"""
import os
import random
import time
import uuid

import requests

BASE_URL = os.environ.get("DETECTIF_BASE_URL", "https://platform.detectif.ai")


class DetectifError(Exception):
    def __init__(self, status, code, message, param=None):
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code
        self.message = message
        self.param = param


class DetectifClient:
    def __init__(self, api_key=None, mock=None, timeout=90):
        self.api_key = api_key if api_key is not None else os.environ.get("DETECTIF_API_KEY", "")
        if mock is None:
            mock = os.environ.get("DETECTIF_MOCK", "0") == "1" or not self.api_key
        self.mock = mock
        self.timeout = timeout
        self._mock_speakers = {}

    # ------------------------------------------------------------------ http
    def _headers(self, idempotent=False):
        h = {"Authorization": f"Bearer {self.api_key}"}
        if idempotent:
            h["Idempotency-Key"] = str(uuid.uuid4())
        return h

    def _handle(self, resp):
        try:
            body = resp.json()
        except ValueError:
            body = {}
        if resp.status_code >= 400:
            err = body.get("error", {}) if isinstance(body, dict) else {}
            raise DetectifError(
                resp.status_code,
                err.get("code", "http_error"),
                err.get("message", resp.text[:200]),
                err.get("param"),
            )
        return body

    # ------------------------------------------------------------- endpoints
    def enroll(self, speaker_id, audio_bytes, filename, display_name=None):
        if self.mock:
            return self._mock_enroll(speaker_id, display_name)
        data = {"speaker_id": speaker_id}
        if display_name:
            data["display_name"] = display_name[:128]
        resp = requests.post(
            f"{BASE_URL}/v1/speakers/enroll",
            headers=self._headers(idempotent=True),
            data=data,
            files={"file": (filename, audio_bytes)},
            timeout=self.timeout,
        )
        return self._handle(resp)

    def verify(self, speaker_id, audio_bytes, filename, detect_deepfake=False, mock_outcome=None):
        if self.mock:
            return self._mock_verify(speaker_id, detect_deepfake, mock_outcome)
        data = {"speaker_id": speaker_id, "detect_deepfake": "true" if detect_deepfake else "false"}
        resp = requests.post(
            f"{BASE_URL}/v1/speakers/verify",
            headers=self._headers(idempotent=True),
            data=data,
            files={"file": (filename, audio_bytes)},
            timeout=self.timeout,
        )
        return self._handle(resp)

    def list_speakers(self, limit=100):
        if self.mock:
            return {"object": "list", "data": list(self._mock_speakers.values()), "has_more": False}
        resp = requests.get(
            f"{BASE_URL}/v1/speakers", headers=self._headers(), params={"limit": limit}, timeout=30
        )
        return self._handle(resp)

    def get_speaker(self, speaker_id):
        if self.mock:
            if speaker_id not in self._mock_speakers:
                raise DetectifError(404, "speaker_not_found", "Speaker not found (demo mode)")
            return self._mock_speakers[speaker_id]
        resp = requests.get(f"{BASE_URL}/v1/speakers/{speaker_id}", headers=self._headers(), timeout=30)
        return self._handle(resp)

    def delete_speaker(self, speaker_id):
        if self.mock:
            self._mock_speakers.pop(speaker_id, None)
            return {"object": "speaker.deleted", "speaker_id": speaker_id, "deleted": True}
        resp = requests.delete(f"{BASE_URL}/v1/speakers/{speaker_id}", headers=self._headers(), timeout=30)
        return self._handle(resp)

    def credits(self):
        """Free read of the credit balance (GET /v1/credits)."""
        if self.mock:
            return {"object": "credits", "available": None, "unlimited": True, "demo": True}
        resp = requests.get(f"{BASE_URL}/v1/credits", headers=self._headers(), timeout=15)
        return self._handle(resp)

    # ------------------------------------------------------- live call streams
    # A phone-call style check: 8 kHz G.711 mu-law audio over a WebSocket, with Eidos verification
    # (early only once the match is clear, else at hang-up with >= 3 s of speech; our genuine 8 kHz
    # caller: 10 s) and Aletheia deepfake checks on the same stream.
    # The browser connects with a single-use token, so the API key never leaves this server.
    def create_stream_token(self):
        if self.mock:
            return {"object": "stream_token", "token": "stk_demo_" + uuid.uuid4().hex, "expires_at": None}
        resp = requests.post(f"{BASE_URL}/v1/stream/tokens", headers=self._headers(), timeout=30)
        return self._handle(resp)

    def stream_url(self, token, speaker_id, reference, mock_port=5001):
        q = (f"checks=deepfake,verify&speaker_id={speaker_id}&encoding=mulaw&sample_rate=8000"
             f"&reference={reference}&token={token}")
        if self.mock:
            return f"ws://localhost:{mock_port}/v1/stream?{q}"
        return f"{BASE_URL.replace('https://', 'wss://')}/v1/stream?{q}"

    def get_stream(self, stream_id):
        if self.mock:
            from mock_stream import RECORDS
            if stream_id not in RECORDS:
                raise DetectifError(404, "not_found", "Unknown stream (demo mode)")
            return RECORDS[stream_id]
        resp = requests.get(f"{BASE_URL}/v1/streams/{stream_id}", headers=self._headers(), timeout=30)
        return self._handle(resp)

    # ------------------------------------------------------------- demo mode
    def _mock_enroll(self, speaker_id, display_name):
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        sp = self._mock_speakers.get(speaker_id)
        if sp and sp["samples"] >= 5:
            raise DetectifError(409, "too_many_samples", "Speaker already has 5 recordings (demo mode)")
        if not sp:
            sp = {"speaker_id": speaker_id, "display_name": display_name, "samples": 0,
                  "created_at": now, "updated_at": now}
        sp["samples"] += 1
        sp["updated_at"] = now
        self._mock_speakers[speaker_id] = sp
        return {
            "request_id": "req_demo", "operation_id": "op_demo", "object": "speaker.enrollment",
            "speaker": dict(sp), "quality": {"speech_seconds": 17.0, "duration_seconds": 20.0},
            "model": {"name": "DEMO-MODE", "version": "simulated"}, "latency_ms": 0, "idempotent_replay": False,
        }

    def _mock_verify(self, speaker_id, detect_deepfake, mock_outcome):
        if speaker_id not in self._mock_speakers:
            raise DetectifError(404, "speaker_not_found", "Speaker not found (demo mode). Enrol first.")
        outcome = mock_outcome or "match"
        if outcome == "insufficient_speech":
            raise DetectifError(422, "insufficient_speech", "Not enough clear speech (demo mode)")
        match = outcome in ("match", "deepfake")
        sim = round(random.uniform(0.62, 0.82) if match else random.uniform(0.05, 0.30), 4)
        deepfake = None
        if detect_deepfake:
            fake = outcome == "deepfake"
            deepfake = {
                "verdict": "fake" if fake else "real",
                "is_synthetic": fake,
                "score": round(random.uniform(0.85, 0.98) if fake else random.uniform(0.02, 0.15), 4),
                "threshold": 0.62,
                "score_semantics": "Simulated in demo mode.",
            }
        return {
            "request_id": "req_demo", "operation_id": "op_demo", "object": "speaker.verification",
            "speaker_id": speaker_id,
            "result": {"decision": "match" if match else "no_match", "similarity": sim, "threshold": 0.53,
                       "similarity_semantics": "Higher means the two voices are more alike. Not a percentage.",
                       "duration_seconds": 6.0},
            "deepfake": deepfake,
            "model": {"name": "DEMO-MODE", "version": "simulated"}, "latency_ms": 0, "idempotent_replay": False,
        }
