"""test_mcp.py <folder with guest>: the real server, spoken to over stdio, in front of the fake console."""
import base64, glob, hashlib, io, json, os, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from fake_console import D, Fake, GUEST, OMNI, XEX
import session                    # pc/ is on the path since fake_console
XPILOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../pc/xpilot.py")


class Client:
    def __init__(self, port, two=False, at=None):
        self.tmp = at or tempfile.mkdtemp(dir=sys.argv[1]); open(self.tmp + "/t.xex", "wb").write(XEX); self.n = 0; tomls = []
        for name in ("game", "other")[:1 + two]:
            tomls.append(f"{self.tmp}/{name}.toml")
            if not at: open(tomls[-1], "w").write(f"folder = '{D}'\nname = \"test.xex\"\nxex = \"t.xex\"\nelf = \"{GUEST}\"\nbackup = [\"config.dat\", \"saves\"]\n")
        self.p = subprocess.Popen([sys.executable, XPILOT, "mcp", *tomls], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                  env=dict(os.environ, XBOX_HOST="127.0.0.1", XBOX_PORT=str(port), XPILOT_PAUSE=".1", TMPDIR=self.tmp))

    def raw(self, line):
        self.p.stdin.write(line + "\n"); self.p.stdin.flush(); return json.loads(self.p.stdout.readline())

    def ask(self, method, **params):
        self.n += 1; r = self.raw(json.dumps(dict(jsonrpc="2.0", id=self.n, method=method, params=params))); assert r["id"] == self.n, r; return r

    def tool(self, _tool, **a):
        r = self.ask("tools/call", name=_tool, arguments=a)["result"]; pictures = [c for c in r["content"] if c["type"] == "image"]
        return not r["isError"], r["content"][0]["text"], [Image.open(io.BytesIO(base64.b64decode(c["data"]))) for c in pictures]

    def end(self):
        self.p.stdin.close(); assert self.p.wait(10) == 0


def t_protocol(port):
    c = Client(port, two=True); r = c.ask("initialize", protocolVersion="2025-03-26", capabilities={}, clientInfo={})["result"]
    assert r["protocolVersion"] == "2025-03-26" and r["serverInfo"]["name"] == "xpilot360-mcp"
    c.p.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')          # never answered
    assert c.ask("ping")["result"] == {} and c.ask("nope")["error"]["code"] == -32601 and c.raw("not json")["error"]["code"] == -32700
    names = {t["name"]: t for t in c.ask("tools/list")["result"]["tools"]}
    assert len(names) == 11 and names["xbox_launch"]["inputSchema"]["properties"]["game"]["enum"] == ["game", "other"], names
    assert "annotations" not in names["xbox_measure"] and names["xbox_verify"]["annotations"]["readOnlyHint"]            # it may press
    for name, a, why in (("xbox_launch", {}, "say which game"), ("xbox_launch", dict(game="/etc"), "say which game"), ("xbox_press", {}, "missing"),
                         ("xbox_press", dict(buttons="dance:5"), "unknown button"), ("xbox_press", dict(buttons="a:5"), "no session"),
                         *(("xbox_press", dict(buttons="a:5", pad=n), why) for n, why in ((0, "from 1 to 2"), (3, "from 1 to 2"), (True, "integer"), ("2", "integer"), (2, "no session"))),
                         ("xbox_screenshot", dict(name=5), "expected"), ("xbox_measure", dict(seconds=9999), "from 1 to"),
                         ("xbox_measure", dict(buttons="dance:5"), "unknown button"), ("xbox_measure", dict(buttons=""), "steps"), ("xbox_measure", dict(pad=2), "only with buttons"),
                         ("xbox_measure", dict(buttons="a:5"), "no session"), ("xbox_status", dict(x=1), "unknown argument"), ("rm", {}, "unknown tool")):
        ok, text, _ = c.tool(name, **a); assert not ok and why in text, (name, text)
    c.end()

def t_play(port):
    k, c = Fake(port), Client(port)
    ok, text, _ = c.tool("xbox_status"); assert ok and "Aurora" in text, text
    ok, text, _ = c.tool("xbox_launch"); assert ok and "sent and read back" in text and "backup, files: 2" in text, text
    assert k.boots == [D + "\\test.xex"] and k.files[D + "\\default.xex"] == b"original"
    ok, text, _ = c.tool("xbox_launch"); assert not ok and "already" not in text and "open" in text, text
    ok, text, im = c.tool("xbox_press", buttons="right:120 none:50"); assert ok and im[0].size == (1280, 720), text
    ok, text, im = c.tool("xbox_press", buttons="a:100", image=False); assert ok and not im, text
    ok, text, im = c.tool("xbox_screenshot", name="a"); assert ok and im and "/a.png" in text, text
    ok, text, im = c.tool("xbox_screenshot", name="a"); assert ok and "/a-2.png" in text, text                   # nothing written over
    ok, text, im = c.tool("xbox_screenshot", name="../a"); assert not ok, text
    ok, text, _ = c.tool("xbox_measure", seconds=2); assert ok and 30 < float(text.split()[1]) < 70 and "frames: usually" in text and "memory: malloc 30.0 MB at the start" in text and "too long (over" in text, text
    c.end(); c2 = Client(port)                                                          # the assistant's session ended: taken up again
    ok, text, _ = c2.tool("xbox_launch"); assert ok and "picked up" in text and len(k.sent) == 1, text
    ok, text, _ = c2.tool("xbox_close"); assert ok and "no crash" in text and "exit: status 0" in text and k.title == OMNI, text
    first, again = (json.load(open(glob.glob(x.tmp + "/results/*/report.json")[0])) for x in (c, c2))
    assert first["program"] == hashlib.sha256(XEX).hexdigest()[:16] and again["resumed"] and "program" not in again, (first, again)   # picked up: unknown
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
    k.files[D + "\\test.log"] = b"one\nTwo\n[fault] no handler\n[fault] at 82000000\ntwo more\n"             # no session: left by another one
    ok, text, _ = c.tool("xbox_log", lines=1); assert ok and "CRASH, lines: 1" in text and "lines shown: 1 of 5" in text and text.endswith("two more"), text
    path = text.split()[1]; assert open(path, "rb").read() == k.files[D + "\\test.log"], path
    ok, text, _ = c.tool("xbox_log", search="TWO"); assert ok and "lines shown: 2 of 2" in text and "\nTwo\ntwo more" in text, text
    ok, text, _ = c.tool("xbox_log", search="no such thing"); assert ok and "lines shown: 0 of 0" in text, text
    assert not k.boots and not k.sent and c.tool("xbox_launch")[0]
    ok, text, _ = c.tool("xbox_log"); assert ok and "started" in text and "-log/" not in text, text                # in the session's own folder
    ok, text, _ = c.tool("xbox_close"); assert ok and "exit: status 0" in text, text
    c.end(); k.end()

def t_log_faults(port):           # the handler's own lines are no crash; a crash is given whole
    k, c = Fake(port), Client(port); log = D + "\\test.log"
    start = ["[fault] handler installed", "[fault] no handler: a crash will leave no trace", "[fault] no RtlSetVectoredExceptionHandler (C0000139): faults stay silent"]
    k.files[log] = "\n".join(start + ["end"]).encode()
    ok, text, _ = c.tool("xbox_log", lines=1); assert ok and "no crash noted" in text and "CRASH" not in text, text
    crash = (["[fault] code C0000005 at 82123450, lr 82123448, reading 0000000C, hardware thread 0"] + [f"[fault] r{r:<2}" + " 00000000" * 8 for r in range(0, 32, 8)]
             + [f"[fault] called from {0x82100000 + 16 * n:08X}" for n in range(16)])
    k.files[log] = "\n".join(start + crash + ["end"]).encode()
    ok, text, _ = c.tool("xbox_log", lines=1); assert ok and "CRASH, lines: 21" in text and "\n".join(crash) in text and start[0] not in text, text
    assert c.tool("xbox_launch")[0]; k.files[log] += ("\n".join(start + crash) + "\n").encode(); k.game.kill(); time.sleep(1)
    ok, text, _ = c.tool("xbox_close"); assert ok and "- CRASH" in text, text
    p, = glob.glob(c.tmp + "/results/*/report.json"); assert json.load(open(p))["crash"] == crash, open(p).read()
    c.end(); k.end()

def t_upload(port):
    k, c = Fake(port), Client(port); c.end(); d = c.tmp + "/data"; os.makedirs(d + "/a/b"); big = bytes(range(256)) * 1000
    def put(name, data): open(f"{d}/{name}", "wb").write(data)
    def up(good, *whys):
        n = len(k.sent); ok, text, _ = c.tool("xbox_upload"); assert ok == good and all(w in text for w in whys), text
        return [p[len(D) + 1:] for p in k.sent[n:]]
    with open(c.tmp + "/game.toml", "a") as f: f.write('data = "data"\n')
    tmp = c.tmp; c = Client(port, at=tmp)
    put("a/b/big.bin", big); put("one.txt", b"one"); put("default.xex", b"no"); k.files[D + "\\Same.txt"] = b"same"; put("Same.txt", b"same"); put("a/empty", b"")
    assert sorted(up(True, "files sent and read back: 3", "already there: 1", "ignored: default.xex")) == ["a\\b\\big.bin", "a\\empty", "one.txt", "test.xex"]
    assert k.files[D + "\\a\\b\\big.bin"] == big and k.dirs == [D + "\\a", D + "\\a\\b"], k.dirs
    assert k.files[D + "\\default.xex"] == b"original" and not k.boots
    assert up(True, "files sent and read back: 0") == []
    put("one.txt", b"two"); assert up(True, "files sent and read back: 1") == ["one.txt"] and k.files[D + "\\one.txt"] == b"two"
    import glob
    def kept(name): return sorted(open(p, "rb").read() for p in glob.glob(f"{tmp}/results/*/replaced/{name}"))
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
    assert c.tool("xbox_status", resume=True)[0]; assert "more" in up(True) and k.files[D + "\\more"] == b"xyzxyz"
    os.rename(tmp + "/t.xex", tmp + "/u.xex"); assert up(False, "ERROR ON THE PC") == []; os.rename(tmp + "/u.xex", tmp + "/t.xex"); assert c.tool("xbox_status")[0]
    env = dict(os.environ, XBOX_HOST="127.0.0.1", XBOX_PORT=str(port), XPILOT_PAUSE=".1", TMPDIR=tmp)
    def line(*a): return subprocess.run([sys.executable, XPILOT, *a, tmp + "/game.toml"], env=env, capture_output=True, text=True)
    r = line("upload"); assert r.returncode == 0 and "files sent and read back: 0" in r.stdout, r
    r = line("log"); assert r.returncode == 1 and "no log" in r.stderr, r
    k.files[D + "\\test.log"] = b"hello\n"; r = line("log"); assert r.returncode == 0 and "hello" in r.stdout, r
    k.title = D + "\\default.xex"; put("more", b"y"); assert up(False, "another program") == []
    c.end(); k.end()

def t_new_game(port):
    k, c = Fake(port), Client(port); up = D.rpartition("\\")[0]
    for f in [f for f in k.files if f.startswith(D)]: del k.files[f]
    ok, text, _ = c.tool("xbox_upload"); assert ok and k.dirs == [up, D] and k.files[D + "\\test.xex"] == XEX and not k.boots, (text, k.dirs)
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
    ok, text, _ = c.tool("xbox_run_scenario", scenario="capture one\npress a:100"); assert ok and "PASSED" in text and k.title == OMNI, text
    ok, text, _ = c.tool("xbox_run_scenario", scenario="verify menu"); assert not ok and "unknown landmark" in text and len(k.boots) == 1, text
    c.end(); k.end()

def t_screens(port):
    k, c = Fake(port), Client(port); c.end(); tmp = c.tmp
    Image.new("RGB", (1280, 720), "black").save(tmp + "/black.png"); Image.new("RGB", (1280, 720), "white").save(tmp + "/white.png")
    with open(tmp + "/game.toml", "a") as f:               # the fake game's first screens are all but black
        for name in ("black", "white"): f.write(f'[landmark.{name}]\nimage = "{name}.png"\nzone = [0, 0, 1280, 720]\n')
    c = Client(port, at=tmp)
    names = {t["name"]: t for t in c.ask("tools/list")["result"]["tools"]}
    assert all("game: black, white" in names[t]["description"] for t in ("xbox_until", "xbox_verify")), names
    until = dict(screen="black", buttons="a:50", most=2)
    for name, a in (("xbox_until", until), ("xbox_verify", dict(screen="black"))):
        ok, text, im = c.tool(name, **a); assert not ok and "no session" in text and not im, text
    assert not k.boots and c.tool("xbox_launch")[0]
    for name, a, why in (("xbox_verify", dict(screen="menu"), "unknown landmark: menu (known: black, white)"), ("xbox_verify", dict(screen="../black"), "unknown landmark"),
                         ("xbox_until", dict(until, screen="menu"), "unknown landmark"), ("xbox_until", dict(until, most=1.5), "integer expected"),
                         ("xbox_until", dict(until, most=True), "integer expected"), ("xbox_until", dict(until, most=100), "from 0 to 99"),
                         ("xbox_until", dict(until, buttons="dance:5"), "unknown button"), ("xbox_until", dict(screen="black", most=1), "missing buttons")):
        ok, text, im = c.tool(name, **a); assert not ok and why in text and not im, (name, a, text)
    ok, text, im = c.tool("xbox_until", **until); assert ok and "reached, presses made: 0" in text and im[0].size == (1280, 720), text
    assert "/seen-black-1.png" in text and "press: controller" not in text, text
    ok, text, im = c.tool("xbox_verify", screen="black"); assert ok and "screen black recognised" in text and im, text
    ok, text, im = c.tool("xbox_verify", screen="white"); assert ok and "this is not the screen white" in text and im, text
    ok, text, im = c.tool("xbox_until", screen="white", buttons="a:50", most=1)
    assert not ok and "never seen, presses made: 1" in text and text.count("press: controller") == 1 and im, text
    k.l.close()
    ok, text, im = c.tool("xbox_until", **until)
    if ok: ok, text, im = c.tool("xbox_until", **until)    # the accept() already waiting took one more
    assert not ok and "SILENCE" in text and not im, text
    ok, text, _ = c.tool("xbox_verify", screen="black"); assert not ok and "no longer answers" in text, text
    c.end(); k.end()

def t_no_landmark(port):
    k, c = Fake(port), Client(port)
    assert "game: none" in str(c.ask("tools/list")) and c.tool("xbox_launch")[0]
    for name, a in (("xbox_verify", {}), ("xbox_until", dict(buttons="a:50", most=1))):
        ok, text, im = c.tool(name, screen="menu", **a); assert not ok and "no [landmark" in text and not im, text
    assert c.tool("xbox_close")[0]; c.end(); k.end()

def t_locked(port):
    k, c = Fake(port), Client(port); import fcntl
    with open(f"{c.tmp}/xpilot360-{os.getuid()}-127_0_0_1.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX); ok, text, _ = c.tool("xbox_status"); assert not ok and "another xpilot" in text, text
    assert c.tool("xbox_status")[0]; c.end(); k.end()

def noted(text):
    """the scenario named by xbox_close: its path, its lines, the orders read back"""
    path = text.split("scenario: ")[1].split("\n")[0]
    body = open(path, encoding="utf-8").read()
    return path, body, session.scenario(body, dict(black=1, white=1))

def marked(port, **kw):
    """a session on a game with two landmarks"""
    k, c = Fake(port, **kw), Client(port); c.end(); tmp = c.tmp
    for name in ("black", "white"): Image.new("RGB", (1280, 720), name).save(f"{tmp}/{name}.png")
    with open(tmp + "/game.toml", "a") as f:
        for name in ("black", "white"): f.write(f'[landmark.{name}]\nimage = "{name}.png"\nzone = [0, 0, 1280, 720]\n')
    c = Client(port, at=tmp); assert c.tool("xbox_launch")[0]
    return k, c, tmp

def t_record(port):
    k, c, tmp = marked(port)
    def on_disk(): p, = glob.glob(tmp + "/results/*/scenario.txt"); return open(p).read()
    assert not glob.glob(tmp + "/results/*/scenario.txt")                                    # nothing noted yet
    assert c.tool("xbox_press", buttons="right:120   none:50")[0] and "press right:120 none:50\n" in on_disk()      # as it goes
    assert not c.tool("xbox_press", buttons="dance:5")[0] and not c.tool("xbox_screenshot", name="../no")[0]
    assert c.tool("xbox_press", buttons="a:100", image=False)[0]
    assert c.tool("xbox_screenshot", name="one", wait=1.2)[0]
    assert c.tool("xbox_until", screen="black", buttons="a:50", most=2)[0]
    assert c.tool("xbox_verify", screen="black")[0] and c.tool("xbox_verify", screen="white")[0]
    assert c.tool("xbox_measure", seconds=1)[0]
    ok, text, _ = c.tool("xbox_close"); assert ok, text
    path, body, steps = noted(text)
    assert [o for o, _ in steps if o != "wait"] == ["press", "capture", "press", "capture", "until", "verify", "measure"], body
    assert "dance" not in body and "../no" not in body and "press_last" not in body and "RESUMED" not in body, body
    assert "# verify white answered no" in body, body
    assert steps[[v for _, v in steps].index("one") - 1][1] >= 1.2, body                        # the wait asked for, at least
    assert json.load(open(os.path.dirname(path) + "/report.json"))["scenario"] == path
    env = dict(os.environ, XBOX_HOST="127.0.0.1", XBOX_PORT=str(port), XPILOT_PAUSE=".1", TMPDIR=tmp)
    r = subprocess.run([sys.executable, XPILOT, "run", tmp + "/game.toml", path], env=env, capture_output=True, text=True)
    assert r.returncode == 0 and "PASSED" in r.stdout, r
    c.end(); k.end()

def t_measure_press(port):       # pressed during the measure, noted, and replayed as it is
    k, c, tmp = marked(port, two=False)
    ok, text, _ = c.tool("xbox_measure", seconds=1, buttons="a:1200"); assert not ok and "longer than the measure" in text and "pad 1000" not in k.printed, text
    ok, text, _ = c.tool("xbox_measure", seconds=4, buttons="none:200   l3:100")
    assert ok and text.startswith("measure: ") and "during the measure: controller reads:" in text and "too long (over" in text and " 0 of" not in text, text
    ok, text, _ = c.tool("xbox_measure", seconds=2, buttons="b:60", pad=2); assert not ok and "did not read controller 2" in text and "measure: " in text, text
    assert c.tool("xbox_press", buttons="x:60", image=False)[0]                             # controller 1 works again
    ok, text, _ = c.tool("xbox_close"); assert ok, text
    path, body, steps = noted(text); assert "\nmeasure 4 none:200 l3:100\n" in body and "b:60" not in body, body
    k.printed = ""; ok, text, _ = c.tool("xbox_run_scenario", scenario=body); assert ok and "PASSED" in text and "pad 0040" in k.printed, text
    c.end(); k.end()

def t_record_second(port):       # the controller's number is kept, and the file replays as it is
    k, c, tmp = marked(port)
    assert c.tool("xbox_press", buttons="a:60", image=False)[0]
    ok, text, _ = c.tool("xbox_press", buttons="start:60", pad=2); assert ok and "controller 1 is no longer simulated" in text, text
    assert not c.tool("xbox_until", screen="white", buttons="b:60", most=1, pad=2)[0]
    assert c.tool("xbox_until", screen="black", buttons="b:60", most=2, pad=2)[0]
    ok, text, _ = c.tool("xbox_close"); assert ok, text
    path, body, steps = noted(text); seen = k.printed; k.printed = ""
    assert "\npress a:60\n" in body and "\npress pad2 start:60\n" in body and "\nuntil black 2 pad2 b:60\n" in body, body
    assert "2: pad 0010" in seen and "2: pad 2000" in seen and "pad 0010 " not in seen and "pad 2000 " not in seen, seen
    ok, text, _ = c.tool("xbox_run_scenario", scenario=body); assert ok and "PASSED" in text, text
    assert "pad 1000 " in k.printed and "2: pad 0010" in k.printed and "2: pad 1000" not in k.printed, k.printed
    c.end(); k.end()

def t_second_unread(port):       # refused and not noted; controller 1 and xbox_close still work
    k, c = Fake(port, two=False), Client(port); assert c.tool("xbox_launch")[0]
    ok, text, _ = c.tool("xbox_press", buttons="start:60", pad=2); assert not ok and "does not read controller 2" in text and "works again" in text, text
    ok, text, _ = c.tool("xbox_press", buttons="a:60", image=False); assert ok, text
    ok, text, _ = c.tool("xbox_close"); body = noted(text)[1]; assert ok and "exit: status 0" in text and k.title == OMNI, text
    assert "press a:60" in body and "pad2" not in body and "pad 1000 " in k.printed, body
    c.end(); k.end()

def t_record_refused(port):      # an until that gives up: its presses are only mentioned
    k, c, tmp = marked(port); assert c.tool("xbox_screenshot", name="a")[0]
    assert not c.tool("xbox_until", screen="white", buttons="b:50", most=1)[0]
    ok, text, _ = c.tool("xbox_close"); body = noted(text)[1]; assert ok, text
    assert "# refused, not replayed: until white (rounds of presses made in the session: 1)" in body and "\nuntil" not in body and "b:50" not in body, body
    c.end(); k.end()

def t_record_resumed(port):
    k, c = Fake(port), Client(port); assert c.tool("xbox_launch")[0]; c.end()
    c = Client(port, at=c.tmp); assert "picked up" in c.tool("xbox_launch")[1]
    ok, text, _ = c.tool("xbox_close"); assert ok and "no scenario" in text, text             # no order, no file
    assert c.tool("xbox_launch")[0]; c.end(); c = Client(port, at=c.tmp); assert "picked up" in c.tool("xbox_launch")[1]
    assert c.tool("xbox_screenshot")[0]
    ok, text, _ = c.tool("xbox_close"); body = noted(text)[1]; assert ok and "RESUMED" in body and "NOT start from the beginning" in body, body
    c.end(); k.end()

def t_record_quit(port):          # the press that quits gets no answer from the fake console: known only later
    k, c = Fake(port), Client(port); assert c.tool("xbox_launch")[0] and c.tool("xbox_screenshot", name="a")[0]
    ok, text, _ = c.tool("xbox_press", buttons="y+back:300"); assert not ok, text
    p, = glob.glob(c.tmp + "/results/*/scenario.txt"); body = open(p).read()
    assert "# press not confirmed" in body and "\npress" not in body, body
    time.sleep(1); assert c.tool("xbox_status", resume=True)[0] and "\npress_last y+back:300\n" in open(p).read(), open(p).read()
    ok, text, _ = c.tool("xbox_close"); assert ok, text
    body = noted(text)[1]; assert "not confirmed" not in body, body
    ok, text, _ = c.tool("xbox_run_scenario", scenario=body); assert ok and "PASSED" in text and "closed_by_scenario" in text, text
    c.end(); k.end()

def t_record_gone(port):          # a press answered, then the game found closed: by itself, or by a crash
    k, c = Fake(port), Client(port); assert c.tool("xbox_launch")[0]
    assert c.tool("xbox_press", buttons="a:100", image=False)[0]; k.game.kill(); time.sleep(1)
    ok, text, _ = c.tool("xbox_screenshot"); assert not ok and "no longer running" in text, text
    ok, text, _ = c.tool("xbox_close"); body = noted(text)[1]; assert ok and "\npress_last a:100\n" in body, body
    assert c.tool("xbox_launch")[0] and c.tool("xbox_screenshot", name="c")[0] and c.tool("xbox_press", buttons="b:100", image=False)[0]; k.crash(); time.sleep(1)
    ok, text, _ = c.tool("xbox_close"); assert ok and "CRASH" in text, text
    body = noted(text)[1]; assert "\npress" not in body and "# the game crashed after this press: press b:100\n" in body, body
    c.end(); k.end()

def t_record_silence(port):
    k, c = Fake(port), Client(port); assert c.tool("xbox_launch")[0] and c.tool("xbox_screenshot", name="a")[0]
    k.l.close()
    ok, text, _ = c.tool("xbox_screenshot", name="b")
    if ok: ok, text, _ = c.tool("xbox_screenshot", name="c")        # the accept() already waiting took one more
    assert not ok and "SILENCE" in text, text
    ok, text, _ = c.tool("xbox_press", buttons="a:50"); assert not ok, text
    c.p.kill(); c.p.wait()                                           # the server stops: the file is there
    p, = glob.glob(c.tmp + "/results/*/scenario.txt"); body = open(p).read()
    assert "capture a\n" in body and "press" not in body and session.scenario(body), body; k.end()

tests = [(k, v) for k, v in list(globals().items()) if k.startswith("t_")]
def run(i):
    try: tests[i][1](27800 + i)
    except BaseException: import traceback; return traceback.format_exc()[-900:]
with ThreadPoolExecutor(3) as ex: res = list(ex.map(run, range(len(tests))))
for (k, _), e in zip(tests, res): print("OK   " if not e else "FAIL ", k, e or "")
sys.exit(any(res))
