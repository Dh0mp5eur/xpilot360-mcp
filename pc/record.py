"""Writes what succeeds during a session as a scenario, to replay with xbox_run_scenario or `xpilot.py run`.

The file is rewritten after every order, so that nothing is lost if the console or the server stops. The wait before an
order is the time really passed since the last order noted, the assistant's thinking included, cut at CAP seconds;
a wait that was asked for is never shortened. What is refused is not an order: at most a comment.
"""
import os, time

CAP, LEAST = 30, 0.5


def seconds(x):
    return f"{x:.1f}".removesuffix(".0")


class Record:
    def __init__(self, path, game, resumed, say):
        self.path, self.say = path, say
        self.lines = [f'# Recorded from a session with game "{game}", ' + ("RESUMED." if resumed else "started by a launch.")]
        if resumed:
            self.lines.append("# The game was already running: this file does NOT start from the beginning.")
        self.orders = 0
        self.last = time.monotonic()        # end of the last order noted
        self.closer = None                  # the press that may have closed the game

    def _wait(self, start, asked):
        total = start - self.last
        wait = max(min(total, CAP), asked)
        if round(wait, 1) < LEAST:
            return []
        note = f"real time: {seconds(total)} s" if total > wait + .05 else "" if self.orders else "before the first order"
        return [f"wait {seconds(wait)}" + (f"   # {note}" if note else "")]

    def order(self, text, start, asked=0):
        """an order that succeeded, begun at `start` (time.monotonic)"""
        self.alive()
        self.lines += [*self._wait(start, asked), text]
        self.orders += 1
        self.last = time.monotonic()
        self.save()

    def press(self, buttons, start):
        wait = self._wait(start, 0)
        self.order(f"press {buttons}", start)
        self.closer = dict(at=len(self.lines) - 1 - len(wait), wait=wait, buttons=buttons, sent=True, last=False)

    def doubt(self, buttons, start):
        """a press sent to the game but refused, or unanswered: only a comment, until the game is found closed"""
        self.alive()
        self.closer = dict(at=len(self.lines), wait=self._wait(start, 0), buttons=buttons, sent=False, last=False)
        self.lines.append(f"# press not confirmed (refused, or console silent): press {buttons}")
        self.save()

    def comment(self, text):
        self.alive()
        self.lines.append("# " + text)
        self.save()

    def alive(self):
        """the game went on after the last press: that press did not close it"""
        c, self.closer = self.closer, None
        if c and not c["sent"]:
            del self.lines[c["at"]:]
            self.save()

    def gone(self):
        """the game is no longer running: the press just before closed it"""
        c = self.closer
        if c and not c["last"]:
            self.lines[c["at"]:] = [*c["wait"], f"press_last {c['buttons']}"]
            self.orders += not c["sent"]
            c.update(sent=True, last=True)
            self.save()

    def crashed(self):
        """the log shows a crash: it was no way of quitting"""
        c, self.closer = self.closer, None
        if c and c["last"]:
            self.lines[c["at"]:] = [f"# the game crashed after this press: press {c['buttons']}"]
            self.orders -= 1
            self.save()

    def save(self):
        """no file without an order: the reader refuses an empty scenario"""
        try:
            if not self.orders:
                if os.path.exists(self.path):
                    os.remove(self.path)
                return
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path + ".new", "w", encoding="utf-8") as f:
                f.write("\n".join(self.lines) + "\n")
            os.replace(self.path + ".new", self.path)
        except OSError as e:                # a full disk on the PC is not a silent console
            self.say(f"scenario not written: {e}")
