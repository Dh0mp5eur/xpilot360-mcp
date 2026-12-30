"""Les appuis : texte -> message, puis boite aux lettres du jeu (jeu/xdev_pad.h).

Une etape : <touches jointes par +>:<millisecondes>. Touches : a b x y lb rb start back l3 r3 haut bas gauche droite rien,
lt= rt= (0 a 255), lx= ly= rx= ry= (-32768 a 32767). 32 etapes de 10 s au plus. Exemple : "droite:120 rien:300 rt=255+lx=-20000:2000"
"""
import struct, time
from xbdm import Refused

BUTTONS = dict(haut=1, bas=2, gauche=4, droite=8, start=0x10, back=0x20, l3=0x40, r3=0x80, lb=0x100, rb=0x200,
               a=0x1000, b=0x2000, x=0x4000, y=0x8000, rien=0)
AXES = ("lt", "rt", "lx", "ly", "rx", "ry")
STEPS, MOST, LONGEST = 64, 32, 10000


def parse(text):
    out = []
    for word in text.split():
        keys, _, ms = word.partition(":")
        if not (ms.isascii() and ms.isdigit()) or not 1 <= int(ms) <= LONGEST:
            raise Refused(f"duree de 1 a {LONGEST} ms attendue : {word}")
        buttons, axes = 0, dict.fromkeys(AXES, 0)
        for key in keys.lower().split("+"):
            name, eq, value = key.partition("=")
            if eq and name in AXES:
                low, high = (0, 255) if name in ("lt", "rt") else (-32768, 32767)
                try:
                    axes[name] = int(value)
                except ValueError:
                    raise Refused(f"nombre attendu : {key}")
                if not low <= axes[name] <= high:
                    raise Refused(f"{key} : de {low} a {high}")
            elif not eq and name in BUTTONS:
                buttons |= BUTTONS[name]
            else:
                raise Refused(f"touche inconnue : {key}")
        out.append(struct.pack(">IHBB4h", int(ms), buttons, *(axes[a] for a in AXES)))
    if not 1 <= len(out) <= MOST:
        raise Refused(f"de 1 a {MOST} etapes")
    return out


class Pad:
    def __init__(self, x, addr):
        self.x, self.addr = x, addr
        if self.state()["signature"] != b"KYPAD01\0":
            raise Refused("boite aux lettres absente : autre jeu ou autre version que cet ELF. Rien n'a ete ecrit")

    def state(self):
        v = struct.unpack(">8s8I", self.x.read(self.addr, 40))
        return dict(zip(("signature", "send", "taken", "finished", "user", "count", "stay", "polls", "pressed"), v))

    def send(self, steps, user=0, stay=True, wait=True):
        st = self.state()
        if not st["send"] == st["taken"] == st["finished"]:
            raise Refused("le message precedent n'est pas fini")
        body = b"".join(steps)
        head = struct.pack(">3I", user, len(steps), int(stay))
        self.x.write(self.addr + STEPS, body)
        self.x.write(self.addr + 20, head)
        if self.x.read(self.addr + STEPS, len(body)) != body or self.x.read(self.addr + 20, 12) != head:
            raise Refused("relecture differente : message non declenche")
        number = st["send"] % 255 + 1
        self.x.write(self.addr + 11, bytes([number]))          # un seul octet : tout ou rien
        total = sum(struct.unpack(">I", s[:4])[0] for s in steps) / 1000
        end = time.monotonic() + total + 5
        while wait:
            time.sleep(.25)
            now = self.state()
            if now["finished"] == number:
                return dict(now, polls=now["polls"] - st["polls"], pressed=now["pressed"] - st["pressed"])
            if time.monotonic() > end:
                raise Refused("le jeu n'a pas " + ("fini le" if now["taken"] == number else "pris le") + " message")
