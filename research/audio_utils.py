"""Small numpy-only audio helpers (scipy is blocked by Smart App Control on this machine)."""
import io
import numpy as np
import soundfile as sf


def load(path, sr=16000):
    x, r = sf.read(path, dtype="float32")
    if x.ndim > 1:
        x = x.mean(1)
    return resample(x, r, sr) if r != sr else x


def resample(x, sr_in, sr_out):
    n = int(round(len(x) * sr_out / sr_in))
    X = np.fft.rfft(x)
    m = n // 2 + 1
    Y = np.zeros(m, dtype=complex)
    k = min(m, len(X))
    Y[:k] = X[:k]
    return (np.fft.irfft(Y, n) * (n / len(x))).astype("float32")


def mulaw_encode(x, mu=255):
    x = np.clip(x, -1, 1)
    y = np.sign(x) * np.log1p(mu * np.abs(x)) / np.log1p(mu)
    return ((y + 1) / 2 * mu + 0.5).astype(np.uint8)


def mulaw_decode(u, mu=255):
    y = 2 * (u.astype("float32") / mu) - 1
    return (np.sign(y) * ((1 + mu) ** np.abs(y) - 1) / mu).astype("float32")


def bandlimit(x, sr, lo=300, hi=3400):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / sr)
    X[(f < lo) | (f > hi)] = 0
    return np.fft.irfft(X, len(x)).astype("float32")


def phone_line(x, sr=16000):
    """Simulate a narrowband phone call: 300-3400 Hz, 8 kHz, G.711 mu-law. Returns (8k float, mulaw bytes)."""
    y = resample(bandlimit(x, sr), sr, 8000)
    y = y / max(1e-6, np.abs(y).max()) * 0.7
    u = mulaw_encode(y)
    return mulaw_decode(u), u.tobytes()


def simulate_replay(x, sr=16000, seed=0):
    """Crude loudspeaker->mic replay: small-speaker band-limit, room reverb, gain change, mic noise."""
    rng = np.random.default_rng(seed)
    y = bandlimit(x, sr, 250, 7000)
    ir_len = int(0.25 * sr)
    t = np.arange(ir_len) / sr
    ir = rng.standard_normal(ir_len) * np.exp(-t / 0.06)
    ir[0] = 1.0
    y = np.convolve(y, ir / np.abs(ir).sum() * 4, mode="full")[: len(x)]
    y = y / max(1e-6, np.abs(y).max()) * 0.6
    y += rng.standard_normal(len(y)).astype("float32") * 0.003
    return y.astype("float32")


def g711_ulaw_bytes(x8k):
    """Real G.711 mu-law bitstream (what Twilio/Telnyx send and /v1/stream?encoding=mulaw expects)."""
    try:
        import audioop
    except ImportError:
        import audioop_lts as audioop  # noqa
    pcm = (np.clip(x8k, -1, 1) * 32767).astype("<i2").tobytes()
    return audioop.lin2ulaw(pcm, 2)


def to_wav_bytes(x, sr):
    b = io.BytesIO()
    sf.write(b, x, sr, format="WAV", subtype="PCM_16")
    return b.getvalue()
