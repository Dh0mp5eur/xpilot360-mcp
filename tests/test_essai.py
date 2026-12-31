"""test_essai.py <folder with guest>: whole tests on the fake console."""
import os, shutil, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from fausse_console import AURORA, D, Fake, GUEST, OMNI, XEX
import console, image, seance, xbdm


def go(i, steps, known=True, old=None, **kw):
    port, tmp, says = 27600 + i, tempfile.mkdtemp(dir=sys.argv[1]), []
    k = Fake(port, **kw); xex = os.path.join(tmp, "t.xex"); open(xex, "wb").write(XEX)
    if old: k.files[D + "\\essai.xex"] = old
    rec = os.path.join(tmp, "envois.json")
    if old and known: import hashlib, json; json.dump([hashlib.sha256(old).hexdigest()[:16]], open(rec, "w"))
    c = console.Console("127.0.0.1", port, pause=.1, switch=6, say=lambda *a: says.append(" ".join(map(str, a))))
    r = seance.run(c, dict(folder=D, name="essai.xex", xex=xex, elf=GUEST, backup=["config.dat", "saves"], repere={}, records=rec), seance.scenario(steps), os.path.join(tmp, "out"))
    k.end(); assert k.files[D + "\\default.xex"] == b"original"; return k, r, tmp, says

def t_whole(i):
    k, r, tmp, _ = go(i, "attendre 0.3\ncapture un\nappuyer droite:120 rien:50\ncapture deux", old=b"XEX2older")
    assert r["ok"] and r["sortie_propre"] and k.title == OMNI, r
    assert k.boots == [D + "\\essai.xex"] and k.files[D + "\\essai.xex"] == XEX, k.boots
    from PIL import Image
    one = [Image.open(p).getcolors(99) for p in r["captures"]]
    assert all(o and len(o) == 1 for o in one) and one[0] != one[1], one       # a single frame's number everywhere
    o = os.path.join(tmp, "out"); assert open(o + "/avant/saves/1.sav").read() == "one" and "exit: status 0" in open(o + "/essai.log").read()

def t_quits(i):
    k, r, _, _ = go(i, "capture a\nappuyer_fin y+back:120"); assert r["ok"] and r["ferme_par_le_scenario"] and "sortie_propre" not in r and k.title == OMNI, r

def t_does_not_quit(i):
    k, r, _, _ = go(i, "appuyer_fin a:120"); assert not r["ok"] and "devait se fermer" in r["erreur"] and r["ferme_par_le_scenario"] is False and r["sortie_propre"], r

def t_omni(i):
    k, r, _, _ = go(i, "capture a", title=OMNI); assert r["ok"] and k.boots == [D + "\\essai.xex"] and k.sent and k.title == OMNI, (r, k.boots)

def t_other_game(i):
    k, r, _, _ = go(i, "capture a", title=r"\Device\Harddisk0\Partition1\Jeux\Autre\default.xex"); assert "autre programme" in r["arret"] and not k.boots and not k.sent, r

def t_foreign_file(i):
    k, r, tmp, _ = go(i, "capture a", old=b"XEX2yours", known=False); assert r["ok"] and r["remplaces"] == ["essai.xex"] and k.files[D + "\\essai.xex"] == XEX, r
    assert open(tmp + "/out/remplaces/essai.xex", "rb").read() == b"XEX2yours"

def t_crash(i):
    k, r, tmp, _ = go(i, "attendre 2\ncapture a", crash_after=1.2)
    assert not r["ok"] and r["plantage"] and "ne tourne plus" in r["erreur"] and k.title == OMNI, (r, k.title)

def t_no_clean_exit(i):
    was = OMNI
    k, r, _, says = None, None, None, None
    g = console.Game.leave
    port = 27600 + i; k = Fake(port); k.boot(D + "\\essai.xex"); c = console.Console("127.0.0.1", port, pause=.1, switch=3, say=lambda *a: None); time.sleep(1)
    game = console.Game(c, D + "\\essai.xex", GUEST); real = xbdm.Xbdm.write
    c.link().write = lambda a, d: a == game.at + 43 or real(c.x, a, d)      # the game never hears it
    assert game.leave() is False and k.title == was, k.title; k.end()

def t_gone_while_leaving(i):     # seen on the console: the memory read is already another title's
    port = 27600 + i; k = Fake(port); k.boot(D + "\\essai.xex"); said = []
    c = console.Console("127.0.0.1", port, pause=.1, switch=4, say=lambda *a: said.append(a)); time.sleep(1)
    game = console.Game(c, D + "\\essai.xex", GUEST); real, n = game.control, []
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
    raise AssertionError("invente")

def t_mute(i):
    t = time.time(); real = xbdm.Xbdm.__init__; port = 27600 + i; Fake(port, mute=True)
    class Quick(xbdm.Xbdm):
        def __init__(s, h, p, w): real(s, h, p, 1)
    c = console.Console("127.0.0.1", port, pause=.1); was, console.Xbdm = console.Xbdm, Quick
    try: c.running()
    except OSError: assert time.time() - t < 3; return
    finally: console.Xbdm = was
    raise AssertionError("pas d'arret")

def t_measure(i):
    k, r, _, _ = go(i, "mesurer 3"); assert r["ok"] and 30 < r["mesures"][0] < 70, r

def t_marks(i):
    seance.scenario("verifier menu", {"menu": 1})
    try: seance.scenario("capture a\nverifier menu", {})
    except xbdm.Refused: return
    raise AssertionError("repere inconnu accepte")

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
    tmp = tempfile.mkdtemp(dir=sys.argv[1]); p = os.path.join(tmp, "jeu.toml"); good = "folder = 'D'\nname = \"essai.xex\"\nxex = \"a.xex\"\nelf = \"a\"\n"
    open(p, "w").write(good); g = seance.load(p); assert g["id"] == "jeu" and g["xex"] == os.path.join(tmp, "a.xex") and g["repere"] == {}
    for bad in (good.replace("essai.xex", "Default.xex"), good.replace("essai.xex", "..\\\\x.xex"), "folder = 'D'", "=="):
        open(p, "w").write(bad)
        try: seance.load(p)
        except xbdm.Refused: continue
        raise AssertionError(bad)

def t_until(i):
    def play(seen, most=4):
        it, n = iter(seen), []; r = seance.until(lambda: next(it), lambda: n.append(1), most, pause=lambda s: None); assert r == len(n); return r
    assert play([(5, 90)]) == 0 and play([(80, 40), (60, 1), (60, 1), (4, 90)]) == 1 and play([(80, 40)] * 3 + [(4, 90)]) == 3
    try: play([(80, 40)] * 9)
    except xbdm.Refused: return
    raise AssertionError("sans fin")

def t_scenario(i):
    for bad in ("", "danser", "attendre x", "attendre 601", "capture ../a", "appuyer zz:5", "jusqua menu a:120", "jusqua menu 3 zz:9", "verifier", "mesurer 0"):
        try: seance.scenario(bad)
        except xbdm.Refused: continue
        raise AssertionError(bad)

tests = [(k, v) for k, v in list(globals().items()) if k.startswith("t_") and k != "t_mute"]
def run(i):
    try: tests[i][1](i); return None
    except BaseException as e: import traceback; return traceback.format_exc()[-900:]
with ThreadPoolExecutor(4) as ex: res = list(ex.map(run, range(len(tests))))
tests.append(("t_mute", t_mute)); res.append(run(len(tests) - 1))
for (k, _), e in zip(tests, res): print("OK   " if not e else "ECHEC", k, e or "")
for d in os.listdir(sys.argv[1]):
    if d.startswith("tmp"): shutil.rmtree(os.path.join(sys.argv[1], d))
sys.exit(any(res))
