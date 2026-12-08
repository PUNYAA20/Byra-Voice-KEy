"""Live check of the server-side spoken-code check (needs internet, spends no DetectifAI credits).

Fixtures are stock Microsoft neural TTS voices saying "my name is Lakshmi" + 5 digits (synthetic, not a real
person). Two of them are clips the recogniser got slightly wrong in our smoke test, on purpose.
Run:  python tests/test_stt_live.py
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import stt  # noqa: E402
from challenges import check_transcript  # noqa: E402

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
CASES = {
    "digits_en_prabhat_3.wav": ("en", [4, 6, 2, 8, 1]),
    "digits_hi_swara_1.wav": ("hi", [9, 9, 3, 5, 1]),
    "digits_kn_gagan_2.wav": ("kn", [7, 5, 2, 9, 1]),
    "digits_kn_sapna_0.wav": ("kn", [6, 2, 5, 2, 7]),
}

ok = 0
for fn, (lang, digits) in CASES.items():
    r = stt.transcribe(open(os.path.join(FIX, fn), "rb").read(), lang)
    status, heard = check_transcript(digits, r["text"])
    good = status in ("passed", "passed_tolerant")
    ok += good
    print(f"{'ok ' if good else 'BAD'} {fn:26s} {lang} expected {digits} -> {status:15s} {r['seconds']}s  "
          f"heard='{r['text']}' {r['error'] or ''}")
print(f"{ok}/{len(CASES)} passed")
sys.exit(0 if ok == len(CASES) else 1)
