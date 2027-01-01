"""Controller presses: text -> message, then the game's mailbox (game/xdev_pad.h).

One step: <buttons joined by +>:<milliseconds>. Buttons: a b x y lb rb start back l3 r3 up down left right none,
lt= rt= (0 to 255), lx= ly= rx= ry= (-32768 to 32767). 32 steps of 10 s at most. Example: "right:120 none:300 rt=255+lx=-20000:2000"
"""
import struct, time
from xbdm import Refused

BUTTONS = dict(up=1, down=2, left=4, right=8, start=0x10, back=0x20, l3=0x40, r3=0x80, lb=0x100, rb=0x200,
               a=0x1000, b=0x2000, x=0x4000, y=0x8000, none=0)
AXES = ("lt", "rt", "lx", "ly", "rx", "ry")
STEPS, MOST, LONGEST = 64, 32, 10000
PADS = 2                                # controllers, numbered from 1 here and from 0 in the game's mailbox


def parse(text):
    out = []
    for word in text.split():
        keys, _, ms = word.partition(":")
        if not (ms.isascii() and ms.isdigit()) or not 1 <= int(ms) <= LONGEST:
            raise Refused(f"duration of 1 to {LONGEST} ms expected: {word}")
        buttons, axes = 0, dict.fromkeys(AXES, 0)
        for key in keys.lower().split("+"):
            name, eq, value = key.partition("=")
            if eq and name in AXES:
                low, high = (0, 255) if name in ("lt", "rt") else (-32768, 32767)
                try:
                    axes[name] = int(value)
                except ValueError:
                    raise Refused(f"number expected: {key}")
                if not low <= axes[name] <= high:
                    raise Refused(f"{key}: from {low} to {high}")
            elif not eq and name in BUTTONS:
                buttons |= BUTTONS[name]
            else:
                raise Refused(f"unknown button: {key}")
        out.append(struct.pack(">IHBB4h", int(ms), buttons, *(axes[a] for a in AXES)))
    if not 1 <= len(out) <= MOST:
        raise Refused(f"from 1 to {MOST} steps")
    return out


def length(steps):
    """the seconds that presses take, at least"""
    return sum(struct.unpack(">I", s[:4])[0] for s in steps) / 1000


def which(text):
    """the presses of a scenario -> (presses, controller): "pad2 a:120" is for controller 2, "a:120" for controller 1"""
    first, _, rest = text.strip().partition(" ")
    if not first.startswith("pad"):
        return text, 1
    if first[3:] not in map(str, range(1, PADS + 1)):
        raise Refused(f"controller from pad1 to pad{PADS} expected: {first}")
    return rest, int(first[3:])


def written(buttons, pad):
    """the reverse: presses as a scenario writes them"""
    return " ".join([f"pad{pad}"] * (pad != 1) + buttons.split())


class Pad:
    """The mailbox holds one message, for one controller: the other is then whatever is really plugged in."""
    def __init__(self, x, addr, say=lambda *a: None):
        self.x, self.addr, self.say, self.triggered = x, addr, say, False
        if self.state()["signature"] != b"KYPAD01\0":
            raise Refused("mailbox absent: another game, or another build than this ELF. Nothing was written")

    def state(self):
        v = struct.unpack(">8s8I", self.x.read(self.addr, 40))
        return dict(zip(("signature", "send", "taken", "finished", "user", "count", "stay", "polls", "pressed"), v))

    def settle(self):
        """true if the mailbox is free; a press that waits for controller 2 while the game does not read it is dropped"""
        st = self.state()
        if st["send"] == st["taken"] and st["finished"] != st["taken"] and st["user"]:
            time.sleep(1)                   # a game that reads it, even slowly, moves `polls`
            now = self.state()
            if now["finished"] != now["taken"] and now["polls"] == st["polls"]:
                self.free(now)
            st = self.state()
        return st["send"] == st["taken"] == st["finished"]

    def free(self, st):
        """an empty message for controller 1 takes the place of one the game never plays; true if the game played it"""
        number, end = self._post([], 0, True, st["send"]), time.monotonic() + 2
        while not (done := self.state()["finished"] == number) and time.monotonic() < end:
            time.sleep(.1)
        self.say(f"the game does not read controller {st['user'] + 1}: press dropped, " + (
            "controller 1 works again" if done else "but controller 1 is not read either"))
        return done

    def begin(self, steps, user=0, stay=True):
        """gives the game a message, without waiting for it to be played -> (its number, the state before)"""
        if not self.settle():
            raise Refused("the previous message is not finished")
        st = self.state()
        number = self._post(steps, user, stay, st["send"])
        if st["send"] and st["user"] != user:
            self.say(f"controller {st['user'] + 1} is no longer simulated: unless a real one is on, the game sees it unplugged")
        return number, st

    def outcome(self, begun, user=0):
        """what became, some time later, of a message given by begin; `over` is false if the game has not finished it"""
        (number, st), now = begun, self.state()
        if now["polls"] == st["polls"]:
            if user and now["taken"] == number:
                self.free(now)
            raise Refused(f"the game did not read controller {user + 1}: nothing pressed so far")
        return dict(now, pressed=now["pressed"] - st["pressed"], over=now["finished"] == number)

    def send(self, steps, user=0, stay=True, wait=True):
        number, st = self.begin(steps, user, stay)
        end = time.monotonic() + length(steps) + 5
        while wait:
            time.sleep(.25)
            now = self.state()
            if now["finished"] == number:
                return dict(now, polls=now["polls"] - st["polls"], pressed=now["pressed"] - st["pressed"])
            if time.monotonic() > end:
                if user and now["taken"] == number:
                    self.free(now)
                raise Refused("the game did not " + ("finish" if now["taken"] == number else "take") + " the message")

    def _post(self, steps, user, stay, last):
        """writes a message after number `last`, then triggers it; returns its number"""
        body = b"".join(steps)
        head = struct.pack(">3I", user, len(steps), int(stay))
        if body:
            self.x.write(self.addr + STEPS, body)
        self.x.write(self.addr + 20, head)
        if body and self.x.read(self.addr + STEPS, len(body)) != body or self.x.read(self.addr + 20, 12) != head:
            raise Refused("read-back differs: message not triggered")
        number = last % 255 + 1
        self.triggered = self.triggered or bool(steps)         # an empty message presses nothing
        self.x.write(self.addr + 11, bytes([number]))          # a single byte: all or nothing
        return number
