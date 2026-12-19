import random, time, sys, json
sys.path.insert(0, "tools")
import segment as S

def synth(n, bism, seed, breath=True, rc_factor=1.15):
    """Make fake silences for a recording the way a real one is laid out."""
    rnd = random.Random(seed)
    letters = [rnd.randint(8, 150) for _ in range(n)]
    L = ([19] if bism else []) + letters
    t, sil, truth = 0.5, [(0.0, 0.5)], []
    for l in L:
        dur = l * 0.19
        sh = (t, t + dur)
        # breaths inside long verses
        def speech(a, d):
            if breath and d > 6:
                k = int(d // 5)
                cur = a
                seg = d / (k + 1)
                for _ in range(k):
                    cur += seg
                    g = rnd.uniform(0.2, 0.34)
                    sil.append((cur, cur + g))
                    cur += g
                return cur + seg
            return a + d
        e1 = speech(t, dur)
        g1 = rnd.uniform(0.35, 0.7)
        sil.append((e1, e1 + g1))
        c0 = e1 + g1
        e2 = speech(c0, dur * rc_factor)
        g2 = rnd.uniform(0.7, 1.2)
        sil.append((e2, e2 + g2))
        truth.append((t, e2))
        t = e2 + g2
    return sil, t, letters, truth

def check(n, bism, surah, seed, label, **kw):
    sil, dur, letters, truth = synth(n, bism, seed, **kw)
    t0 = time.time()
    r = S.segment(sil, dur, surah, n, letters)
    el = time.time() - t0
    if not r or "items" not in r:
        print(label, "FAIL", r, f"{el:.1f}s"); return False
    items = r["items"]
    exp = n + bism
    ok = len(items) == exp and r["b"] == bism
    err = max(abs(items[i][0] - truth[i][0]) for i in range(min(len(items), len(truth))))
    err2 = max(abs(items[i][3] - truth[i][1]) for i in range(min(len(items), len(truth))))
    print(label, r["method"], "items", len(items), "bism", r["b"], f"maxerr start {err:.2f}s end {err2:.2f}s", f"{el:.1f}s", "OK" if ok and err < 0.6 and err2 < 0.6 else "BAD")
    return ok and err < 0.6 and err2 < 0.6

res = []
res.append(check(7, 0, 1, 1, "fatihah  no-breath", breath=False))
res.append(check(6, 1, 112, 2, "short surah bism", breath=False))
res.append(check(286, 1, 2, 3, "baqarah with breaths"))
res.append(check(75, 1, 8, 4, "anfal with breaths"))
res.append(check(129, 0, 9, 5, "tawbah (no bism)"))
# breaths as long as the sheikh->child gap: only the DP can solve this
res.append(check(40, 1, 19, 6, "hard case: breaths ~ gap", breath=True))
print("ALL OK" if all(res) else "SOME FAILED")
