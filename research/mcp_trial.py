"""Smoke-test DetectifAI Eidos + Aletheia through the public MCP free trial (no account, 10 checks / network address).
usage: python mcp_trial.py <exp_dir> [list|run]
"""
import base64, json, os, sys, time, uuid
import requests
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_utils import load, phone_line, simulate_replay, to_wav_bytes

EXP = sys.argv[1]
MODE = sys.argv[2] if len(sys.argv) > 2 else "list"
URL = "https://platform.detectif.ai/mcp"
S = requests.Session()
S.headers.update({"Accept": "application/json, text/event-stream", "Content-Type": "application/json"})
_id = 0


def rpc(method, params=None, notify=False):
    global _id
    body = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        body["params"] = params
    if not notify:
        _id += 1; body["id"] = _id
    r = S.post(URL, json=body, timeout=180)
    if "mcp-session-id" in r.headers:
        S.headers["Mcp-Session-Id"] = r.headers["mcp-session-id"]
    if notify:
        return r.status_code
    if r.headers.get("content-type", "").startswith("text/event-stream"):
        msgs = [json.loads(l[5:]) for l in r.text.splitlines() if l.startswith("data:")]
        msg = [m for m in msgs if m.get("id") == _id]
        return msg[-1] if msg else {"raw": r.text[:500]}
    try:
        return r.json()
    except ValueError:
        return {"http": r.status_code, "raw": r.text[:500]}


init = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                          "clientInfo": {"name": "eidos-smoke-test", "version": "0.1"}})
print("server:", json.dumps(init.get("result", init), ensure_ascii=False)[:300])
rpc("notifications/initialized", notify=True)


def call(tool, **args):
    t0 = time.time()
    r = rpc("tools/call", {"name": tool, "arguments": args})
    dt = time.time() - t0
    res = r.get("result", r)
    content = res.get("structuredContent")
    if content is None and isinstance(res.get("content"), list):
        txt = "".join(c.get("text", "") for c in res["content"] if c.get("type") == "text")
        try:
            content = json.loads(txt)
        except ValueError:
            content = txt
    return content, round(dt, 2), res.get("isError", False)


if MODE == "list":
    tl = rpc("tools/list")
    for t in tl.get("result", {}).get("tools", []):
        print("-", t["name"], json.dumps(t.get("inputSchema", {}).get("properties", {}))[:150])
    print("balance:", call("get_credit_balance"))
    sys.exit()


def b64(x, sr):
    return base64.b64encode(to_wav_bytes(x, sr)).decode()


H = os.path.join(EXP, "human"); A = os.path.join(EXP, "audio")
hum_enrol = load(f"{H}/human_enrol_A.wav")
hum_b1 = load(f"{H}/human_genuine_B1.wav")
hum_b2 = load(f"{H}/human_genuine_B2.wav")
tts_en = load(f"{A}/digits_en_prabhat_0.wav")
tts_kn = load(f"{A}/digits_kn_sapna_0.wav")
tts_hi = load(f"{A}/digits_hi_swara_0.wav")
pad = lambda x: __import__("numpy").concatenate([x, x])  # TTS digit clips ~7 s; doubled to give the detector >10 s
SPK = "smk-human-" + uuid.uuid4().hex[:6]

plan = [
    ("enrol human (25 s, chapter A)", "enroll_speaker", dict(speaker_id=SPK, filename="enrol.wav", audio_base64=b64(hum_enrol, 16000))),
    ("verify GENUINE human, clean, other chapter (+deepfake)", "verify_speaker",
     dict(speaker_id=SPK, filename="v.wav", audio_base64=b64(hum_b1, 16000), detect_deepfake=True)),
    ("verify GENUINE human over PHONE line 8k mu-law", "verify_speaker",
     dict(speaker_id=SPK, filename="v.wav", audio_base64=b64(phone_line(hum_b2)[0], 8000))),
    ("verify GENUINE human REPLAYED speaker->mic", "verify_speaker",
     dict(speaker_id=SPK, filename="v.wav", audio_base64=b64(simulate_replay(hum_b2, seed=3), 16000))),
    ("verify IMPOSTOR (different voice, TTS en)", "verify_speaker",
     dict(speaker_id=SPK, filename="v.wav", audio_base64=b64(tts_en, 16000))),
    ("Aletheia: TTS English (synthetic)", "detect_deepfake", dict(filename="a.wav", audio_base64=b64(pad(tts_en), 16000))),
    ("Aletheia: TTS Kannada (synthetic)", "detect_deepfake", dict(filename="a.wav", audio_base64=b64(pad(tts_kn), 16000))),
    ("Aletheia: TTS Hindi over PHONE 8k (synthetic)", "detect_deepfake", dict(filename="a.wav", audio_base64=b64(phone_line(pad(tts_hi))[0], 8000))),
    ("Aletheia: REAL human over PHONE 8k", "detect_deepfake", dict(filename="a.wav", audio_base64=b64(phone_line(hum_b1)[0], 8000))),
]
out = []
for label, tool, args in plan:
    content, dt, is_err = call(tool, **args)
    short = content
    if isinstance(content, dict):
        short = {k: content.get(k) for k in ("result", "decision", "similarity", "verdict", "score", "deepfake", "speaker", "error", "code", "message", "quality") if k in content} or content
    print(f"\n## {label}  [{tool}, {dt}s{' ERROR' if is_err else ''}]\n{json.dumps(short, ensure_ascii=False)[:700]}", flush=True)
    out.append({"label": label, "tool": tool, "sec": dt, "error": is_err, "content": content})
    if isinstance(content, str) and "trial_ended" in content:
        break
print("\nbalance:", call("get_credit_balance")[0])
print("cleanup:", call("delete_speaker", speaker_id=SPK)[0])
json.dump(out, open(os.path.join(EXP, "mcp_trial.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
