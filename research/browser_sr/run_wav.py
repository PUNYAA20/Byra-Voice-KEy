"""E2E: Edge (fake mic) -> in-browser 16 kHz WAV -> Flask -> server-side Google STT -> check_transcript."""
import io, json, os, subprocess, sys, tempfile, threading, time
import numpy as np, soundfile as sf
import speech_recognition as srlib
from flask import Flask, request, send_from_directory
sys.stdout.reconfigure(encoding="utf-8")
EXP, BASE = sys.argv[1], sys.argv[2]
sys.path.insert(0, BASE)
from challenges import check_transcript  # noqa
HERE = os.path.dirname(os.path.abspath(__file__))
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
labels = json.load(open(os.path.join(EXP, "audio", "labels.json"), encoding="utf-8"))
app = Flask(__name__)
got = []


@app.get("/<path:p>")
def static_(p):
    return send_from_directory(HERE, p)


@app.post("/upload")
def upload():
    f = request.files.get("file")
    if not f:
        got.append({"err": request.get_data(as_text=True)[:200]}); return "x"
    raw = f.read()
    x, sr = sf.read(io.BytesIO(raw), dtype="int16")
    t0 = time.time()
    try:
        txt = srlib.Recognizer().recognize_google(srlib.AudioData(x.tobytes(), sr, 2), language=request.form["lang"])
    except srlib.UnknownValueError:
        txt = ""
    got.append({"sr": sr, "sec": round(len(x) / sr, 2), "bytes": len(raw), "rms": float(np.sqrt(np.mean((x / 32768.) ** 2))),
                "stt_s": round(time.time() - t0, 2), "text": txt, "capture_ms": request.form.get("capture_ms")})
    return "ok"


threading.Thread(target=lambda: app.run(port=8766, use_reloader=False), daemon=True).start()
time.sleep(1)
for fn, lang in [("digits_en_prabhat_3.wav", "en-IN"), ("digits_hi_swara_1.wav", "hi-IN"), ("digits_kn_gagan_2.wav", "kn-IN")]:
    x, sr = sf.read(os.path.join(EXP, "audio", fn), dtype="float32")
    x = np.concatenate([np.zeros(sr // 2), x, np.zeros(sr * 2)])
    wav = os.path.join(tempfile.gettempdir(), "fakemic2.wav"); sf.write(wav, x, sr, subtype="PCM_16")
    n0 = len(got)
    p = subprocess.Popen([EDGE, "--headless=new", f"--user-data-dir={tempfile.mkdtemp()}", "--use-fake-ui-for-media-stream",
                          "--use-fake-device-for-media-stream", f"--use-file-for-fake-audio-capture={wav}%noloop",
                          "--autoplay-policy=no-user-gesture-required", "--no-first-run",
                          f"http://127.0.0.1:8766/wav.html?lang={lang}&sec={len(x)/sr + 0.5:.1f}"])
    t0 = time.time()
    while len(got) == n0 and time.time() - t0 < 40:
        time.sleep(0.3)
    p.kill()
    g = got[-1] if len(got) > n0 else {"err": "timeout"}
    st = check_transcript(labels[fn]["digits"], g.get("text"))[0] if g.get("text") else "unchecked"
    print(f"{lang} {fn}: expected {labels[fn]['digits']} -> {st} | {json.dumps(g, ensure_ascii=False)}")
