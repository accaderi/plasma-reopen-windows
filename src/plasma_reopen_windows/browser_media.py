"""plasma-reopen-windows: videos through the browser extension.

With the extension "Reopen Windows: videos" in a browser, every video in
every tab is known (the desktop's media list shows one per browser), and
the extension puts each back itself. Without it, nothing here finds
anything and the media list is used as before.
"""

import glob
import json
import os
import socket
import time
from .browser_host import BROWSER_DIRS, NAME, PLAN, RUN
from .config import STATE_DIR, log


def _ask(path, req, timeout=8):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(path)
        s.sendall((json.dumps(req) + "\n").encode())
        data = b""
        while not data.endswith(b"\n"):
            chunk = s.recv(65536)
            if not chunk:
                break
            data += chunk
        return json.loads(data.decode() or "null")
    except (OSError, ValueError):
        return None
    finally:
        s.close()


def hosts():
    """Sockets of the running browsers that have the extension."""
    out = []
    for path in glob.glob(os.path.join(RUN, "browser-*.sock")):
        pid = path.rsplit("-", 1)[-1][:-len(".sock")]
        if pid.isdigit() and os.path.exists("/proc/" + pid):
            out.append(path)
        else:
            try:
                os.remove(path)        # its browser ended without removing it
            except OSError:
                pass
    return out


def main_video(items):
    """A tab's video to save: the playing one, else the largest; none that
    never started (a preview, a video not watched)."""
    items = [i for i in items if not i.get("ad") and (i.get("duration", 0) > 1 or i.get("duration") == -1)]
    started = [i for i in items if not i["paused"] or i["position"] >= 1]
    if not started:
        return None
    return next((i for i in started if not i["paused"]),
                max(started, key=lambda i: i.get("width", 0) * i.get("height", 0)))


def saved_videos(now=None):
    """{browser app: [saved video, ...]} from every browser with the
    extension: per tab its main video, with the page's address."""
    now = time.time() if now is None else now
    out = {}
    for path in hosts():
        ans = _ask(path, {"cmd": "list"})
        if not ans or ans.get("media") is None:
            continue
        app = ans["app"]
        out.setdefault(app, [])
        tabs = {}
        for i in ans["media"]:
            tabs.setdefault((i.get("window"), i["url"]), []).append(i)
        for (win, url), items in tabs.items():
            v = main_video(items)
            if v is None:
                continue
            pos = v["position"] + (0 if v["paused"] else max(0, now - v.get("at", now)))   # it played on since
            out[app].append({"title": v.get("title") or url, "url": url, "app": app,
                             "position": int(pos * 1000000), "status": "Paused" if v["paused"] else "Playing",
                             "live": v.get("duration") == -1 or bool(v.get("live")), "edge": bool(v.get("edge")),
                             "via": "extension"})
    return out


def resume():
    """The sound is on again: saved playing videos that waited for it play now."""
    for path in hosts():
        _ask(path, {"cmd": "resume"})


def installed():
    """The helper is set up for at least one browser (the extension itself
    may still be missing there: then nothing answers, as without it)."""
    home = os.environ.get("PRW_BROWSER_HOME")          # tests
    for d in BROWSER_DIRS.values():
        d = os.path.expanduser(d) if not home else os.path.join(home, os.path.basename(d))
        if os.path.exists(os.path.join(d, "NativeMessagingHosts", NAME + ".json")):
            return True
    return False


def put_back(items, seconds, hold=0):
    """Hand the extension the saved videos to put back (and, for that long,
    to pause videos that start by themselves in tabs nobody clicked in).
    hold: while the sound is off, saved playing videos wait at their moment
    (at most this many seconds, or until resume()), so nothing is missed.
    Written to a file for a browser started after this, and sent to the
    running ones. Returns how many running browsers took it."""
    until = time.time() + seconds
    plan = {"until": until, "hold_until": time.time() + hold if hold else 0, "items": [{"url": m["url"], "title": m["title"], "position": m["position"] / 1000000,
                                       "paused": m["status"] == "Paused", "live": bool(m.get("live")),
                                       "edge": bool(m.get("edge"))}
                                      for m in items]}
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(PLAN, "w") as f:
        json.dump(plan, f)
    took = sum(1 for path in hosts() if (_ask(path, dict(plan, cmd="plan")) or {}).get("ok"))
    if items or took:
        log("videos handed to the browser extension: %d (%s)" % (
            len(items), "; ".join(m["title"][:40] for m in items) or "none, only pausing the ones that start by themselves"))
    return took
