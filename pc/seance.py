"""Une seance : sauvegarder, envoyer la version d'essai, la lancer, agir, la fermer, lire son journal.

Tout est garde dans resultats/<date>/ a cote du .toml du jeu. Le meme code sert aux scenarios et au serveur MCP.
"""
import hashlib, json, os, re, time, tomllib
import envoi, image
from console import DASHBOARDS, Game, base
from manette import parse
from xbdm import Refused, symbol

NAME = re.compile(r"[\w-]{1,40}")
NEAR, DARK = 12, 3


def load(path):
    """le .toml d'un jeu ; ses chemins partent de son dossier"""
    path = os.path.abspath(path)
    at = os.path.dirname(path)
    with open(path, "rb") as f:
        try:
            game = tomllib.load(f)
        except tomllib.TOMLDecodeError as e:
            raise Refused(f"{path} : {e}")
    if missing := [k for k in ("folder", "name", "xex", "elf") if not game.get(k)]:
        raise Refused(f"{path} : missing {', '.join(missing)}")
    if not re.fullmatch(r"[\w-]+\.xex", game["name"]) or game["name"].lower() == "default.xex":
        raise Refused("test program name refused (never default.xex)")
    if re.search(r'["\r\n]', game["folder"]):
        raise Refused("game folder refused")
    for k in ("xex", "elf"):
        game[k] = os.path.join(at, os.path.expanduser(game[k]))
    if game.get("data"):
        game["data"] = os.path.join(at, os.path.expanduser(game["data"]))
    for m in game.setdefault("repere", {}).values():
        m["image"] = os.path.join(at, m["image"])
    game.setdefault("backup", [])
    return dict(game, id=os.path.splitext(os.path.basename(path))[0], results=os.path.join(at, "resultats"),
                records=os.path.join(at, "envois.json"))


def until(look, press, most, near=NEAR, dark=DARK, pause=time.sleep):
    """appuie tant que look() (ecart, clarte) est loin ; une image noire s'attend, on n'appuie pas dessus. Rend les appuis"""
    presses = blacks = 0
    while True:
        distance, light = look()
        if distance <= near:
            return presses
        if light < dark and blacks < 6:
            blacks += 1
            pause(1)
            continue
        if presses == most:
            raise Refused(f"expected screen never seen, presses made: {most}")
        press()
        presses += 1
        blacks = 0
        pause(1.5)


def fresh(game, end=""):
    """un dossier de resultats qui n'existe pas encore"""
    path, n = os.path.join(game["results"], time.strftime("%Y%m%d-%H%M%S") + end), 1
    while os.path.exists(path + (f"-{n}" if n > 1 else "")):
        n += 1
    return path + (f"-{n}" if n > 1 else "")


def faults(text):
    return [l for l in text.splitlines() if "[fault]" in l and "no handler" not in l]


def fetch_log(console, game, out):
    """copie le journal du jeu dans out ; rend (chemin, texte), ou rien s'il n'y en a pas"""
    folder, log = game["folder"], os.path.splitext(game["name"])[0] + ".log"
    if log.lower() not in {k.lower() for k in console.listing(folder)}:
        return None
    data, path = console.get(f"{folder}\\{log}"), os.path.join(out, log)
    os.makedirs(out, exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path, data.decode("latin-1")


class Seance:
    def __init__(self, console, game, out=None):
        self.c, self.game, self.g = console, game, None
        self.remote = f"{game['folder']}\\{game['name']}"
        self.out = out or fresh(game)
        self.report = {"ok": False, "game": game.get("id"), "captures": []}
        self.launched = self.closed = False
        self.looks = 0

    def open(self, resume=False):
        """resume : reprendre la version d'essai si elle tourne deja"""
        say, xex = self.c.say, self._program()
        now = self.c.running()
        if resume and now.lower() == self.remote.lower():
            self.g = Game(self.c, self.remote, self.game["elf"])
            self.launched = self.report["resumed"] = True
            say("already running: picked up without sending anything")
            return
        self._free(now)
        self._send_program(xex)
        say("launching")
        self.launched = True
        self.c.launch(self.remote)
        self.g = Game(self.c, self.remote, self.game["elf"])

    def upload(self):
        """le programme d'essai et les donnees, sans rien lancer"""
        xex = self._program()
        files = envoi.local(self.game, self.c.say) if self.game.get("data") else {}
        self._free(self.c.running())
        self.c.make(self.game["folder"])
        data = envoi.Data(self.c, self.game)
        todo, foreign = data.compare(files)
        self._send_program(xex)
        kept = os.path.join(self.out, "remplaces")
        data.send(files, todo, set(foreign), kept)
        if foreign:
            self.report.setdefault("replaced", []).extend(foreign)
            self.c.say(f"files replaced that did not come from this tool: {len(foreign)}, old ones kept in {kept}:", ", ".join(foreign[:20]))
        self.report["sent"] = todo
        if files:
            self.c.say(f"data: files sent and read back: {len(todo)} ({sum(files[t][1] for t in todo) / 1e6:.1f} MB), already there: {len(files) - len(todo)}")
        else:
            self.c.say("no data to send")
        self.report["ok"] = True

    def _program(self):
        with open(self.game["xex"], "rb") as f:
            xex = f.read()
        if xex[:4] != b"XEX2":
            raise Refused(f"{self.game['xex']} : not a .xex")
        symbol(self.game["elf"], "xdev_control")
        os.makedirs(self.out)
        return xex

    def _free(self, now):
        if not now.lower().endswith(DASHBOARDS):
            raise Refused(f"another program is running: {now}. Nothing was done")
        self.c.say("starting from:", base(now))

    def _send_program(self, xex):
        say, folder, name = self.c.say, self.game["folder"], self.game["name"]
        self.c.make(folder)
        there = {k.lower() for k in self.c.listing(folder)}
        known, digest = self._known(), hashlib.sha256(xex).hexdigest()[:16]
        was = self.c.get(self.remote) if name.lower() in there else None
        old = was and hashlib.sha256(was).hexdigest()[:16]
        if was and old not in known and old != digest:
            kept = os.path.join(self.out, "remplaces", name)
            os.makedirs(os.path.dirname(kept), exist_ok=True)
            with open(kept, "xb") as f:
                f.write(was)
            self.report["replaced"] = [name]
            say(f"{name} did not come from this tool: old one kept in {kept}")
        say("backup, files:", self._backup(folder, self.game["backup"], os.path.join(self.out, "avant")))
        if old != digest:
            with open(self.game["records"], "w") as f:      # avant l'envoi : un envoi coupe reste reconnu ici
                json.dump(sorted({*known, digest}), f)
            self.c.put(self.remote, xex)
            say("sent and read back:", name)
        else:
            say("already on the console:", name)

    def _known(self):
        if not os.path.exists(self.game["records"]):
            return []
        with open(self.game["records"]) as f:
            return json.load(f)

    def _backup(self, folder, names, to, depth=0):
        n, there = 0, {k.lower(): (k, v) for k, v in self.c.listing(folder).items()}
        for name, is_dir in there.values() if names is None else [there[k.lower()] for k in names if k.lower() in there]:
            if re.search(r"[/\\]", name) or name in ("", ".", ".."):
                raise Refused("strange file name")
            os.makedirs(to, exist_ok=True)
            time.sleep(self.c.pause / 10)
            if is_dir:
                if depth < 4:
                    n += self._backup(f"{folder}\\{name}", None, os.path.join(to, name), depth + 1)
            else:
                with open(os.path.join(to, name), "xb") as f:
                    f.write(self.c.get(f"{folder}\\{name}"))
                n += 1
        return n

    def game_on(self):
        if not self.g:
            raise Refused("no game launched")
        return self.g

    def press(self, steps):
        n = self.game_on().press(steps)["pressed"]
        self.c.say("press: controller reads:", n)

    def press_last(self, steps):
        done = self.report["closed_by_scenario"] = self.game_on().press_last(steps)
        self.c.say("press:", "the game closed" if done else "the game is still running")
        if not done:
            raise Refused("the game should have closed, it is still running")

    def picture(self, name):
        """(image, chemin du PNG) ; ne remplace jamais une image deja prise"""
        if not NAME.fullmatch(name):
            raise Refused("picture name: letters, digits, - and _")
        im, path, n = image.untile(self.game_on().capture()), os.path.join(self.out, name + ".png"), 1
        while os.path.exists(path):
            n += 1
            path = os.path.join(self.out, f"{name}-{n}.png")
        im.save(path)
        return im, path

    def capture(self, name):
        im, path = self.picture(name)
        self.report["captures"].append(path)
        self.c.say("capture:", path)
        return im, path

    def look(self, screen):
        mark = self.game["repere"].get(screen) or self._no_mark(screen)
        self.looks += 1
        im, _ = self.picture(f"vu-{screen}-{self.looks}")
        return image.distance(im, mark["image"], tuple(mark["zone"]))

    @staticmethod
    def _no_mark(screen):
        raise Refused(f"unknown landmark: {screen}")

    def until(self, screen, most, steps):
        n = until(lambda: self.look(screen), lambda: self.press(steps), most)
        self.c.say("screen", screen, "reached, presses made:", n)

    def verify(self, screen):
        d = self.look(screen)[0]
        if d > NEAR:
            raise Refused(f"this is not the screen {screen} (difference {d:.0f})")
        self.c.say("screen", screen, "recognised")

    def measure(self, seconds):
        r = round(self.game_on().rate(seconds), 2)
        self.report.setdefault("measures", []).append(r)
        self.c.say(f"measure: {r} frames per second over {seconds:g} s" + (": game frozen, or loading" if not r else ""))
        return r

    def close(self):
        """ferme le jeu s'il tourne encore, attend le tableau de bord, prend le journal"""
        if self.launched and not self.closed:
            if self.c.is_running(self.remote):
                try:
                    self.report["clean_exit"] = Game(self.c, self.remote, self.game["elf"]).leave()
                except Refused as e:
                    if self.c.is_running(self.remote):
                        raise
                    self.c.say(str(e))
            self.report["returned_to"] = self.c.wait_left(self.remote)
            self.closed, self.g = True, None
            self.c.say("the console is back on", base(self.report["returned_to"]))
            self._log()

    def _log(self):
        if not (got := fetch_log(self.c, self.game, self.out)):
            return
        path, text = got
        bad = faults(text)
        self.report["crash"], self.report["log"] = bad[:20], path
        self.c.say("log:", os.path.basename(path), "- CRASH" if bad else "- no crash noted")

    def save(self):
        if os.path.isdir(self.out):
            with open(os.path.join(self.out, "rapport.json"), "w") as f:
                json.dump(self.report, f, indent=1, ensure_ascii=False)


# --- scenarios : un ordre par ligne, # pour les remarques
ORDERS = """attendre 20 | appuyer droite:120 rien:300 a:120 | capture menu | mesurer 10
jusqua menu 6 a:120   press until the screen [repere.menu] of the .toml, 6 times at most
verifier menu         fail if this is not that screen
appuyer_fin a:120     this press must close the game"""


def scenario(text, marks=None):
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        order, _, rest = line.split("#")[0].strip().partition(" ")
        rest, screen = rest.strip(), None
        if not order:
            continue
        number = float(rest) if re.fullmatch(r"\d+(\.\d+)?", rest, re.A) else None
        if order == "attendre" and number is not None and number <= 600:
            out.append((order, number))
        elif order == "mesurer" and number is not None and 1 <= number <= 600:
            out.append((order, number))
        elif order in ("appuyer", "appuyer_fin"):
            out.append((order, parse(rest)))
        elif order == "jusqua" and (m := re.fullmatch(r"([\w-]{1,40}) (\d{1,2}) (.+)", rest)):
            screen = m[1]
            out.append((order, (m[1], int(m[2]), parse(m[3]))))
        elif order in ("capture", "verifier") and NAME.fullmatch(rest):
            screen = rest if order == "verifier" else None
            out.append((order, rest))
        else:
            raise Refused(f"scenario, line {n}: {line.strip()}")
        if marks is not None and screen and screen not in marks:
            raise Refused(f"scenario, line {n}: unknown landmark, {screen}")
    if not out:
        raise Refused("empty scenario")
    return out


def run(console, game, steps, out=None):
    """un scenario entier ; rend le rapport, ne leve rien pour ce que la console refuse"""
    s = Seance(console, game, out)
    r = s.report
    try:
        s.open()
        try:
            for order, value in steps:
                if order == "attendre":
                    console.say("wait", value)
                    console.drop()
                    time.sleep(value)
                elif order == "jusqua":
                    s.until(*value)
                else:
                    dict(appuyer=s.press, appuyer_fin=s.press_last, capture=s.capture, verifier=s.verify, mesurer=s.measure)[order](value)
            r["ok"] = True
        except Refused as e:
            r["error"] = str(e)
        s.close()
        r["ok"] = r["ok"] and not r.get("crash")
    except (OSError, Refused) as e:
        r["ok"], r["stopped"] = False, str(e) or repr(e)
        if isinstance(e, OSError):
            console.cut()
    finally:
        try:
            console.drop()
        except OSError:
            pass
        s.save()
    return r
