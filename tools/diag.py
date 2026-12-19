"""Measure loudness and pitch over time for a few short surahs so the structure of the recording can be seen."""
import json, os, subprocess, sys, urllib.request, numpy as np
BASE = "https://cdn.mp3quran.net/audio/muhammad-minshawi/r3/"
OUT = {}
SR = 8000
for n in [int(x) for x in os.environ.get("SURAHS", "1,112,114,108,103").split(",")]:
    f = f"/tmp/d{n}.mp3"
    urllib.request.urlretrieve(BASE + f"{n:03d}.mp3", f)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"], capture_output=True).stdout
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
    hop = int(SR * 0.05); win = int(SR * 0.04)
    rows = []
    for i in range(0, len(x) - win, hop):
        w = x[i:i + win]
        rms = float(np.sqrt(np.mean(w ** 2)) + 1e-9)
        db = 20 * np.log10(rms)
        f0 = 0.0
        if db > -45:
            w2 = w - w.mean()
            ac = np.correlate(w2, w2, "full")[len(w2) - 1:]
            lo, hi = int(SR / 500), int(SR / 70)
            if ac[0] > 0:
                k = lo + int(np.argmax(ac[lo:hi]))
                if ac[k] / ac[0] > 0.45:
                    f0 = SR / k
        rows.append([round(i / SR, 2), round(db, 1), round(f0)])
    OUT[str(n)] = rows
os.makedirs("data/diag", exist_ok=True)
json.dump(OUT, open("data/diag/envelope.json", "w"), separators=(",", ":"))
