"""Smoke test: landmark (peak-pair) audio fingerprints to catch replayed / spliced audio from earlier attempts.

Store = hashes of every previous verification clip (non-reversible; no raw audio kept).
A new clip is scored by its best time-aligned hash overlap with any stored clip, per 1.5 s window,
so a clip stitched together from pieces of older attempts is caught even if no single old clip matches whole.
"""
import json, os, sys, time
import numpy as np
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_utils import load, phone_line, resample, simulate_replay

AUD = sys.argv[1]
SR = 8000  # fingerprint at phone bandwidth so it survives phone lines too
NFFT, HOP = 512, 128
FAN, DT_MAX = 6, 40


def spec(x):
    w = np.hanning(NFFT)
    n = 1 + (len(x) - NFFT) // HOP
    fr = np.stack([x[i * HOP:i * HOP + NFFT] * w for i in range(n)])
    return np.log1p(np.abs(np.fft.rfft(fr, axis=1)))


def peaks(S):
    """Local maxima above the frame median, max ~5 per frame, in 300-3400 Hz."""
    out = []
    lo, hi = int(300 / (SR / NFFT)), int(3400 / (SR / NFFT))
    for t in range(1, S.shape[0] - 1):
        row = S[t, lo:hi]
        thr = np.median(row) + 1.0
        cand = np.where((row > thr) & (row >= np.roll(row, 1)) & (row >= np.roll(row, -1))
                        & (row >= S[t - 1, lo:hi]) & (row >= S[t + 1, lo:hi]))[0]
        if len(cand):
            top = cand[np.argsort(row[cand])[-5:]]
            out += [(t, f + lo) for f in top]
    return out


def hashes(x, sr):
    if sr != SR:
        x = resample(x, sr, SR)
    pk = sorted(peaks(spec(x)))
    H = []
    for i, (t1, f1) in enumerate(pk):
        for t2, f2 in pk[i + 1:i + 1 + FAN]:
            dt = t2 - t1
            if 0 < dt <= DT_MAX:
                H.append(((f1 // 2, f2 // 2, dt), t1))
    return H


class Store:
    def __init__(self):
        self.idx = {}  # hash -> list of (clip_id, t)

    def add(self, cid, H):
        for h, t in H:
            self.idx.setdefault(h, []).append((cid, t))

    def score(self, H, win_frames=int(1.5 * SR / HOP)):
        """Max over windows of (aligned matches / hashes in window). Returns (score, clip)."""
        best = (0.0, None)
        if not H:
            return best
        tmax = max(t for _, t in H)
        for w0 in range(0, tmax + 1, win_frames // 2):
            Hw = [(h, t) for h, t in H if w0 <= t < w0 + win_frames]
            if len(Hw) < 15:
                continue
            votes = {}
            for h, t in Hw:
                for cid, ts in self.idx.get(h, ()):
                    k = (cid, (ts - t) // 2)
                    votes[k] = votes.get(k, 0) + 1
            if votes:
                (cid, _), v = max(votes.items(), key=lambda kv: kv[1])
                s = v / len(Hw)
                if s > best[0]:
                    best = (s, cid)
        return best


labels = json.load(open(os.path.join(AUD, "labels.json"), encoding="utf-8"))
NAME_SKIP = 2.6  # seconds: drop the identical "my name is Lakshmi" prefix (deterministic TTS would match itself trivially)
clips = {}
for fn in labels:
    x = load(os.path.join(AUD, fn))
    clips[fn] = x[int(NAME_SKIP * 16000):]

# "history": clips 0-2 of every voice were earlier attempts; clip 3 is the new, genuine attempt
hist = [f for f in clips if not f.endswith("_3.wav")]
fresh = [f for f in clips if f.endswith("_3.wav")]
store = Store()
t0 = time.time()
for f in hist:
    store.add(f, hashes(clips[f], 16000))
print(f"indexed {len(hist)} clips in {time.time()-t0:.2f}s, {sum(len(v) for v in store.idx.values())} hash entries")

rows = []
def test(kind, x, sr, attack):
    t = time.time()
    s, c = store.score(hashes(x, sr))
    rows.append({"kind": kind, "attack": attack, "score": round(s, 3), "best": c, "ms": round((time.time() - t) * 1000)})

for f in fresh:                                   # genuine new attempts (same voices!) -> should be LOW
    test("fresh_same_voice", clips[f], 16000, False)
    test("fresh_same_voice_phone", phone_line(clips[f])[0], 8000, False)
for i, f in enumerate(hist[:12]):                 # replay of an earlier attempt -> HIGH
    test("exact_replay", clips[f], 16000, True)
    test("speaker_to_mic_replay", simulate_replay(clips[f], seed=i), 16000, True)
    test("replay_over_phone", phone_line(simulate_replay(clips[f], seed=i))[0], 8000, True)
# splice: 1.2 s pieces from three different earlier clips of the same voice, stitched -> HIGH
voices = sorted({f.rsplit("_", 1)[0] for f in hist})
for i, v in enumerate(voices):
    parts = [clips[f"{v}_{k}.wav"] for k in range(3)]
    seg = int(1.2 * 16000)
    stitched = np.concatenate([p[(j + 1) * seg // 2:(j + 1) * seg // 2 + seg] for j, p in enumerate(parts)])
    test("splice_from_3_old_clips", stitched, 16000, True)
    test("splice_replayed_over_phone", phone_line(simulate_replay(stitched, seed=99 + i))[0], 8000, True)

by = {}
for r in rows:
    by.setdefault(r["kind"], []).append(r["score"])
print(f"\n{'condition':30s} {'n':>3s} {'min':>6s} {'median':>7s} {'max':>6s}")
for k, v in by.items():
    print(f"{k:30s} {len(v):3d} {min(v):6.3f} {np.median(v):7.3f} {max(v):6.3f}")
neg = [r["score"] for r in rows if not r["attack"]]
pos = [r["score"] for r in rows if r["attack"]]
best = None
for thr in np.arange(0.02, 0.6, 0.01):
    fpr = np.mean([s >= thr for s in neg]); tpr = np.mean([s >= thr for s in pos])
    if fpr == 0 and (best is None or tpr > best[1]):
        best = (round(float(thr), 2), float(tpr))
print(f"\nmax genuine score {max(neg):.3f}; best threshold with 0 false alarms: {best}")
print(f"avg scoring time {np.mean([r['ms'] for r in rows]):.0f} ms")
json.dump(rows, open(os.path.join(os.path.dirname(AUD), "replay_fp.json"), "w"), indent=1)
