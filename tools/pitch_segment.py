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


def label_runs(f0, win_frames=20):
    lab = np.zeros(len(f0), np.int8)
    lab[(f0 >= 110) & (f0 < 255)] = -1
    lab[(f0 >= 255) & (f0 <= 520)] = 1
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
