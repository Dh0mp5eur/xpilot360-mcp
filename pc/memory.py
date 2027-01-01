"""The game's memory, as it noted it about once a second (XdevMemory in game/xdev_control.h): where it goes, and a steady rise.

Two numbers: what malloc gave and was not given back, and the pages the kernel has left for the game, whoever took the rest.
"""
import struct

NOTE = struct.Struct(">5I")     # frame, at_us, free_pages, malloc_bytes, read_us
ROUND = 1 << 32
JUST_BEFORE = 2_000_000         # microseconds: an older reading says nothing of the start
PARTS, EACH = 6, 4              # a steady rise: the lowest of each part is above that of the part before
LEAST = 16                      # KB after the first part: less is not worth saying


def pick(data, a, b):
    """the readings from frame a to b, b excluded, in order, after the one just before a: [(seconds, free KB, malloc KB, read_us)]"""
    inside, before = [], []
    for frame, us, pages, size, cost in NOTE.iter_unpack(data):
        if pages:                                           # otherwise never written
            far = (frame - a + ROUND // 2) % ROUND - ROUND // 2
            if far < 0:
                before.append((far, us, pages, size, cost))
            elif far < (b - a) % ROUND:
                inside.append((far, us, pages, size, cost))
    inside.sort()
    if inside and before and (inside[0][1] - max(before)[1]) % ROUND < JUST_BEFORE:
        inside.insert(0, max(before))
    return [((us - inside[0][1]) % ROUND / 1e6, pages * 4, size / 1024, cost) for _, us, pages, size, cost in inside]


def study(notes):
    """what report.json keeps of them"""
    if not notes:
        return dict(samples=0, seconds=0, slowest_read_ms=None, malloc=None, free=None)
    start, end, highest, at, rate, steady = series([(t, used) for t, _, used, _ in notes])
    malloc = dict(start_kb=start, end_kb=end, highest_kb=highest, highest_at=at, per_minute_kb=rate, steady_per_minute_kb=steady)
    start, end, highest, at, rate, steady = series([(t, -free) for t, free, _, _ in notes])        # taken: the free pages going down
    free = dict(start_kb=-start, end_kb=-end, lowest_kb=-highest, lowest_at=at, taken_per_minute_kb=rate, steady_per_minute_kb=steady)
    return dict(samples=len(notes), seconds=round(notes[-1][0], 1), slowest_read_ms=round(max(n[3] for n in notes) / 1000, 2), malloc=malloc, free=free)


def series(points):
    """[(seconds, KB)] -> start, end, highest, when, KB per minute from start to end, KB per minute of a steady rise (0: none, None: too short)"""
    (first, start), (last, end) = points[0], points[-1]
    at, highest = max(points, key=lambda p: p[1])
    return (round(start), round(end), round(highest), round(at, 1), round((end - start) / (last - first) * 60) if last > first else None, steady(points))


def steady(points):
    """the lowest of each part, as a game also takes and gives back all the time. The first part is left out of the rate: it may hold a loading"""
    n = len(points)
    if n < PARTS * EACH:
        return None
    low = [min(points[n * k // PARTS:n * (k + 1) // PARTS], key=lambda p: p[1]) for k in range(PARTS)]
    if low[-1][1] - low[1][1] < LEAST or any(y[1] <= x[1] for x, y in zip(low, low[1:])):
        return 0
    return round((low[-1][1] - low[1][1]) / (low[-1][0] - low[1][0]) * 60)


def mb(kb):
    return f"{kb / 1024:.1f} MB"


def lines(r):
    """the same, to read"""
    if not r["samples"]:
        return ["memory: nothing noted, no frame finished during the measure: game frozen, or loading"]
    m, f = r["malloc"], r["free"]
    rate = lambda kb, what: "" if kb is None else f", {kb:+d} KB per minute{what}"
    out = [f"memory: malloc {mb(m['start_kb'])} at the start, {mb(m['end_kb'])} at the end, highest {mb(m['highest_kb'])} at {m['highest_at']} s{rate(m['per_minute_kb'], '')}",
           f"memory: free {mb(f['start_kb'])} at the start, {mb(f['end_kb'])} at the end, lowest {mb(f['lowest_kb'])} at {f['lowest_at']} s{rate(f['taken_per_minute_kb'], ' taken')}"]
    rises = [f"{what} {x['steady_per_minute_kb']} KB per minute" for what, x in (("malloc", m), ("pages taken", f)) if x["steady_per_minute_kb"]]
    if rises:
        out.append(f"memory: steady rise until the end: {', '.join(rises)}. Not a proof of a leak: a loading or a cache does it too, measure for longer")
    elif m["steady_per_minute_kb"] is None:
        out.append("memory: too short to tell a steady rise, measure for 30 s or more")
    return out
