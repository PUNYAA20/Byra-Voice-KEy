import requests
for p in ["ctranslate2", "av", "onnxruntime", "vosk", "tokenizers", "torch", "sherpa-onnx", "faster-whisper"]:
    try:
        j = requests.get(f"https://pypi.org/pypi/{p}/json", timeout=30).json()
        v = j["info"]["version"]
        fs = [u["filename"] for u in j["urls"]]
        win = [f for f in fs if ("win" in f and ("cp314" in f or "abi3" in f)) or f.endswith("py3-none-any.whl")]
        print(f"{p:14s} {v:10s} wheels usable on win/py3.14: {len(win)}  e.g. {win[:2]}")
    except Exception as e:
        print(p, "ERR", e)
