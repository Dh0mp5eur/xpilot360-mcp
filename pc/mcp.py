"""MCP server (stdio): the assistant sees and drives a test game on the real console.

Only the games given at startup exist for it. A silent console blocks everything until xbox_status(resume).
"""
import base64, json, os, sys, time
import image, session
import pad as controller
from record import Record
from xbdm import Lost, Refused

VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18")
KEYS = controller.__doc__.split("\n\n")[1].replace("\n", " ")
INSTRUCTIONS = """Drives a test build of a game on the user's real Xbox 360.
Usual order: xbox_status, xbox_launch, then xbox_press and xbox_screenshot, and finally xbox_close (always).
To reach or check a screen named in the game's .toml, use xbox_until and xbox_verify.
Tell the user before xbox_upload, xbox_launch or xbox_run_scenario: they may be using the console.
A picture shows what the game computed, not the HDMI output or the sound: the user judges those two.
A capture stops the game for about 0.2 s: take none during xbox_measure.
What succeeds during a session is written as a scenario; xbox_close gives its path.
If the console goes silent: do not insist, ask the user to look at the screen."""


def _obj(required=(), **p):
    return dict(type="object", properties=p, required=list(required), additionalProperties=False)


def _num(low, high, text):
    return dict(type="number", minimum=low, maximum=high, description=text)


def tools(games):
    marks = "; ".join(f"{g}: {', '.join(sorted(games[g]['landmark'])) or 'none'}" for g in sorted(games))
    screen = dict(type="string", description="a landmark of the session's game. " + marks)
    game = dict(type="string", enum=sorted(games), description="the game (not needed if there is only one)")
    wait = _num(0, 60, "seconds to wait before the picture")
    pad = dict(type="integer", minimum=1, maximum=controller.PADS, description="the controller that presses, 1 by default. Only one is simulated at a time: "
               "pressing on one unplugs the other for the game, unless a real one is on")
    text = lambda d: dict(type="string", description=d)
    return [
        dict(name="xbox_status", description="Says which program is running on the console, and where the session stands.",
             inputSchema=_obj(resume=dict(type="boolean", description="after the console went silent, and only once the user has looked at the screen")),
             annotations=dict(readOnlyHint=True)),
        dict(name="xbox_launch", description="Backs up the game's settings on the PC, sends the test build if it has changed, launches it. "
             "Refuses if another game is running; picks up the test build if it is already running.", inputSchema=_obj(game=game)),
        dict(name="xbox_upload", description="Sends the test build and the game's data (the `data` folder of its .toml), without launching. Sends only what has changed; "
             "creates the game's folder if it is missing; keeps on the PC any replaced file that did not come from this tool. May take long. Refuses if a game is running. A cut upload resumes by calling the tool again.", inputSchema=_obj(game=game)),
        dict(name="xbox_press", description="Plays controller presses, then returns the game's picture. " + KEYS,
             inputSchema=_obj(["buttons"], buttons=text("for example right:120 none:300 a:120"), pad=pad, wait=wait,
                              image=dict(type="boolean", description="return the picture afterwards (yes by default)"))),
        dict(name="xbox_screenshot", description="Returns the game's current picture; the exact PNG is kept on the PC.",
             inputSchema=_obj(name=text("file name: letters, digits, - and _"), wait=wait), annotations=dict(readOnlyHint=True)),
        dict(name="xbox_until", description="Presses until the game shows a known screen, then returns the picture. Looks before the first press; "
             "a black screen is given a few seconds before pressing again. Only the [landmark.…] screens of the game's .toml: " + marks,
             inputSchema=_obj(["screen", "buttons", "most"], screen=screen, buttons=text("one round of presses, for example a:120"), pad=pad,
                              most=dict(type="integer", minimum=0, maximum=99, description="rounds of presses at most"))),
        dict(name="xbox_verify", description="Says whether the game is showing a known screen, then returns the picture. "
             "Only the [landmark.…] screens of the game's .toml: " + marks,
             inputSchema=_obj(["screen"], screen=screen), annotations=dict(readOnlyHint=True)),
        dict(name="xbox_measure", description="Counts the game's frames per second, and finds the stutters: the longest frame, the frames "
             "that took too long and when. It is the pace of the game, not what the TV shows. Also gives the memory at the start, at the end and at its "
             "highest, and says if it rises steadily: a sign, not a proof, of a leak (30 s or more to tell). With `buttons`, presses once the measure has begun: "
             "the way to measure a loading, as xbox_press only returns when it is over.",
             inputSchema=_obj(seconds=_num(1, 120, "duration, 10 by default"), pad=pad,
                              buttons=text("presses to play from the start of the measure, for example a:120; none by default. They must not last longer than it"))),
        dict(name="xbox_close", description="Closes the game cleanly, waits for the dashboard, returns the end of the log and the crashes noted, "
             "and the path of the scenario written from the session.",
             inputSchema=_obj()),
        dict(name="xbox_log", description="Copies the game's log to the PC, even without a session; returns the crashes noted and the end of the log, "
             "or the last lines that contain a text. While the game is running, the console may refuse it or give only the start.",
             inputSchema=_obj(search=text("keep only the lines that contain this text (case ignored)"),
                              lines=_num(1, 400, "lines returned, 40 by default"), game=game), annotations=dict(readOnlyHint=True)),
        dict(name="xbox_run_scenario", description="A whole, repeatable test run: launches, plays the scenario, closes, returns the report. One order per line:\n" + session.ORDERS,
             inputSchema=_obj(["scenario"], scenario=text("the orders"), game=game)),
    ]


class Server:
    def __init__(self, console, games):
        self.c, self.games, self.s, self.silent, self.said = console, games, None, None, []
        self.rec = None                     # the scenario written from the session
        console.say = lambda *a: self.said.append(" ".join(map(str, a)))
        self.tools = {t["name"]: t for t in tools(games)}

    # --- tools: return pieces of content (text or picture)
    def pick(self, game):
        if game is None and len(self.games) == 1:
            return next(iter(self.games.values()))
        if game not in self.games:
            raise Refused("say which game: " + ", ".join(sorted(self.games)))
        return self.games[game]

    def live(self):
        if not self.s:
            raise Refused("no session: xbox_launch first")
        return self.s

    def shown(self, name, wait):
        s = self.live()
        if wait:
            self.c.drop()
            time.sleep(wait)
        start = time.monotonic()
        im, _ = s.capture(name)
        self.rec.order(f"capture {name}", start, wait)
        return self.picture(im)

    @staticmethod
    def picture(im):
        return [dict(type="image", mimeType="image/jpeg", data=base64.b64encode(image.jpeg(im)).decode())]

    def judged(self, s):
        """the very picture the last comparison was made on: no second capture"""
        im, path = s.seen
        s.note(path)
        return self.picture(im)

    def xbox_status(self, resume=False):
        if self.silent and not resume:
            raise Refused(self.silent)
        self.silent = None
        self.c.say("running:", self.c.running())
        if self.s and not self.c.is_running(self.s.remote):
            self.c.say("the session's game is no longer running: xbox_close will fetch its log")
            self.rec.gone()
        self.c.say("session:", self.s.game["id"] if self.s else "none", "- known games:", ", ".join(sorted(self.games)))
        return []

    def xbox_launch(self, game=None):
        if self.s:
            raise Refused(f"a session is open ({self.s.game['id']}): xbox_close first")
        s = session.Session(self.c, self.pick(game))
        try:
            s.open(resume=True)
        except (OSError, Refused) as e:
            s.report["stopped"] = str(e) or repr(e)
            raise
        finally:
            if s.launched:                  # even if it failed: xbox_close must be able to close it and read its log
                self.s = s
                self.rec = Record(os.path.join(s.out, "scenario.txt"), s.game["id"], s.report.get("resumed"), self.c.say)
            s.save()
        return []

    def xbox_upload(self, game=None):
        if self.s:
            raise Refused(f"a session is open ({self.s.game['id']}): xbox_close first")
        s = session.Session(self.c, self.pick(game))
        try:
            s.upload()
        except (OSError, Refused) as e:
            s.report["stopped"] = str(e) or repr(e)
            raise
        finally:
            s.save()
        return []

    def xbox_press(self, buttons, pad=1, wait=0.5, image=True):
        steps = controller.parse(buttons)
        s, start, text = self.live(), time.monotonic(), controller.written(buttons, pad)
        try:
            s.press(steps, pad)
        except (OSError, Refused):
            if s.g and s.g.played:
                self.rec.doubt(text, start)
            raise
        self.rec.press(text, start)
        return self.shown("view", wait) if image else []

    def xbox_screenshot(self, name="view", wait=0):
        return self.shown(name, wait)

    def xbox_until(self, screen, buttons, most, pad=1):
        steps, s = controller.parse(buttons), self.live()
        s.mark(screen)
        s.seen, s.rounds = None, 0
        start = time.monotonic()
        try:
            s.until(screen, most, steps, pad)
            self.rec.order(f"until {screen} {most} {controller.written(buttons, pad)}", start)
        except (OSError, Refused) as e:
            if s.rounds:
                self.rec.comment(f"refused, not replayed: until {screen} (rounds of presses made in the session: {s.rounds})")
            if isinstance(e, OSError):
                raise
            if s.seen:                      # shows where the game ended up
                e.content = self.judged(s)
            raise
        return self.judged(s)

    def xbox_verify(self, screen):
        s, start = self.live(), time.monotonic()
        why = s.mismatch(screen)            # "no" is an answer, not an error
        if why:                             # but replayed, it would fail
            self.rec.comment(f"verify {screen} answered no, not replayed")
        else:
            self.rec.order(f"verify {screen}", start)
        self.c.say(why or f"screen {screen} recognised")
        return self.judged(s)

    def xbox_measure(self, seconds=10, buttons=None, pad=None):
        if buttons is None and pad is not None:
            raise Refused("pad: only with buttons")
        steps, pad = () if buttons is None else controller.parse(buttons), pad or 1
        s, start, text = self.live(), time.monotonic(), controller.written(buttons, pad) if steps else ""
        try:
            s.measure(seconds, steps, pad)
        except (OSError, Refused):
            if steps and s.g and s.g.played:
                self.rec.doubt(text, start)
            raise
        self.rec.order(f"measure {max(1, round(seconds, 1)):g} {text}".rstrip(), start)
        return []

    def xbox_close(self):
        s = self.live()
        if not s.closed:
            if self.c.is_running(s.remote):
                self.rec.alive()
            else:
                self.rec.gone()
        s.close()
        if s.report.get("crash"):
            self.rec.crashed()
        if self.rec.orders:
            s.report["scenario"] = self.rec.path
            self.c.say("scenario:", self.rec.path)
        else:
            self.c.say("no scenario: no order succeeded")
        s.report["ok"] = not s.report.get("crash")
        s.save()
        self.s = self.rec = None
        for l in s.report.get("crash", []):
            self.c.say(l)
        if path := s.report.get("log"):
            with open(path, encoding="latin-1") as f:
                tail = f.read().splitlines()[-40:]
            self.c.say(f"end of the log ({path}):\n" + "\n".join(tail))
        return []

    def xbox_log(self, search="", lines=40, game=None):
        mine = self.s and game in (None, self.s.game["id"])
        game = self.s.game if mine else self.pick(game)
        got = session.fetch_log(self.c, game, self.s.out if mine else session.fresh(game, "-log"))
        if not got:
            raise Refused("no log on the console")
        path, text = got
        kept, bad = [l for l in text.splitlines() if search.lower() in l.lower()], session.faults(text)
        self.c.say(f"log: {path}", f"- CRASH, lines: {len(bad)}" if bad else "- no crash noted")
        for l in bad:
            self.c.say(l)
        shown = kept[-int(lines):]
        self.c.say(f"lines shown: {len(shown)} of {len(kept)}" + (f" containing \"{search}\"" if search else "") + ":\n" + "\n".join(shown))
        return []

    def xbox_run_scenario(self, scenario, game=None):
        if self.s:
            raise Refused("a session is open: xbox_close first")
        game = self.pick(game)
        r = session.run(self.c, game, scenario)
        self.c.say("PASSED (no error: look at the pictures anyway)" if r["ok"] else "FAILED")
        self.c.say(json.dumps(r, ensure_ascii=False))
        return []

    def call(self, name, arguments):
        self.said.clear()
        tool, content, failed = self.tools.get(name), [], False
        try:
            if not tool:
                raise Refused("unknown tool")
            self.valid(tool["inputSchema"], arguments)
            if self.silent and name != "xbox_status":
                raise Refused(self.silent)
            content = getattr(self, name)(**arguments)
        except Refused as e:
            failed, content = True, getattr(e, "content", [])
            if isinstance(e, Lost) and self.rec:
                self.rec.gone()
            self.said.append(f"REFUSED: {e}")
        except (FileNotFoundError, FileExistsError, PermissionError, IsADirectoryError, NotADirectoryError) as e:
            failed = True                   # a file on the PC: the console has nothing to do with it
            self.said.append(f"ERROR ON THE PC: {e}")
        except OSError as e:
            failed = True
            self.c.cut()
            self.silent = ("the console no longer answers: nothing else is attempted. Ask the user to look at the screen, "
                           "then xbox_status with resume=true")
            self.said.append(f"SILENCE ({e!r}): {self.silent}")
        finally:
            if not self.silent:
                try:
                    self.c.drop()           # nothing stays open between two requests
                except OSError:
                    self.c.cut()
        text = "\n".join(self.said) or "done"
        return dict(content=[dict(type="text", text=text), *content], isError=failed)

    @staticmethod
    def valid(schema, arguments):
        kinds = dict(string=str, boolean=bool, number=(int, float), integer=int)
        if not isinstance(arguments, dict):
            raise Refused("unexpected arguments")
        if missing := [k for k in schema["required"] if k not in arguments]:
            raise Refused("missing " + ", ".join(missing))
        for k, v in arguments.items():
            p = schema["properties"].get(k)
            if not p:
                raise Refused(f"unknown argument: {k}")
            if not isinstance(v, kinds[p["type"]]) or (p["type"] != "boolean" and isinstance(v, bool)):
                raise Refused(f"{k}: {p['type']} expected")
            if "minimum" in p and not p["minimum"] <= v <= p["maximum"]:
                raise Refused(f"{k}: from {p['minimum']} to {p['maximum']}")

    # --- protocol: one JSON request per line
    def answer(self, q):
        method, p = q.get("method"), q.get("params") or {}
        if method == "initialize":
            asked = p.get("protocolVersion")
            return dict(protocolVersion=asked if asked in VERSIONS else VERSIONS[-1], capabilities=dict(tools={}),
                        serverInfo=dict(name="xpilot360-mcp", version="4.7.0"), instructions=INSTRUCTIONS)
        if method == "ping":
            return {}
        if method == "tools/list":
            return dict(tools=list(self.tools.values()))
        if method == "tools/call":
            return self.call(p.get("name"), p.get("arguments") or {})
        raise LookupError(method)

    def serve(self, lines, out):
        for line in lines:
            if not line.strip():
                continue
            number, reply = None, None
            try:
                q = json.loads(line)
                if not isinstance(q, dict):
                    raise ValueError("an object expected")
                if "id" not in q:
                    continue
                number = q["id"]
                reply = dict(result=self.answer(q))
            except ValueError as e:
                reply = dict(error=dict(code=-32700 if number is None else -32603, message=str(e)))
            except LookupError as e:
                reply = dict(error=dict(code=-32601, message=f"unknown method: {e}"))
            except Exception as e:                                      # an error in the tool must not stop the server
                print(repr(e), file=sys.stderr)
                reply = dict(error=dict(code=-32603, message=repr(e)))
            out.write(json.dumps(dict(jsonrpc="2.0", id=number, **reply)) + "\n")
            out.flush()
