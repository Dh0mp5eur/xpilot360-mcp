"""test_session.py <folder with guest>: whole tests on the fake console."""
import hashlib, json, os, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from fake_console import AURORA, D, Fake, GUEST, OMNI, XEX
import console, frames, image, memory, session, xbdm


def go(i, steps, known=True, old=None, **kw):
    port, tmp, says = 27600 + i, tempfile.mkdtemp(dir=sys.argv[1]), []
    k = Fake(port, **kw); xex = os.path.join(tmp, "t.xex"); open(xex, "wb").write(XEX)
    if old: k.files[D + "\\test.xex"] = old
    rec = os.path.join(tmp, "uploads.json")
    if old and known: json.dump([hashlib.sha256(old).hexdigest()[:16]], open(rec, "w"))
    c = console.Console("127.0.0.1", port, pause=.1, switch=6, say=lambda *a: says.append(" ".join(map(str, a))))
    r = session.run(c, dict(folder=D, name="test.xex", xex=xex, elf=GUEST, backup=["config.dat", "saves"], landmark={}, records=rec), steps, os.path.join(tmp, "out"))
    k.end(); assert k.files[D + "\\default.xex"] == b"original"; return k, r, tmp, says

def t_whole(i):
    k, r, tmp, _ = go(i, "wait 0.3\ncapture one\npress right:120 none:50\ncapture two", old=b"XEX2older")
    assert r["ok"] and r["clean_exit"] and k.title == OMNI, r
    assert k.boots == [D + "\\test.xex"] and k.files[D + "\\test.xex"] == XEX, k.boots
    from PIL import Image
    one = [Image.open(p).getcolors(99) for p in r["captures"]]
    assert all(o and len(o) == 1 for o in one) and one[0] != one[1], one       # a single frame's number everywhere
    assert r["program"] == hashlib.sha256(XEX).hexdigest()[:16] and "measures" not in r and "measure_seconds" not in r and "measure_frames" not in r and "measure_memory" not in r, r
    o = os.path.join(tmp, "out"); assert open(o + "/backup/saves/1.sav").read() == "one" and "exit: status 0" in open(o + "/test.log").read()

def t_quits(i):
    k, r, _, _ = go(i, "capture a\npress_last y+back:120"); assert r["ok"] and r["closed_by_scenario"] and "clean_exit" not in r and k.title == OMNI, r

def t_does_not_quit(i):
    k, r, _, _ = go(i, "press_last a:120"); assert not r["ok"] and "should have closed" in r["error"] and r["closed_by_scenario"] is False and r["clean_exit"], r

def t_second_quits(i):
    k, r, _, _ = go(i, "press pad2 start:60\npress_last pad2 y+back:120"); assert r["ok"] and r["closed_by_scenario"] and "2: pad 0010" in k.printed, (r, k.printed)
    assert "pad 0010 " not in k.printed and "pad 8020 " not in k.printed, k.printed         # controller 1 pressed nothing

def t_second_unread(i):          # the whole run still closes cleanly
    k, r, _, says = go(i, "press pad2 a:50", two=False); assert not r["ok"] and "did not finish" in r["error"] and r["clean_exit"] and k.title == OMNI, r
    assert any("does not read controller 2" in s for s in says), says

def t_second_unread_last(i):
    k, r, _, says = go(i, "press_last pad2 a:50", two=False); assert "should have closed" in r["error"] and r["clean_exit"], r
    assert any("does not read controller 2" in s for s in says), says

def t_omni(i):
    k, r, _, _ = go(i, "capture a", title=OMNI); assert r["ok"] and k.boots == [D + "\\test.xex"] and k.sent and k.title == OMNI, (r, k.boots)

def t_other_game(i):
    k, r, _, _ = go(i, "capture a", title=r"\Device\Harddisk0\Partition1\Games\Other\default.xex"); assert "another program" in r["stopped"] and "program" not in r and not k.boots and not k.sent, r

def t_foreign_file(i):
    k, r, tmp, _ = go(i, "capture a", old=b"XEX2yours", known=False); assert r["ok"] and r["replaced"] == ["test.xex"] and k.files[D + "\\test.xex"] == XEX, r
    assert open(tmp + "/out/replaced/test.xex", "rb").read() == b"XEX2yours"

def t_crash(i):
    k, r, tmp, _ = go(i, "wait 2\ncapture a", crash_after=1.2)
    assert not r["ok"] and r["crash"] and "no longer running" in r["error"] and k.title == OMNI, (r, k.title)

def t_no_clean_exit(i):
    was = OMNI
    k, r, _, says = None, None, None, None
    g = console.Game.leave
    port = 27600 + i; k = Fake(port); k.boot(D + "\\test.xex"); c = console.Console("127.0.0.1", port, pause=.1, switch=3, say=lambda *a: None); time.sleep(1)
    game = console.Game(c, D + "\\test.xex", GUEST); real = xbdm.Xbdm.write
    c.link().write = lambda a, d: a == game.at + 43 or real(c.x, a, d)      # the game never hears it
    assert game.leave() is False and k.title == was, k.title; k.end()

def t_gone_while_leaving(i):     # seen on the console: the memory read is already another title's
    port = 27600 + i; k = Fake(port); k.boot(D + "\\test.xex"); said = []
    c = console.Console("127.0.0.1", port, pause=.1, switch=4, say=lambda *a: said.append(a)); time.sleep(1)
    game = console.Game(c, D + "\\test.xex", GUEST); real, n = game.control, []
    def control():
        n.append(1); return real() if len(n) == 1 else dict(dict.fromkeys(game.KEYS, 0x7F0BC378), signature=b"garbage!")
    game.control = control
    assert game.leave() is True and not said and k.title == OMNI, (said, k.title); k.end()

def t_default(i):
    c = console.Console("", 0); real = b"Default = Hdd:\\Apps\\Aurora\\Aurora.xex\r\n"
    c.get = lambda p: b"; Default = Hdd:\\No.xex\r\n" + real; assert c.default_dashboard() == AURORA
    c.get = lambda p: b"Default = \r\nBUT_A = Hdd:\\No.xex\r\n"
    try: c.default_dashboard()
    except xbdm.Refused: return
    raise AssertionError("made up")

def t_mute(i):
    t = time.time(); real = xbdm.Xbdm.__init__; port = 27600 + i; Fake(port, mute=True)
    class Quick(xbdm.Xbdm):
        def __init__(s, h, p, w): real(s, h, p, 1)
    c = console.Console("127.0.0.1", port, pause=.1); was, console.Xbdm = console.Xbdm, Quick
    try: c.running()
    except OSError: assert time.time() - t < 3; return
    finally: console.Xbdm = was
    raise AssertionError("did not stop")

def t_measure(i):
    k, r, tmp, _ = go(i, "measure 3\nmeasure 1.5   # shorter"); assert r["ok"] and 30 < r["measures"][0] < 70, r
    assert r["measure_seconds"] == [3, 1.5] and len(r["measures"]) == 2, r
    assert r["scenario"] == tmp + "/out/scenario.txt" and open(r["scenario"]).read() == "measure 3\nmeasure 1.5   # shorter", r
    assert json.load(open(tmp + "/out/report.json")) == r
    f = r["measure_frames"]; assert len(f) == 2 and 14 < f[0]["usual_ms"] < 30 and f[0]["frames"] > 90 and not f[0]["frozen_at_end_s"], f
    assert f[0]["too_long"] < 15 and f[0]["after_capture"] == 0, f                      # a busy PC is late now and then
    m = r["measure_memory"]; assert len(m) == 2 and 20 <= m[0]["samples"] <= 34 and 2.5 < m[0]["seconds"] < 3.5, m     # not at every frame
    assert m[0]["malloc"] == dict(start_kb=30720, end_kb=30720, highest_kb=30720, highest_at=0, per_minute_kb=0, steady_per_minute_kb=0), m
    assert m[0]["free"] == dict(start_kb=369280, end_kb=369280, lowest_kb=369280, lowest_at=0, taken_per_minute_kb=0, steady_per_minute_kb=0), m

def t_study(i):                  # exact times, without a console
    a, b = 16667, 33333
    r = frames.study([a] * 600, 10); assert (r["usual_ms"], r["limit_ms"], r["too_long"], r["worst"], r["frozen_at_end_s"]) == (16.7, 25.0, 0, [], 0), r
    r = frames.study([a] * 300 + [b] + [a] * 298, 10); assert r["too_long"] == 1 and r["worst"] == [dict(at=5.0, ms=33.3)] and r["longest_at"] == 5.0, r
    r = frames.study([b] * 300, 10); assert (r["usual_ms"], r["limit_ms"], r["too_long"]) == (33.3, 41.7, 0), r
    r = frames.study([b] * 150 + [50000] + [b] * 148, 10); assert r["worst"] == [dict(at=5.0, ms=50.0)], r   # at 30, a single refresh missed
    r = frames.study([a] * 60 + [200000 | frames.PAUSED] + [a] * 60 + [b] + [a] * 60, 3.2)
    assert r["after_capture"] == 1 and r["longest_ms"] == 33.3 and r["worst"] == [dict(at=2.2, ms=33.3)], r     # the pause still takes its time
    r = frames.study([a] * 120, 5); assert r["frozen_at_end_s"] == 3.0 and "last 3.0 s" in frames.lines(r)[-1], r
    r = frames.study([], 3); assert r["frames"] == 0 and r["usual_ms"] is None and r["frozen_at_end_s"] == 3 and len(frames.lines(r)) == 1, r
    r = frames.study(([a] * 59 + [50000]) * 600, 620); assert r["frames"] == 36000 and r["too_long"] == 600 and len(r["worst"]) == 10, r
    assert "600 of 36000, the 10 longest" in frames.lines(r)[1], frames.lines(r)

def t_memory_study(i):           # one reading a second, exact numbers, without a console
    def study(used): return memory.study([(float(s), 400000 - -(-u // 64) * 64, u, 90) for s, u in enumerate(used)])
    r = study([5000] * 60); assert r["malloc"]["per_minute_kb"] == r["malloc"]["steady_per_minute_kb"] == r["free"]["steady_per_minute_kb"] == 0 and len(memory.lines(r)) == 2, r
    r = study([5000 + 10 * s for s in range(61)]); m = r["malloc"]                     # steady
    assert (m["start_kb"], m["end_kb"], m["highest_kb"], m["highest_at"], m["per_minute_kb"], m["steady_per_minute_kb"]) == (5000, 5600, 5600, 60, 600, 600), r
    assert r["free"]["steady_per_minute_kb"] > 500 and "Not a proof" in memory.lines(r)[-1], r
    r = study([5000 + 10 * s + 3000 * (s % 3) for s in range(60)]); assert 500 < r["malloc"]["steady_per_minute_kb"] < 700, r    # under a saw tooth
    r = study([5000 + 2000 * min(s, 8) for s in range(60)]); m = r["malloc"]           # a loading, then stable
    assert m["steady_per_minute_kb"] == 0 and m["highest_kb"] == 21000 and m["highest_at"] == 8 and m["per_minute_kb"] > 0 and len(memory.lines(r)) == 2, r
    r = study([5000 + 2000 * min(s, 8) + 10 * s for s in range(60)]); assert 500 < r["malloc"]["steady_per_minute_kb"] < 700, r  # a loading, then a rise: the rise alone
    r = study([22876 + 8900 * min(s, 4) + s // 3 for s in range(31)]); assert r["malloc"]["steady_per_minute_kb"] == 0, r        # seen on the console: a few KB after a loading
    r = study([9000 - 10 * s for s in range(60)]); assert r["malloc"]["steady_per_minute_kb"] == 0 and r["malloc"]["per_minute_kb"] == -600, r
    r = study([5000 + 900 * (s * 7 % 5) for s in range(60)]); assert r["malloc"]["steady_per_minute_kb"] == 0, r
    r = study([5000 + 10 * s for s in range(10)]); assert r["malloc"]["steady_per_minute_kb"] is None and "too short" in memory.lines(r)[-1], r
    r = study([5000]); assert r["malloc"]["per_minute_kb"] is None and memory.lines(r), r
    r = study([]); assert r["samples"] == 0 and r["malloc"] is None and len(memory.lines(r)) == 1, r

def t_memory_pick(i):            # which readings belong to a measure, as the list and the counts go round
    top = 1 << 32
    def pick(rows, a, b): return [x[0] for x in memory.pick(b"".join(memory.NOTE.pack(f % top, int(s * 1e6) % top, 100, 4096, 5) for f, s in rows) + bytes(40), a, b)]
    rows = [(600 + 60 * k, 4290 + k) for k in range(10)]                               # the clock goes round after 4294.97 s
    assert pick(rows, 700, 900) == [0, 1, 2, 3] and pick(rows[5:] + rows[:5], 700, 900) == [0, 1, 2, 3]        # the one just before is the start
    assert pick([(f - 800, s) for f, s in rows], top - 100, 100) == [0, 1, 2, 3]
    assert pick([(600, 10), (660, 40), (720, 41)], 610, 800) == [0, 1]                  # the one before is too old: a loading went by
    assert pick(rows, 5000, 5100) == [] and pick([], 0, 50) == []

def t_memory_grows(i):
    k, r, _, says = go(i, "measure 4", letters="g"); m = r["measure_memory"][0]; assert r["ok"], r
    for x in (m["malloc"]["per_minute_kb"], m["malloc"]["steady_per_minute_kb"], m["free"]["taken_per_minute_kb"], m["free"]["steady_per_minute_kb"]): assert 27000 < x < 33000, m
    assert m["malloc"]["end_kb"] - m["malloc"]["start_kb"] > 1500 and m["free"]["start_kb"] - m["free"]["end_kb"] > 1500, m
    assert any("steady rise" in s and "Not a proof" in s for s in says), says

def t_memory_loading(i):         # pressed from the start of the measure: the start is from before the rise
    k, r, _, says = go(i, "measure 5 lb:100"); m = r["measure_memory"][0]; assert r["ok"], r
    assert m["malloc"]["start_kb"] == 30720 and m["malloc"]["end_kb"] == m["malloc"]["highest_kb"] == 36864 and 1 < m["malloc"]["highest_at"] < 3.5, m
    assert m["free"]["end_kb"] == m["free"]["lowest_kb"] == 369280 - 6144 and m["malloc"]["steady_per_minute_kb"] == m["free"]["steady_per_minute_kb"] == 0, m
    assert not any("steady rise" in s for s in says), says

def t_before_memory(i):          # a build from 4.5.0 or 4.6.0: the frame times, without the memory
    k, r, _, says = go(i, "measure 1", letters="n"); assert r["ok"] and r["measure_memory"] == [None] and r["measure_frames"][0]["frames"] > 20, r
    assert any("memory: not available in this test build" in s for s in says), says

def t_stutter(i):
    k, r, _, says = go(i, "press l3:100\nmeasure 4"); f = r["measure_frames"][0]; assert r["ok"] and f["too_long"] >= 2, r
    (x, y) = sorted(sorted(f["worst"], key=lambda w: -w["ms"])[:2], key=lambda w: w["at"])
    assert 200 <= x["ms"] < 320 and 400 <= y["ms"] < 560 and y["ms"] == f["longest_ms"] and y["at"] == f["longest_at"], f
    assert .2 < x["at"] < 1.2 and .85 < y["at"] - x["at"] < 1.25, f
    assert any(f"{y['ms']} ms at {y['at']} s" in s for s in says), says

def t_freezes(i):
    k, r, _, says = go(i, "press r3:100\nmeasure 4\nmeasure 1"); f, g = r["measure_frames"]
    assert f["frames"] > 5 and 2.5 < f["frozen_at_end_s"] < 4 and g["frames"] == 0 and 1 <= g["frozen_at_end_s"] < 1.5 and r["measures"][1] == 0, r

def t_measure_press(i):          # pressed from the start of the measure, without waiting for the game to have read it
    k, r, _, says = go(i, "measure 4 r3:100\n"); f = r["measure_frames"][0]; assert r["ok"] and r["measure_seconds"] == [4], r
    assert f["frames"] > 20 and 2 < f["frozen_at_end_s"] < 3.2 and "pad 0080" in k.printed, (f, k.printed)
    assert any("during the measure: controller reads:" in s and "not over" not in s for s in says), says

def t_measure_press_frozen(i):
    k, r, _, says = go(i, "measure 3 none:200 r3:2000"); f = r["measure_frames"][0]          # frozen while it is pressed
    assert r["ok"] and f["frames"] > 20 and f["frozen_at_end_s"] > 1 and any("- not over at the end" in s for s in says), (r, says)

def t_measure_unread(i):         # controller 2 is not read: what was measured is kept, the press is refused and dropped
    k, r, _, says = go(i, "press b:60\nmeasure 2 pad2 a:100", two=False); assert not r["ok"] and "did not read controller 2" in r["error"] and 30 < r["measures"][0] < 70, r
    assert any("press dropped, controller 1 works again" in s for s in says) and "1000" not in k.printed, (says, k.printed)

def t_old_build(i):
    k, r, _, says = go(i, "capture a\nmeasure 2", letters="o"); assert r["ok"] and 30 < r["measures"][0] < 70 and r["measure_frames"] == r["measure_memory"] == [None], r
    assert any("not in this test build, rebuild it" in s for s in says), says

def game(i, **kw):
    k, says = Fake(27600 + i, **kw), []; k.boot(D + "\\test.xex"); time.sleep(.5)
    c = console.Console("127.0.0.1", 27600 + i, pause=.1, say=lambda *a: says.append(" ".join(map(str, a))))
    return k, console.Game(c, D + "\\test.xex", GUEST), says

def t_capture_while_measuring(i):
    k, g, _ = game(i, letters="s")
    def capture():
        time.sleep(1); c = console.Console("127.0.0.1", 27600 + i, pause=.1); console.Game(c, D + "\\test.xex", GUEST).capture(); c.drop()
    with ThreadPoolExecutor(1) as ex: t = ex.submit(capture); _, f, _ = g.rate(4); t.result()
    k.end(); assert f["after_capture"] == 1 and f["longest_ms"] < 300 and not f["frozen_at_end_s"], f

def t_long(i):                   # 600 s at 60 a second, sped up: the list, then the count itself, go round
    k, g, says = game(i, rate=2000, first=(1 << 32) - 2000)
    try: r, f, _ = g.rate(12)
    except xbdm.Lost: raise AssertionError(f"the fake game ended: {k.ended}, {k.printed[-200:]!r}")
    assert f and abs(f["frames"] / 12 - r) < r / 10 and f["frames"] > 6000 and f["usual_ms"] < 2 and not f["frozen_at_end_s"], (r, f, says); k.end()

def t_too_long(i):               # more frames than the game keeps: said, never a mix
    g = object.__new__(console.Game); says, now = [], [70000]
    class C:
        say = lambda s, t: says.append(t)
        link = lambda s: s
        def read(s, at, n): return (0x1000).to_bytes(4, "big") + (65536).to_bytes(4, "big") if at == 176 else bytes(n)
    g.c, g.at, g.frames = C(), 0, lambda: (now[0], 0)
    assert g.times(0, 65536) is None and len(says) == 1 and len(g.times(5000, 70000)) == 65000
    now[0] = 5000 + 65536; assert g.times(5000, 70000) is None and len(says) == 2       # written over while being read

def t_half_written_count(i):
    g = object.__new__(console.Game)
    for seen, good in (([0x1FF, 0x100, 0x101], 0x100), ([0, 0x100, 0x100], 0x100), ([0xFF, 0x1FF, 0x101, 0x102], 0x101), ([0xFFFFFFFF, 1], 0xFFFFFFFF)):
        it = iter(seen); g.control = lambda: dict(frames=next(it)); assert g.frames()[0] == good, seen

def t_marks(i):
    session.scenario("verify menu", {"menu": 1})
    try: session.scenario("capture a\nverify menu", {})
    except xbdm.Refused: return
    raise AssertionError("unknown landmark accepted")

def t_untile(i):        # against the plain formula, word by word
    import array, random
    w, h = 96, 64; data = random.Random(1).randbytes(w * h * 4); words = array.array("I"); words.frombytes(data)
    if sys.byteorder == "little": words.byteswap()
    im = image.untile(data, w, h)
    for y in range(h):
        for x in range(w):
            o = ((x >> 5) + (y >> 5) * (w >> 5)) << 9; m = ((x & 7) + ((y & 6) << 2)) << 2
            o += ((m & ~15) << 1) + (m & 15) + ((y & 8) << 5) + ((y & 1) << 4)
            v = words[(((o & ~0x1FF) << 3) + ((o & 0x1C0) << 2) + (o & 0x3F) + ((y & 16) << 7) + ((((y & 8) >> 2) + (x >> 3) & 3) << 6)) >> 2]
            assert im.getpixel((x, y)) == (v >> 8 & 255, v >> 16 & 255, v >> 24), (x, y)

def t_toml(i):
    tmp = tempfile.mkdtemp(dir=sys.argv[1]); p = os.path.join(tmp, "game.toml"); good = "folder = 'D'\nname = \"test.xex\"\nxex = \"a.xex\"\nelf = \"a\"\n"
    open(p, "w").write(good); g = session.load(p); assert g["id"] == "game" and g["xex"] == os.path.join(tmp, "a.xex") and g["landmark"] == {}
    for bad in (good.replace("test.xex", "Default.xex"), good.replace("test.xex", "..\\\\x.xex"), "folder = 'D'", "=="):
        open(p, "w").write(bad)
        try: session.load(p)
        except xbdm.Refused: continue
        raise AssertionError(bad)

def t_until(i):
    def play(seen, most=4):
        it, n = iter(seen), []; r = session.until(lambda: next(it), lambda: n.append(1), most, pause=lambda s: None); assert r == len(n); return r
    assert play([(5, 90)]) == 0 and play([(80, 40), (60, 1), (60, 1), (4, 90)]) == 1 and play([(80, 40)] * 3 + [(4, 90)]) == 3
    try: play([(80, 40)] * 9)
    except xbdm.Refused: return
    raise AssertionError("never ends")

def t_record(i):
    import record
    path = os.path.join(tempfile.mkdtemp(dir=sys.argv[1]), "s.txt"); now = [1000.0]; real = record.time.monotonic
    record.time = type("T", (), dict(monotonic=staticmethod(lambda: now[0])))
    try:
        r = record.Record(path, "g", False, print)
        def later(s): now[0] += s; return now[0]
        r.doubt("a:5", later(3)); assert not os.path.exists(path)
        r.order("capture a", later(21.5)); r.order("capture b", later(.4)); r.order("capture c", later(212)); r.order("capture d", later(48), 45)
        r.order("capture e", later(2), 5); r.doubt("b:5", later(9)); r.order("measure 10", later(1))
        got = open(path).read().splitlines()[1:]
    finally:
        record.time = __import__("time")
    assert got == ["wait 24.5   # before the first order", "capture a", "capture b", "wait 30   # real time: 212 s", "capture c",
                   "wait 45   # real time: 48 s", "capture d", "wait 5", "capture e", "wait 10", "measure 10"], got
    session.scenario("\n".join(got))

def t_scenario(i):
    for bad in ("", "dance", "wait x", "wait 601", "capture ../a", "press zz:5", "press pad3 a:5", "press pad2", "press_last pad0 a:5", "until menu 3 pad3 a:5", "press a:5 pad2 b:5", "until menu a:120", "until menu 3 zz:9", "verify", "measure 0", "measure", "measure a:5", "measure 601 a:5", "measure 5 zz:5", "measure 5 pad3 a:5", "measure 5 pad2", "measure 2 a:1500 b:600"):
        try: session.scenario(bad)
        except xbdm.Refused: continue
        raise AssertionError(bad)
    a = session.parse("a:120")
    assert session.scenario("press a:120\npress pad2 a:120\nuntil menu 3 pad2 a:120\npress_last pad2 a:120") == [
        ("press", (a, 1)), ("press", (a, 2)), ("until", ("menu", 3, a, 2)), ("press_last", (a, 2))]
    assert session.scenario("measure 20\nmeasure 1.5 a:120\nmeasure 2 pad2 a:120") == [
        ("measure", (20, (), 1)), ("measure", (1.5, a, 1)), ("measure", (2, a, 2))]

tests = [(k, v) for k, v in list(globals().items()) if k.startswith("t_") and k != "t_mute"]
def run(i):
    try: tests[i][1](i); return None
    except BaseException as e: import traceback; return traceback.format_exc()[-900:]
with ThreadPoolExecutor(4) as ex: res = list(ex.map(run, range(len(tests))))
tests.append(("t_mute", t_mute)); res.append(run(len(tests) - 1))
for (k, _), e in zip(tests, res): print("OK   " if not e else "FAIL ", k, e or "")
sys.exit(any(res))
