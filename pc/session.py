"""A session: back up, send the test build, launch it, act, close it, read its log.

Everything is kept in results/<date>/ next to the game's .toml. The same code serves the scenarios and the MCP server.
"""
import hashlib, json, os, re, time, tomllib
import frames, image, memory, upload
from console import DASHBOARDS, Game, base
from pad import length, parse, which
from xbdm import Refused, symbol

NAME = re.compile(r"[\w-]{1,40}")
NEAR, DARK = 12, 3
# what a port says of its fault handler when it starts: not a crash
HANDLER = re.compile(r"\[fault\] (no handler|no RtlSetVectoredExceptionHandler|handler installed)")


def load(path):
    """a game's .toml; its paths start from its folder"""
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
    for m in game.setdefault("landmark", {}).values():
        m["image"] = os.path.join(at, m["image"])
    game.setdefault("backup", [])
    return dict(game, id=os.path.splitext(os.path.basename(path))[0], results=os.path.join(at, "results"),
                records=os.path.join(at, "uploads.json"))


def until(look, press, most, near=NEAR, dark=DARK, pause=time.sleep):
    """presses while look() (difference, brightness) is far off; a black picture is waited out, not pressed on. Returns the presses"""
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
    """a results folder that does not exist yet"""
    path, n = os.path.join(game["results"], time.strftime("%Y%m%d-%H%M%S") + end), 1
    while os.path.exists(path + (f"-{n}" if n > 1 else "")):
        n += 1
    return path + (f"-{n}" if n > 1 else "")


def faults(text):
    return [l for l in text.splitlines() if "[fault]" in l and not HANDLER.search(l)]


def fetch_log(console, game, out):
    """copies the game's log into out; returns (path, text), or nothing if there is none"""
    folder, log = game["folder"], os.path.splitext(game["name"])[0] + ".log"
    if log.lower() not in {k.lower() for k in console.listing(folder)}:
        return None
    data, path = console.get(f"{folder}\\{log}"), os.path.join(out, log)
    os.makedirs(out, exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path, data.decode("latin-1")


class Session:
    def __init__(self, console, game, out=None):
        self.c, self.game, self.g = console, game, None
        self.remote = f"{game['folder']}\\{game['name']}"
        self.out = out or fresh(game)
        self.report = {"ok": False, "game": game.get("id"), "captures": []}
        self.launched = self.closed = False
        self.looks, self.seen = 0, None

    def open(self, resume=False):
        """resume: pick up the test build if it is already running"""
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
        """the test program and the data, launching nothing"""
        xex = self._program()
        files = upload.local(self.game, self.c.say) if self.game.get("data") else {}
        self._free(self.c.running())
        self.c.make(self.game["folder"])
        data = upload.Data(self.c, self.game)
        todo, foreign = data.compare(files)
        self._send_program(xex)
        kept = os.path.join(self.out, "replaced")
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
            kept = os.path.join(self.out, "replaced", name)
            os.makedirs(os.path.dirname(kept), exist_ok=True)
            with open(kept, "xb") as f:
                f.write(was)
            self.report["replaced"] = [name]
            say(f"{name} did not come from this tool: old one kept in {kept}")
        say("backup, files:", self._backup(folder, self.game["backup"], os.path.join(self.out, "backup")))
        if old != digest:
            with open(self.game["records"], "w") as f:      # before the upload: a cut upload is still recognised here
                json.dump(sorted({*known, digest}), f)
            self.c.put(self.remote, xex)
            say("sent and read back:", name)
        else:
            say("already on the console:", name)
        self.report["program"] = digest             # the same digest as in uploads.json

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

    def press(self, steps, pad=1):
        n = self.game_on().press(steps, pad)["pressed"]
        self.c.say("press: controller reads:", n)

    def press_last(self, steps, pad=1):
        done = self.report["closed_by_scenario"] = self.game_on().press_last(steps, pad)
        self.c.say("press:", "the game closed" if done else "the game is still running")
        if not done:
            raise Refused("the game should have closed, it is still running")

    def picture(self, name):
        """(picture, path of the PNG); never replaces a picture already taken"""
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
        self.note(path)
        return im, path

    def note(self, path):
        self.report["captures"].append(path)
        self.c.say("capture:", path)

    def mark(self, screen):
        marks = self.game["landmark"]
        if not marks:
            raise Refused("no [landmark.…] in the game's .toml")
        if screen not in marks:
            raise Refused(f"unknown landmark: {screen} (known: {', '.join(sorted(marks))})")
        return marks[screen]

    def look(self, screen):
        """takes a picture, kept in self.seen, and compares it with the landmark"""
        mark = self.mark(screen)
        self.looks += 1
        self.seen = self.picture(f"seen-{screen}-{self.looks}")
        return image.distance(self.seen[0], mark["image"], tuple(mark["zone"]))

    def mismatch(self, screen):
        """why this is not the screen; nothing if it is"""
        d = self.look(screen)[0]
        return f"this is not the screen {screen} (difference {d:.0f})" if d > NEAR else None

    def until(self, screen, most, steps, pad=1):
        self.rounds = 0                     # presses made, known even if the screen never comes

        def press():
            self.press(steps, pad)
            self.rounds += 1
        n = until(lambda: self.look(screen), press, most)
        self.c.say("screen", screen, "reached, presses made:", n)

    def verify(self, screen):
        if why := self.mismatch(screen):
            raise Refused(why)
        self.c.say("screen", screen, "recognised")

    def measure(self, seconds, steps=(), pad=1):
        """the presses, if any, are played during the measure, from its start"""
        fits(steps, seconds)
        r, each, mem = self.game_on().rate(seconds, steps, pad)
        r = round(r, 2)
        self.report.setdefault("measures", []).append(r)
        self.report.setdefault("measure_seconds", []).append(seconds)       # one for each of the measures
        self.report.setdefault("measure_frames", []).append(each)          # None: a test build from before 4.5.0
        self.report.setdefault("measure_memory", []).append(mem)           # None: from before 4.7.0
        self.c.say(f"measure: {r} frames per second over {seconds:g} s" + (": game frozen, or loading" if not r else ""))
        for l in (frames.lines(each) if each else []) + (memory.lines(mem) if mem else []):
            self.c.say(l)
        if steps:                           # last: what was measured is kept even if the game read nothing
            n, over = self.g.pressed(pad)
            self.c.say("press, during the measure: controller reads:", n, *[] if over else ["- not over at the end: game frozen, or loading"])
        return r

    def close(self):
        """closes the game if it is still running, waits for the dashboard, takes the log"""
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
        self.report["crash"], self.report["log"] = bad, path
        self.c.say("log:", os.path.basename(path), "- CRASH" if bad else "- no crash noted")

    def played(self, text):
        """keeps the scenario that was run, comments included, next to the report"""
        if os.path.isdir(self.out):
            path = os.path.join(self.out, "scenario.txt")
            try:
                with open(path, "w", encoding="utf-8", errors="replace") as f:
                    f.write(text)
                self.report["scenario"] = path
            except OSError as e:            # the report must still be written
                self.c.say(f"scenario not written: {e}")

    def save(self):
        if os.path.isdir(self.out):
            with open(os.path.join(self.out, "report.json"), "w") as f:
                json.dump(self.report, f, indent=1, ensure_ascii=False)


# --- scenarios: one order per line, # for comments
ORDERS = """wait 20 | press right:120 none:300 a:120 | capture menu | measure 10
measure 20 a:120      press once the measure has begun, for example to measure a loading
until menu 6 a:120    press until the screen [landmark.menu] of the .toml, 6 times at most
verify menu           fail if this is not that screen
press_last a:120      this press must close the game
press pad2 start:120  pad2 before the presses: controller 2, for press, until, measure and press_last"""


def presses(text):
    """the presses of an order -> (steps, controller)"""
    buttons, pad = which(text)
    return parse(buttons), pad


def fits(steps, seconds):
    if length(steps) > round(seconds, 1):           # rounded as in a recorded scenario
        raise Refused(f"the presses last {length(steps):g} s, longer than the measure")


def scenario(text, marks=None):
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        order, _, rest = line.split("#")[0].strip().partition(" ")
        rest, screen = rest.strip(), None
        if not order:
            continue
        number = float(rest) if re.fullmatch(r"\d+(\.\d+)?", rest, re.A) else None
        if order == "wait" and number is not None and number <= 600:
            out.append((order, number))
        elif order == "measure" and (m := re.fullmatch(r"(\d+(?:\.\d+)?)(?: +(.+))?", rest, re.A)) and 1 <= float(m[1]) <= 600:
            steps, pad = presses(m[2]) if m[2] else ((), 1)
            fits(steps, float(m[1]))
            out.append((order, (float(m[1]), steps, pad)))
        elif order in ("press", "press_last"):
            out.append((order, presses(rest)))
        elif order == "until" and (m := re.fullmatch(r"([\w-]{1,40}) (\d{1,2}) (.+)", rest)):
            screen = m[1]
            out.append((order, (m[1], int(m[2]), *presses(m[3]))))
        elif order in ("capture", "verify") and NAME.fullmatch(rest):
            screen = rest if order == "verify" else None
            out.append((order, rest))
        else:
            raise Refused(f"scenario, line {n}: {line.strip()}")
        if marks is not None and screen and screen not in marks:
            raise Refused(f"scenario, line {n}: unknown landmark, {screen}")
    if not out:
        raise Refused("empty scenario")
    return out


def run(console, game, text, out=None):
    """a whole scenario; returns the report, raises nothing for what the console refuses. A bad scenario is refused before any contact"""
    steps = scenario(text, game["landmark"])
    s = Session(console, game, out)
    r = s.report
    try:
        s.open()
        try:
            for order, value in steps:
                if order == "wait":
                    console.say("wait", value)
                    console.drop()
                    time.sleep(value)
                elif order in ("press", "press_last", "until", "measure"):
                    getattr(s, order)(*value)
                else:
                    dict(capture=s.capture, verify=s.verify)[order](value)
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
        s.played(text)
        s.save()
    return r
