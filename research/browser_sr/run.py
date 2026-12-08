"""Probe Edge's Web Speech API (the base app's digit check) with a fake mic playing a test clip.
usage: python run.py <exp_dir> <base_dir>"""
import http.server, json, os, subprocess, sys, tempfile, threading, time
import numpy as np, soundfile as sf
sys.stdout.reconfigure(encoding="utf-8")
EXP, BASE = sys.argv[1], sys.argv[2]
sys.path.insert(0, BASE)
from challenges import check_transcript  # noqa
HERE = os.path.dirname(os.path.abspath(__file__))
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
labels = json.load(open(os.path.join(EXP, "audio", "labels.json"), encoding="utf-8"))
results = []


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=HERE, **k)

    def do_POST(self):
        results.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(200); self.end_headers()

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8765), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
for fn, lang in [("digits_en_neerja_0.wav", "en-IN"), ("digits_hi_madhur_0.wav", "hi-IN"), ("digits_kn_sapna_0.wav", "kn-IN")]:
    x, sr = sf.read(os.path.join(EXP, "audio", fn), dtype="float32")
    x = np.concatenate([np.zeros(sr), x, np.zeros(sr * 3)])
    wav = os.path.join(tempfile.gettempdir(), "fakemic.wav")
    sf.write(wav, x, sr, subtype="PCM_16")
    prof = tempfile.mkdtemp()
    n0 = len(results)
    p = subprocess.Popen([EDGE, "--headless=new", f"--user-data-dir={prof}", "--use-fake-ui-for-media-stream",
                          "--use-fake-device-for-media-stream", f"--use-file-for-fake-audio-capture={wav}%noloop",
                          "--autoplay-policy=no-user-gesture-required", "--no-first-run",
                          f"http://127.0.0.1:8765/index.html?lang={lang}"])
    t0 = time.time()
    while len(results) == n0 and time.time() - t0 < 30:
        time.sleep(0.5)
    p.kill()
    r = results[-1] if len(results) > n0 else {"lang": lang, "events": ["no result (timeout)"]}
    st = check_transcript(labels[fn]["digits"], r.get("final"))[0] if r.get("final") else "unchecked"
    print(f"{lang}: SR={r.get('hasSR')} mimes={r.get('mimes')} events={r.get('events')} final='{(r.get('final') or '').strip()}' -> {st}")
srv.shutdown()
