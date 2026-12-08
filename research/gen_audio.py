"""Generate labelled synthetic test audio (stock Microsoft neural TTS voices, not clones of anyone).

Outputs to <out>/:
  digits_<lang>_<voice>_<i>.wav   prompt-style utterance with 5 random digits (16 kHz mono)
  passage_<lang>_<voice>.wav      ~20 s enrolment passage
  labels.json                     expected digits per clip
"""
import asyncio, io, json, random, sys, os
import numpy as np, soundfile as sf
import edge_tts


def resample_poly(x, up, down):  # numpy-only (scipy DLLs are blocked by Smart App Control here)
    n = int(round(len(x) * up / down))
    X = np.fft.rfft(x)
    m = n // 2 + 1
    Y = np.zeros(m, dtype=complex)
    k = min(m, len(X))
    Y[:k] = X[:k]
    return np.fft.irfft(Y, n) * (n / len(x))

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
random.seed(7)

VOICES = {
    "en": ["en-IN-NeerjaNeural", "en-IN-PrabhatNeural"],
    "hi": ["hi-IN-SwaraNeural", "hi-IN-MadhurNeural"],
    "kn": ["kn-IN-SapnaNeural", "kn-IN-GaganNeural"],
}
DIGIT_WORDS = {
    "en": ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"],
    "hi": ["शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ"],
    "kn": ["ಸೊನ್ನೆ", "ಒಂದು", "ಎರಡು", "ಮೂರು", "ನಾಲ್ಕು", "ಐದು", "ಆರು", "ಏಳು", "ಎಂಟು", "ಒಂಬತ್ತು"],
}
NAME = {"en": "My name is Lakshmi.", "hi": "मेरा नाम लक्ष्मी है।", "kn": "ನನ್ನ ಹೆಸರು ಲಕ್ಷ್ಮಿ."}
sys.path.insert(0, sys.argv[2])  # base app dir, for PASSAGES
from challenges import PASSAGES  # noqa


async def tts(text, voice):
    buf = io.BytesIO()
    async for chunk in edge_tts.Communicate(text, voice, rate="-15%").stream():
        if chunk["type"] == "audio":
            buf.write(chunk["data"])
    buf.seek(0)
    x, sr = sf.read(buf, dtype="float32")
    if x.ndim > 1:
        x = x.mean(1)
    if sr != 16000:
        g = np.gcd(sr, 16000)
        x = resample_poly(x, 16000 // g, sr // g).astype("float32")
    return x


async def main():
    labels = {}
    for lang, voices in VOICES.items():
        for v in voices:
            short = v.split("-")[2].replace("Neural", "").lower()
            x = await tts(PASSAGES[lang] + " " + PASSAGES[lang].split(".")[0] + ".", v)
            sf.write(f"{OUT}/passage_{lang}_{short}.wav", x, 16000)
            for i in range(4):
                d = [random.randrange(10) for _ in range(5)]
                # half the clips use words, half use bare numerals (the recogniser may get either)
                text = NAME[lang] + " " + ", ".join(DIGIT_WORDS[lang][k] for k in d) + "."
                x = await tts(text, v)
                fn = f"digits_{lang}_{short}_{i}.wav"
                sf.write(f"{OUT}/{fn}", x, 16000)
                labels[fn] = {"lang": lang, "voice": v, "digits": d, "seconds": round(len(x) / 16000, 2)}
                print(fn, d, labels[fn]["seconds"], "s", flush=True)
    json.dump(labels, open(f"{OUT}/labels.json", "w"), indent=1, ensure_ascii=False)


asyncio.run(main())
