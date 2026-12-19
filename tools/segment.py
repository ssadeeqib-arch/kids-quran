"""Find where each verse starts and ends in a 'teacher + children' recording.

Recording layout per verse: [sheikh recites][short pause][children repeat][pause]
Input: silences detected by ffmpeg (start, end) and the file duration.
Output: for every verse a list [sheikh_start, sheikh_end, child_start, child_end] in seconds.

Method 1 ("exact"): choose a silence length T so that speech blocks == 2 x verses and
  the sheikh/child blocks of each verse have similar length.
Method 2 ("dp"): split the speech chunks into 2 x verses groups whose lengths match the
  number of letters in each verse (sheikh and child may read at different speeds).
Anything that cannot be explained is reported, never guessed.
"""
import math, re

LETTERS = re.compile(r"[\u0621-\u064A\u0671\u0679-\u06D3]")
TAGS = re.compile(r"<[^>]+>")


def letter_count(html):
    txt = re.sub(r"<span class=end>.*?</span>", "", html)
    return max(1, len(LETTERS.findall(TAGS.sub("", txt))))


def speech_chunks(silences, duration, min_len=0.12):
    """Speech = everything between silences. Returns [(start, end)]."""
    chunks, pos = [], 0.0
    for s, e in sorted(silences):
        if s - pos >= min_len:
            chunks.append((pos, s))
        pos = max(pos, e)
    if duration - pos >= min_len:
        chunks.append((pos, duration))
    return chunks


def merge_by_threshold(silences, duration, T):
    seps = [(s, e) for s, e in silences if e - s >= T]
    return speech_chunks(seps, duration, min_len=0.2)


def targets(surah, n):
    """Possible numbers of verse blocks: with or without a spoken bismillah."""
    if surah == 1:
        return [(n, 0)]          # bismillah is verse 1 itself
    if surah == 9:
        return [(n, 0)]          # no bismillah
    return [(n + 1, 1), (n, 0)]


def _pairs_score(blocks):
    tot = 0.0
    k = len(blocks) // 2
    for i in range(k):
        a = blocks[2 * i][1] - blocks[2 * i][0]
        b = blocks[2 * i + 1][1] - blocks[2 * i + 1][0]
        tot += abs(math.log(max(b, 0.05) / max(a, 0.05)))
    return tot / max(1, k)


def to_items(blocks, duration):
    items = []
    k = len(blocks) // 2
    for i in range(k):
        ss, se = blocks[2 * i]
        cs, ce = blocks[2 * i + 1]
        prev_end = blocks[2 * i - 1][1] if i > 0 else 0.0
        next_start = blocks[2 * i + 2][0] if i + 1 < k else duration
        ss2 = ss - min(0.15, max(0.0, (ss - prev_end) / 2))
        ce2 = ce + min(0.25, max(0.0, (next_start - ce) / 2))
        se2 = se + min(0.1, max(0.0, (cs - se) / 2))
        cs2 = cs - min(0.1, max(0.0, (cs - se) / 2))
        items.append([round(max(0, ss2), 2), round(se2, 2), round(cs2, 2), round(min(duration, ce2), 2)])
    return items


def method_exact(silences, duration, surah, n):
    thresholds = [round(0.18 + 0.02 * i, 2) for i in range(0, 120)]  # 0.18 .. 2.56 s
    for m, b in targets(surah, n):          # first choice: spoken bismillah present
        want = 2 * m
        best, seen = None, set()
        for T in thresholds:
            blocks = merge_by_threshold(silences, duration, T)
            if len(blocks) != want:
                continue
            key = tuple((round(x, 1), round(y, 1)) for x, y in blocks)
            if key in seen:
                continue
            seen.add(key)
            sc = _pairs_score(blocks)
            if best is None or sc < best[0]:
                best = (sc, T, blocks)
        if best and best[0] < 0.45:
            sc, T, blocks = best
            return {"method": "exact", "b": b, "score": round(sc, 3), "T": T, "items": to_items(blocks, duration)}
    return None


def method_dp(silences, duration, surah, n, letters):
    """letters: list with the letter count of every verse (not bismillah)."""
    chunks = speech_chunks(silences, duration, min_len=0.15)
    K = len(chunks)
    out = None
    for m, b in targets(surah, n):
        L = ([6] if b else []) + list(letters)      # bismillah ~ 19 letters but short; rough weight
        if b:
            L[0] = 19
        G = 2 * m
        if K < G:
            continue
        res = _dp(chunks, L, G)
        if res is None:
            continue
        cost, blocks = res
        if out is None or cost < out[0]:
            out = (cost, b, blocks)
    if not out:
        return None
    cost, b, blocks = out
    if cost > 0.40:
        return {"method": "dp-rejected", "score": round(cost, 3)}
    return {"method": "dp", "b": b, "score": round(cost, 3), "items": to_items(blocks, duration)}


def _dp(chunks, L, G, maxspan=60):
    K = len(chunks)
    M = G // 2
    span0 = chunks[-1][1] - chunks[0][0]
    rs = rc = span0 / (2.0 * sum(L))
    band = max(60, int(0.12 * K))
    best = None
    for _ in range(3):  # re-estimate the sheikh / children speeds
        INF = 1e18
        dp = [dict() for _ in range(G + 1)]
        bp = [dict() for _ in range(G + 1)]
        dp[0][0] = 0.0
        for g in range(1, G + 1):
            verse = (g - 1) // 2
            rate = rs if (g - 1) % 2 == 0 else rc
            pred = L[verse] * rate
            centre = g * K / G
            lo = max(g, int(centre - band))
            hi = min(K - (G - g), int(centre + band))
            prev = dp[g - 1]
            for j in range(lo, hi + 1):
                bestc, besti = INF, -1
                for i in range(max(g - 1, j - maxspan), j):
                    pc = prev.get(i)
                    if pc is None:
                        continue
                    d = chunks[j - 1][1] - chunks[i][0]
                    c = pc + math.log(d / pred) ** 2
                    # silence inside the group should be short; silence at the border should be long
                    internal = sum(max(0.0, chunks[x + 1][0] - chunks[x][1]) for x in range(i, j - 1))
                    c += 0.15 * internal
                    if i > 0:
                        gap = chunks[i][0] - chunks[i - 1][1]
                        c += 0.4 * math.exp(-gap / 0.35)
                    if c < bestc:
                        bestc, besti = c, i
                if besti >= 0:
                    dp[g][j] = bestc
                    bp[g][j] = besti
        if K not in dp[G]:
            return None
        j = K
        groups = []
        for g in range(G, 0, -1):
            i = bp[g][j]
            groups.append((i, j))
            j = i
        groups.reverse()
        blocks = [(chunks[i][0], chunks[j - 1][1]) for i, j in groups]
        cost = dp[G][K] / G
        best = (cost, blocks)
        sd = [blocks[2 * v][1] - blocks[2 * v][0] for v in range(M)]
        cd = [blocks[2 * v + 1][1] - blocks[2 * v + 1][0] for v in range(M)]
        rs = sum(sd) / sum(L)
        rc = sum(cd) / sum(L)
    return best


def segment(silences, duration, surah, n, letters):
    r = method_exact(silences, duration, surah, n)
    if r:
        return r
    return method_dp(silences, duration, surah, n, letters)
