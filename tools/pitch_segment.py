"""Find sheikh / children blocks by pitch.

In the Minshawi teaching recordings the sheikh (low voice, about 150-230 Hz) and the children
(higher voices, about 270-450 Hz) follow each other with no silence between them. So the
recording is a chain of blocks: sheikh, children, sheikh, children ...
Frames (50 ms) carry loudness (dB) and pitch (Hz, 0 when unvoiced)."""
import math
import numpy as np

HOP = 0.05
SR = 8000


def frame_features(x):
    """x: float32 mono 8 kHz samples -> (db, f0) per 50 ms frame."""
    win, hop = int(SR * 0.04), int(SR * HOP)
    n = (len(x) - win) // hop + 1
    if n <= 0:
        return np.zeros(0, np.float32), np.zeros(0, np.float32)
    db = np.zeros(n, np.float32)
    f0 = np.zeros(n, np.float32)
    lo, hi = int(SR / 500), int(SR / 70)
    CH = 20000
    for s in range(0, n, CH):
        e = min(n, s + CH)
        idx = (np.arange(s, e)[:, None] * hop) + np.arange(win)[None, :]
        w = x[idx]
        rms = np.sqrt((w ** 2).mean(axis=1)) + 1e-9
        d = 20 * np.log10(rms)
        w = w - w.mean(axis=1, keepdims=True)
        F = np.fft.rfft(w, 1024, axis=1)
        ac = np.fft.irfft(F * np.conj(F), 1024, axis=1)[:, :hi + 1]
        k = lo + np.argmax(ac[:, lo:hi], axis=1)
        pk = ac[np.arange(len(k)), k] / (ac[:, 0] + 1e-12)
        f = np.where((pk > 0.45) & (d > -45), SR / k, 0.0)
        db[s:e] = d
        f0[s:e] = f
    return db, f0


def otsu_threshold(f):
    """Pitch (Hz) that best separates the low (sheikh) and high (children) voices."""
    v = np.log(f[(f >= 110) & (f <= 520)])
    if len(v) < 50:
        return 255.0
    h, e = np.histogram(v, bins=64)
    c = (e[:-1] + e[1:]) / 2
    best, bt = -1.0, 255.0
    for i in range(4, 60):
        w0, w1 = h[:i].sum(), h[i:].sum()
        if w0 == 0 or w1 == 0:
            continue
        m0, m1 = (h[:i] * c[:i]).sum() / w0, (h[i:] * c[i:]).sum() / w1
        var = w0 * w1 * (m0 - m1) ** 2
        if var > best:
            best, bt = var, float(np.exp(e[i]))
    return bt


def label_runs(f0, win_frames=20, local=0):
    lab = np.zeros(len(f0), np.int8)
    if local:
        thr = np.zeros(len(f0))
        for a in range(0, len(f0), local // 2):
            seg = f0[max(0, a - local // 4): a + local + local // 4]
            t = otsu_threshold(seg[seg > 0])
            thr[a:a + local // 2] = t
    else:
        thr = np.full(len(f0), otsu_threshold(f0[f0 > 0]))
    lab[(f0 >= 110) & (f0 < thr)] = -1
    lab[(f0 >= thr) & (f0 <= 520)] = 1
    c = np.concatenate([[0], np.cumsum(lab, dtype=np.int32)])
    h = win_frames // 2
    idx = np.arange(len(lab))
    lo = np.maximum(0, idx - h)
    hi = np.minimum(len(lab), idx + h + 1)
    s = c[hi] - c[lo]
    sm = np.where(np.abs(s) >= 2, np.sign(s), 0).astype(np.int8)
    cur = 0
    out = np.zeros(len(sm), np.int8)
    for i, v in enumerate(sm):          # carry the last label over unvoiced stretches
        if v != 0:
            cur = v
        out[i] = cur
    runs, st = [], 0
    for i in range(1, len(out) + 1):
        if i == len(out) or out[i] != out[st]:
            if out[st] != 0:
                runs.append([st, i, int(out[st])])
            st = i
    return runs


def repair(runs, want):
    """Remove the shortest runs (merging neighbours) until `want` runs remain, keeping S,C,S,C order."""
    runs = [r[:] for r in runs]
    removed = 0
    while len(runs) > want:
        i = min(range(len(runs)), key=lambda k: runs[k][1] - runs[k][0])
        if i == 0:
            runs.pop(0)
        elif i == len(runs) - 1:
            runs.pop()
        else:
            runs[i - 1][1] = runs[i + 1][1]
            del runs[i:i + 2]
        removed += 1
    if runs and runs[0][2] != -1:
        return None, removed
    return runs, removed


def refine(db, runs, reach=14):
    k = 5
    sm = np.convolve(db, np.ones(k) / k, mode="same")
    for i in range(1, len(runs)):
        b = runs[i][0]
        a, e = max(1, b - reach), min(len(db) - 1, b + reach)
        nb = a + int(np.argmin(sm[a:e + 1]))
        runs[i - 1][1] = nb
        runs[i][0] = nb
    return runs


def pearson(a, b):
    a, b = np.array(a, float), np.array(b, float)
    if len(a) < 3 or a.std() == 0 or b.std() == 0:
        return 1.0
    return float(np.corrcoef(a, b)[0, 1])


def segment_pitch(db, f0, surah, n, letters):
    raw = label_runs(f0)
    options = [(n, 0)] if surah in (1, 9) else [(n + 1, 1), (n, 0)]
    best = None
    for m, b in options:
        runs, removed = repair(raw, 2 * m)
        if runs is None or len(runs) != 2 * m:
            continue
        L = ([19] if b else []) + list(letters)
        runs = refine(db, runs)
        sd = [(runs[2 * i][1] - runs[2 * i][0]) * HOP for i in range(m)]
        cd = [(runs[2 * i + 1][1] - runs[2 * i + 1][0]) * HOP for i in range(m)]
        corr = pearson(sd, L)
        ratio = float(np.mean([abs(math.log(max(c, .2) / max(s, .2))) for s, c in zip(sd, cd)]))
        key = (removed, -corr)
        cand = {"b": b, "removed": removed, "corr": round(corr, 3), "ratio": round(ratio, 3), "runs": runs, "m": m}
        if best is None or key < best[0]:
            best = (key, cand)
    if best is None:
        return {"method": "pitch-failed", "raw_runs": len(raw)}
    c = best[1]
    runs = c["runs"]
    dur = len(db) * HOP
    items = []
    for i in range(c["m"]):
        s0, s1 = runs[2 * i][0] * HOP, runs[2 * i][1] * HOP
        c1 = runs[2 * i + 1][1] * HOP
        start = max(0.0, s0 - 0.05) if i == 0 else s0
        items.append([round(start, 2), round(s1, 2), round(s1, 2), round(min(dur, c1 + (0.1 if i == c["m"] - 1 else 0)), 2)])
    return {"method": "pitch", "b": c["b"], "removed": c["removed"], "corr": c["corr"], "ratio": c["ratio"], "raw_runs": len(raw), "items": items}


# ---------------------------------------------------------------------------------------------
# Phrase level. In teaching mode long verses are recited in phrases: sheikh phrase, children repeat,
# next phrase ... So: blocks -> phrases (sheikh+children pairs) -> verses (groups of phrases).

def clean_runs(runs, minlen=14):
    """Absorb runs shorter than `minlen` frames (0.7 s) into their neighbours."""
    runs = [r[:] for r in runs]
    changed = True
    while changed and len(runs) > 2:
        changed = False
        i = min(range(len(runs)), key=lambda k: runs[k][1] - runs[k][0])
        if runs[i][1] - runs[i][0] >= minlen:
            break
        if i == 0:
            runs.pop(0)
        elif i == len(runs) - 1:
            runs.pop()
        else:
            runs[i - 1][1] = runs[i + 1][1]
            del runs[i:i + 2]
        changed = True
    while runs and runs[0][2] != -1:     # recording starts with the sheikh
        runs.pop(0)
    return runs


def group_phrases(sd, L, iters=3, maxgroup=14):
    """sd: sheikh duration of every phrase (s). L: letter weight of every verse.
    Partition phrases into len(L) consecutive groups so group length follows the letter count."""
    Pn, M = len(sd), len(L)
    if Pn < M:
        return None, 1e9
    cs = np.concatenate([[0], np.cumsum(sd)])
    pred_rate = np.full(M, cs[-1] / sum(L))
    best = None
    for _ in range(iters):
        INF = 1e18
        band = max(30, int(0.15 * Pn))
        dp = [dict() for _ in range(M + 1)]
        bp = [dict() for _ in range(M + 1)]
        dp[0][0] = 0.0
        for g in range(1, M + 1):
            pred = L[g - 1] * pred_rate[g - 1]
            centre = g * Pn / M
            lo = max(g, int(centre - band))
            hi = min(Pn - (M - g), int(centre + band))
            prev = dp[g - 1]
            for j in range(lo, hi + 1):
                bc, bi = INF, -1
                for i in range(max(g - 1, j - maxgroup), j):
                    pc = prev.get(i)
                    if pc is None:
                        continue
                    d = cs[j] - cs[i]
                    c = pc + math.log(d / pred) ** 2
                    if c < bc:
                        bc, bi = c, i
                if bi >= 0:
                    dp[g][j] = bc
                    bp[g][j] = bi
        if Pn not in dp[M]:
            return None, 1e9
        j, cuts = Pn, []
        for g in range(M, 0, -1):
            i = bp[g][j]
            cuts.append((i, j))
            j = i
        cuts.reverse()
        cost = dp[M][Pn] / M
        best = (cuts, cost)
        # local speed: median of the actual seconds-per-letter of the 15 nearest verses
        act = np.array([(cs[j] - cs[i]) / L[k] for k, (i, j) in enumerate(cuts)])
        for k in range(M):
            a, b = max(0, k - 7), min(M, k + 8)
            pred_rate[k] = float(np.median(act[a:b]))
    return best


def segment_phrases(db, f0, surah, n, letters):
    raw = label_runs(f0)
    runs = clean_runs(raw)
    if len(runs) < 2:
        return {"method": "pitch-failed", "raw_runs": len(raw)}
    dur = len(db) * HOP
    ph = []                                    # [sheikh_start, sheikh_end, child_end] in frames
    k = 0
    while k + 1 < len(runs):
        ph.append([runs[k][0], runs[k][1], runs[k + 1][1]])
        k += 2
    if k < len(runs):                          # a lone sheikh block at the very end
        ph.append([runs[k][0], runs[k][1], runs[k][1]])
    # refine boundaries between phrases/blocks at loudness valleys
    sm = np.convolve(db, np.ones(5) / 5, mode="same")
    def valley(b, reach=14):
        a, e = max(1, b - reach), min(len(db) - 1, b + reach)
        return a + int(np.argmin(sm[a:e + 1]))
    for i in range(len(ph)):
        ph[i][1] = valley(ph[i][1])
        ph[i][2] = valley(ph[i][2]) if i + 1 < len(ph) else ph[i][2]
        if i + 1 < len(ph):
            ph[i + 1][0] = ph[i][2]
        if ph[i][2] < ph[i][1]:
            ph[i][2] = ph[i][1]
    sd = [max(0.3, (p[1] - p[0]) * HOP) for p in ph]
    options = [(n, 0)] if surah in (1, 9) else [(n + 1, 1), (n, 0)]
    best = None
    for m, b in options:
        L = ([19] if b else []) + list(letters)
        cuts, cost = group_phrases(sd, L)
        if cuts is None:
            continue
        sdv = [sum(sd[i:j]) for i, j in cuts]
        corr = pearson(sdv, L)
        if b and (cuts[0][1] - cuts[0][0]) != 1:
            cost += 0.3                         # the bismillah is a single phrase
        if best is None or cost < best[0]:
            best = (cost, b, cuts, corr)
    if best is None:
        return {"method": "pitch-failed", "raw_runs": len(raw), "phrases": len(ph)}
    cost, b, cuts, corr = best
    items = []
    for i, j in cuts:
        items.append([[round(p[0] * HOP, 2), round(p[1] * HOP, 2), round(min(dur, p[2] * HOP), 2)] for p in ph[i:j]])
    ratio = float(np.mean([abs(math.log(max((p[2] - p[1]) * HOP, .2) / max((p[1] - p[0]) * HOP, .2))) for p in ph]))
    return {"method": "phrases", "b": b, "cost": round(cost, 3), "corr": round(corr, 3), "ratio": round(ratio, 3),
            "phrases": len(ph), "raw_runs": len(raw), "items": items}
