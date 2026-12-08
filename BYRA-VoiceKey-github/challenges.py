"""
Random spoken challenges (one-time digit codes) in English, Hindi and Kannada.

A challenge is single-use and expires quickly. This makes a pre-recorded
clip much less useful: an old recording will not contain today's digits.
It does NOT stop a real-time voice clone on its own, which is why the
verify step can also run DetectifAI's deepfake check.
"""
import os
import secrets
import time
import unicodedata
import uuid

import captcha

CHALLENGE_TTL_SECONDS = 120
DIGITS = 5
# Anti-cloning time limit: once the CAPTCHA is solved and the code appears, the person has RESPONSE_WINDOW_S
# seconds to say it (the browser records for at most that long). The server accepts the answer only if it arrives
# within the window plus UPLOAD_GRACE_S for the upload, so a voice-cloning tool has almost no time to work.
RESPONSE_WINDOW_S = float(os.environ.get("RESPONSE_WINDOW_S", "6"))
UPLOAD_GRACE_S = float(os.environ.get("UPLOAD_GRACE_S", "4"))
TEST_DIGITS = os.environ.get("CHALLENGE_TEST_DIGITS")  # automated UI tests only; never set in a real deployment

LANGUAGES = {
    "en": {"label": "English", "speech_code": "en-IN"},
    "hi": {"label": "हिंदी (Hindi)", "speech_code": "hi-IN"},
    "kn": {"label": "ಕನ್ನಡ (Kannada)", "speech_code": "kn-IN"},
}

DIGIT_WORDS = {
    "en": ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"],
    "hi": ["शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ"],
    "kn": ["ಸೊನ್ನೆ", "ಒಂದು", "ಎರಡು", "ಮೂರು", "ನಾಲ್ಕು", "ಐದು", "ಆರು", "ಏಳು", "ಎಂಟು", "ಒಂಬತ್ತು"],
}

# Extra spellings speech recognisers commonly return.
EXTRA_WORDS = {
    "oh": 0, "o": 0, "for": 4, "to": 2, "too": 2, "won": 1, "ate": 8,
    "पांच": 5, "छः": 6, "छे": 6, "छ": 6, "सुन्ना": 0, "ज़ीरो": 0, "जीरो": 0,
    "ಒಂಬತ್": 9, "ಎಂಟ್": 8, "ಝೀರೋ": 0,
    # Seen in our phone-line test: Google heard ಎಂಟು (eight) as ಎಂದು ("that"). A stray 8 elsewhere in the
    # sentence is harmless: the code must appear as a contiguous run of digits.
    "ಎಂದು": 8,
}

# Digits only: with a 6-second window there is no time for the name as well (5 digits are still >= 2 s of speech,
# which is what Eidos needs to verify).
PROMPTS = {
    "en": "Say these numbers clearly:",
    "hi": "ये अंक साफ़-साफ़ बोलिए:",
    "kn": "ಈ ಅಂಕೆಗಳನ್ನು ಸ್ಪಷ್ಟವಾಗಿ ಹೇಳಿ:",
}

# Enrolment passages: ~20 seconds of natural reading. Teammates who are
# native speakers should proofread these before the demo.
PASSAGES = {
    "en": ("This is my voice. Today the weather is pleasant and the market is busy. "
           "In my village there is an old temple, a school and a big lake. "
           "In the morning people go to work in the fields and come back home in the evening. "
           "I like eating dinner with my family and talking about our day."),
    "hi": ("यह मेरी आवाज़ है। आज मौसम अच्छा है और बाज़ार में बहुत भीड़ है। "
           "मेरे गाँव में एक पुराना मंदिर, एक स्कूल और एक बड़ा तालाब है। "
           "सुबह लोग खेतों में काम करने जाते हैं और शाम को घर लौटते हैं। "
           "मुझे अपने परिवार के साथ खाना खाना और दिन भर की बातें करना अच्छा लगता है।"),
    "kn": ("ಇದು ನನ್ನ ಧ್ವನಿ. ಇಂದು ಹವಾಮಾನ ಚೆನ್ನಾಗಿದೆ ಮತ್ತು ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ತುಂಬಾ ಜನ ಇದ್ದಾರೆ. "
           "ನಮ್ಮ ಊರಿನಲ್ಲಿ ಒಂದು ಹಳೆಯ ದೇವಸ್ಥಾನ, ಒಂದು ಶಾಲೆ ಮತ್ತು ಒಂದು ದೊಡ್ಡ ಕೆರೆ ಇದೆ. "
           "ಬೆಳಿಗ್ಗೆ ಜನರು ಹೊಲದಲ್ಲಿ ಕೆಲಸಕ್ಕೆ ಹೋಗುತ್ತಾರೆ ಮತ್ತು ಸಂಜೆ ಮನೆಗೆ ಮರಳುತ್ತಾರೆ. "
           "ನನಗೆ ನನ್ನ ಕುಟುಂಬದೊಂದಿಗೆ ಊಟ ಮಾಡುವುದು ಮತ್ತು ಮಾತನಾಡುವುದು ಇಷ್ಟ."),
}

# Varied enrolment text: an opener plus 4 sentences drawn at random from a pool, so every enrolment
# (and every extra sample) reads something different. Eidos is text-independent, so the words don't
# matter for the voiceprint; varied text gives it more varied speech. Native speakers should proofread.
PASSAGE_OPENER = {"en": "This is my voice.", "hi": "यह मेरी आवाज़ है।", "kn": "ಇದು ನನ್ನ ಧ್ವನಿ."}
PASSAGE_POOL = {
    "en": [
        "Today the weather is pleasant and the market is busy.",
        "In my village there is an old temple, a school and a big lake.",
        "In the morning people go to work in the fields and come back home in the evening.",
        "I like eating dinner with my family and talking about our day.",
        "My grandson goes to school by bus every morning.",
        "We grow rice, ragi and vegetables on our small farm.",
        "On Sundays we visit the temple and meet our old friends.",
        "The doctor said to walk a little every day and drink more water.",
        "In the rainy season the river near our house becomes very full.",
        "We buy milk, rice and fresh vegetables from the shop near the bus stand.",
        "My daughter calls me every evening to ask how I am.",
        "During the festival the whole street is decorated with lights and flowers.",
    ],
    "hi": [
        "आज मौसम अच्छा है और बाज़ार में बहुत भीड़ है।",
        "मेरे गाँव में एक पुराना मंदिर, एक स्कूल और एक बड़ा तालाब है।",
        "सुबह लोग खेतों में काम करने जाते हैं और शाम को घर लौटते हैं।",
        "मुझे अपने परिवार के साथ खाना खाना और दिन भर की बातें करना अच्छा लगता है।",
        "मेरा पोता हर सुबह बस से स्कूल जाता है।",
        "हम अपने छोटे से खेत में धान, रागी और सब्ज़ियाँ उगाते हैं।",
        "रविवार को हम मंदिर जाते हैं और पुराने दोस्तों से मिलते हैं।",
        "डॉक्टर ने कहा है कि रोज़ थोड़ा चलें और ज़्यादा पानी पिएँ।",
        "बरसात के मौसम में हमारे घर के पास वाली नदी पूरी भर जाती है।",
        "हम बस स्टैंड के पास वाली दुकान से दूध, चावल और ताज़ी सब्ज़ियाँ लाते हैं।",
        "मेरी बेटी हर शाम फ़ोन करके मेरा हाल पूछती है।",
        "त्योहार के समय पूरी गली रोशनी और फूलों से सजी होती है।",
    ],
    "kn": [
        "ಇಂದು ಹವಾಮಾನ ಚೆನ್ನಾಗಿದೆ ಮತ್ತು ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ತುಂಬಾ ಜನ ಇದ್ದಾರೆ.",
        "ನಮ್ಮ ಊರಿನಲ್ಲಿ ಒಂದು ಹಳೆಯ ದೇವಸ್ಥಾನ, ಒಂದು ಶಾಲೆ ಮತ್ತು ಒಂದು ದೊಡ್ಡ ಕೆರೆ ಇದೆ.",
        "ಬೆಳಿಗ್ಗೆ ಜನರು ಹೊಲದಲ್ಲಿ ಕೆಲಸಕ್ಕೆ ಹೋಗುತ್ತಾರೆ ಮತ್ತು ಸಂಜೆ ಮನೆಗೆ ಮರಳುತ್ತಾರೆ.",
        "ನನಗೆ ನನ್ನ ಕುಟುಂಬದೊಂದಿಗೆ ಊಟ ಮಾಡುವುದು ಮತ್ತು ಮಾತನಾಡುವುದು ಇಷ್ಟ.",
        "ನನ್ನ ಮೊಮ್ಮಗ ಪ್ರತಿದಿನ ಬೆಳಿಗ್ಗೆ ಬಸ್ಸಿನಲ್ಲಿ ಶಾಲೆಗೆ ಹೋಗುತ್ತಾನೆ.",
        "ನಾವು ನಮ್ಮ ಚಿಕ್ಕ ಹೊಲದಲ್ಲಿ ಭತ್ತ, ರಾಗಿ ಮತ್ತು ತರಕಾರಿ ಬೆಳೆಯುತ್ತೇವೆ.",
        "ಭಾನುವಾರ ನಾವು ದೇವಸ್ಥಾನಕ್ಕೆ ಹೋಗಿ ಹಳೆಯ ಸ್ನೇಹಿತರನ್ನು ಭೇಟಿ ಮಾಡುತ್ತೇವೆ.",
        "ಪ್ರತಿದಿನ ಸ್ವಲ್ಪ ನಡೆಯಿರಿ ಮತ್ತು ಹೆಚ್ಚು ನೀರು ಕುಡಿಯಿರಿ ಎಂದು ವೈದ್ಯರು ಹೇಳಿದರು.",
        "ಮಳೆಗಾಲದಲ್ಲಿ ನಮ್ಮ ಮನೆಯ ಹತ್ತಿರದ ನದಿ ತುಂಬಿ ಹರಿಯುತ್ತದೆ.",
        "ನಾವು ಬಸ್ ನಿಲ್ದಾಣದ ಹತ್ತಿರದ ಅಂಗಡಿಯಿಂದ ಹಾಲು, ಅಕ್ಕಿ ಮತ್ತು ತಾಜಾ ತರಕಾರಿ ತರುತ್ತೇವೆ.",
        "ನನ್ನ ಮಗಳು ಪ್ರತಿದಿನ ಸಂಜೆ ಫೋನ್ ಮಾಡಿ ನಾನು ಹೇಗಿದ್ದೇನೆ ಎಂದು ಕೇಳುತ್ತಾಳೆ.",
        "ಹಬ್ಬದ ಸಮಯದಲ್ಲಿ ಇಡೀ ಬೀದಿಯನ್ನು ದೀಪಗಳು ಮತ್ತು ಹೂವುಗಳಿಂದ ಅಲಂಕರಿಸುತ್ತಾರೆ.",
    ],
}


def make_passage(lang, n=4, avoid=None):
    """Opener + n random sentences (~20 s of reading). Tries not to repeat the text shown just before."""
    lang = lang if lang in PASSAGE_POOL else "en"
    rng = secrets.SystemRandom()
    text = None
    for _ in range(5):
        text = " ".join([PASSAGE_OPENER[lang]] + rng.sample(PASSAGE_POOL[lang], n))
        if text != avoid:
            break
    return text


_WORD_TO_DIGIT = {}
for _lang, _words in DIGIT_WORDS.items():
    for _i, _w in enumerate(_words):
        _WORD_TO_DIGIT[_w.lower()] = _i
for _w, _d in EXTRA_WORDS.items():
    _WORD_TO_DIGIT[_w.lower()] = _d


class ChallengeStore:
    """In-memory, single-use challenges. Fine for a demo; use Redis in production."""

    def __init__(self):
        self._items = {}

    def create(self, speaker_id, language, with_captcha=True):
        """New one-time code. With a CAPTCHA (the app), the digits stay on the server until reveal() succeeds."""
        language = language if language in LANGUAGES else "en"
        if TEST_DIGITS:
            digits = [int(c) for c in TEST_DIGITS if c.isdigit()][:DIGITS]
        else:
            digits = [secrets.randbelow(10) for _ in range(DIGITS)]
        cid = uuid.uuid4().hex
        rec = {"speaker_id": speaker_id, "language": language, "digits": digits,
               "created": time.time(), "used": False, "revealed_at": None if with_captcha else time.time(),
               "captcha": captcha.new_answer() if with_captcha else None, "captcha_tries": 0}
        self._items[cid] = rec
        out = {"challenge_id": cid, "expires_in": CHALLENGE_TTL_SECONDS, "window_s": RESPONSE_WINDOW_S}
        if with_captcha:
            out.update({"captcha": captcha.svg_data_uri(rec["captcha"]), "captcha_tries_left": captcha.MAX_TRIES})
        else:
            out.update(self._public(rec))
        return out

    @staticmethod
    def _public(rec):
        lang = rec["language"]
        return {"digits": "  ".join(str(d) for d in rec["digits"]),
                "words": "  ".join(DIGIT_WORDS[lang][d] for d in rec["digits"]),
                "prompt": PROMPTS[lang], "speech_code": LANGUAGES[lang]["speech_code"]}

    def _usable(self, cid, speaker_id):
        ch = self._items.get(cid)
        if not ch:
            return None, "unknown"
        if ch["speaker_id"] != speaker_id:
            return None, "wrong_speaker"
        if ch["used"]:
            return None, "reused"
        if time.time() - ch["created"] > CHALLENGE_TTL_SECONDS:
            ch["used"] = True
            return None, "expired"
        return ch, None

    def new_captcha(self, cid, speaker_id):
        """A fresh picture for the same code (counts as no extra try)."""
        ch, problem = self._usable(cid, speaker_id)
        if problem or not ch.get("captcha") or ch["revealed_at"]:
            return None, problem or "no_captcha"
        ch["captcha"] = captcha.new_answer()
        return {"captcha": captcha.svg_data_uri(ch["captcha"]),
                "captcha_tries_left": captcha.MAX_TRIES - ch["captcha_tries"]}, None

    def reveal(self, cid, speaker_id, answer):
        """Check the CAPTCHA. Right: reveal the digits and start the response window. Wrong: a new picture;
        after MAX_TRIES wrong answers the code is burnt."""
        ch, problem = self._usable(cid, speaker_id)
        if problem:
            return None, problem
        if ch["revealed_at"]:
            return None, "already_revealed"
        if not captcha.matches(ch["captcha"], answer):
            ch["captcha_tries"] += 1
            left = captcha.MAX_TRIES - ch["captcha_tries"]
            if left <= 0:
                ch["used"] = True
                return None, "captcha_locked"
            ch["captcha"] = captcha.new_answer()
            return {"captcha": captcha.svg_data_uri(ch["captcha"]), "captcha_tries_left": left}, "captcha_wrong"
        ch["revealed_at"] = time.time()
        return {**self._public(ch), "window_s": RESPONSE_WINDOW_S}, None

    def consume(self, cid, speaker_id):
        """Returns (challenge or None, problem string or None). Marks it used.
        Problems: unknown, wrong_speaker, reused, expired, captcha_required (code never revealed),
        too_slow (answer arrived after the response window)."""
        ch, problem = self._usable(cid, speaker_id)
        if problem:
            return None, problem
        ch["used"] = True
        if not ch["revealed_at"]:
            return None, "captcha_required"
        ch["response_s"] = round(time.time() - ch["revealed_at"], 1)
        if ch["captcha"] and ch["response_s"] > RESPONSE_WINDOW_S + UPLOAD_GRACE_S:
            return None, "too_slow"
        return ch, None


def extract_digits(transcript):
    """Turn '4 7 two ನಾಲ್ಕು ९' into [4, 7, 2, 4, 9]. Handles any Unicode digit script."""
    out = []
    if not transcript:
        return out
    cleaned = transcript.lower()
    for ch in ",.;:!?।-–—()\"'":
        cleaned = cleaned.replace(ch, " ")
    for tok in cleaned.split():
        if all(unicodedata.digit(c, None) is not None for c in tok):
            out.extend(unicodedata.digit(c) for c in tok)
        elif tok in _WORD_TO_DIGIT:
            out.append(_WORD_TO_DIGIT[tok])
    return out


def _edit_distance(a, b):
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, d[0] = d[0], i
        for j, y in enumerate(b, 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (x != y))
    return d[-1]


def check_transcript(expected_digits, transcript, tolerance=1):
    """
    'passed'          the expected digits appear, in order, in the transcript
    'passed_tolerant' they appear with at most `tolerance` digits dropped, added or misheard
    'failed'          heard something else ('' = audio but no words)
    'unchecked'       no transcript at all (STT unavailable)

    Tolerance 1 lifted our smoke-test pass rate from 90% to 98% (en/hi/kn), while the chance that a clip
    with some *other* random 5-digit code passes rises only from 0.001% to ~0.12% (and it must still
    pass the Eidos voice match). Elderly users should not be refused for one slurred digit.
    """
    if transcript is None:
        return "unchecked", []
    heard = extract_digits(transcript)
    n = len(expected_digits)
    for i in range(len(heard) - n + 1):
        if heard[i:i + n] == expected_digits:
            return "passed", heard
    if tolerance and heard and n >= 5:  # on short codes one error would let almost anything through
        best = min(
            _edit_distance(expected_digits, heard[i:i + L])
            for L in range(max(1, n - tolerance), n + tolerance + 1)
            for i in range(0, max(1, len(heard) - L + 1))
        )
        if best <= tolerance:
            return "passed_tolerant", heard
    return "failed", heard
