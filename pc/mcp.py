"""Serveur MCP (stdio) : l'assistant voit et pilote un jeu d'essai sur la vraie console.

Seuls les jeux donnes au demarrage existent pour lui. Un silence de la console bloque tout jusqu'a xbox_status(reprendre).
"""
import base64, json, sys, time
import image, manette, seance
from xbdm import Refused

VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18")
KEYS = manette.__doc__.split("\n\n")[1].replace("\n", " ")
INSTRUCTIONS = """Pilote une version d'essai de jeu sur la vraie Xbox 360 de l'utilisateur.
Ordre normal : xbox_status, xbox_launch, puis xbox_press et xbox_screenshot, enfin xbox_close (toujours).
Prevenir l'utilisateur avant xbox_upload, xbox_launch ou xbox_run_scenario : il utilise peut-etre la console.
Une image montre ce que le jeu a calcule, ni la sortie HDMI ni le son : l'utilisateur juge ces deux points.
Une capture arrete le jeu environ 0,2 s : ne pas en prendre pendant xbox_measure.
Si la console se tait : ne pas insister, demander a l'utilisateur de regarder l'ecran."""


def _obj(required=(), **p):
    return dict(type="object", properties=p, required=list(required), additionalProperties=False)


def _num(low, high, text):
    return dict(type="number", minimum=low, maximum=high, description=text)


def tools(games):
    jeu = dict(type="string", enum=sorted(games), description="le jeu (inutile s'il n'y en a qu'un)")
    wait = _num(0, 60, "secondes a attendre avant l'image")
    text = lambda d: dict(type="string", description=d)
    return [
        dict(name="xbox_status", description="Dit quel programme tourne sur la console, et ou en est la seance.",
             inputSchema=_obj(reprendre=dict(type="boolean", description="apres un silence de la console, et seulement quand l'utilisateur a regarde l'ecran")),
             annotations=dict(readOnlyHint=True)),
        dict(name="xbox_launch", description="Sauvegarde les reglages du jeu sur le PC, envoie la version d'essai si elle a change, la lance. "
             "Refuse si un autre jeu tourne ; reprend la version d'essai si elle tourne deja.", inputSchema=_obj(jeu=jeu)),
        dict(name="xbox_upload", description="Envoie la version d'essai et les donnees du jeu (dossier `data` de son .toml), sans lancer. N'envoie que ce qui a change ; "
             "cree le dossier du jeu s'il manque ; garde sur le PC tout fichier remplace qui ne venait pas de cet outil. Peut etre long. Refuse si un jeu tourne. Un envoi coupe se reprend en rappelant l'outil.", inputSchema=_obj(jeu=jeu)),
        dict(name="xbox_press", description="Joue des appuis de manette, puis rend l'image du jeu. " + KEYS,
             inputSchema=_obj(["touches"], touches=text("par exemple droite:120 rien:300 a:120"), attendre=wait,
                              image=dict(type="boolean", description="rendre l'image ensuite (oui par defaut)"))),
        dict(name="xbox_screenshot", description="Rend l'image actuelle du jeu ; le PNG exact est garde sur le PC.",
             inputSchema=_obj(nom=text("nom du fichier : lettres, chiffres, - et _"), attendre=wait), annotations=dict(readOnlyHint=True)),
        dict(name="xbox_measure", description="Compte les images par seconde du jeu, sans le ralentir.",
             inputSchema=_obj(secondes=_num(1, 120, "duree, 10 par defaut")), annotations=dict(readOnlyHint=True)),
        dict(name="xbox_close", description="Ferme le jeu proprement, attend le tableau de bord, rend la fin du journal et les plantages notes.",
             inputSchema=_obj()),
        dict(name="xbox_log", description="Copie le journal du jeu sur le PC, meme sans seance ; rend les plantages notes et la fin du journal, "
             "ou les dernieres lignes qui contiennent un texte. Pendant que le jeu tourne, la console peut le refuser ou n'en donner que le debut.",
             inputSchema=_obj(chercher=text("ne garder que les lignes qui contiennent ce texte (majuscules ou non)"),
                              lignes=_num(1, 400, "lignes rendues, 40 par defaut"), jeu=jeu), annotations=dict(readOnlyHint=True)),
        dict(name="xbox_run_scenario", description="Un essai entier et repetable : lance, joue le scenario, ferme, rend le rapport. Un ordre par ligne :\n" + seance.ORDERS,
             inputSchema=_obj(["scenario"], scenario=text("les ordres"), jeu=jeu)),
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
            raise Refused("jeu a preciser : " + ", ".join(sorted(self.games)))
        return self.games[jeu]

    def live(self):
        if not self.s:
            raise Refused("aucune seance : xbox_launch d'abord")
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
        self.c.say("en cours :", self.c.running())
        if self.s and not self.c.is_running(self.s.remote):
            self.c.say("le jeu de la seance ne tourne plus : xbox_close prendra son journal")
        self.c.say("seance :", self.s.game["id"] if self.s else "aucune", "- jeux connus :", ", ".join(sorted(self.games)))
        return []

    def xbox_launch(self, jeu=None):
        if self.s:
            raise Refused(f"une seance est ouverte ({self.s.game['id']}) : xbox_close d'abord")
        s = seance.Seance(self.c, self.pick(jeu))
        try:
            s.open(resume=True)
        except (OSError, Refused) as e:
            s.report["arret"] = str(e) or repr(e)
            raise
        finally:
            if s.launched:                  # meme rate : xbox_close doit pouvoir le fermer et lire son journal
                self.s = s
            s.save()
        return []

    def xbox_upload(self, jeu=None):
        if self.s:
            raise Refused(f"une seance est ouverte ({self.s.game['id']}) : xbox_close d'abord")
        s = seance.Seance(self.c, self.pick(jeu))
        try:
            s.upload()
        except (OSError, Refused) as e:
            s.report["arret"] = str(e) or repr(e)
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
        s.report["ok"] = not s.report.get("plantage")
        s.save()
        self.s = None
        for l in s.report.get("plantage", []):
            self.c.say(l)
        if path := s.report.get("journal"):
            with open(path, encoding="latin-1") as f:
                tail = f.read().splitlines()[-40:]
            self.c.say(f"fin du journal ({path}) :\n" + "\n".join(tail))
        return []

    def xbox_log(self, chercher="", lignes=40, jeu=None):
        mine = self.s and jeu in (None, self.s.game["id"])
        game = self.s.game if mine else self.pick(jeu)
        got = seance.fetch_log(self.c, game, self.s.out if mine else seance.fresh(game, "-log"))
        if not got:
            raise Refused("pas de journal sur la console")
        path, text = got
        kept, bad = [l for l in text.splitlines() if chercher.lower() in l.lower()], seance.faults(text)
        self.c.say(f"journal : {path}", f"- PLANTAGE, {len(bad)} lignes" if bad else "- pas de plantage note")
        for l in bad[:20]:
            self.c.say(l)
        shown = kept[-int(lignes):]
        self.c.say(f"{len(shown)} lignes sur {len(kept)}" + (f" qui contiennent « {chercher} »" if chercher else "") + " :\n" + "\n".join(shown))
        return []

    def xbox_run_scenario(self, scenario, jeu=None):
        if self.s:
            raise Refused("une seance est ouverte : xbox_close d'abord")
        game = self.pick(jeu)
        r = seance.run(self.c, game, seance.scenario(scenario, game["repere"]))
        self.c.say("REUSSI (aucune erreur : regarder quand meme les images)" if r["ok"] else "ECHEC")
        self.c.say(json.dumps(r, ensure_ascii=False))
        return []

    def call(self, name, arguments):
        self.said.clear()
        tool, content, failed = self.tools.get(name), [], False
        try:
            if not tool:
                raise Refused("outil inconnu")
            self.valid(tool["inputSchema"], arguments)
            if self.silent and name != "xbox_status":
                raise Refused(self.silent)
            content = getattr(self, name)(**arguments)
        except Refused as e:
            failed = True
            self.said.append(f"REFUSE : {e}")
        except (FileNotFoundError, FileExistsError, PermissionError, IsADirectoryError, NotADirectoryError) as e:
            failed = True                   # un fichier du PC : la console n'y est pour rien
            self.said.append(f"ERREUR SUR LE PC : {e}")
        except OSError as e:
            failed = True
            self.c.cut()
            self.silent = ("la console ne repond plus : rien d'autre n'est tente. Demander a l'utilisateur de regarder l'ecran, "
                           "puis xbox_status avec reprendre=true")
            self.said.append(f"SILENCE ({e!r}) : {self.silent}")
        finally:
            if not self.silent:
                try:
                    self.c.drop()           # rien ne reste ouvert entre deux demandes
                except OSError:
                    self.c.cut()
        text = "\n".join(self.said) or "fait"
        return dict(content=[dict(type="text", text=text), *content], isError=failed)

    @staticmethod
    def valid(schema, arguments):
        kinds = dict(string=str, boolean=bool, number=(int, float))
        if not isinstance(arguments, dict):
            raise Refused("arguments inattendus")
        if missing := [k for k in schema["required"] if k not in arguments]:
            raise Refused("il manque " + ", ".join(missing))
        for k, v in arguments.items():
            p = schema["properties"].get(k)
            if not p:
                raise Refused(f"argument inconnu : {k}")
            if not isinstance(v, kinds[p["type"]]) or (p["type"] == "number" and isinstance(v, bool)):
                raise Refused(f"{k} : {p['type']} attendu")
            if p["type"] == "number" and not p["minimum"] <= v <= p["maximum"]:
                raise Refused(f"{k} : de {p['minimum']} a {p['maximum']}")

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
                    raise ValueError("un objet attendu")
                if "id" not in q:
                    continue
                number = q["id"]
                reply = dict(result=self.answer(q))
            except ValueError as e:
                reply = dict(error=dict(code=-32700 if number is None else -32603, message=str(e)))
            except LookupError as e:
                reply = dict(error=dict(code=-32601, message=f"methode inconnue : {e}"))
            except Exception as e:                                      # une erreur de l'outil ne doit pas couper le serveur
                print(repr(e), file=sys.stderr)
                reply = dict(error=dict(code=-32603, message=repr(e)))
            out.write(json.dumps(dict(jsonrpc="2.0", id=number, **reply)) + "\n")
            out.flush()
