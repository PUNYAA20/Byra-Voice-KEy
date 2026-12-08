"""Download the tiny public LibriSpeech dummy split (public-domain LibriVox read speech, CC-BY 4.0)
and build: enrol clip (~25 s, chapter A), genuine verify clips (chapter B), impostor clip (other speaker)."""
import io, json, os, sys
import numpy as np, requests, soundfile as sf
sys.stdout.reconfigure(encoding="utf-8")
OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
API = "https://datasets-server.huggingface.co/rows"
rows = []
for off in range(0, 80, 20):
    r = requests.get(API, params={"dataset": "hf-internal-testing/librispeech_asr_dummy", "config": "clean",
                                  "split": "validation", "offset": off, "length": 20}, timeout=60).json()
    rows += [x["row"] for x in r.get("rows", [])]
print(len(rows), "rows; speakers:", sorted({(x["speaker_id"], x["chapter_id"]) for x in rows}))


def get(row):
    src = row["audio"][0]["src"] if isinstance(row["audio"], list) else row["audio"]["src"]
    x, sr = sf.read(io.BytesIO(requests.get(src, timeout=60).content), dtype="float32")
    assert sr == 16000
    return x


by = {}
for r in rows:
    by.setdefault((r["speaker_id"], r["chapter_id"]), []).append(r)
keys = sorted(by, key=lambda k: -len(by[k]))
spk = keys[0][0]
chapA = [k for k in keys if k[0] == spk][0]
chapB = [k for k in keys if k[0] == spk and k != chapA]
other = [k for k in keys if k[0] != spk]
meta = {}


def build(name, rs, min_s):
    xs, used = [], []
    for r in rs:
        xs.append(get(r)); xs.append(np.zeros(4000, "float32")); used.append(r["id"])
        if sum(len(a) for a in xs) / 16000 >= min_s:
            break
    x = np.concatenate(xs)
    sf.write(os.path.join(OUT, name), x, 16000)
    meta[name] = {"ids": used, "seconds": round(len(x) / 16000, 1)}
    print(name, meta[name])


build("human_enrol_A.wav", by[chapA], 25)
if chapB:
    build("human_genuine_B1.wav", by[chapB[0]][:6], 8)
    build("human_genuine_B2.wav", by[chapB[0]][6:], 8)
else:
    build("human_genuine_B1.wav", by[chapA][-6:], 8)
if other:
    build("human_impostor.wav", by[other[0]], 8)
else:
    print("NO second speaker in this split")
json.dump(meta, open(os.path.join(OUT, "human_meta.json"), "w"), indent=1)
