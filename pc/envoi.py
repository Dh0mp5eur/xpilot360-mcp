"""Les donnees d'un jeu : le dossier `data` du .toml, copie dans le dossier du jeu sur la console.

N'envoie que ce qui a change, et relit tout ce qu'il envoie. N'efface rien ; copie d'abord sur le PC un fichier
qu'il remplace sans l'avoir envoye lui-meme (envois-donnees.json).
"""
import hashlib, json, os, re
from console import base
from xbdm import Refused

GOOD = re.compile(r"[A-Za-z0-9 _.()&'!#$%@^{}~\[\]-]{1,42}")          # ce qu'accepte le disque de la console
BIGGEST = (1 << 32) - 1


def _digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def local(game, say):
    """{chemin sur la console, depuis le dossier du jeu: (chemin sur le PC, taille, empreinte)}"""
    top, out, seen = game["data"], {}, set()
    if not os.path.isdir(top):
        raise Refused(f"dossier de donnees introuvable : {top}")
    never = {game["name"].lower(), os.path.splitext(game["name"])[0].lower() + ".log"}
    keep = {b.lower() for b in game["backup"]}
    for at, folders, files in os.walk(top):
        folders.sort()
        for name in folders + sorted(files):
            path = os.path.join(at, name)
            to = os.path.relpath(path, top).replace(os.sep, "\\")
            if name.lower() == "default.xex" or to.lower() in never:
                say("ignore :", to)
                continue
            if not GOOD.fullmatch(name) or name != name.strip(" ") or name.endswith("."):
                raise Refused(f"nom impossible sur la console : {to}")
            if os.path.islink(path) or not (os.path.isdir(path) or os.path.isfile(path)):
                raise Refused(f"ni un fichier ni un dossier ordinaire : {to}")
            if to.lower() in seen:
                raise Refused(f"deux noms que la console confond : {to}")
            if to.partition("\\")[0].lower() in keep:
                raise Refused(f"{to} fait partie des sauvegardes (backup) : jamais envoye")
            seen.add(to.lower())
            if name in files:
                if (size := os.path.getsize(path)) > BIGGEST:
                    raise Refused(f"{to} : trop gros pour le disque de la console (4 Go)")
                out[to] = path, size, _digest(path)
    return out


class Data:
    def __init__(self, console, game):
        self.c, self.game, self.dirs = console, game, {}
        self.path = os.path.join(os.path.dirname(game["records"]), "envois-donnees.json")
        self.all = {}
        if os.path.exists(self.path):
            with open(self.path) as f:
                self.all = json.load(f)
        self.sent = self.all.setdefault(game["folder"].lower(), {})     # {chemin: taille, empreinte, a_nous, fini}

    def note(self, to, size, digest, mine, done):
        self.sent[to.lower()] = dict(taille=size, empreinte=digest, a_nous=mine, fini=done)
        with open(self.path + ".neuf", "w") as f:
            json.dump(self.all, f, indent=1)
        os.replace(self.path + ".neuf", self.path)

    def there(self, folder):
        """{nom en minuscules: (dossier ?, taille)} ; None si le dossier n'existe pas"""
        key = folder.lower()
        if key not in self.dirs:
            if key != self.game["folder"].lower():
                parent = self.there(folder.rpartition("\\")[0])
                found = parent and parent.get(base(key))
                if found and not found[0]:
                    raise Refused(f"un fichier porte deja le nom du dossier {folder}")
                if not found:
                    return None
            self.dirs[key] = {k.lower(): v for k, v in self.c.entries(folder).items()}
        return self.dirs[key]

    def compare(self, files):
        """(ce qu'il faut envoyer, ce qu'il faut copier sur le PC avant). Ne change rien sur la console"""
        todo, foreign = [], []
        for to, (_, size, digest) in files.items():
            remote = f"{self.game['folder']}\\{to}"
            found = (self.there(remote.rpartition("\\")[0]) or {}).get(base(remote).lower())
            old = self.sent.get(to.lower())
            if not found:
                todo.append(to)
            elif found[0]:
                raise Refused(f"un dossier porte deja le nom du fichier {to}")
            elif old and old["a_nous"] and not old["fini"]:         # notre envoi, coupe en route
                todo.append(to)
            elif old and found[1] == old["taille"] and digest == old["empreinte"]:
                pass
            elif old and old["a_nous"]:
                todo.append(to)
                if found[1] != old["taille"] or self.c.digest(remote) != old["empreinte"]:
                    foreign.append(to)                              # change depuis notre envoi
            elif found[1] == size and self.c.digest(remote) == digest:
                self.note(to, size, digest, False, True)            # deja la, pareil, mais pas envoye par nous
            else:
                todo.append(to)
                foreign.append(to)
        return todo, foreign

    def folder(self, folder):
        if self.there(folder) is None:
            parent, _, name = folder.rpartition("\\")
            self.folder(parent)
            self.c.mkdir(folder)
            self.dirs[parent.lower()][name.lower()], self.dirs[folder.lower()] = (True, 0), {}

    def send(self, files, todo, foreign, kept):
        for to in todo:
            path, size, digest = files[to]
            remote = f"{self.game['folder']}\\{to}"
            self.folder(remote.rpartition("\\")[0])
            if to in foreign:
                self.c.copy(remote, os.path.join(kept, *to.split("\\")))
            self.note(to, size, digest, True, False)                # avant l'envoi : s'il est coupe, il sera refait
            self.c.put_file(remote, path, size, digest)
            self.note(to, size, digest, True, True)
