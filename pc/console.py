"""The console as seen from the PC: programs, files, and the running test game (game/xdev_control.h).

Never: delete, touch default.xex, start on top of another game, insist when the console goes
silent (it only retries, spaced out, during the change of program that it asked for).
"""
import os, re, struct, time
import frames, image, memory
from pad import Pad
from xbdm import Lost, Refused, Xbdm, symbol

LAUNCH_INI = r"\Device\Harddisk0\Partition1\launch.ini"
DASHBOARDS = ("\\aurora.xex", "\\omni360.xex")
ERRNO = {2: "not found", 11: "no picture yet", 12: "out of memory", 110: "graphics chip hung", 116: "graphics chip hung"}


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
        raise Refused("running program unknown")

    def is_running(self, path):
        return self.running().lower() == path.lower()

    def listing(self, folder):
        return {k: is_dir for k, (is_dir, _) in self.entries(folder).items()}

    def entries(self, folder):
        """{name: (is a folder, size)}"""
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
            raise Refused("the file sent differs when read back: game not launched")

    def digest(self, path):
        time.sleep(self.pause / 10)
        return self.link().digest(path)

    def copy(self, path, to):
        """keeps a file of the console on the PC, never replacing one"""
        os.makedirs(os.path.dirname(to), exist_ok=True)
        with open(to, "xb") as f:
            self.link().digest(path, f)

    def make(self, folder):
        """creates a folder and those that contain it, if they do not exist"""
        try:
            self.entries(folder)
        except Refused:
            parent = folder.rpartition("\\")[0]
            if parent.count("\\") < 3:      # \\Device\\disk\\partition: cannot be created
                raise
            self.make(parent)
            self.mkdir(folder)
            self.say("folder created:", folder)

    def mkdir(self, folder):
        self.link().ask(f'mkdir name="{folder}"', "200")
        time.sleep(self.pause / 10)

    def put_file(self, path, source, size, digest):
        """like put, without holding the file in memory"""
        try:
            with open(source, "rb") as f:
                self.link().sendfrom(path, f, size)
        finally:
            if self.x and self.x.f.closed:
                self.x = None
        if self.digest(path) != digest:
            raise Refused(f"{base(path)} : differs when read back")

    def launch(self, path):
        """starts a program (never "cold"), then waits for it: the console is unreachable for a while"""
        x = self.link()
        x.s.sendall(f'magicboot title="{path}" directory="{path.rpartition(chr(92))[0]}"\r\n'.encode("latin-1"))
        try:
            x.expect(x.line(), "200")
        except OSError:
            pass
        self.cut()
        self.wait_until(lambda now: now.lower() == path.lower(), f"{base(path)} is not running", 4)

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
        """the game is over: where the console went by itself"""
        return self.wait_until(lambda now: now.lower() != path.lower(), "the game did not close")

    def default_dashboard(self):
        """DashLaunch's Default, only for a game that no longer closes"""
        m = re.search(r"(?mi)^[ \t]*Default[ \t]*=[ \t]*Hdd:(\\[^\r\n]+?\.xex)[ \t]*\r?$", self.get(LAUNCH_INI).decode("latin-1"))
        if not m:
            raise Refused("game stuck, and default dashboard unknown: close the game by hand")
        return r"\Device\Harddisk0\Partition1" + m[1]


class Game:
    """a running test build"""
    KEYS = ("signature", "frames", "shot_want", "shot_done", "address", "bytes", "width", "height", "shot_error", "exit_want", "exit_error")

    def __init__(self, console, path, elf):
        self.c, self.path, self.played = console, path, False
        self.at, self.pad_at = symbol(elf, "xdev_control"), symbol(elf, "xdev_pad")
        if self.control()["signature"] != b"KYCTL01\0":
            raise Refused("the running program is not the build of this ELF")

    def check(self):
        if not self.c.is_running(self.path):
            raise Lost("the game is no longer running")

    def control(self):
        return dict(zip(self.KEYS, struct.unpack(">8s10I", self.c.link().read(self.at, 48))))

    def press(self, steps, pad=1):
        self.played = False         # true once the game was told to play: even a refused press may have acted
        self.check()
        box = Pad(self.c.link(), self.pad_at, self.c.say)
        try:
            return box.send(steps, pad - 1)
        finally:
            self.played = box.triggered

    def press_last(self, steps, pad=1, wait=15):
        """a press that must close the game: true as soon as something else is running"""
        self.check()
        Pad(self.c.link(), self.pad_at, self.c.say).send(steps, pad - 1, wait=False)
        self.c.drop()
        end = time.monotonic() + wait
        while time.monotonic() < end:
            time.sleep(self.c.pause * 3)
            try:
                if not self.c.is_running(self.path):
                    return True
            except OSError:
                self.c.cut()                # unreachable while the program changes
        if pad != 1:                        # says so if the game never read it
            Pad(self.c.link(), self.pad_at, self.c.say).settle()
        return False

    def capture(self, wait=8):
        self.check()
        want = (self.control()["shot_want"] + 1) % 256
        self.c.link().write(self.at + 15, bytes([want]))
        end = time.monotonic() + wait
        while (r := self.control())["shot_done"] != want:
            if time.monotonic() > end:
                raise Refused(f"no picture within {wait} s: loading or stuck (frame {r['frames']})")
            time.sleep(.1)
        if r["shot_error"]:
            raise Refused("capture: " + ERRNO.get(r["shot_error"], str(r["shot_error"])))
        if (r["width"], r["height"], r["bytes"]) != (image.WIDTH, image.HEIGHT, image.BYTES):
            raise Refused("unexpected picture")
        return self.block(r["address"], r["bytes"])

    def frames(self):
        """(frames presented, when it was read). Read until two readings agree: one may fall while the game changes it"""
        n, t = self.control()["frames"], time.monotonic()
        for _ in range(10):
            again, later = self.control()["frames"], time.monotonic()
            if (again - n) % (1 << 32) < 128:       # a mix of two values is off by 256 at least, or goes back
                return n, t
            n, t = again, later
        raise Refused("the game's count of frames makes no sense")

    def rate(self, seconds, steps=(), pad=1):
        """(frames per second, frames.study or None, memory.study or None), noted by the game; the connection is closed during the measurement.
        The presses, if any, are given to the game once the measurement has begun; self.pressed() says what became of them"""
        self.played = False
        self.check()
        a, start = self.frames()
        if steps:
            box = Pad(self.c.link(), self.pad_at, self.c.say)
            try:
                self.begun = box.begin(steps, pad - 1)
            finally:
                self.played = box.triggered
        self.c.drop()
        time.sleep(max(0, start + seconds - time.monotonic()))
        self.c.link()
        b, end = self.frames()
        self.check()
        times, notes = self.times(a, b), self.memory(a, b)
        return (((b - a) % (1 << 32)) / (end - start), None if times is None else frames.study(times, end - start),
                None if notes is None else memory.study(notes))

    def pressed(self, pad=1):
        """(reads of the controller while pressed, whether the presses are over), for those given during rate"""
        r = Pad(self.c.link(), self.pad_at, self.c.say).outcome(self.begun, pad - 1)
        return r["pressed"], r["over"]

    def times(self, a, b):
        """the time of each frame from a to b, b excluded; None, and says why, if the game does not have them"""
        address, count = struct.unpack(">2I", self.c.link().read(self.at + 176, 8))
        if not address or not count:
            self.c.say("frame times: not in this test build, rebuild it to get them")
            return None
        n, first = (b - a) % (1 << 32), a % count
        if n < count:
            head = min(n, count - first)            # the list goes round
            data = self.block(address + 4 * first, 4 * head) + self.block(address, 4 * (n - head))
            if (self.frames()[0] - a) % (1 << 32) < count:      # the game went on: was the start written over?
                return struct.unpack(f">{n}I", data)
        self.c.say(f"frame times: more than the {count} frames that the game keeps, measure for a shorter time")
        return None

    def memory(self, a, b):
        """what the game noted of its memory from frame a to b, b excluded: memory.pick; None, and says why, if it notes nothing"""
        address, count = struct.unpack(">2I", self.c.link().read(self.at + 184, 8))
        if not address or not count:
            self.c.say("memory: not available in this test build, rebuild it to get it")
            return None
        return memory.pick(self.block(address, memory.NOTE.size * count), a, b)

    def block(self, address, size):
        return b"".join(self.c.link().read(address + i, min(65536, size - i)) for i in range(0, size, 65536))

    def leave(self, wait=5):
        """the game closes itself, as when one quits; otherwise the console closes it. True if the exit is clean"""
        self.check()
        want = (self.control()["exit_want"] + 1) % 256
        self.c.link().write(self.at + 48, b"\0")
        end = time.monotonic() + wait
        try:
            self.c.link().write(self.at + 43, bytes([want]))        # it may be gone before the reply
            while time.monotonic() < end:
                time.sleep(self.c.pause / 2)
                if self.control()["signature"] != b"KYCTL01\0" or not self.c.is_running(self.path):
                    break                   # the memory is already another program's
        except (OSError, Refused):          # gone, probably in the middle of a reply
            self.c.cut()
        try:
            self.c.wait_left(self.path)
            return True
        except Refused:
            self.c.say("the game does not close: the console closes it")
            self.c.launch(self.c.default_dashboard())
            return False
