"""Compare exact vs tolerant (edit distance <= 1) digit matching on real STT outputs, and its security cost."""
import itertools, json, os, sys, random
sys.stdout.reconfigure(encoding="utf-8")


def ed(a, b):
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        p, d[0] = d[0], i
        for j, y in enumerate(b, 1):
            p, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, p + (x != y))
    return d[-1]


def tolerant(expected, heard, k=1):
    n = len(expected)
    if not heard:
        return False
    # best edit distance between expected and any contiguous window of heard (length n-1..n+1)
    best = min(ed(expected, heard[i:i + L]) for L in range(max(1, n - 1), n + 2) for i in range(0, max(1, len(heard) - L + 1)))
    return best <= k


for f in sys.argv[1:]:
    rows = json.load(open(f, encoding="utf-8"))["rows"]
    ex = sum(r["ok"] for r in rows); tol = sum(tolerant(r["expected"], r["heard"]) for r in rows)
    print(f"{os.path.basename(f)}: exact {ex}/{len(rows)}  tolerant(ED<=1) {tol}/{len(rows)}")
    by = {}
    for r in rows:
        k = r["lang"]; by.setdefault(k, [0, 0, 0]); by[k][0] += 1; by[k][1] += r["ok"]; by[k][2] += tolerant(r["expected"], r["heard"])
    for k, (n, e, t) in by.items():
        print(f"   {k}: exact {e}/{n}  tolerant {t}/{n}")

# security cost: chance an attacker's clip containing some OTHER random 5-digit code passes
random.seed(1)
N = 200000
hits = sum(tolerant([random.randrange(10) for _ in range(5)], [random.randrange(10) for _ in range(5)]) for _ in range(N))
print(f"\nP(random old 5-digit clip passes)  exact: {1/1e5:.5%}   tolerant ED<=1: {hits/N:.4%}")
