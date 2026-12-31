"""A game's data: the `data` folder of the .toml, copied into the game's folder on the console.

Sends only what has changed, and reads back all it sends. Deletes nothing; first copies to the PC any file it
replaces without having sent it itself (envois-donnees.json).
"""
import hashlib, json, os, re
from console import base
from xbdm import Refused

GOOD = re.compile(r"[A-Za-z0-9 _.()&'!#$%@^{}~\[\]-]{1,42}")          # what the console's disk accepts
BIGGEST = (1 << 32) - 1


def _digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def local(game, say):
    """{path on the console, from the game's folder: (path on the PC, size, hash)}"""
    top, out, seen = game["data"], {}, set()
    if not os.path.isdir(top):
        raise Refused(f"data folder not found: {top}")
    never = {game["name"].lower(), os.path.splitext(game["name"])[0].lower() + ".log"}
    keep = {b.lower() for b in game["backup"]}
    for at, folders, files in os.walk(top):
        folders.sort()
        for name in folders + sorted(files):
            path = os.path.join(at, name)
            to = os.path.relpath(path, top).replace(os.sep, "\\")
            if name.lower() == "default.xex" or to.lower() in never:
                say("ignored:", to)
                continue
            if not GOOD.fullmatch(name) or name != name.strip(" ") or name.endswith("."):
                raise Refused(f"name not possible on the console: {to}")
            if os.path.islink(path) or not (os.path.isdir(path) or os.path.isfile(path)):
                raise Refused(f"neither a regular file nor a regular folder: {to}")
            if to.lower() in seen:
                raise Refused(f"two names the console cannot tell apart: {to}")
            if to.partition("\\")[0].lower() in keep:
                raise Refused(f"{to} is part of the saves (backup): never sent")
            seen.add(to.lower())
            if name in files:
                if (size := os.path.getsize(path)) > BIGGEST:
                    raise Refused(f"{to}: too big for the console's disk (4 GB)")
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
        self.sent = self.all.setdefault(game["folder"].lower(), {})     # {path: taille (size), empreinte (hash), a_nous (ours), fini (done)}

    def note(self, to, size, digest, mine, done):
        self.sent[to.lower()] = dict(taille=size, empreinte=digest, a_nous=mine, fini=done)
        with open(self.path + ".neuf", "w") as f:
            json.dump(self.all, f, indent=1)
        os.replace(self.path + ".neuf", self.path)

    def there(self, folder):
        """{lower-case name: (is a folder, size)}; None if the folder does not exist"""
        key = folder.lower()
        if key not in self.dirs:
            if key != self.game["folder"].lower():
                parent = self.there(folder.rpartition("\\")[0])
                found = parent and parent.get(base(key))
                if found and not found[0]:
                    raise Refused(f"a file already has the name of the folder {folder}")
                if not found:
                    return None
            self.dirs[key] = {k.lower(): v for k, v in self.c.entries(folder).items()}
        return self.dirs[key]

    def compare(self, files):
        """(what to send, what to copy to the PC first). Changes nothing on the console"""
        todo, foreign = [], []
        for to, (_, size, digest) in files.items():
            remote = f"{self.game['folder']}\\{to}"
            found = (self.there(remote.rpartition("\\")[0]) or {}).get(base(remote).lower())
            old = self.sent.get(to.lower())
            if not found:
                todo.append(to)
            elif found[0]:
                raise Refused(f"a folder already has the name of the file {to}")
            elif old and old["a_nous"] and not old["fini"]:         # our upload, cut on the way
                todo.append(to)
            elif old and found[1] == old["taille"] and digest == old["empreinte"]:
                pass
            elif old and old["a_nous"]:
                todo.append(to)
                if found[1] != old["taille"] or self.c.digest(remote) != old["empreinte"]:
                    foreign.append(to)                              # changed since our upload
            elif found[1] == size and self.c.digest(remote) == digest:
                self.note(to, size, digest, False, True)            # already there, identical, but not sent by us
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
            self.note(to, size, digest, True, False)                # before the upload: if it is cut, it will be redone
            self.c.put_file(remote, path, size, digest)
            self.note(to, size, digest, True, True)
