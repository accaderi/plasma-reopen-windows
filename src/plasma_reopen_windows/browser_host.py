"""plasma-reopen-windows: the program the browser extension talks to.

The browser starts it ("native messaging": messages on stdin/stdout, each a
4-byte length and JSON) when the extension "Reopen Windows: videos" starts,
and ends it with the browser. It opens a socket for this tool:

  {"cmd": "list"}                          -> {"media": [...every video in every tab...]}
  {"cmd": "plan", "items": [...], "until": t, "hold_until": t}
                                           -> the extension puts them back (playing ones
                                              wait, paused, until "resume" or hold_until)
  {"cmd": "resume"}                        -> the sound is on again: they play now

At its start it hands the extension the plan a restore wrote before starting
the browser (browser-plan.json), and writes what the extension reports to the
log. Only this user can reach the socket; nothing leaves this computer.
"""

import json
import os
import socket
import struct
import sys
import threading
import time
from .config import STATE_DIR, log

PLAN = os.path.join(STATE_DIR, "browser-plan.json")
RUN = os.environ.get("PRW_RUN_DIR") or os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp",
                                                    "plasma-reopen-windows")
NAME = "org.plasma_reopen_windows.browser"       # the extension asks the browser for this name
# where each browser looks for the helper's description (installed by install.sh)
BROWSER_DIRS = {"google-chrome": "~/.config/google-chrome", "chromium-browser": "~/.config/chromium",
                "brave-browser": "~/.config/BraveSoftware/Brave-Browser", "vivaldi-stable": "~/.config/vivaldi",
                "microsoft-edge": "~/.config/microsoft-edge"}


def browser_app(pid=None):
    """The browser's app id (as its windows have it), from the program that started this."""
    try:
        exe = os.readlink("/proc/%d/exe" % (pid or os.getppid()))
    except OSError:
        return "browser"
    for part, app in (("/google/chrome", "google-chrome"), ("chromium", "chromium-browser"),
                      ("brave", "brave-browser"), ("vivaldi", "vivaldi-stable"), ("/msedge", "microsoft-edge")):
        if part in exe:
            return app
    return os.path.basename(exe)


class Host:
    def __init__(self, inp=None, out=None):
        self.inp = inp or sys.stdin.buffer
        self.out = out or sys.stdout.buffer
        self.lock = threading.Lock()
        self.waiting = {}          # request id -> [event, answer]
        self.next_id = 1
        self.app = browser_app()

    def send(self, msg):
        data = json.dumps(msg).encode()
        with self.lock:
            self.out.write(struct.pack("<I", len(data)) + data)
            self.out.flush()

    def read(self):
        head = self.inp.read(4)
        if len(head) < 4:
            return None
        n = struct.unpack("<I", head)[0]
        return json.loads(self.inp.read(n).decode())

    def ask(self, msg, timeout=5):
        """A request to the extension, and its answer (None if it does not answer)."""
        with self.lock:
            rid = self.next_id
            self.next_id += 1
        ev = threading.Event()
        self.waiting[rid] = [ev, None]
        self.send(dict(msg, id=rid))
        ev.wait(timeout)
        return self.waiting.pop(rid, [None, None])[1]

    def from_extension(self, msg):
        if msg.get("type") == "log":
            log("%s extension: %s" % (self.app, msg.get("text", "")))
        elif msg.get("id") in self.waiting:
            self.waiting[msg["id"]][1] = msg
            self.waiting[msg["id"]][0].set()

    def give_plan(self):
        """The plan a restore wrote before it started the browser."""
        try:
            with open(PLAN) as f:
                plan = json.load(f)
        except (OSError, ValueError):
            return
        if plan.get("until", 0) > time.time():
            self.send({"type": "plan", "id": 0, "items": plan.get("items", []), "until": plan["until"],
                       "hold_until": plan.get("hold_until", 0)})

    def client(self, conn):
        with conn:
            conn.settimeout(10)
            try:
                req = json.loads(conn.makefile().readline() or "{}")
            except (OSError, ValueError):
                return
            if req.get("cmd") == "list":
                ans = self.ask({"type": "list"})
                out = {"app": self.app, "media": ans.get("media", []) if ans else None}
            elif req.get("cmd") == "plan":
                ans = self.ask({"type": "plan", "items": req.get("items", []), "until": req.get("until", 0),
                                "hold_until": req.get("hold_until", 0)})
                out = {"app": self.app, "ok": bool(ans)}
            elif req.get("cmd") == "resume":
                out = {"app": self.app, "ok": bool(self.ask({"type": "resume"}))}
            else:
                out = {"error": "unknown command"}
            try:
                conn.sendall((json.dumps(out) + "\n").encode())
            except OSError:
                pass

    def serve(self, path):
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(path)
        os.chmod(path, 0o600)
        srv.listen(4)
        while True:
            conn, _ = srv.accept()
            threading.Thread(target=self.client, args=(conn,), daemon=True).start()

    def run(self):
        os.makedirs(RUN, mode=0o700, exist_ok=True)
        path = os.path.join(RUN, "browser-%s-%d.sock" % (self.app, os.getpid()))
        threading.Thread(target=self.serve, args=(path,), daemon=True).start()
        self.give_plan()
        try:
            while True:
                msg = self.read()
                if msg is None:
                    break
                self.from_extension(msg)
        finally:
            try:
                os.remove(path)
            except OSError:
                pass


def main():
    # stdout is the channel to the browser: anything printed there (log()
    # prints too) ends the connection (measured 2026-11-29: Chrome read the
    # first log line as a message 1.7 GB long and closed the helper)
    channel = sys.stdout.buffer
    sys.stdout = sys.stderr
    Host(out=channel).run()
