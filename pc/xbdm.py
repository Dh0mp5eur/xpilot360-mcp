"""XBDM (port 730) : une connexion a la fois, aucun nouvel essai, arret au premier silence."""
import hashlib, socket, struct


class Refused(Exception):
    """l'outil ou la console refuse : rien de grave, rien n'est fait"""


class Lost(Refused):
    """le jeu ne tourne plus"""


class Xbdm:
    def __init__(self, host, port=730, wait=12):
        self.s = socket.create_connection((host, port), wait)
        self.s.settimeout(wait)
        self.f = self.s.makefile("rb")
        try:
            self.expect(self.line(), "201")
        except BaseException:
            self.cut()
            raise

    def line(self):
        l = self.f.readline(4096)
        if not l.endswith(b"\n"):
            raise OSError("connexion fermee")
        return l.decode("latin-1").rstrip()

    def exactly(self, n):
        b = self.f.read(n)
        if len(b) != n:
            raise OSError("connexion fermee")
        return b

    @staticmethod
    def expect(reply, code):
        if not reply.startswith(code):
            raise Refused("XBDM : " + reply)
        return reply

    def ask(self, command, code):
        self.s.sendall(command.encode("latin-1") + b"\r\n")
        return self.expect(self.line(), code)

    def lines(self, command):
        self.ask(command, "202")
        out = []
        while (l := self.line()) != ".":
            out.append(l)
        return out

    def read(self, addr, n):
        self.ask(f"getmemex addr=0x{addr:08X} length=0x{n:X}", "203")
        out = b""
        while True:
            k = int.from_bytes(self.exactly(2), "little")
            out += self.exactly(k & 0x7FFF)
            if k & 0x8000:
                break
        if len(out) != n:
            raise Refused(f"memoire illisible a 0x{addr:08X}")
        return out

    def write(self, addr, data):
        """octet par octet cote console : ce qui valide un message s'ecrit a part, en un seul octet"""
        for i in range(0, len(data), 64):
            part = data[i:i + 64]
            r = self.ask(f"setmem addr=0x{addr + i:08X} data={part.hex()}", "200")
            if f"set {len(part)} bytes" not in r:
                raise Refused("ecriture incomplete : " + r)

    def getfile(self, path, most=64 << 20):
        n = self._start(path)
        if n > most:
            self.cut()                      # le reste arriverait quand meme
            raise Refused(f"{path} : {n} octets, taille inattendue")
        return self.exactly(n)

    def _start(self, path):
        self.ask(f'getfile name="{path}"', "203")
        return struct.unpack("<I", self.exactly(4))[0]

    def digest(self, path, to=None):
        """empreinte d'un fichier de la console, de n'importe quelle taille ; le copie dans `to` si on le donne"""
        left, h = self._start(path), hashlib.sha256()
        while left:
            part = self.exactly(min(left, 65536))
            h.update(part)
            if to:
                to.write(part)
            left -= len(part)
        return h.hexdigest()

    def sendfrom(self, path, f, size):
        self.ask(f'sendfile name="{path}" length=0x{size:X}', "204")
        while size:
            part = f.read(min(size, 65536))
            if not part:
                self.cut()                  # la console attend le reste
                raise Refused(f"{path} : le fichier a change sur le PC pendant l'envoi")
            self.s.sendall(part)
            size -= len(part)
        self.expect(self.line(), "200")

    def sendfile(self, path, data):
        self.ask(f'sendfile name="{path}" length=0x{len(data):X}', "204")
        for i in range(0, len(data), 65536):
            self.s.sendall(data[i:i + 65536])
        self.expect(self.line(), "200")

    def close(self):
        if not self.f.closed:
            try:
                self.ask("bye", "200")
            except (OSError, Refused):
                pass
            self.cut()

    def cut(self):
        """apres un silence ou une coupure : ne plus rien envoyer"""
        self.f.close()
        self.s.close()


def symbol(path, name):
    """adresse d'un symbole dans l'ELF du programme d'essai"""
    with open(path, "rb") as f:
        d = f.read()
    if d[:6] != b"\x7fELF\x01\x02":
        raise Refused(f"{path} : pas un ELF PowerPC 32 bits")
    off, n = struct.unpack(">I", d[32:36])[0], struct.unpack(">H", d[48:50])[0]
    s = [struct.unpack(">10I", d[off + 40 * i:off + 40 * i + 40]) for i in range(n)]
    for t in s:
        if t[1] == 2:
            text = s[t[6]][4]
            for i in range(t[4], t[4] + t[5], 16):
                a, value = struct.unpack(">II", d[i:i + 8])
                if d[text + a:text + a + len(name) + 1] == name.encode() + b"\0":
                    return value
    raise Refused(f"{path} : pas de {name}, ce n'est pas une version d'essai")
