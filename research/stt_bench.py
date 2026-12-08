"""Smoke-test speech-to-text approaches for the spoken one-time-code check.

usage: python stt_bench.py <audio_dir> <base_app_dir> <engine> [model]
engines: google (Google Web Speech via SpeechRecognition = same backend family Chrome's Web Speech API uses)
         whisper (faster-whisper, model tiny/base/small)
Scores with the app's own check_transcript(): a clip passes if the 5 expected digits appear in order.
"""
import json, os, sys, time
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_utils import load, phone_line, resample, to_wav_bytes

AUD, BASE, ENGINE = sys.argv[1], sys.argv[2], sys.argv[3]
MODEL = sys.argv[4] if len(sys.argv) > 4 else "small"
sys.path.insert(0, BASE)
from challenges import check_transcript  # noqa

labels = json.load(open(os.path.join(AUD, "labels.json"), encoding="utf-8"))
LOCALE = {"en": "en-IN", "hi": "hi-IN", "kn": "kn-IN"}

if ENGINE == "google":
    import speech_recognition as srlib
    R = srlib.Recognizer()

    def transcribe(x, sr, lang):
        audio = srlib.AudioData((x * 32767).astype("int16").tobytes(), sr, 2)
        try:
            return R.recognize_google(audio, language=LOCALE[lang])
        except srlib.UnknownValueError:
            return ""
elif ENGINE == "whisper":
    from faster_whisper import WhisperModel
    t0 = time.time()
    M = WhisperModel(MODEL, device="cpu", compute_type="int8")
    print(f"model load {time.time()-t0:.1f}s", flush=True)

    def transcribe(x, sr, lang):
        if sr != 16000:
            x = resample(x, sr, 16000)
        segs, _ = M.transcribe(x, language=lang, beam_size=1, vad_filter=False)
        return " ".join(s.text for s in segs)
else:
    raise SystemExit("unknown engine")

res = {"engine": ENGINE, "model": MODEL if ENGINE == "whisper" else None, "rows": []}
for fn, lab in labels.items():
    x = load(os.path.join(AUD, fn))
    if os.environ.get("PAD", "1") == "1":  # real mic captures continue past the last word
        import numpy as np
        x = np.concatenate([np.zeros(4000, "float32"), x, np.zeros(12800, "float32")])
    for cond in ("clean16k", "phone8k"):
        if cond == "clean16k":
            xx, sr = x, 16000
        else:
            xx, _ = phone_line(x)
            sr = 8000
        t0 = time.time()
        try:
            txt = transcribe(xx, sr, lab["lang"])
            err = None
        except Exception as e:  # network or model error
            txt, err = "", repr(e)[:120]
        dt = time.time() - t0
        status, heard = check_transcript(lab["digits"], txt)
        res["rows"].append({"file": fn, "lang": lab["lang"], "cond": cond, "ok": status == "passed",
                            "expected": lab["digits"], "heard": heard, "text": txt, "sec": round(dt, 2), "err": err})
        print(f"{fn:28s} {cond:8s} {'PASS' if status=='passed' else 'fail'} {dt:5.2f}s  heard={heard}  | {txt[:70]}", flush=True)

summary = {}
for r in res["rows"]:
    k = f"{r['lang']}/{r['cond']}"
    s = summary.setdefault(k, {"n": 0, "ok": 0, "sec": 0.0})
    s["n"] += 1; s["ok"] += r["ok"]; s["sec"] += r["sec"]
for k, s in sorted(summary.items()):
    print(f"SUMMARY {k:14s} {s['ok']}/{s['n']}  avg {s['sec']/s['n']:.2f}s")
res["summary"] = summary
tag = ENGINE + (f"_{MODEL}" if ENGINE == "whisper" else "")
json.dump(res, open(os.path.join(os.path.dirname(AUD), f"stt_{tag}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
