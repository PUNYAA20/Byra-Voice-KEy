import importlib, sys, time
t = time.time()
m = sys.argv[1]
try:
    importlib.import_module(m)
    print(f"{m} ok {time.time()-t:.1f}s")
except Exception as e:
    print(f"{m} FAIL {time.time()-t:.1f}s {e!r}"[:300])
