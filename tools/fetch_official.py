"""Download mp3quran.net's official verse timings for this recording (read 114 = Minshawi, teaching Mushaf, r3)."""
import json, os, time, urllib.request
os.makedirs("data/official", exist_ok=True)
LOG = []
HOSTS = ["https://www.mp3quran.net", "https://mp3quran.net", "https://api.mp3quran.net"]
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36", "Accept": "application/json,text/plain,*/*", "Accept-Language": "en-US,en;q=0.9", "Referer": "https://mp3quran.net/"}
def get(path):
    for k in range(3):
        for h in HOSTS:
            try:
                req = urllib.request.Request(h + path, headers=UA)
                return urllib.request.urlopen(req, timeout=60).read()
            except Exception as e:
                LOG.append(f"{h}{path}: {type(e).__name__} {e}")
                time.sleep(1)
    raise RuntimeError("all hosts failed")
bad = []
try:
  for n in range(1, 115):
    d = json.loads(get(f"/api/v3/ayat_timing?surah={n}&read=114"))
    rows = [[r["ayah"], r["start_time"], r["end_time"]] for r in d]
    if not rows: bad.append(n)
    json.dump(rows, open(f"data/official/{n:03d}.json", "w"), separators=(",", ":"))
    print(n, len(rows), rows[:1], rows[-1:], flush=True)
  print("empty:", bad)
finally:
    open("data/official/log.txt", "w").write("\n".join(LOG[-40:]) or "ok")
