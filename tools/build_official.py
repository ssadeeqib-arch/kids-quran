"""Build data/timing.json from mp3quran's official verse spans + our pitch data (who is speaking inside each verse).
Verse span  = official start .. end (sheikh and children together).
Phrases     = [sheikhStart, sheikhEnd, childrenEnd] found by pitch inside the span; a verse whose pitch pattern is not
              clean keeps its span but is marked unknown (4th value 0) so the app never claims who is speaking."""
import json, os, sys
import numpy as np

HOP = 0.05

def kmeans2(v):
    lo, hi = np.percentile(v, 20), np.percentile(v, 80)
    for _ in range(12):
        m = np.abs(v - lo) < np.abs(v - hi)
        if m.sum() == 0 or (~m).sum() == 0: break
        lo, hi = v[m].mean(), v[~m].mean()
    return lo, hi

def smooth_labels(lab, win=9):
    """majority over a short window; 0 = unvoiced -> carry previous"""
    n = len(lab); out = np.zeros(n, np.int8)
    c = np.concatenate([[0], np.cumsum(lab, dtype=np.int32)])
    h = win // 2
    for i in range(n):
        s = c[min(n, i + h + 1)] - c[max(0, i - h)]
        out[i] = np.sign(s) if abs(s) >= 2 else 0
    cur = 0
    for i in range(n):
        if out[i] != 0: cur = out[i]
        else: out[i] = cur
    return out

def runs_of(lab):
    r, st = [], 0
    for i in range(1, len(lab) + 1):
        if i == len(lab) or lab[i] != lab[st]:
            if lab[st] != 0: r.append([st, i, int(lab[st])])
            st = i
    return r

def split_verse(f0, a, b, minrun=8):
    """a,b = frame range of the verse. Returns list of phrases (seconds) or None if the pattern is not clean."""
    seg = f0[a:b].astype(np.float32)
    voiced = seg[(seg >= 110) & (seg <= 520)]
    if len(voiced) < 20: return None
    lo, hi = kmeans2(voiced)
    if hi / max(lo, 1) < 1.3: return None                      # one voice only
    thr = (lo + hi) / 2
    lab = np.zeros(len(seg), np.int8)
    lab[(seg >= 110) & (seg < thr)] = -1
    lab[(seg >= thr) & (seg <= 520)] = 1
    lab = smooth_labels(lab)
    runs = runs_of(lab)
    # absorb short runs into their neighbours
    changed = True
    while changed and len(runs) > 1:
        changed = False
        for k, r in enumerate(runs):
            if r[1] - r[0] < minrun:
                if k > 0: runs[k - 1][1] = r[1]
                else: runs[1][0] = r[0]
                del runs[k]; changed = True; break
        # merge equal neighbours
        m = []
        for r in runs:
            if m and m[-1][2] == r[2]: m[-1][1] = r[1]
            else: m.append(list(r))
        runs = m
    # the span can catch a little of the neighbouring verse: drop a short child run at the start and a short sheikh run at the end
    if len(runs) > 2 and runs[0][2] == 1 and (runs[0][1] - runs[0][0]) * HOP < 2.5: runs = runs[1:]
    if len(runs) > 2 and runs[-1][2] == -1 and (runs[-1][1] - runs[-1][0]) * HOP < 3.0: runs = runs[:-1]
    if len(runs) < 2 or len(runs) % 2: return None
    if runs[0][2] != -1: return None                            # must start with the sheikh
    ph = []
    for k in range(0, len(runs), 2):
        s, c = runs[k], runs[k + 1]
        ph.append([round((a + s[0]) * HOP, 2), round((a + s[1]) * HOP, 2), round((a + c[1]) * HOP, 2)])
    sh = sum(p[1] - p[0] for p in ph); ch = sum(p[2] - p[1] for p in ph)
    if not (0.3 <= ch / max(sh, 0.1) <= 2.2): return None      # the children repeat roughly what the sheikh said
    return ph

def main(out="data/timing.json", report="data/report.md"):
    sj = json.load(open("data/surahs.json"))
    timing, lines = {}, ["# Verse timing report", "", "| Surah | Source | Verses | Who-is-speaking known |", "|---|---|---|---|"]
    for s in sj:
        n = s["n"]
        rows = json.load(open(f"data/official/{n:03d}.json"))
        if not rows:
            lines.append(f"| {n} | none | - | - |"); continue
        # official data sometimes lists bismillah (ayah 0) with a wrong end; fix it to the start of verse 1
        rows = [list(r) for r in rows]
        has0 = rows[0][0] == 0
        if has0 and len(rows) > 1:
            rows[0][1] = 0; rows[0][2] = rows[1][1]
        # a verse runs until the next one starts (children's repeat belongs to the verse before)
        starts = [r[1] / 1000 for r in rows]
        ends = [r[2] / 1000 for r in rows]
        spans = []
        for i in range(len(rows)):
            e = starts[i + 1] if i + 1 < len(rows) else ends[i]
            e = max(e, ends[i]) if i + 1 == len(rows) else e
            spans.append((starts[i], e))
        z = np.load(f"data/diag/{n:03d}.npz"); f0 = z["f0"].astype(np.float32); dur = len(z["db"]) * HOP
        items, known = [], 0
        for (a, e) in spans:
            ph = split_verse(f0, int(a / HOP), int(min(e, dur) / HOP))
            if ph:
                ph[0][0] = round(a, 2); ph[-1][2] = round(e, 2)
                known += 1; items.append(ph)
            else:
                items.append([[round(a, 2), round(e, 2), round(e, 2), 0]])
        frac = known / len(items)
        entry = {"b": 1 if has0 else 0, "m": "official", "d": round(dur, 2), "v": items}
        if frac < 0.9: entry["so"] = 0                           # no reliable sheikh/children split: Sheikh-only is switched off
        timing[str(n)] = entry
        lines.append(f"| {n} | official | {len(items)} | {known}/{len(items)} ({round(frac*100)}%) |")
    json.dump(timing, open(out, "w"), separators=(",", ":"))
    open(report, "w").write("\n".join(lines) + "\n")
    print("surahs with timing:", len(timing), "| with reliable who-is-speaking:", sum(1 for t in timing.values() if t.get("so", 1)))

if __name__ == "__main__":
    main()
