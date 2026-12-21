"""Download mp3quran.net's official verse timings for this recording (read 114 = Minshawi, teaching Mushaf, r3)."""
import json, os, time, urllib.request
os.makedirs("data/official", exist_ok=True)
def get(url):
    for k in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 kids-quran"})
            return urllib.request.urlopen(req, timeout=60).read()
        except Exception as e:
            err = e; time.sleep(2 + k * 2)
    raise err
bad = []
for n in range(1, 115):
    d = json.loads(get(f"https://www.mp3quran.net/api/v3/ayat_timing?surah={n}&read=114"))
    rows = [[r["ayah"], r["start_time"], r["end_time"]] for r in d]
    if not rows: bad.append(n)
    json.dump(rows, open(f"data/official/{n:03d}.json", "w"), separators=(",", ":"))
    print(n, len(rows), rows[0], rows[-1], flush=True)
print("empty:", bad)
