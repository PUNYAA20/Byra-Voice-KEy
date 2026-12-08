"""
DEMO MODE stand-in for DetectifAI's live call stream (wss://platform.detectif.ai/v1/stream).

Speaks the same message protocol (ready -> early verification -> deepfake updates -> completed) so the
phone-call UI can be built and rehearsed without spending credits. Every message is marked "simulated".
Never present these results as Eidos output.
"""
import asyncio
import json
import random
import threading
import time
import uuid
from urllib.parse import parse_qs, urlparse

RECORDS = {}        # stream_id -> record, read back by DetectifClient.get_stream in demo mode
OUTCOMES = {}       # token -> chosen demo outcome (match / no_match / deepfake / insufficient_speech)


def _speech_seconds(buf):
    """Very rough: count 20 ms G.711 frames whose bytes are not near silence (0xFF/0x7F)."""
    n = 0
    for i in range(0, len(buf) - 160, 160):
        frame = buf[i:i + 160]
        loud = sum(1 for b in frame if (b & 0x7F) < 0x60)  # samples above ~-39 dBFS
        n += loud > 16
    return n * 0.02


async def _handler(ws):
    path = ws.request.path if hasattr(ws, "request") else ws.path
    q = {k: v[0] for k, v in parse_qs(urlparse(path).query).items()}
    token = q.get("token", "")
    if not token.startswith("stk_demo_"):
        await ws.send(json.dumps({"type": "error", "code": "invalid_stream_token", "message": "demo token required"}))
        await ws.close(4401)
        return
    outcome = OUTCOMES.pop(token, "match")
    sid = "str_demo_" + uuid.uuid4().hex[:16]
    ref = q.get("reference", "")
    base = {"stream_id": sid, "reference": ref, "simulated": True}
    await ws.send(json.dumps({"type": "ready", "checks": ["deepfake", "verify"], **base}))
    buf, t0, ver, df_sent, ended = bytearray(), time.time(), None, False, "client_closed"
    fake = outcome == "deepfake"
    match = outcome in ("match", "deepfake")
    try:
        async for msg in ws:
            if isinstance(msg, str):
                if json.loads(msg).get("type") == "stop" or json.loads(msg).get("event") == "stop":
                    ended = "client_stop"
                    break
                continue
            buf.extend(msg)
            sp = _speech_seconds(buf)
            if ver is None and sp >= 2.5 and outcome != "insufficient_speech":
                sim = round(random.uniform(0.62, 0.82) if match else random.uniform(0.05, 0.3), 4)
                ver = {"decision": "match" if match else "no_match", "similarity": sim, "duration_seconds": round(sp, 1)}
                await ws.send(json.dumps({"type": "verification", "final": True, "early": True,
                                          "object": "speaker.verification", "speaker_id": q.get("speaker_id"),
                                          "result": ver, **base}))
            if not df_sent and sp >= 3.0:
                df_sent = True
                await ws.send(json.dumps({"type": "deepfake", "early": True, "final": False, "seconds": round(len(buf) / 8000, 1),
                                          "speech_seconds": round(sp, 1), "verdict": "fake" if fake else "real",
                                          "score": round(random.uniform(0.85, 0.97) if fake else random.uniform(0.02, 0.12), 3), **base}))
    except Exception:
        pass
    sp = _speech_seconds(buf)
    results = {
        "deepfake": {"final": True, "result": {"verdict": "fake" if fake else "real",
                                               "score": round(random.uniform(0.85, 0.97) if fake else random.uniform(0.02, 0.12), 3),
                                               "duration_seconds": round(sp, 1)}} if sp >= 2 else
                    {"final": True, "error": {"code": "insufficient_speech", "message": "Not enough speech (demo mode)"}},
        "verification": {"final": True, "result": ver} if ver else
                        {"final": True, "error": {"code": "insufficient_speech", "message": "Not enough speech (demo mode)"}},
    }
    rec = {"object": "stream", "stream_id": sid, "reference": ref, "speaker_id": q.get("speaker_id"),
           "status": "completed", "ended_by": ended, "seconds": round(len(buf) / 8000, 1), "speech_seconds": round(sp, 1),
           "results": results, "credits_charged": 0, "simulated": True}
    RECORDS[sid] = rec
    try:
        await ws.send(json.dumps({"type": "completed", **rec, **base}))
        await ws.close(1000)
    except Exception:
        pass


def start(port=5001):
    import websockets

    async def main():
        async with websockets.serve(_handler, "127.0.0.1", port, max_size=2 ** 20):
            await asyncio.Future()

    threading.Thread(target=lambda: asyncio.run(main()), daemon=True).start()
