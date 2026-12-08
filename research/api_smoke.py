"""Live DetectifAI smoke tests within a fixed credit budget. Reads DETECTIF_API_KEY from <env_file>; never prints it.
usage: python api_smoke.py <exp_dir> <env_file> [--budget 2000] [--dry]
"""
import asyncio, json, os, sys, time, uuid
import numpy as np, requests
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_utils import load, phone_line, to_wav_bytes, g711_ulaw_bytes

EXP, ENVF = sys.argv[1], sys.argv[2]
BUDGET = int(sys.argv[sys.argv.index("--budget") + 1]) if "--budget" in sys.argv else 2000
DRY = "--dry" in sys.argv
CORE = "--core" in sys.argv  # enrol + genuine REST verify (+deepfake) + 8 kHz stream only; skips impostor, standalone Aletheia, Noesis
KEY = None
if ENVF == "auto":  # same lookup as app.py: nearest .env from the current directory upwards
    from dotenv import load_dotenv, find_dotenv
    load_dotenv(find_dotenv(usecwd=True))
    KEY = os.environ.get("DETECTIF_API_KEY", "").strip() or None
else:
    for line in open(ENVF, encoding="utf-8-sig"):
        if line.strip().startswith("DETECTIF_API_KEY="):
            KEY = line.split("=", 1)[1].strip().strip('"').strip("'")
if not KEY or KEY.startswith("paste_"):
    sys.exit("DETECTIF_API_KEY missing in .env")
BASE = "https://platform.detectif.ai"
HDR = {"Authorization": f"Bearer {KEY}"}
spent = 0
log = []


def rec(label, status, body, dt, extra=None):
    global spent
    ch = 0
    if isinstance(body, dict):
        ch = (body.get("credits") or {}).get("charged") or 0
        df = body.get("deepfake") or {}
        ch += df.get("credits_charged") or 0
    spent += ch
    log.append({"label": label, "status": status, "sec": round(dt, 2), "credits": ch, "body": body, **(extra or {})})
    slim = body
    if isinstance(body, dict):
        slim = {k: body.get(k) for k in ("result", "deepfake", "speaker", "quality", "error", "model", "latency_ms") if body.get(k) is not None}
        if isinstance(slim.get("deepfake"), dict):
            slim["deepfake"] = {k: slim["deepfake"].get(k) for k in ("verdict", "score", "scored_seconds", "error", "credits_charged")}
        if isinstance(slim.get("result"), dict):
            slim["result"] = {k: v for k, v in slim["result"].items() if k != "segments"}
    print(f"\n## {label}  HTTP {status}  {dt:.2f}s  credits={ch}  (running total {spent})\n{json.dumps(slim, ensure_ascii=False)[:900]}", flush=True)


def post(label, path, wav, data=None):
    t0 = time.time()
    r = requests.post(BASE + path, headers={**HDR, "Idempotency-Key": uuid.uuid4().hex}, data=data or {},
                      files={"file": ("clip.wav", wav, "audio/wav")}, timeout=180)
    try:
        body = r.json()
    except ValueError:
        body = {"raw": r.text[:300]}
    rec(label, r.status_code, body, time.time() - t0)
    return body


cred = requests.get(BASE + "/v1/credits", headers=HDR, timeout=30)
health = requests.get(BASE + "/v1/health", timeout=30)
print("health:", health.status_code, health.text[:200])
print("credits:", cred.status_code, cred.text[:300])
if cred.status_code != 200:
    sys.exit("key rejected")
c = cred.json()
if not c.get("unlimited") and (c.get("available") or 0) < BUDGET:
    print(f"WARNING available {c.get('available')} < budget {BUDGET}; will stop early if needed")
if DRY:
    sys.exit()

H, A = os.path.join(EXP, "human"), os.path.join(EXP, "audio")
enrol, b1, b2 = load(f"{H}/human_enrol_A.wav"), load(f"{H}/human_genuine_B1.wav"), load(f"{H}/human_genuine_B2.wav")
imp = load(f"{A}/digits_en_prabhat_1.wav")
imp = np.concatenate([imp, load(f"{A}/digits_en_prabhat_2.wav")])
SPK = "smk-" + uuid.uuid4().hex[:8]

# 1. REST enrol + verify (the path the app uses today)
post("enrol human 25 s (chapter A)", "/v1/speakers/enroll", to_wav_bytes(enrol, 16000), {"speaker_id": SPK, "display_name": "smoke test"})
post("verify GENUINE human, other chapter, +deepfake", "/v1/speakers/verify", to_wav_bytes(b1, 16000),
     {"speaker_id": SPK, "detect_deepfake": "true"})
if not CORE:
    post("verify IMPOSTOR (TTS en-IN male voice)", "/v1/speakers/verify", to_wav_bytes(imp, 16000), {"speaker_id": SPK})


# 2. Live-call stream: genuine human over a simulated phone line (8 kHz G.711 mu-law), verify + deepfake
async def stream():
    import websockets
    x = np.concatenate([b2, b1])  # ~20 s of speech so we can see when the early decision lands
    x8, _ = phone_line(x)          # band-limit + 8 kHz + mu-law quantisation noise
    ulaw = g711_ulaw_bytes(x8)     # real G.711 bytes for the wire
    # Browser-style auth: server mints a single-use stream token; the socket carries no API key and a browser Origin.
    tok = requests.post(BASE + "/v1/stream/tokens", headers=HDR, timeout=30)
    print("   stream token:", tok.status_code, {k: v for k, v in tok.json().items() if k != "token"})
    url = (f"wss://platform.detectif.ai/v1/stream?checks=deepfake,verify&speaker_id={SPK}"
           f"&encoding=mulaw&sample_rate=8000&reference=smoke-{SPK}&token={tok.json()['token']}")
    msgs, t0 = [], time.time()
    async with websockets.connect(url, origin="http://localhost:5000", max_size=None) as ws:
        msgs.append(json.loads(await ws.recv()))
        sent_s = 0.0

        async def reader():
            async for m in ws:
                j = json.loads(m); j["_t_wall"] = round(time.time() - t0, 2); j["_audio_sent_s"] = round(sent_s, 2)
                msgs.append(j)
                print(f"   [{j['_t_wall']:5.1f}s wall, {j['_audio_sent_s']:4.1f}s audio] {j.get('type')} "
                      f"early={j.get('early')} {json.dumps(j.get('result') or {k: j.get(k) for k in ('verdict','score','code','message')}, ensure_ascii=False)[:160]}", flush=True)
                if j.get("type") == "completed":
                    return
        rt = asyncio.create_task(reader())
        for i in range(0, len(ulaw), 800):  # 100 ms frames, real time
            await ws.send(ulaw[i:i + 800]); sent_s += 0.1
            await asyncio.sleep(0.1)
        await ws.send(json.dumps({"type": "stop"}))
        await asyncio.wait_for(rt, 60)
    return msgs

print("\n## LIVE STREAM: genuine human over phone line (8 kHz mu-law), checks=deepfake,verify")
t0 = time.time()
try:
    msgs = asyncio.run(stream())
    comp = [m for m in msgs if m.get("type") == "completed"]
    log.append({"label": "live stream phone genuine", "sec": round(time.time() - t0, 1), "messages": msgs})
except Exception as e:
    print("stream failed:", repr(e)); log.append({"label": "live stream", "error": repr(e)})
st = [m for m in log[-1].get("messages", []) if m.get("type") == "ready"]
if st:
    r = requests.get(f"{BASE}/v1/streams/{st[0]['stream_id']}", headers=HDR, timeout=30).json()
    print("stream record credits:", r.get("credits_charged"), "| results:", json.dumps(r.get("results"), ensure_ascii=False)[:500])
    spent += r.get("credits_charged") or 0

# 3. Aletheia standalone: language coverage + false positives on a real human over a phone line
pad = lambda x: np.concatenate([x, x])
for label, x, sr in [
    ("Aletheia: TTS Kannada (synthetic, expect fake)", pad(load(f"{A}/digits_kn_sapna_0.wav")), 16000),
    ("Aletheia: TTS Hindi over phone 8k (synthetic, expect fake)", phone_line(pad(load(f"{A}/digits_hi_swara_0.wav")))[0], 8000),
    ("Aletheia: REAL human over phone 8k (expect real)", phone_line(b1)[0], 8000),
] if not CORE else []:
    if spent + 40 > BUDGET:
        print("budget reached; skipping", label); continue
    post(label, "/v1/deepfake/detect", to_wav_bytes(x, sr))

# 4. Alternative probe: Noesis transcript as the spoken-code checker (en/hi only; 100 credits per started minute)
if not CORE and spent + 100 <= BUDGET:
    lab = json.load(open(f"{A}/labels.json", encoding="utf-8"))["digits_hi_swara_1.wav"]
    t0 = time.time()
    try:
        r = requests.post("https://api.noesis.detectif.ai/v1/detect/file", headers={**HDR, "Idempotency-Key": uuid.uuid4().hex},
                          data={"language": "hi", "record": "false", "call_id": "smoke-noesis"},
                          files={"file": ("c.wav", open(f"{A}/digits_hi_swara_1.wav", "rb"), "audio/wav")}, timeout=120)
        txt = r.text.strip().splitlines()[-1] if r.text.strip() else ""
        body = json.loads(txt) if txt.startswith("{") else {"raw": r.text[:300]}
    except Exception as e:
        r, body = None, {"exception": repr(e)}
    sys.path.insert(0, sys.argv[sys.argv.index("--base") + 1]) if "--base" in sys.argv else None
    words = " ".join(seg.get("text", "") for seg in (body.get("transcript") or []))
    st = None
    try:
        from challenges import check_transcript
        st = check_transcript(lab["digits"], words)
    except Exception:
        pass
    print(f"\n## Noesis transcript probe (hi, expected {lab['digits']}) HTTP {getattr(r, 'status_code', None)} {time.time()-t0:.1f}s")
    print("   transcript:", words, "| check:", st, "| final:", body.get("final"), "| credits:", body.get("credits"), "| error:", body.get("error"))
    log.append({"label": "noesis transcript probe", "sec": round(time.time() - t0, 1), "body": body, "check": st})
    spent += 100

requests.delete(f"{BASE}/v1/speakers/{SPK}", headers=HDR, timeout=30)
print(f"\nTOTAL credits spent ~{spent}; speaker {SPK} deleted")
print("credits after:", requests.get(BASE + "/v1/credits", headers=HDR, timeout=30).text[:200])
json.dump(log, open(os.path.join(EXP, "api_smoke.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
