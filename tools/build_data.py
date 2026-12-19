"""Builds data/tajweed.json and data/timing.json (+ data/report.md).
Runs on GitHub Actions: downloads the Tajweed text and the Minshawi teaching recordings,
finds where each verse starts, checks the count and writes a report. Audio is never committed."""
import json, os, re, subprocess, sys, time, urllib.request, html
sys.path.insert(0, os.path.dirname(__file__))
import segment as S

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


def silences(path, noise):
    p = subprocess.run(["ffmpeg", "-nostats", "-hide_banner", "-i", path, "-af", f"silencedetect=noise={noise}dB:d=0.18", "-f", "null", "-"],
                       capture_output=True, text=True)
    err = p.stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    st = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", err)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    pairs = []
    for i, s in enumerate(st):
        e = en[i] if i < len(en) else dur
        pairs.append((max(0.0, s), e))
    return pairs, dur


def main():
    taj = tajweed()
    tpath = "data/timing.json"
    timing = json.load(open(tpath)) if os.path.exists(tpath) else {}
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
        res, info = None, ""
        raw = {}
        for noise in (-35, -45, -30, -50):
            sil, dur = silences(f, noise)
            raw[str(noise)] = [[round(a, 2), round(b, 2)] for a, b in sil]
            if not (res and "items" in res):
                res = S.segment(sil, dur, n, s["v"], letters)
                if res and "items" in res:
                    info = f"{noise}dB"
        SIL[str(n)] = {"dur": round(dur, 2), "s": raw}
        json.dump(SIL, open("data/silences.json", "w"), separators=(",", ":"))
        size = os.path.getsize(f)
        os.remove(f)
        if res and "items" in res:
            timing[str(n)] = {"b": res["b"], "m": res["method"], "d": round(dur, 2), "v": res["items"]}
            report.append((n, s["en"], ("OK (exact)" if res["method"]=="exact" else "CHECK (backup method)"), f"score {res['score']} noise {info} dur {dur/60:.1f} min size {size/1e6:.0f} MB"))
        else:
            timing.pop(str(n), None)
            report.append((n, s["en"], "NEEDS REVIEW", f"{res} dur {dur/60:.1f} min size {size/1e6:.0f} MB"))
        print(report[-1], flush=True)
        json.dump(timing, open(tpath, "w"), separators=(",", ":"))
    ok = sum(1 for r in report if r[2].startswith(("OK","CHECK")))
    lines = ["# Verse timing report", "", f"{ok} of {len(report)} surahs processed fully.", "", "| # | Surah | Status | Details |", "|---|---|---|---|"]
    lines += [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in report]
    open("data/report.md", "w").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
