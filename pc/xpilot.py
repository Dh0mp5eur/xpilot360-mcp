#!/usr/bin/env python3
"""xpilot360-mcp : piloter et tester une version d'essai de jeu sur la vraie Xbox 360, depuis le PC, par XBDM.

XBOX_HOST=<adresse> xpilot.py etat                          ce qui tourne
XBOX_HOST=<adresse> xpilot.py essai <jeu.toml> <scenario>   un essai entier ; resultats/<date>/ a cote du .toml
XBOX_HOST=<adresse> xpilot.py upload <jeu.toml>             envoie le programme d'essai et les donnees, sans lancer
XBOX_HOST=<adresse> xpilot.py log <jeu.toml>                copie et affiche le journal du jeu
XBOX_HOST=<adresse> xpilot.py mcp <jeu.toml>...             serveur MCP pour un assistant
"""
import fcntl, json, os, sys, tempfile
from console import Console
from seance import Seance, fetch_log, fresh, load, run, scenario
from xbdm import Refused


def alone(host):
    """un seul xpilot a la fois par console : XBDM supporte mal plusieurs connexions"""
    name = "".join(c if c.isalnum() else "_" for c in host)
    # nom garde depuis la premiere version 2 : ancien et nouveau s'excluent aussi
    f = open(os.path.join(tempfile.gettempdir(), f"xpilot360-{os.getuid()}-{name}.verrou"), "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise Refused("un autre xpilot utilise deja cette console")
    return f


def main(args):
    if not args or len(args) != dict(etat=1, essai=3, upload=2, log=2).get(args[0], len(args) if args[0] == "mcp" and args[1:] else -1):
        sys.exit(__doc__)
    try:
        host = os.environ.get("XBOX_HOST") or sys.exit("XBOX_HOST=<adresse de la console>")
        c = Console(host, int(os.environ.get("XBOX_PORT", 730)), pause=float(os.environ.get("XPILOT_PAUSE", 1)))
        if args[0] == "mcp":
            from mcp import Server
            games = [load(p) for p in args[1:]]
            server = Server(c, {g["id"]: g for g in games})
            call = server.call

            def locked(name, arguments):        # le temps d'une demande : une session oubliee ne bloque pas les autres
                try:
                    with alone(host):
                        return call(name, arguments)
                except Refused as e:
                    return dict(content=[dict(type="text", text=f"REFUSE : {e}")], isError=True)
            server.call = locked
            return server.serve(sys.stdin, sys.stdout)
        with alone(host):
            if args[0] == "etat":
                print("en cours :", c.running())
                return c.drop()
            game = load(args[1])
            if args[0] == "upload":
                s = Seance(c, game)
                try:
                    s.upload()
                    return c.drop()
                finally:
                    s.save()
            if args[0] == "log":
                got = fetch_log(c, game, fresh(game, "-log"))
                c.drop()
                if not got:
                    raise Refused("pas de journal sur la console")
                return print(got[1], "\njournal :", got[0])
            with open(args[2]) as f:
                steps = scenario(f.read(), game["repere"])
            r = run(c, game, steps)
            print("REUSSI" if r["ok"] else "ECHEC", json.dumps(r, ensure_ascii=False))
            sys.exit(not r["ok"])
    except (OSError, Refused) as e:
        sys.exit(f"ARRET : {e!r}")


if __name__ == "__main__":
    main(sys.argv[1:])
