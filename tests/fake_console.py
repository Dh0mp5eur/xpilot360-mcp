"""A fake console over XBDM, whose game is the real PowerPC code (guest, in the folder given as first argument)."""
import atexit, os, re, socket, struct, subprocess, sys, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../pc"))
import console
GUEST = os.path.join(sys.argv[1], "guest"); D = r"\Device\Harddisk0\Partition1\Games\Game"; OMNI = r"\Device\Harddisk0\Partition1\Apps\Omni360\Omni360.xex"; AURORA = r"\Device\Harddisk0\Partition1\Apps\Aurora\Aurora.xex"
XEX = b"XEX2" + bytes(range(256)) * 40


class Fake:
    def __init__(self, port, title=AURORA, crash_after=None, mute=False, two=True, rate=60, letters="", first=0):
        self.port, self.title, self.crash_after, self.mute, self.game, self.boots, self.sent, self.dirs, self.cut = port, title, crash_after, mute, None, [], [], [], None
        self.guest = [str(rate), "1", str(int(two)), letters, str(first)]
        self.ended, self.printed = None, ""        # the last exit code; what the ended games printed
        self.files = {console.LAUNCH_INI: b"[Paths]\r\nBUT_A = \r\nDefault = Hdd:\\Apps\\Omni360\\Omni360.xex\r\n", D + "\\default.xex": b"original", D + "\\config.dat": b"cfg", D + "\\saves\\1.sav": b"one"}
        atexit.register(self.end)       # a test that fails leaves no game behind, on a port the next run needs
        self.l = socket.create_server(("127.0.0.1", port)); threading.Thread(target=self.serve, daemon=True).start()

    def boot(self, path):
        self.boots.append(path); self.end(); self.title = path
        if path.endswith("test.xex"):
            self.files[D + "\\test.log"] = b"started\n"
            self.game = subprocess.Popen(["qemu-ppc", GUEST, str(self.port + 50), *self.guest], stdout=subprocess.PIPE, text=True)
            threading.Thread(target=self.watch, args=(self.game,), daemon=True).start()
            if self.crash_after: threading.Timer(self.crash_after, self.crash).start()

    def crash(self):
        self.files[D + "\\test.log"] += b"[fault] at 82000000\n"; self.game.kill()

    def watch(self, g):
        to = OMNI
        self.printed += g.stdout.read()
        self.ended = g.wait()                   # negative: the signal that ended it
        if self.ended == 0: self.files[D + "\\test.log"] += b"exit: status 0\n"
        if self.game is g: self.title = to; self.game = None

    def end(self):
        g, self.game = self.game, None
        if g: g.kill()

    def serve(self):
        while True:
            try: c, _ = self.l.accept()
            except OSError: return          # the test closed it: a console that no longer answers
            self.one(c); c.close()

    def one(self, c):
        if self.mute: time.sleep(30); return
        f = c.makefile("rb"); c.sendall(b"201- connected\r\n"); mem = None
        for q in f:
            q = q.decode().strip(); m = re.search(r'(?:name|title)="([^"]*)"', q); p = m and m[1]; r = b"200- OK\r\n"
            if q.startswith("xbeinfo"): r = f'202- m\r\ntimestamp=0x0\r\nname="{self.title}"\r\n.\r\n'.encode()
            elif q.startswith("dirlist"):
                s = {}
                for k in self.files:
                    if k.startswith(p + "\\"): a, d, _ = k[len(p) + 1:].partition("\\"); s[a] = (bool(d), 0 if d else len(self.files[k]))
                for k in self.dirs:
                    if k.rpartition("\\")[0] == p: s[k.rpartition("\\")[2]] = (True, 0)
                if not s and p not in self.dirs: c.sendall(b"402- file not found\r\n"); continue
                r = ("202- m\r\n" + "".join(f'name="{k}" sizehi=0x0 sizelo=0x{v[1]:x}{" directory" if v[0] else ""}\r\n' for k, v in s.items()) + ".\r\n").encode()
            elif q.startswith("getfile"): b = self.files[p]; r = b"203- b\r\n" + struct.pack("<I", len(b)) + b
            elif q.startswith("sendfile"):
                up = p.rpartition("\\")[0]
                if up not in self.dirs and not any(k.startswith(up + "\\") for k in self.files): c.sendall(b"402- file not found\r\n"); continue
                if p == self.cut: c.sendall(b"204- go\r\n"); self.cut = None; self.files[p] = f.read(3); return
                n = int(q.split("length=")[1], 16); c.sendall(b"204- go\r\n"); self.files[p] = f.read(n); self.sent.append(p)
            elif q.startswith("mkdir"):
                up = p.rpartition("\\")[0]
                if up in self.dirs or any(k.startswith(up + "\\") for k in self.files): self.dirs.append(p)
                else: r = b"402- file not found\r\n"
            elif q.startswith("magicboot"): c.sendall(r); time.sleep(.05); self.boot(p); return
            elif q.startswith(("getmemex", "setmem")):
                try:
                    if not mem: mem = socket.create_connection(("127.0.0.1", self.port + 50)); mf = mem.makefile("rb"); mf.readline()
                    mem.sendall(q.encode() + b"\r\n"); r = mf.readline()
                    if not r: raise OSError
                    if q.startswith("getmemex"):
                        while True:
                            h = mf.read(2); k = int.from_bytes(h, "little"); r += h + mf.read(k & 0x7FFF)
                            if len(h) < 2: raise OSError
                            if k & 0x8000: break
                except OSError: return
            elif q == "bye": c.sendall(r); return
            c.sendall(r)
