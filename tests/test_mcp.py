"""test_mcp.py <folder with guest>: the real server, spoken to over stdio, in front of the fake console."""
import base64, io, json, os, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from fausse_console import D, Fake, GUEST, OMNI, XEX
XPILOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../pc/xpilot.py")


class Client:
    def __init__(self, port, two=False, at=None):
        self.tmp = at or tempfile.mkdtemp(dir=sys.argv[1]); open(self.tmp + "/t.xex", "wb").write(XEX); self.n = 0; tomls = []
        for name in ("jeu", "autre")[:1 + two]:
            tomls.append(f"{self.tmp}/{name}.toml")
            if not at: open(tomls[-1], "w").write(f"folder = '{D}'\nname = \"essai.xex\"\nxex = \"t.xex\"\nelf = \"{GUEST}\"\nbackup = [\"config.dat\", \"saves\"]\n")
        self.p = subprocess.Popen([sys.executable, XPILOT, "mcp", *tomls], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                  env=dict(os.environ, XBOX_HOST="127.0.0.1", XBOX_PORT=str(port), XPILOT_PAUSE=".1", TMPDIR=self.tmp))

    def raw(self, line):
        self.p.stdin.write(line + "\n"); self.p.stdin.flush(); return json.loads(self.p.stdout.readline())

    def ask(self, method, **params):
        self.n += 1; r = self.raw(json.dumps(dict(jsonrpc="2.0", id=self.n, method=method, params=params))); assert r["id"] == self.n, r; return r

    def tool(self, name, **a):
        r = self.ask("tools/call", name=name, arguments=a)["result"]; pictures = [c for c in r["content"] if c["type"] == "image"]
        return not r["isError"], r["content"][0]["text"], [Image.open(io.BytesIO(base64.b64decode(c["data"]))) for c in pictures]

    def end(self):
        self.p.stdin.close(); assert self.p.wait(10) == 0


def t_protocol(port):
    c = Client(port, two=True); r = c.ask("initialize", protocolVersion="2025-03-26", capabilities={}, clientInfo={})["result"]
    assert r["protocolVersion"] == "2025-03-26" and r["serverInfo"]["name"] == "xpilot360-mcp"
    c.p.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')          # never answered
    assert c.ask("ping")["result"] == {} and c.ask("zut")["error"]["code"] == -32601 and c.raw("pas du json")["error"]["code"] == -32700
    names = {t["name"]: t for t in c.ask("tools/list")["result"]["tools"]}
    assert len(names) == 9 and names["xbox_launch"]["inputSchema"]["properties"]["jeu"]["enum"] == ["autre", "jeu"], names
    for name, a, why in (("xbox_launch", {}, "say which game"), ("xbox_launch", dict(jeu="/etc"), "say which game"), ("xbox_press", {}, "missing"),
                         ("xbox_press", dict(touches="danse:5"), "unknown button"), ("xbox_press", dict(touches="a:5"), "no session"),
                         ("xbox_screenshot", dict(nom=5), "expected"), ("xbox_measure", dict(secondes=9999), "from 1 to"), ("xbox_status", dict(x=1), "unknown argument"), ("rm", {}, "unknown tool")):
        ok, text, _ = c.tool(name, **a); assert not ok and why in text, (name, text)
    c.end()

def t_play(port):
    k, c = Fake(port), Client(port)
    ok, text, _ = c.tool("xbox_status"); assert ok and "Aurora" in text, text
    ok, text, _ = c.tool("xbox_launch"); assert ok and "sent and read back" in text and "backup, files: 2" in text, text
    assert k.boots == [D + "\\essai.xex"] and k.files[D + "\\default.xex"] == b"original"
    ok, text, _ = c.tool("xbox_launch"); assert not ok and "already" not in text and "open" in text, text
    ok, text, im = c.tool("xbox_press", touches="droite:120 rien:50"); assert ok and im[0].size == (1280, 720), text
    ok, text, im = c.tool("xbox_press", touches="a:100", image=False); assert ok and not im, text
    ok, text, im = c.tool("xbox_screenshot", nom="a"); assert ok and im and "/a.png" in text, text
    ok, text, im = c.tool("xbox_screenshot", nom="a"); assert ok and "/a-2.png" in text, text                   # nothing written over
    ok, text, im = c.tool("xbox_screenshot", nom="../a"); assert not ok, text
    ok, text, _ = c.tool("xbox_measure", secondes=2); assert ok and 30 < float(text.split()[1]) < 70, text
    c.end(); c2 = Client(port)                                                          # the assistant's session ended: taken up again
    ok, text, _ = c2.tool("xbox_launch"); assert ok and "picked up" in text and len(k.sent) == 1, text
    ok, text, _ = c2.tool("xbox_close"); assert ok and "no crash" in text and "exit: status 0" in text and k.title == OMNI, text
    ok, text, _ = c2.tool("xbox_close"); assert not ok and "no session" in text, text
    c2.end(); k.end()

def t_crash(port):
    k, c = Fake(port, crash_after=2.5), Client(port); assert c.tool("xbox_launch")[0]; time.sleep(2.5)
    ok, text, _ = c.tool("xbox_screenshot"); assert not ok and "no longer running" in text, text
    ok, text, _ = c.tool("xbox_close"); assert ok and "CRASH" in text and "[fault] at 82000000" in text, text
    c.end(); k.end()

def t_log(port):
    k, c = Fake(port), Client(port)
    ok, text, _ = c.tool("xbox_log"); assert not ok and "no log" in text, text
    k.files[D + "\\essai.log"] = b"un\nDeux\n[fault] no handler\n[fault] at 82000000\ndeux encore\n"             # no session: left by another one
    ok, text, _ = c.tool("xbox_log", lignes=1); assert ok and "CRASH, lines: 1" in text and "lines shown: 1 of 5" in text and text.endswith("deux encore"), text
    path = text.split()[1]; assert open(path, "rb").read() == k.files[D + "\\essai.log"], path
    ok, text, _ = c.tool("xbox_log", chercher="DEUX"); assert ok and "lines shown: 2 of 2" in text and "\nDeux\ndeux encore" in text, text
    ok, text, _ = c.tool("xbox_log", chercher="rien de tel"); assert ok and "lines shown: 0 of 0" in text, text
    assert not k.boots and not k.sent and c.tool("xbox_launch")[0]
    ok, text, _ = c.tool("xbox_log"); assert ok and "started" in text and "-log/" not in text, text                # in the session's own folder
    ok, text, _ = c.tool("xbox_close"); assert ok and "exit: status 0" in text, text
    c.end(); k.end()

def t_upload(port):
    k, c = Fake(port), Client(port); c.end(); d = c.tmp + "/data"; os.makedirs(d + "/a/b"); big = bytes(range(256)) * 1000
    def put(name, data): open(f"{d}/{name}", "wb").write(data)
    def up(good, *whys):
        n = len(k.sent); ok, text, _ = c.tool("xbox_upload"); assert ok == good and all(w in text for w in whys), text
        return [p[len(D) + 1:] for p in k.sent[n:]]
    with open(c.tmp + "/jeu.toml", "a") as f: f.write('data = "data"\n')
    tmp = c.tmp; c = Client(port, at=tmp)
    put("a/b/big.bin", big); put("one.txt", b"one"); put("default.xex", b"no"); k.files[D + "\\Same.txt"] = b"same"; put("Same.txt", b"same"); put("a/empty", b"")
    assert sorted(up(True, "files sent and read back: 3", "already there: 1", "ignored: default.xex")) == ["a\\b\\big.bin", "a\\empty", "essai.xex", "one.txt"]
    assert k.files[D + "\\a\\b\\big.bin"] == big and k.dirs == [D + "\\a", D + "\\a\\b"], k.dirs
    assert k.files[D + "\\default.xex"] == b"original" and not k.boots
    assert up(True, "files sent and read back: 0") == []
    put("one.txt", b"two"); assert up(True, "files sent and read back: 1") == ["one.txt"] and k.files[D + "\\one.txt"] == b"two"
    import glob
    def kept(name): return sorted(open(p, "rb").read() for p in glob.glob(f"{tmp}/resultats/*/remplaces/{name}"))
    assert not kept("*")                                                                                            # ours: no copy
    put("one.txt", b"new"); k.files[D + "\\one.txt"] = b"hisown"; assert up(True, "did not come from this tool: 1,") == ["one.txt"] and kept("one.txt") == [b"hisown"]
    put("one.txt", b"tri"); k.files[D + "\\one.txt"] = b"his"; assert up(True, "replaced") == ["one.txt"] and kept("one.txt") == [b"his", b"hisown"]  # same size
    put("Same.txt", b"diff"); assert up(True, "replaced") == ["Same.txt"] and kept("Same.txt") == [b"same"] and k.files[D + "\\Same.txt"] == b"diff"
    k.files[D + "\\a\\b\\big.bin"] = b"old"; put("a/b/big.bin", big + b"!"); assert up(True) == ["a\\b\\big.bin"] and kept("a/b/big.bin") == [b"old"]
    put("more", b"xyzxyz")
    put("config.dat", b"z"); assert up(False, "saves") == []; os.remove(d + "/config.dat")
    os.symlink("/etc/passwd", d + "/link"); assert up(False, "regular") == []; os.remove(d + "/link")
    put("ONE.txt", b"z"); assert up(False, "cannot tell apart") == []; os.remove(d + "/ONE.txt")
    k.cut = D + "\\more"; up(False, "SILENCE"); assert k.files[D + "\\more"] == b"xyz"
    assert c.tool("xbox_status", reprendre=True)[0]; assert "more" in up(True) and k.files[D + "\\more"] == b"xyzxyz"
    os.rename(tmp + "/t.xex", tmp + "/u.xex"); assert up(False, "ERROR ON THE PC") == []; os.rename(tmp + "/u.xex", tmp + "/t.xex"); assert c.tool("xbox_status")[0]
    env = dict(os.environ, XBOX_HOST="127.0.0.1", XBOX_PORT=str(port), XPILOT_PAUSE=".1", TMPDIR=tmp)
    def line(*a): return subprocess.run([sys.executable, XPILOT, *a, tmp + "/jeu.toml"], env=env, capture_output=True, text=True)
    r = line("upload"); assert r.returncode == 0 and "files sent and read back: 0" in r.stdout, r
    r = line("log"); assert r.returncode == 1 and "no log" in r.stderr, r
    k.files[D + "\\essai.log"] = b"bonjour\n"; r = line("log"); assert r.returncode == 0 and "bonjour" in r.stdout, r
    k.title = D + "\\default.xex"; put("more", b"y"); assert up(False, "another program") == []
    c.end(); k.end()

def t_new_game(port):
    k, c = Fake(port), Client(port); up = D.rpartition("\\")[0]
    for f in [f for f in k.files if f.startswith(D)]: del k.files[f]
    ok, text, _ = c.tool("xbox_upload"); assert ok and k.dirs == [up, D] and k.files[D + "\\essai.xex"] == XEX and not k.boots, (text, k.dirs)
    ok, text, _ = c.tool("xbox_launch"); assert ok and "already on the console" in text and k.boots, text
    assert c.tool("xbox_close")[0]; c.end(); k.end()

def t_silence(port):
    k, c = Fake(port), Client(port); assert c.tool("xbox_status")[0]; k.l.close()
    ok, text, _ = c.tool("xbox_status")
    if ok: ok, text, _ = c.tool("xbox_status")        # the accept() already waiting took one more
    assert not ok and "SILENCE" in text, text
    t = time.time(); ok, text, _ = c.tool("xbox_launch"); assert not ok and "no longer answers" in text and time.time() - t < .5, text
    ok, text, _ = c.tool("xbox_status"); assert not ok, text; c.end()

def t_scenario(port):
    k, c = Fake(port), Client(port)
    ok, text, _ = c.tool("xbox_run_scenario", scenario="capture un\nappuyer a:100"); assert ok and "PASSED" in text and k.title == OMNI, text
    ok, text, _ = c.tool("xbox_run_scenario", scenario="verifier menu"); assert not ok and "unknown landmark" in text and len(k.boots) == 1, text
    c.end(); k.end()

def t_locked(port):
    k, c = Fake(port), Client(port); import fcntl
    with open(f"{c.tmp}/xpilot360-{os.getuid()}-127_0_0_1.verrou", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX); ok, text, _ = c.tool("xbox_status"); assert not ok and "another xpilot" in text, text
    assert c.tool("xbox_status")[0]; c.end(); k.end()

tests = [(k, v) for k, v in list(globals().items()) if k.startswith("t_")]
def run(i):
    try: tests[i][1](27800 + i)
    except BaseException: import traceback; return traceback.format_exc()[-900:]
with ThreadPoolExecutor(3) as ex: res = list(ex.map(run, range(len(tests))))
for (k, _), e in zip(tests, res): print("OK   " if not e else "ECHEC", k, e or "")
sys.exit(any(res))
