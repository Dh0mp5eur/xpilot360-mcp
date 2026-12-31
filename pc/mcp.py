"""Serveur MCP (stdio) : l'assistant voit et pilote un jeu d'essai sur la vraie console.

Seuls les jeux donnes au demarrage existent pour lui. Un silence de la console bloque tout jusqu'a xbox_status(reprendre).
"""
import base64, json, sys, time
import image, manette, seance
from xbdm import Refused

VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18")
KEYS = manette.__doc__.split("\n\n")[1].replace("\n", " ")
INSTRUCTIONS = """Drives a test build of a game on the user's real Xbox 360.
Usual order: xbox_status, xbox_launch, then xbox_press and xbox_screenshot, and finally xbox_close (always).
Tell the user before xbox_upload, xbox_launch or xbox_run_scenario: they may be using the console.
A picture shows what the game computed, not the HDMI output or the sound: the user judges those two.
A capture stops the game for about 0.2 s: take none during xbox_measure.
If the console goes silent: do not insist, ask the user to look at the screen."""


def _obj(required=(), **p):
    return dict(type="object", properties=p, required=list(required), additionalProperties=False)


def _num(low, high, text):
    return dict(type="number", minimum=low, maximum=high, description=text)


def tools(games):
    jeu = dict(type="string", enum=sorted(games), description="the game (not needed if there is only one)")
    wait = _num(0, 60, "seconds to wait before the picture")
    text = lambda d: dict(type="string", description=d)
    return [
        dict(name="xbox_status", description="Says which program is running on the console, and where the session stands.",
             inputSchema=_obj(reprendre=dict(type="boolean", description="after the console went silent, and only once the user has looked at the screen")),
             annotations=dict(readOnlyHint=True)),
        dict(name="xbox_launch", description="Backs up the game's settings on the PC, sends the test build if it has changed, launches it. "
             "Refuses if another game is running; picks up the test build if it is already running.", inputSchema=_obj(jeu=jeu)),
        dict(name="xbox_upload", description="Sends the test build and the game's data (the `data` folder of its .toml), without launching. Sends only what has changed; "
             "creates the game's folder if it is missing; keeps on the PC any replaced file that did not come from this tool. May take long. Refuses if a game is running. A cut upload resumes by calling the tool again.", inputSchema=_obj(jeu=jeu)),
        dict(name="xbox_press", description="Plays controller presses, then returns the game's picture. " + KEYS,
             inputSchema=_obj(["touches"], touches=text("for example droite:120 rien:300 a:120"), attendre=wait,
                              image=dict(type="boolean", description="return the picture afterwards (yes by default)"))),
        dict(name="xbox_screenshot", description="Returns the game's current picture; the exact PNG is kept on the PC.",
             inputSchema=_obj(nom=text("file name: letters, digits, - and _"), attendre=wait), annotations=dict(readOnlyHint=True)),
        dict(name="xbox_measure", description="Counts the game's frames per second, without slowing it down.",
             inputSchema=_obj(secondes=_num(1, 120, "duration, 10 by default")), annotations=dict(readOnlyHint=True)),
        dict(name="xbox_close", description="Closes the game cleanly, waits for the dashboard, returns the end of the log and the crashes noted.",
             inputSchema=_obj()),
        dict(name="xbox_log", description="Copies the game's log to the PC, even without a session; returns the crashes noted and the end of the log, "
             "or the last lines that contain a text. While the game is running, the console may refuse it or give only the start.",
             inputSchema=_obj(chercher=text("keep only the lines that contain this text (case ignored)"),
                              lignes=_num(1, 400, "lines returned, 40 by default"), jeu=jeu), annotations=dict(readOnlyHint=True)),
        dict(name="xbox_run_scenario", description="A whole, repeatable test run: launches, plays the scenario, closes, returns the report. One order per line:\n" + seance.ORDERS,
             inputSchema=_obj(["scenario"], scenario=text("the orders"), jeu=jeu)),
    ]


class Server:
    def __init__(self, console, games):
        self.c, self.games, self.s, self.silent, self.said = console, games, None, None, []
        console.say = lambda *a: self.said.append(" ".join(map(str, a)))
        self.tools = {t["name"]: t for t in tools(games)}

    # --- outils : rendent des morceaux de contenu (texte ou image)
    def pick(self, jeu):
        if jeu is None and len(self.games) == 1:
            return next(iter(self.games.values()))
        if jeu not in self.games:
            raise Refused("say which game: " + ", ".join(sorted(self.games)))
        return self.games[jeu]

    def live(self):
        if not self.s:
            raise Refused("no session: xbox_launch first")
        return self.s

    def shown(self, name, attendre):
        s = self.live()
        if attendre:
            self.c.drop()
            time.sleep(attendre)
        im, _ = s.capture(name)
        return [dict(type="image", mimeType="image/jpeg", data=base64.b64encode(image.jpeg(im)).decode())]

    def xbox_status(self, reprendre=False):
        if self.silent and not reprendre:
            raise Refused(self.silent)
        self.silent = None
        self.c.say("running:", self.c.running())
        if self.s and not self.c.is_running(self.s.remote):
            self.c.say("the session's game is no longer running: xbox_close will fetch its log")
        self.c.say("session:", self.s.game["id"] if self.s else "none", "- known games:", ", ".join(sorted(self.games)))
        return []

    def xbox_launch(self, jeu=None):
        if self.s:
            raise Refused(f"a session is open ({self.s.game['id']}): xbox_close first")
        s = seance.Seance(self.c, self.pick(jeu))
        try:
            s.open(resume=True)
        except (OSError, Refused) as e:
            s.report["stopped"] = str(e) or repr(e)
            raise
        finally:
            if s.launched:                  # meme rate : xbox_close doit pouvoir le fermer et lire son journal
                self.s = s
            s.save()
        return []

    def xbox_upload(self, jeu=None):
        if self.s:
            raise Refused(f"a session is open ({self.s.game['id']}): xbox_close first")
        s = seance.Seance(self.c, self.pick(jeu))
        try:
            s.upload()
        except (OSError, Refused) as e:
            s.report["stopped"] = str(e) or repr(e)
            raise
        finally:
            s.save()
        return []

    def xbox_press(self, touches, attendre=0.5, image=True):
        steps = manette.parse(touches)
        self.live().press(steps)
        return self.shown("vue", attendre) if image else []

    def xbox_screenshot(self, nom="vue", attendre=0):
        return self.shown(nom, attendre)

    def xbox_measure(self, secondes=10):
        self.live().measure(secondes)
        return []

    def xbox_close(self):
        s = self.live()
        s.close()
        s.report["ok"] = not s.report.get("crash")
        s.save()
        self.s = None
        for l in s.report.get("crash", []):
            self.c.say(l)
        if path := s.report.get("log"):
            with open(path, encoding="latin-1") as f:
                tail = f.read().splitlines()[-40:]
            self.c.say(f"end of the log ({path}):\n" + "\n".join(tail))
        return []

    def xbox_log(self, chercher="", lignes=40, jeu=None):
        mine = self.s and jeu in (None, self.s.game["id"])
        game = self.s.game if mine else self.pick(jeu)
        got = seance.fetch_log(self.c, game, self.s.out if mine else seance.fresh(game, "-log"))
        if not got:
            raise Refused("no log on the console")
        path, text = got
        kept, bad = [l for l in text.splitlines() if chercher.lower() in l.lower()], seance.faults(text)
        self.c.say(f"log: {path}", f"- CRASH, lines: {len(bad)}" if bad else "- no crash noted")
        for l in bad[:20]:
            self.c.say(l)
        shown = kept[-int(lignes):]
        self.c.say(f"lines shown: {len(shown)} of {len(kept)}" + (f" containing \"{chercher}\"" if chercher else "") + ":\n" + "\n".join(shown))
        return []

    def xbox_run_scenario(self, scenario, jeu=None):
        if self.s:
            raise Refused("a session is open: xbox_close first")
        game = self.pick(jeu)
        r = seance.run(self.c, game, seance.scenario(scenario, game["repere"]))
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
            failed = True
            self.said.append(f"REFUSED: {e}")
        except (FileNotFoundError, FileExistsError, PermissionError, IsADirectoryError, NotADirectoryError) as e:
            failed = True                   # un fichier du PC : la console n'y est pour rien
            self.said.append(f"ERROR ON THE PC: {e}")
        except OSError as e:
            failed = True
            self.c.cut()
            self.silent = ("the console no longer answers: nothing else is attempted. Ask the user to look at the screen, "
                           "then xbox_status with reprendre=true")
            self.said.append(f"SILENCE ({e!r}): {self.silent}")
        finally:
            if not self.silent:
                try:
                    self.c.drop()           # rien ne reste ouvert entre deux demandes
                except OSError:
                    self.c.cut()
        text = "\n".join(self.said) or "done"
        return dict(content=[dict(type="text", text=text), *content], isError=failed)

    @staticmethod
    def valid(schema, arguments):
        kinds = dict(string=str, boolean=bool, number=(int, float))
        if not isinstance(arguments, dict):
            raise Refused("unexpected arguments")
        if missing := [k for k in schema["required"] if k not in arguments]:
            raise Refused("missing " + ", ".join(missing))
        for k, v in arguments.items():
            p = schema["properties"].get(k)
            if not p:
                raise Refused(f"unknown argument: {k}")
            if not isinstance(v, kinds[p["type"]]) or (p["type"] == "number" and isinstance(v, bool)):
                raise Refused(f"{k}: {p['type']} expected")
            if p["type"] == "number" and not p["minimum"] <= v <= p["maximum"]:
                raise Refused(f"{k}: from {p['minimum']} to {p['maximum']}")

    # --- protocole : une demande JSON par ligne
    def answer(self, q):
        method, p = q.get("method"), q.get("params") or {}
        if method == "initialize":
            asked = p.get("protocolVersion")
            return dict(protocolVersion=asked if asked in VERSIONS else VERSIONS[-1], capabilities=dict(tools={}),
                        serverInfo=dict(name="xpilot360-mcp", version="3.0.0"), instructions=INSTRUCTIONS)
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
            except Exception as e:                                      # une erreur de l'outil ne doit pas couper le serveur
                print(repr(e), file=sys.stderr)
                reply = dict(error=dict(code=-32603, message=repr(e)))
            out.write(json.dumps(dict(jsonrpc="2.0", id=number, **reply)) + "\n")
            out.flush()
