"""Builds data/tajweed.json and data/timing.json (+ data/report.md).
Runs on GitHub Actions: downloads the Tajweed text and the Minshawi teaching recordings,
finds where each verse starts, checks the count and writes a report. Audio is never committed."""
import json, os, re, subprocess, sys, time, urllib.request, html
sys.path.insert(0, os.path.dirname(__file__))
import segment as S
import numpy as np
import pitch_segment as P

BASE = "https://cdn.mp3quran.net/audio/muhammad-minshawi/r3/"
SURAHS = json.load(open("data/surahs.json"))
WORK = os.environ.get("WORK", "/tmp/kq")
os.makedirs(WORK, exist_ok=True)
SIL = json.load(open("data/silences.json")) if os.path.exists("data/silences.json") else {}
ONLY = [int(x) for x in os.environ.get("ONLY", "").split(",") if x.strip()]


def get(url, dest=None, tries=5):
    last = None
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "kids-quran-build/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                if dest:
                    with open(dest, "wb") as f:
                        while True:
                            b = r.read(1 << 20)
                            if not b:
                                break
                            f.write(b)
                    return dest
                return r.read()
        except Exception as e:
            last = e
            time.sleep(2 + 3 * k)
    raise RuntimeError(f"download failed {url}: {last}")


def tajweed():
    path = "data/tajweed.json"
    have = json.load(open(path)) if os.path.exists(path) else {}
    for s in SURAHS:
        n = str(s["n"])
        if n in have and len(have[n]) == s["v"]:
            continue
        d = json.loads(get(f"https://api.quran.com/api/v4/quran/verses/uthmani_tajweed?chapter_number={n}&per_page=300"))
        vs = [v["text_uthmani_tajweed"] for v in d["verses"]]
        assert len(vs) == s["v"], (n, len(vs), s["v"])
        have[n] = [re.sub(r"<tajweed class=([a-z_]+)>", r"<t class=\1>", v).replace("</tajweed>", "</t>") for v in vs]
    json.dump(have, open(path, "w"), ensure_ascii=False, separators=(",", ":"))
    return have


def pcm(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(P.SR), "-f", "s16le", "-"], capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768


def main():
    taj = tajweed()
    tpath = "data/timing.json"
    timing = json.load(open(tpath)) if os.path.exists(tpath) else {}
    os.makedirs("data/diag", exist_ok=True)
    report = []
    for s in SURAHS:
        n = s["n"]
        if ONLY and n not in ONLY:
            continue
        f = f"{WORK}/{n:03d}.mp3"
        try:
            get(f"{BASE}{n:03d}.mp3", f)
        except Exception as e:
            report.append((n, s["en"], "DOWNLOAD FAILED", str(e)[:80]))
            continue
        letters = [S.letter_count(v) for v in taj[str(n)]]
        size = os.path.getsize(f)
        x = pcm(f)
        os.remove(f)
        db, f0 = P.frame_features(x)
        np.savez_compressed(f"data/diag/{n:03d}.npz", db=np.clip(np.round(db), -127, 0).astype(np.int8), f0=np.round(f0).astype(np.uint16))
        dur = len(x) / P.SR
        res = P.segment_pitch(db, f0, n, s["v"], letters)
        if "items" in res:
            good = res["corr"] >= 0.75 and res["removed"] <= 2 and res["ratio"] < 0.35
            timing[str(n)] = {"b": res["b"], "m": "pitch", "d": round(dur, 2), "v": res["items"]}
            report.append((n, s["en"], "OK" if good else "CHECK",
                           f"verses found {len(res['items'])} (bismillah {res['b']}) fit {res['corr']} child/sheikh {res['ratio']} merged {res['removed']} dur {dur/60:.1f} min size {size/1e6:.0f} MB"))
        else:
            timing.pop(str(n), None)
            report.append((n, s["en"], "NEEDS REVIEW", f"{res} dur {dur/60:.1f} min size {size/1e6:.0f} MB"))
        print(report[-1], flush=True)
        json.dump(timing, open(tpath, "w"), separators=(",", ":"))
    ok = sum(1 for r in report if r[2] == "OK")
    chk = sum(1 for r in report if r[2] == "CHECK")
    lines = ["# Verse timing report", "", f"{ok} surahs OK, {chk} to check, {len(report) - ok - chk} need review (of {len(report)}).", "",
             "fit = how well the length of each sheikh block follows the number of letters in the verse (1.0 is perfect).", "",
             "| # | Surah | Status | Details |", "|---|---|---|---|"]
    lines += [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in report]
    open("data/report.md", "w").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
