"""La console vue du PC : programmes, fichiers, et le jeu d'essai en marche (jeu/xdev_control.h).

Jamais : effacer, toucher a default.xex, demarrer par-dessus un autre jeu, insister quand la
console se tait (il ne reessaie, espace, que pendant le changement de programme qu'il a demande).
"""
import os, re, struct, time
import image
from manette import Pad
from xbdm import Lost, Refused, Xbdm, symbol

LAUNCH_INI = r"\Device\Harddisk0\Partition1\launch.ini"
DASHBOARDS = ("\\aurora.xex", "\\omni360.xex")
ERRNO = {2: "introuvable", 11: "pas encore d'image", 12: "plus de memoire", 110: "puce graphique bloquee", 116: "puce graphique bloquee"}


def base(path):
    return path.rpartition("\\")[2]


class Console:
    def __init__(self, host, port=730, pause=1.0, switch=45.0, say=print, wait=12):
        self.host, self.port, self.pause, self.switch, self.say, self.wait, self.x = host, port, pause, switch, say, wait, None

    def link(self):
        if not self.x:
            self.x = Xbdm(self.host, self.port, self.wait)
            time.sleep(self.pause / 2)
        return self.x

    def drop(self):
        if self.x:
            self.x.close()
            self.x = None
            time.sleep(self.pause)

    def cut(self):
        if self.x:
            self.x.cut()
            self.x = None

    def running(self):
        for l in self.link().lines("xbeinfo running"):
            if m := re.search(r'name="([^"]*)"', l):
                return m[1]
        raise Refused("programme en cours inconnu")

    def is_running(self, path):
        return self.running().lower() == path.lower()

    def listing(self, folder):
        return {k: is_dir for k, (is_dir, _) in self.entries(folder).items()}

    def entries(self, folder):
        """{nom: (dossier ?, taille)}"""
        out = {}
        for l in self.link().lines(f'dirlist name="{folder}"'):
            if m := re.match(r'name="([^"]*)"', l):
                high, low = (int(s[1], 16) if (s := re.search(rf" size{k}=0x([0-9a-fA-F]+)", l[m.end():])) else 0 for k in ("hi", "lo"))
                out[m[1]] = l.rstrip().endswith("directory"), high << 32 | low
        return out

    def get(self, path):
        try:
            return self.link().getfile(path)
        finally:
            if self.x and self.x.f.closed:
                self.x = None

    def put(self, path, data):
        self.link().sendfile(path, data)
        time.sleep(self.pause)
        if self.get(path) != data:
            raise Refused("fichier envoye different a la relecture : jeu non lance")

    def digest(self, path):
        time.sleep(self.pause / 10)
        return self.link().digest(path)

    def copy(self, path, to):
        """garde un fichier de la console sur le PC, sans jamais en remplacer un"""
        os.makedirs(os.path.dirname(to), exist_ok=True)
        with open(to, "xb") as f:
            self.link().digest(path, f)

    def make(self, folder):
        """cree un dossier et ceux qui le contiennent, s'ils n'existent pas"""
        try:
            self.entries(folder)
        except Refused:
            parent = folder.rpartition("\\")[0]
            if parent.count("\\") < 3:      # \\Device\\disque\\partition : ne se cree pas
                raise
            self.make(parent)
            self.mkdir(folder)
            self.say("dossier cree :", folder)

    def mkdir(self, folder):
        self.link().ask(f'mkdir name="{folder}"', "200")
        time.sleep(self.pause / 10)

    def put_file(self, path, source, size, digest):
        """comme put, sans garder le fichier en memoire"""
        try:
            with open(source, "rb") as f:
                self.link().sendfrom(path, f, size)
        finally:
            if self.x and self.x.f.closed:
                self.x = None
        if self.digest(path) != digest:
            raise Refused(f"{base(path)} : different a la relecture")

    def launch(self, path):
        """demarre un programme (jamais "cold"), puis l'attend : la console est injoignable un moment"""
        x = self.link()
        x.s.sendall(f'magicboot title="{path}" directory="{path.rpartition(chr(92))[0]}"\r\n'.encode("latin-1"))
        try:
            x.expect(x.line(), "200")
        except OSError:
            pass
        self.cut()
        self.wait_until(lambda now: now.lower() == path.lower(), f"{base(path)} n'est pas en cours", 4)

    def wait_until(self, good, why, every=2):
        end, now = time.monotonic() + self.switch, "?"
        while time.monotonic() < end:
            time.sleep(self.pause * every)
            try:
                if good(now := self.running()):
                    return now
            except OSError:
                self.cut()
        raise Refused(f"{why} ({now})")

    def wait_left(self, path):
        """le jeu est fini : ou la console est allee d'elle-meme"""
        return self.wait_until(lambda now: now.lower() != path.lower(), "le jeu ne s'est pas ferme")

    def default_dashboard(self):
        """le Default de DashLaunch, seulement pour un jeu qui ne se ferme plus"""
        m = re.search(r"(?mi)^[ \t]*Default[ \t]*=[ \t]*Hdd:(\\[^\r\n]+?\.xex)[ \t]*\r?$", self.get(LAUNCH_INI).decode("latin-1"))
        if not m:
            raise Refused("jeu bloque, et tableau de bord par defaut inconnu : ferme le jeu a la main")
        return r"\Device\Harddisk0\Partition1" + m[1]


class Game:
    """une version d'essai en marche"""
    KEYS = ("signature", "frames", "shot_want", "shot_done", "address", "bytes", "width", "height", "shot_error", "exit_want", "exit_error")

    def __init__(self, console, path, elf):
        self.c, self.path = console, path
        self.at, self.pad_at = symbol(elf, "xdev_control"), symbol(elf, "xdev_pad")
        if self.control()["signature"] != b"KYCTL01\0":
            raise Refused("le programme en cours n'est pas la version de cet ELF")

    def check(self):
        if not self.c.is_running(self.path):
            raise Lost("le jeu ne tourne plus")

    def control(self):
        return dict(zip(self.KEYS, struct.unpack(">8s10I", self.c.link().read(self.at, 48))))

    def press(self, steps):
        self.check()
        return Pad(self.c.link(), self.pad_at).send(steps)

    def press_last(self, steps, wait=15):
        """un appui qui doit fermer le jeu : vrai des qu'autre chose tourne"""
        self.check()
        Pad(self.c.link(), self.pad_at).send(steps, wait=False)
        self.c.drop()
        end = time.monotonic() + wait
        while time.monotonic() < end:
            time.sleep(self.c.pause * 3)
            try:
                if not self.c.is_running(self.path):
                    return True
            except OSError:
                self.c.cut()                # injoignable pendant le changement de programme
        return False

    def capture(self, wait=8):
        self.check()
        want = (self.control()["shot_want"] + 1) % 256
        self.c.link().write(self.at + 15, bytes([want]))
        end = time.monotonic() + wait
        while (r := self.control())["shot_done"] != want:
            if time.monotonic() > end:
                raise Refused(f"pas d'image en {wait} s : chargement ou blocage (image {r['frames']})")
            time.sleep(.1)
        if r["shot_error"]:
            raise Refused("capture : " + ERRNO.get(r["shot_error"], str(r["shot_error"])))
        if (r["width"], r["height"], r["bytes"]) != (image.WIDTH, image.HEIGHT, image.BYTES):
            raise Refused("image inattendue")
        return b"".join(self.c.link().read(r["address"] + i, min(65536, r["bytes"] - i)) for i in range(0, r["bytes"], 65536))

    def rate(self, seconds):
        """images par seconde, comptees par le jeu ; la connexion est fermee pendant la mesure"""
        self.check()
        a, t = self.control()["frames"], time.monotonic()
        self.c.drop()
        time.sleep(max(0, t + seconds - time.monotonic()))
        self.c.link()
        b, t = self.control()["frames"], time.monotonic() - t
        self.check()
        return ((b - a) % (1 << 32)) / t

    def leave(self, wait=5):
        """le jeu se ferme lui-meme, comme quand on quitte ; sinon la console le ferme. Vrai si la sortie est propre"""
        self.check()
        want = (self.control()["exit_want"] + 1) % 256
        self.c.link().write(self.at + 48, b"\0")
        end = time.monotonic() + wait
        try:
            self.c.link().write(self.at + 43, bytes([want]))        # il peut partir avant meme la reponse
            while time.monotonic() < end:
                time.sleep(self.c.pause / 2)
                if self.control()["signature"] != b"KYCTL01\0" or not self.c.is_running(self.path):
                    break                   # la memoire est deja celle d'un autre programme
        except (OSError, Refused):          # parti, sans doute au milieu d'une reponse
            self.c.cut()
        try:
            self.c.wait_left(self.path)
            return True
        except Refused:
            self.c.say("le jeu ne se ferme pas : la console le ferme")
            self.c.launch(self.c.default_dashboard())
            return False
