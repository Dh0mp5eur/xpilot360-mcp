"""The time of each frame, as the game noted it (game/xdev_control.h): the usual one, and the stutters."""
from statistics import median

PAUSED = 1 << 31            # XDEV_TIME_PAUSED
HALF_REFRESH = 1e6 / 120    # of a 60 Hz screen, in microseconds
WORST = 10
STUCK = .5                  # seconds without a frame at the end that are worth saying


def study(times, seconds):
    """times: microseconds, in order, during a measure of that many seconds -> what report.json keeps of them.
    Too long is half a refresh more than usual: a missed refresh shows at 60 frames per second as at 30."""
    at, own = 0, []
    for t in times:
        if not t & PAUSED:
            own.append((at, t))
        at += t & ~PAUSED
    left = seconds - at / 1e6               # the frame that was not over: the game could not note it
    r = dict(frames=len(times), usual_ms=None, limit_ms=None, longest_ms=None, longest_at=None, too_long=0, worst=[],
             after_capture=len(times) - len(own), frozen_at_end_s=round(left, 1) if left >= STUCK else 0)
    if own:
        usual = median(t for _, t in own)
        limit = usual + HALF_REFRESH
        long = sorted((x for x in own if x[1] > limit), key=lambda x: -x[1])
        where, longest = max(own, key=lambda x: x[1])
        r.update(usual_ms=ms(usual), limit_ms=ms(limit), longest_ms=ms(longest), longest_at=sec(where), too_long=len(long),
                 worst=[dict(at=sec(a), ms=ms(t)) for a, t in sorted(long[:WORST])])
    return r


def ms(us):
    return round(us / 1000, 1)


def sec(us):
    return round(us / 1e6, 1)


def lines(r):
    """the same, to read"""
    out = []
    if r["usual_ms"] is not None:
        out.append(f"frames: usually {r['usual_ms']} ms, longest {r['longest_ms']} ms at {r['longest_at']} s")
        long = f"too long (over {r['limit_ms']} ms): {r['too_long']} of {r['frames'] - r['after_capture']}"
        if r["worst"]:
            long += (": " if r["too_long"] <= WORST else f", the {WORST} longest: ") + ", ".join(f"{w['ms']} ms at {w['at']} s" for w in r["worst"])
        out.append(long)
    if r["after_capture"]:
        out.append(f"not counted, the game was stopped by a capture: {r['after_capture']}")
    if r["frozen_at_end_s"]:
        out.append(f"no new frame for the last {r['frozen_at_end_s']} s: game frozen, or loading")
    return out
