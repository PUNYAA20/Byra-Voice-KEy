"""
End-to-end test of the real UI in Microsoft Edge (headless) with a fake microphone. DEMO MODE (no credits).

Flow per scenario: open the app -> fill the Verify form -> "Get my code" -> read the digits off the page ->
synthesise speech saying those digits (stock TTS voice) -> feed it to Edge's fake mic -> press record ->
wait for the result badge. Exercises: browser WAV / 8 kHz mu-law capture, auto-stop on silence, the live-call
WebSocket (mock), server-side STT (real Google), risk engine and result rendering.

Run (from eidos-voicekey/):  python tests/e2e_edge.py
Needs: pip install edge-tts websockets requests numpy soundfile SpeechRecognition
"""
import asyncio
import io
import json
import os
import subprocess
import sys
import tempfile
import time

import numpy as np
import requests
import soundfile as sf

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 5057
TMP = tempfile.mkdtemp()
MIC = os.path.join(TMP, "mic.wav")
VOICE = {"en": "en-IN-PrabhatNeural", "hi": "hi-IN-SwaraNeural", "kn": "kn-IN-SapnaNeural"}
WORDS = {"en": "zero one two three four five six seven eight nine".split(),
         "hi": ["शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ"],
         "kn": ["ಸೊನ್ನೆ", "ಒಂದು", "ಎರಡು", "ಮೂರು", "ನಾಲ್ಕು", "ಐದು", "ಆರು", "ಏಳು", "ಎಂಟು", "ಒಂಬತ್ತು"]}
NAME = {"en": "My name is Lakshmi.", "hi": "मेरा नाम लक्ष्मी है।", "kn": "ನನ್ನ ಹೆಸರು ಲಕ್ಷ್ಮಿ."}


async def tts(text, voice):
    import edge_tts
    for attempt in range(4):  # the TTS service drops connections now and then on this network
        buf = io.BytesIO()
        try:
            async for ch in edge_tts.Communicate(text, voice, rate="-15%").stream():
                if ch["type"] == "audio":
                    buf.write(ch["data"])
            break
        except Exception as e:
            if attempt == 3:
                raise
            print(f"    (TTS retry {attempt + 1}: {type(e).__name__})")
            await asyncio.sleep(2 + 2 * attempt)
    buf.seek(0)
    x, sr = sf.read(buf, dtype="float32")
    return (x.mean(1) if x.ndim > 1 else x), sr


def write_mic(x, sr, lead=0.6, tail=4.0):
    x = np.concatenate([np.zeros(int(sr * lead)), x, np.zeros(int(sr * tail))]).astype("float32")
    sf.write(MIC, x, sr, subtype="PCM_16")


class CDP:
    def __init__(self, ws):
        self.ws, self.i = ws, 0

    async def ev(self, js, timeout=30):
        self.i += 1
        await self.ws.send(json.dumps({"id": self.i, "method": "Runtime.evaluate",
                                       "params": {"expression": js, "awaitPromise": True, "returnByValue": True}}))
        while True:
            m = json.loads(await asyncio.wait_for(self.ws.recv(), timeout))
            if m.get("id") == self.i:
                return m.get("result", {}).get("result", {}).get("value")


TEST_DIGITS = [4, 2, 7, 1, 9]   # the app is started with CHALLENGE_TEST_DIGITS so the test can prepare the voice in time
CAPTCHA = "TEST7"                # ... and CAPTCHA_TEST_ANSWER (the test can't read the picture)


async def open_captcha(cdp, lang, mock, channel="app"):
    """Fill the Verify form, press Get my code, and wait for the CAPTCHA. Returns True if the CAPTCHA appeared."""
    await cdp.ev(f"""(() => {{ go('verify');
      const ch = document.querySelector('input[name=channel][value={channel}]'); if (ch) ch.checked = true;
      document.querySelector('#vId').value = 'E2E-1'; document.querySelector('#vLang').value = '{lang}';
      const m = document.querySelector('#vMock'); if (m) m.value = '{mock}';
      const r = document.querySelector('#vResult'); r.className = 'result hidden'; r.innerHTML = '';
      document.querySelector('#vCall').innerHTML = ''; challenge = null; return 1; }})()""")
    await cdp.ev("document.querySelector('#vGetCode').click(), 1")
    for _ in range(40):
        if await cdp.ev("!!document.querySelector('#capIn')"):
            return True
        await asyncio.sleep(0.25)
    return False


async def solve_captcha(cdp, answer=CAPTCHA):
    await cdp.ev(f"(() => {{ document.querySelector('#capIn').value = '{answer}'; document.querySelector('#capGo').click(); return 1; }})()")


async def scenario(cdp, name, lang, channel, mock, say="code", expect=None):
    shown = await open_captcha(cdp, lang, mock, channel)
    hidden = await cdp.ev("!document.querySelector('#vChallenge .digits')")   # code must be hidden behind the CAPTCHA
    d = TEST_DIGITS
    spoken = d if say == "code" else [(v + 3) % 10 for v in d]  # 'wrong' = an old recording with other digits
    x, sr = await tts(", ".join(WORDS[lang][k] for k in spoken) + ".", VOICE[lang])
    write_mic(x, sr)                     # ready before the code appears: recording starts the moment it does
    await solve_captcha(cdp)
    t0 = time.time()
    res = None
    while time.time() - t0 < 60:
        res = await cdp.ev("""(() => { const b = document.querySelector('#vResult .badge');
            if (!b) return null;
            return { outcome: b.textContent, heard: document.querySelector('#vHeard').textContent,
              checks: [...document.querySelectorAll('#vResult .checks li')].map(li => li.querySelector('.ic').className.split(' ')[1] + ' ' + li.querySelector('b').textContent),
              call: [...document.querySelectorAll('#vCall li')].map(li => li.textContent),
              qa: [...document.querySelectorAll('#vQa .qchip')].map(c => c.textContent.trim()),
              explain: [...document.querySelectorAll('#vResult .explain .xp-h')].map(x => x.textContent.replace(/\\s+/g, ' ').trim()) }; })()""")
        if res:
            break
        await asyncio.sleep(0.5)
    dt = time.time() - t0
    if not res:
        print("    (no result) page says:", await cdp.ev("document.querySelector('#vHeard').textContent + ' | audio check: ' + document.querySelector('#vQa').textContent + ' | btn: ' + document.querySelector('#vRecBtn').textContent"))
    ok = res and (expect is None or res["outcome"] == expect)
    print(f"\n{'PASS' if ok else 'FAIL'} {name}: code {d} said {spoken} -> {res and res['outcome']} (expected {expect}) in {dt:.1f}s")
    if res:
        print("   ", res["heard"])
        for c in res["call"]:
            print("    call:", c)
        print("    audio check:", " | ".join(res.get("qa") or []))
        for x in res.get("explain") or []:
            print("    why:", x)
        ok = ok and len(res.get("explain") or []) >= 2  # the "Why this decision" panel must render
        for c in res["checks"]:
            print("    check:", c)
        if expect in ("PASS", "FLAG"):  # answered inside the window: the timing check must be there and pass
            ok = ok and "pass Answered within the time limit" in res["checks"]
    print(f"    CAPTCHA shown first: {shown}, code hidden until solved: {hidden}")
    return bool(ok and shown and hidden)


async def scenario_captcha_wrong(cdp):
    """A wrong CAPTCHA answer: an error and a new picture, and the code stays hidden."""
    shown = await open_captcha(cdp, "en", "match")
    await solve_captcha(cdp, "WRONG")
    await asyncio.sleep(1.0)
    err = await cdp.ev("(document.querySelector('#vChallenge .msg.bad') || {}).textContent || ''")
    hidden = await cdp.ev("!document.querySelector('#vChallenge .digits')")
    ok = shown and "match the picture" in err and hidden
    print(f"\n{'PASS' if ok else 'FAIL'} Wrong CAPTCHA keeps the code hidden: {err!r}")
    return bool(ok)


async def scenario_silent(cdp):
    """Audio pre-check: a silent mic must be stopped in the browser and never sent to Eidos."""
    await open_captcha(cdp, "en", "match")
    write_mic(np.zeros(16000 * 20, "float32"), 16000)
    await solve_captcha(cdp)
    t0, heard = time.time(), ""
    while time.time() - t0 < 40:
        heard = await cdp.ev("document.querySelector('#vHeard').textContent") or ""
        if "Not sent" in heard:
            break
        await asyncio.sleep(0.5)
    sent = await cdp.ev("!!document.querySelector('#vResult .badge')")
    ok = "Not sent" in heard and not sent
    print(f"\n{'PASS' if ok else 'FAIL'} Silent microphone is blocked before Eidos: {heard!r}")
    return ok


async def main():
    env = dict(os.environ, DETECTIF_MOCK="1", DETECTIF_API_KEY="", PORT=str(PORT),
               EIDOS_DB=os.path.join(TMP, "e2e.db"), ADMIN_PIN="1234",
               CAPTCHA_TEST_ANSWER=CAPTCHA, CHALLENGE_TEST_DIGITS="".join(map(str, TEST_DIGITS)))
    app = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2.5)
    passage = os.path.join(ROOT, "tests", "fixtures", "digits_en_prabhat_3.wav")
    r = requests.post(f"http://localhost:{PORT}/api/enroll",
                      data={"speaker_id": "E2E-1", "display_name": "Test", "language": "kn", "consent": "yes"},
                      files={"file": ("e.wav", open(passage, "rb"))})
    assert r.ok, r.text
    write_mic(np.zeros(16000, "float32"), 16000)
    edge = subprocess.Popen([EDGE, "--headless=new", f"--user-data-dir={tempfile.mkdtemp()}", "--remote-debugging-port=9333",
                             "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                             f"--use-file-for-fake-audio-capture={MIC}%noloop", "--autoplay-policy=no-user-gesture-required",
                             "--no-first-run", f"http://localhost:{PORT}/"])
    import websockets
    try:
        for _ in range(40):
            try:
                tabs = requests.get("http://127.0.0.1:9333/json", timeout=2).json()
                page = [t for t in tabs if t.get("type") == "page"][0]
                break
            except Exception:
                time.sleep(0.5)
        async with websockets.connect(page["webSocketDebuggerUrl"], max_size=None) as ws:
            cdp = CDP(ws)
            await asyncio.sleep(2)
            results = [
                await scenario(cdp, "App mic, Kannada, genuine", "kn", "app", "match", expect="PASS"),
                await scenario(cdp, "App mic, Hindi, old recording (wrong digits)", "hi", "app", "match", say="wrong", expect="RETRY"),
                await scenario(cdp, "App mic, English, genuine", "en", "app", "match", expect="PASS"),
                await scenario(cdp, "App mic, Kannada, AI-cloned voice", "kn", "app", "deepfake", expect="FLAG"),
                await scenario_silent(cdp),
                await scenario_captcha_wrong(cdp),
            ]
            # Fraud analytics must have picked up the replay (right voice, wrong code) and the AI voice.
            st = requests.get(f"http://localhost:{PORT}/api/admin/stats", headers={"X-Admin-Pin": "1234"}).json()
            kinds = sorted({a["kind"] for a in st["fraud"]["alerts"]})
            fr_ok = "Possible replay" in kinds and "AI voice" in kinds and st["fraud"]["timeline"]["buckets"]
            print(f"\n{'PASS' if fr_ok else 'FAIL'} Fraud analytics alerts: {kinds}; risk: {st['fraud']['risk']}")
            results.append(bool(fr_ok))
    finally:
        edge.kill(); app.kill()
    print(f"\n{sum(results)}/{len(results)} scenarios passed")
    sys.exit(0 if all(results) else 1)


asyncio.run(main())
