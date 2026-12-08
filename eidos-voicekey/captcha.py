"""
Picture CAPTCHA, generated on our server as SVG (no third-party service, works offline at a service centre).

Why it is here: the one-time code is only revealed after the CAPTCHA is solved, and the answer must then arrive
within a few seconds (see challenges.RESPONSE_WINDOW_S). A bot can't fetch codes in bulk, and a voice-cloning tool
gets almost no time to turn fresh digits into cloned speech.

Honest limit: this is a demo-grade CAPTCHA. A determined attacker can OCR it; a real deployment would harden it
(glyphs drawn as paths, rate limits per device) or rely on staff at the counter. Characters that look alike
(O/0, I/1, S/5, B/8, G/6, Q, Z/2) are left out so elderly users aren't tripped up.
"""
import base64
import os
import secrets

ALPHABET = "ACDEFHJKLMNPRTUVWXY34679"
LENGTH = 5
MAX_TRIES = 3
FIXED = os.environ.get("CAPTCHA_TEST_ANSWER") or None  # automated tests only; never set in a real deployment

_rng = secrets.SystemRandom()


def new_answer():
    return FIXED or "".join(_rng.choice(ALPHABET) for _ in range(LENGTH))


def normalise(text):
    return "".join(ch for ch in (text or "").upper() if not ch.isspace())


def matches(answer, given):
    return bool(answer) and secrets.compare_digest(normalise(answer), normalise(given))


def svg_data_uri(answer):
    """Return the CAPTCHA picture as a data: URI (SVG): tilted letters, varied sizes, noise curves and dots."""
    w, h = 240, 84
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
             '<rect width="100%" height="100%" rx="12" fill="#f3ebdd"/>']
    for _ in range(26):  # dots
        parts.append(f'<circle cx="{_rng.uniform(0, w):.1f}" cy="{_rng.uniform(0, h):.1f}" r="{_rng.uniform(0.8, 2.2):.1f}" '
                     f'fill="#6b5a40" opacity="{_rng.uniform(0.25, 0.6):.2f}"/>')
    for _ in range(3):  # curves behind the text
        parts.append(_curve(w, h, "#a8977c", 1.4))
    step = (w - 36) / LENGTH
    for i, ch in enumerate(answer):
        x = 22 + i * step + _rng.uniform(-4, 4)
        y = 56 + _rng.uniform(-8, 8)
        rot = _rng.uniform(-28, 28)
        size = _rng.uniform(34, 44)
        skew = _rng.uniform(-12, 12)
        fill = _rng.choice(["#161412", "#2b2620", "#3a332b", "#6b2a1e"])
        parts.append(f'<text x="{x:.1f}" y="{y:.1f}" font-family="Georgia, \'Courier New\', serif" font-weight="700" '
                     f'font-size="{size:.0f}" fill="{fill}" transform="rotate({rot:.1f} {x + 12:.1f} {y - 14:.1f}) '
                     f'skewX({skew:.1f})">{ch}</text>')
    for _ in range(2):  # curves across the text
        parts.append(_curve(w, h, "#161412", 2.2))
    parts.append("</svg>")
    return "data:image/svg+xml;base64," + base64.b64encode("".join(parts).encode()).decode()


def _curve(w, h, colour, width):
    y0, y1 = _rng.uniform(10, h - 10), _rng.uniform(10, h - 10)
    c1 = (_rng.uniform(40, 100), _rng.uniform(0, h))
    c2 = (_rng.uniform(140, 200), _rng.uniform(0, h))
    return (f'<path d="M0 {y0:.1f} C {c1[0]:.1f} {c1[1]:.1f}, {c2[0]:.1f} {c2[1]:.1f}, {w} {y1:.1f}" '
            f'stroke="{colour}" stroke-width="{width}" fill="none" opacity="0.7"/>')
