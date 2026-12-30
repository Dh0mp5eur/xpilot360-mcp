"""test_manette.py <folder with guest>: pc/manette.py against the fake game, in PowerPC. Each test has its own game: they run together."""
import os, struct, subprocess, sys, time, unittest
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../pc"))
import manette as pad, xbdm
G = os.path.join(sys.argv.pop(1), "guest"); PORT = 47400


def game(port, rate, there, work):
    log = open(f"{G}.{port}.log", "w+")
    p = subprocess.Popen(["qemu-ppc", G, str(port), str(rate), str(there)], stdout=log)
    try:
        for _ in range(50):
            try:
                x = xbdm.Xbdm("127.0.0.1", port, 5); break
            except OSError:
                time.sleep(.1)
        r = work(pad.Pad(x, xbdm.symbol(G, "xdev_pad"))); x.close(); time.sleep(.2)
        assert p.poll() is None, "le jeu s'est arrete"
    finally:
        p.kill(); p.wait()
    log.seek(0)
    return r, log.read().splitlines()

REST = "pad 0000 0 0 0 0 0 0"


def t_tap(port):
    r, log = game(port, 60, 1, lambda p: p.send(pad.parse("droite:120 rien:200 a:120")))
    assert log == [REST, "pad 0008 0 0 0 0 0 0", REST, "pad 1000 0 0 0 0 0 0", REST], log
    assert 8 <= r["pressed"] <= 20, r

def t_axes(port):
    _, log = game(port, 60, 1, lambda p: p.send(pad.parse("a+lb+rt=255+lx=-32768+ry=32767:100")))
    assert log == [REST, "pad 1100 0 255 -32768 0 0 32767", REST], log

def t_slow(port):       # 10 frames a second: a 1 ms press is still seen
    _, log = game(port, 10, 1, lambda p: p.send(pad.parse("b:1")))
    assert log == [REST, "pad 2000 0 0 0 0 0 0", REST], log

def t_absent(port):     # no controller: there from the first message, and stays
    _, log = game(port, 60, 0, lambda p: p.send(pad.parse("start:50")))
    assert log == ["absente 0000 0 0 0 0 0 0", "pad 0010 0 0 0 0 0 0", REST], log

def stress(port, first):  # flat out, 100 messages, slow byte writes: never half a message
    def work(p):
        if first: p.x.write(p.addr + 11, bytes([first])); time.sleep(.1)     # an empty message
        for i in range(100):
            before = p.state(); p.send([struct.pack(">IHBB4h", 1, 0x5555 if i % 2 else 0xAAAA, 0x77, 0x77, *[0x1234] * 4)], wait=False)
            for _ in range(400):
                if p.state()["finished"] != before["finished"]: break
                time.sleep(.002)
            else: raise AssertionError("message %d jamais fini" % i)
    _, log = game(port, 0, 1, work)
    ok = {REST, "pad 5555 119 119 4660 4660 4660 4660", "pad aaaa 119 119 4660 4660 4660 4660"}
    assert set(log) == ok, set(log) - ok
    assert sum(l != REST for l in log) == 100, len(log)

def t_stress_1(port): stress(port, 0)
def t_stress_2(port): stress(port, 100)
def t_stress_wrap(port): stress(port, 200)     # the number wraps past 255

def t_busy(port):
    def work(p):
        p.send(pad.parse("a:800"), wait=False); time.sleep(.2)
        try: p.send(pad.parse("b:10"))
        except pad.Refused: return True
    r, log = game(port, 60, 1, work); assert r and not any("2000" in l for l in log), log

def t_wrong_build(port):
    def work(p):
        try: pad.Pad(p.x, p.addr + 64)
        except pad.Refused: return p.state()["send"] == 0
    assert game(port, 60, 1, work)[0]

def t_silence(port):    # accepts, then says nothing
    import socket
    s = socket.create_server(("127.0.0.1", port)); t = time.time()
    try: xbdm.Xbdm("127.0.0.1", port, 1)
    except OSError: assert time.time() - t < 2; return
    finally: s.close()
    raise AssertionError("pas d'arret")

def t_parse(port):
    for bad in ("", "a", "a:0", "a:10001", "zz:5", "lt=256:5", "lx=40000:5", "lx=a:5", "a:²", " ".join(["a:5"] * 33)):
        try: pad.parse(bad)
        except pad.Refused: continue
        raise AssertionError("accepte : " + bad)

tests = [(k, v) for k, v in list(globals().items()) if k.startswith("t_")]
def run(i):
    k, v = tests[i]
    try: v(PORT + i); return k, None
    except Exception as e: return k, repr(e)[:600]
with ThreadPoolExecutor(4) as ex: res = list(ex.map(run, range(len(tests))))
for k, e in res: print("OK   " if not e else "ECHEC", k, e or "")
sys.exit(any(e for _, e in res))
