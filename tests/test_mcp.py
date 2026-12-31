"""test_mcp.py <folder with guest>: the real server, spoken to over stdio, in front of the fake console."""
import base64, io, json, os, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from fausse_console import D, Fake, GUEST, OMNI, XEX
XPILOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../pc/xpilot.py")


class Client:
    def __init__(self, port, two=False):
        self.tmp = tempfile.mkdtemp(dir=sys.argv[1]); open(self.tmp + "/t.xex", "wb").write(XEX); self.n = 0; tomls = []
        for name in ("jeu", "autre")[:1 + two]:
            tomls.append(f"{self.tmp}/{name}.toml")
            open(tomls[-1], "w").write(f"folder = '{D}'\nname = \"essai.xex\"\nxex = \"t.xex\"\nelf = \"{GUEST}\"\nbackup = [\"config.dat\", \"saves\"]\n")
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
    assert len(names) == 8 and names["xbox_lancer"]["inputSchema"]["properties"]["jeu"]["enum"] == ["autre", "jeu"], names
    for name, a, why in (("xbox_lancer", {}, "jeu a preciser"), ("xbox_lancer", dict(jeu="/etc"), "jeu a preciser"), ("xbox_appuyer", {}, "il manque"),
                         ("xbox_appuyer", dict(touches="danse:5"), "touche inconnue"), ("xbox_appuyer", dict(touches="a:5"), "aucune seance"),
                         ("xbox_capture", dict(nom=5), "attendu"), ("xbox_mesurer", dict(secondes=9999), "de 1 a"), ("xbox_etat", dict(x=1), "argument inconnu"), ("rm", {}, "outil inconnu")):
        ok, text, _ = c.tool(name, **a); assert not ok and why in text, (name, text)
    c.end()

def t_play(port):
    k, c = Fake(port), Client(port)
    ok, text, _ = c.tool("xbox_etat"); assert ok and "Aurora" in text, text
    ok, text, _ = c.tool("xbox_lancer"); assert ok and "envoye et relu" in text and "sauvegarde : 2" in text, text
    assert k.boots == [D + "\\essai.xex"] and k.files[D + "\\default.xex"] == b"original"
    ok, text, _ = c.tool("xbox_lancer"); assert not ok and "deja" not in text and "ouverte" in text, text
    ok, text, im = c.tool("xbox_appuyer", touches="droite:120 rien:50"); assert ok and im[0].size == (1280, 720), text
    ok, text, im = c.tool("xbox_appuyer", touches="a:100", image=False); assert ok and not im, text
    ok, text, im = c.tool("xbox_capture", nom="a"); assert ok and im and "/a.png" in text, text
    ok, text, im = c.tool("xbox_capture", nom="a"); assert ok and "/a-2.png" in text, text                   # nothing written over
    ok, text, im = c.tool("xbox_capture", nom="../a"); assert not ok, text
    ok, text, _ = c.tool("xbox_mesurer", secondes=2); assert ok and 30 < float(text.split()[2]) < 70, text
    c.end(); c2 = Client(port)                                                          # the assistant's session ended: taken up again
    ok, text, _ = c2.tool("xbox_lancer"); assert ok and "repris" in text and len(k.sent) == 1, text
    ok, text, _ = c2.tool("xbox_fermer"); assert ok and "pas de plantage" in text and "exit: status 0" in text and k.title == OMNI, text
    ok, text, _ = c2.tool("xbox_fermer"); assert not ok and "aucune seance" in text, text
    c2.end(); k.end()

def t_crash(port):
    k, c = Fake(port, crash_after=2.5), Client(port); assert c.tool("xbox_lancer")[0]; time.sleep(2.5)
    ok, text, _ = c.tool("xbox_capture"); assert not ok and "ne tourne plus" in text, text
    ok, text, _ = c.tool("xbox_fermer"); assert ok and "PLANTAGE" in text and "[fault] at 82000000" in text, text
    c.end(); k.end()

def t_log(port):
    k, c = Fake(port), Client(port)
    ok, text, _ = c.tool("xbox_log"); assert not ok and "pas de journal" in text, text
    k.files[D + "\\essai.log"] = b"un\nDeux\n[fault] no handler\n[fault] at 82000000\ndeux encore\n"             # no session: left by another one
    ok, text, _ = c.tool("xbox_log", lignes=1); assert ok and "PLANTAGE, 1 " in text and "1 lignes sur 5" in text and text.endswith("deux encore"), text
    path = text.split()[2]; assert open(path, "rb").read() == k.files[D + "\\essai.log"], path
    ok, text, _ = c.tool("xbox_log", chercher="DEUX"); assert ok and "2 lignes sur 2" in text and "\nDeux\ndeux encore" in text, text
    ok, text, _ = c.tool("xbox_log", chercher="rien de tel"); assert ok and "0 lignes sur 0" in text, text
    assert not k.boots and not k.sent and c.tool("xbox_lancer")[0]
    ok, text, _ = c.tool("xbox_log"); assert ok and "started" in text and "-log/" not in text, text                # in the session's own folder
    ok, text, _ = c.tool("xbox_fermer"); assert ok and "exit: status 0" in text, text
    c.end(); k.end()

def t_silence(port):
    k, c = Fake(port), Client(port); assert c.tool("xbox_etat")[0]; k.l.close()
    ok, text, _ = c.tool("xbox_etat")
    if ok: ok, text, _ = c.tool("xbox_etat")        # the accept() already waiting took one more
    assert not ok and "SILENCE" in text, text
    t = time.time(); ok, text, _ = c.tool("xbox_lancer"); assert not ok and "ne repond plus" in text and time.time() - t < .5, text
    ok, text, _ = c.tool("xbox_etat"); assert not ok, text; c.end()

def t_scenario(port):
    k, c = Fake(port), Client(port)
    ok, text, _ = c.tool("xbox_scenario", scenario="capture un\nappuyer a:100"); assert ok and "REUSSI" in text and k.title == OMNI, text
    ok, text, _ = c.tool("xbox_scenario", scenario="verifier menu"); assert not ok and "repere inconnu" in text and len(k.boots) == 1, text
    c.end(); k.end()

def t_locked(port):
    k, c = Fake(port), Client(port); import fcntl
    with open(f"{c.tmp}/xpilot360-{os.getuid()}-127_0_0_1.verrou", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX); ok, text, _ = c.tool("xbox_etat"); assert not ok and "un autre xpilot" in text, text
    assert c.tool("xbox_etat")[0]; c.end(); k.end()

tests = [(k, v) for k, v in list(globals().items()) if k.startswith("t_")]
def run(i):
    try: tests[i][1](27800 + i)
    except BaseException: import traceback; return traceback.format_exc()[-900:]
with ThreadPoolExecutor(3) as ex: res = list(ex.map(run, range(len(tests))))
for (k, _), e in zip(tests, res): print("OK   " if not e else "ECHEC", k, e or "")
sys.exit(any(res))
