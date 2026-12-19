import random, sys, time
sys.path.insert(0, "tools")
import segment as S

def hard(n, bism, seed):
    """Breaths inside a verse (0.45-0.8 s) are LONGER than the sheikh->child gap (0.3-0.45 s)."""
    rnd = random.Random(seed)
    letters = [rnd.randint(10, 120) for _ in range(n)]
    L = ([19] if bism else []) + letters
    t, sil, truth = 0.5, [(0.0, 0.5)], []
    for l in L:
        for role in (0, 1):
            dur = l * (0.19 if role == 0 else 0.22)
            k = int(dur // 4.5)
            seg = dur / (k + 1); cur = t
            for _ in range(k):
                cur += seg; g = rnd.uniform(0.45, 0.8); sil.append((cur, cur + g)); cur += g
            end = cur + seg
            if role == 0:
                gap = rnd.uniform(0.3, 0.45); sil.append((end, end + gap)); t = end + gap; start0 = None
            else:
                gap = rnd.uniform(0.9, 1.4); sil.append((end, end + gap)); t = end + gap
        truth.append(end)
    return sil, t, letters, truth

for n, b, surah, seed in [(7, 0, 1, 1), (40, 1, 19, 2), (75, 1, 8, 3)]:
    sil, dur, letters, truth = hard(n, b, seed)
    t0 = time.time()
    ex = S.method_exact(sil, dur, surah, n)
    r = S.method_dp(sil, dur, surah, n, letters)
    el = time.time() - t0
    if not r or "items" not in r:
        print(n, "exact:", bool(ex), "dp FAIL", r, f"{el:.1f}s"); continue
    it = r["items"]
    err = max(abs(it[i][3] - truth[i]) for i in range(min(len(it), len(truth))))
    print(n, "exact:", bool(ex), "dp items", len(it), "b", r["b"], "cost", r["score"], f"end err {err:.2f}s", f"{el:.1f}s", "OK" if len(it)==n+b and err < 0.6 else "BAD")
