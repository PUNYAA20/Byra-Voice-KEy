"""
Server-side speech-to-text for the spoken one-time code.

Why on the server: the browser used to send its own transcript, which anyone could forge with one request.
Now the server transcribes the same audio that goes to Eidos, so the code check and the voice check are
done on one recording.

Engine: Google Web Speech (via the SpeechRecognition package). In our smoke test on synthetic en/hi/kn clips,
clean and 8 kHz phone-line, it matched 43/48 codes exactly and 47/48 when one digit may differ
(research/plan.md, A2/A6). It needs internet and uses a free, rate-limited endpoint: fine for a demo,
not for production (use a paid/onsite ASR there).

If STT is unavailable the result is "unchecked" and the risk engine offers staff confirmation or OTP,
so a network problem never locks anyone out.
"""
import io
import os
import time

import numpy as np
import soundfile as sf

ENGINE = os.environ.get("STT_ENGINE", "google")  # google | none
LOCALES = {"en": "en-IN", "hi": "hi-IN", "kn": "kn-IN"}
TRAIL_PAD_S = 0.8  # recognisers drop the last word when audio stops right after it (smoke test: 4/8 -> 8/8)


class STTResult(dict):
    """{'text': str|None, 'engine': str, 'error': str|None, 'seconds': float, 'audio_seconds': float}"""


def decode(audio_bytes):
    """Return (mono float32 samples, sample_rate). WAV/FLAC/OGG via soundfile; WebM/M4A via PyAV if installed."""
    try:
        x, sr = sf.read(io.BytesIO(audio_bytes), dtype="float32")
    except Exception:
        x, sr = _decode_av(audio_bytes)
    if x.ndim > 1:
        x = x.mean(axis=1)
    return x.astype("float32"), sr


def _decode_av(audio_bytes):
    import av  # optional dependency; only needed for uploaded non-WAV files
    with av.open(io.BytesIO(audio_bytes)) as c:
        rs = av.AudioResampler(format="flt", layout="mono", rate=16000)
        chunks = []
        for frame in c.decode(audio=0):
            for f in rs.resample(frame):
                chunks.append(f.to_ndarray().reshape(-1))
    return (np.concatenate(chunks) if chunks else np.zeros(0, "float32")), 16000


def transcribe(audio_bytes, lang):
    t0 = time.time()
    res = STTResult(text=None, engine=ENGINE, error=None, seconds=0.0, audio_seconds=0.0)
    if ENGINE == "none":
        res["error"] = "disabled"
        return res
    try:
        x, sr = decode(audio_bytes)
        res["audio_seconds"] = round(len(x) / sr, 2) if sr else 0.0
        if len(x) < sr * 0.5:
            res["error"] = "too_short"
            return res
        x = np.concatenate([x, np.zeros(int(TRAIL_PAD_S * sr), "float32")])
        pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
        import speech_recognition as srlib
        try:
            res["text"] = srlib.Recognizer().recognize_google(
                srlib.AudioData(pcm, sr, 2), language=LOCALES.get(lang, "en-IN"))
        except srlib.UnknownValueError:
            res["text"] = ""  # heard audio but no words: a real "failed", not "unchecked"
    except Exception as e:  # network down, decoder missing, quota...
        res["error"] = f"{type(e).__name__}: {str(e)[:120]}"
    res["seconds"] = round(time.time() - t0, 2)
    return res
