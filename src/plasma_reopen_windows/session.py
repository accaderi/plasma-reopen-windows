"""plasma-reopen-windows: saving and restoring a session."""

import configparser
import fnmatch
import json
import os
import subprocess
import time
import urllib.parse
import xml.etree.ElementTree as ET
from .apps import CLOSE_ONLY, FIREFOX, ORDER, close_only_apps, end_app, firefox_profiles, app_kind, app_name, find_desktop, ignored, konsole_tabs, launch_spec, quit_app, real_path, relaunch, user_pids, wait_closed
from .browsers import BROWSER_APPS, CHROME_DIRS, bring_tab_to_front, live_tabs, match_titles, session_windows, tab_overlap, window_tabs, window_title
from .audio import chosen_sink, mute_outputs, set_sound_output, unmute_outputs, wait_for_quiet
from .config import CFG, STATE, app_rule, log, notify, progress, rule_setting, seconds, setting
from .kwin import JS_PLACE, JS_RAISE, KWin
from .media import Media, Unknown, mpris_players, same_video, similar, watch_later
from .screens import annotate, target_geometry

DOLPHIN = {"org.kde.dolphin", "dolphin"}


# ---- save --------------------------------------------------------------------
def snapshot(kw, only=None):
    """Everything about the open apps, without closing anything: windows (with
    their monitor), Konsole tabs, files open in players, videos, sound output."""
    snap = kw.windows()
    wins = [w for w in snap["windows"] if not ignored(w["app"])]
    if only:
        wins = [w for w in wins if w["app"] in only or app_kind(w["app"]) in only]
    annotate(wins, snap["screens"])
    apps = {}
    for w in sorted(wins, key=lambda w: w["stack"]):
        apps.setdefault(w["app"], []).append(w)
    konsole, busy = {}, []
    for w in apps.get("org.kde.konsole", []):
        if w["pid"] not in konsole:
            tabs, b = konsole_tabs(kw, w["pid"])
            konsole[w["pid"]] = tabs or []
            busy += b
    players = mpris_players(kw.bus)
    app_of = {w["pid"]: w["app"] for w in wins}
    media = [dict({k: p[k] for k in ("title", "position", "status")}, app=app_of.get(p["pid"]),
                  live=p.get("live", False))
             for p in players if p["title"] and p["status"] in ("Playing", "Paused")]
    # browsers with the extension: every video of every tab, with its page
    # (the desktop's list has one per browser, the one started last)
    from .browser_media import saved_videos
    ext = saved_videos()
    if ext:
        media = [m for m in media if m["app"] not in ext and not any(
            same_video(m["title"], e["title"]) for es in ext.values() for e in es)] + sum(ext.values(), [])
    from .profiles import one_per_video
    media = one_per_video(media)          # the browser integration reports videos a second time
    files = {}                    # files open in media players (VLC ...), per process
    for p in players:
        if p["url"].startswith("file://") and p["pid"]:
            files.setdefault(p["pid"], []).append(real_path(urllib.parse.unquote(p["url"][7:])))
    from .reopen import details
    ff = {app: sorted({d for w in ws for d in firefox_profiles(w["pid"])}) for app, ws in apps.items() if app in FIREFOX}
    return {"snap": snap, "wins": wins, "apps": apps, "konsole": konsole, "busy": busy,
            "media": media, "files": files, "sound": chosen_sink(), "details": details(kw.bus, wins, files),
            "tabs": window_tabs(kw.bus, apps, ff)}


def close_apps(kw, apps, konsole, files, what="Shutdown", undo=relaunch):
    """Quit apps as a whole, in a safe order. Returns their launch specs, or None
    if one did not close (then undo starts the ones closed so far again)."""
    launches = []
    timeout = int(CFG.get("close_timeout"))
    for n, app in enumerate(sorted(apps, key=lambda a: ORDER[app_kind(a)])):
        name = app_name(find_desktop(app, apps[app][0]) or app)
        own = app_rule(app, "close")
        limit = timeout if own is None else own
        progress("closing %s (%s)" % (name, setting("close_timeout") if own is None
                                      else rule_setting(name, "close", own)), n, len(apps))
        kind, ws = app_kind(app), apps[app]
        launch = launch_spec(app, kind, ws, konsole, files)
        pids = quit_app(kw, app, kind, ws)
        if not wait_closed(kw, app, kind, ws, pids, limit):
            log("cancelled: %s did not close within %d s" % (app, limit))
            notify("%s cancelled" % what, "%s did not close (maybe it asks to save something). "
                   "Close it yourself, then try again. Reopening the apps closed so far." % app, critical=True)
            undo(launches + [launch] if launch and undo is not relaunch else launches)
            return None
        log("closed %s" % app)
        if launch:
            launches.append(launch)
        else:
            log("no desktop file for %s, it will not be started again" % app)
    return launches


def close_apps_remote(kw, st, remote):
    """Like close_apps, but an app that stays open does not end the shutdown:
    the others are closed first, then all open ones are listed together and
    somebody decides from outside (remote.py). An app started twice is listed
    twice, one entry per process. None if cancelled (then what was closed is
    back in its place)."""
    apps, konsole, files = st["apps"], st["konsole"], st["files"]
    launches, still = [], {}
    timeout = int(CFG.get("close_timeout"))
    for app in sorted(apps, key=lambda a: ORDER[app_kind(a)]):
        own = app_rule(app, "close")
        kind, ws = app_kind(app), apps[app]
        launch = launch_spec(app, kind, ws, konsole, files)
        pids = quit_app(kw, app, kind, ws)
        if wait_closed(kw, app, kind, ws, pids, timeout if own is None else own):
            log("closed %s" % app)
        else:
            log("remote: %s stays open" % app)
            for pid in pids:
                mine = [w for w in ws if w["pid"] == pid]
                still[app if len(pids) == 1 else "%s:%s" % (app, pid)] = (app, kind, mine, [pid])
        if launch:
            launches.append(launch)

    def look():
        """The apps that are open now (somebody may have answered at the screen)."""
        for key in [k for k, (app, kind, ws, pids) in still.items() if wait_closed(kw, app, kind, ws, pids, 0.1)]:
            log("closed %s" % key)
            del still[key]
        return set(still)

    while look():
        chosen = remote.decide([dict(blocker(app, ws), app=key) for key, (app, _, ws, _) in still.items()], look)
        if chosen is None:
            log("cancelled from outside, or no answer")
            remote.tell("reopening")
            put_back(kw, st, launches)
            return None
        for key in chosen & set(still):
            log("remote: ending %s as decided" % key)
            end_app(still[key][3])
    return launches


def put_back(kw, st, launches):
    """After a cancelled shutdown: start the closed apps again, with every
    window in its place, like at login. An app started several times, of which
    one is still open, is started once for each of the closed ones."""
    open_now = {w["id"] for w in kw.windows()["windows"]}
    gone = [w for w in st["wins"] if w["id"] not in open_now]
    specs = []
    for launch in launches:
        app = launch["app"]
        if not any(w["app"] == app and w["id"] in open_now for w in st["wins"]):
            specs.append(launch)
            continue
        for pid in sorted({w["pid"] for w in gone if w["app"] == app}):
            mine = [w for w in gone if w["app"] == app and w["pid"] == pid]
            specs.append(launch_spec(app, app_kind(app), mine, st["konsole"], st["files"]))
    if not specs:
        return
    apps = {w["app"] for w in gone}
    log("putting back %d apps, %d windows" % (len(specs), len(gone)))
    bring_back(kw, specs, gone, open_now, placement_for({"windows": gone}),
               media_items=[m for m in st["media"] if m.get("app") in apps], sound=st["sound"],
               pause_unknown=True, login=True)


def blocker(app, wins):
    """One app that stays open, for the question. With the window titles, since
    unsaved work is lost if it is ended; not for browsers (private pages)."""
    titles = [] if app in BROWSER_APPS else sorted({w.get("caption", "")[:60] for w in wins} - {""})
    return {"app": app, "name": app_name(find_desktop(app, wins[0]) or app),
            "why": "did not close, maybe it asks to save something" + (": " + ", ".join(titles) if titles else "")}


def busy_message(busy):
    return ", ".join("%s in %s" % (prog, cwd) for cwd, prog in busy)


def do_save(only=None, yes=False, remote=None):
    """Save the session and close the apps. yes: without the question on the
    screen; remote: decisions about apps that stay open come from outside."""
    kw = KWin()
    st = snapshot(kw, only)
    apps = st["apps"]
    if st["busy"] and remote:
        # nothing is closed yet: leaving it like this costs nothing
        log("remote: programs running in Konsole: " + busy_message(st["busy"]))
        if not remote.decide([{"app": "org.kde.konsole", "name": "Konsole",
                               "why": "still running: " + busy_message(st["busy"])}]):
            log("cancelled from outside, or no answer")
            return None
    elif st["busy"]:
        msg = busy_message(st["busy"])
        log("cancelled: programs running in Konsole: " + msg)
        notify("Shutdown cancelled", "Programs are still running in Konsole: %s. "
               "Finish or stop them, then try again." % msg, critical=True)
        return None

    if CFG.get("confirm") == "yes" and only is None and not yes and not remote:
        names = ", ".join(sorted(app_name(find_desktop(a, apps[a][0]) or a) for a in apps)) or "no apps"
        r = subprocess.run(["kdialog", "--title", "Reopen windows", "--yesno",
                            "Close all apps, save the session and continue?\n\nOpen: %s" % names],
                           check=False)
        if r.returncode != 0:
            log("cancelled by the user")
            return None

    for m in st["media"]:
        log("media: \"%s\" %s at %d s" % (m["title"][:50], m["status"].lower(), m["position"] // 1000000))
    if st["sound"]:
        log("sound output: %s" % (st["sound"]["description"] or st["sound"]["name"]))

    if only is None:
        left = close_only_apps(kw, int(CFG.get("close_timeout")))
        while left and remote:
            shots = [w for w in kw.windows()["windows"] if w["app"] == left]
            if not shots:
                break
            if not remote.decide([blocker(left, shots)]):
                log("cancelled from outside, or no answer")
                return None
            end_app(user_pids(CLOSE_ONLY[left]))
            left = close_only_apps(kw, int(CFG.get("close_timeout")))
        if left and not remote:
            log("cancelled: %s did not close" % left)
            notify("Shutdown cancelled", "%s did not close (maybe a screenshot is not saved). "
                   "Close it yourself, then try again." % app_name(left), critical=True)
            return None

    notify("Saving session", "Closing %d apps…" % len(apps))
    log("saving: " + ", ".join("%s (%d)" % (a, len(ws)) for a, ws in apps.items()))
    for w in st["wins"]:            # the pages of each browser window (matched by them after a restart)
        t = st["tabs"].get(w["id"])
        if t:
            w.update(urls=t["urls"], active=t["active"])
        shown = st.get("details", {}).get(w["id"], {})
        if shown.get("folders"):    # Dolphin brings back only the window closed last
            w.update({k: shown[k] for k in ("folders", "split") if k in shown})
    if remote:
        launches = close_apps_remote(kw, st, remote)
    else:
        launches = close_apps(kw, apps, st["konsole"], st["files"], undo=lambda done: put_back(kw, st, done))
    if launches is None:
        return None

    state = {"saved": time.time(), "outputs": st["snap"]["outputs"], "screens": st["snap"]["screens"],
             "launch": launches, "windows": st["wins"], "media": st["media"], "sound": st["sound"]}
    write_json(STATE, state)
    log("saved %d apps, %d windows to %s" % (len(launches), len(st["wins"]), STATE))
    return state


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(path + ".tmp", path)


# ---- restore -----------------------------------------------------------------
def strip_caption(c):
    for sep in (" — ", " - "):
        if sep in c:
            c = c.rsplit(sep, 1)[0]
    return c.strip().lower()


RWP_DIR = os.path.expanduser("~/.local/share/kwin/scripts/rememberwindowpositions")


def rwp_config():
    """Settings of the KWin script "Remember Window Positions", or None when it
    is off: its mode and app lists (yours from kwinrc, else its defaults)."""
    kwinrc = configparser.ConfigParser(strict=False, interpolation=None)
    kwinrc.optionxform = str
    kwinrc.read(os.path.expanduser("~/.config/kwinrc"))
    if kwinrc.get("Plugins", "rememberwindowpositionsEnabled", fallback="false") != "true":
        return None
    cfg = {"restoreType": "2", "blacklist": "", "whitelist": ""}
    try:
        for e in ET.parse(os.path.join(RWP_DIR, "contents/config/main.xml")).getroot().iter():
            if e.tag.endswith("entry") and e.get("name") in cfg:
                d = [c for c in e if c.tag.endswith("default")]
                if d:
                    cfg[e.get("name")] = d[0].text or ""
    except (OSError, ET.ParseError):
        pass
    for key in cfg:
        v = kwinrc.get("Script-rememberwindowpositions", key, fallback=None)
        if v is not None:
            cfg[key] = v.replace("\\n", "\n")
    return {"type": int(cfg["restoreType"] or 2),
            "black": [l.strip() for l in cfg["blacklist"].splitlines() if l.strip()],
            "white": [l.strip() for l in cfg["whitelist"].splitlines() if l.strip()]}


def rwp_handles(rwp, w, count):
    """Does "Remember Window Positions" place this window itself?
    Its modes: 0 all apps, 1 apps with several windows, 2 all but its blacklist,
    3 only its whitelist."""
    names = {w.get("cls", ""), w.get("app", "")} - {""}
    listed = lambda lst: any(fnmatch.fnmatch(n, pat) for n in names for pat in lst)
    if rwp["type"] == 0:
        return True
    if rwp["type"] == 1:
        return count > 1
    if rwp["type"] == 3:
        return listed(rwp["white"])
    return not listed(rwp["black"])


def placement_for(state):
    """Which saved windows this tool places: all, none, or (auto, with
    "Remember Window Positions" on) only the apps that script leaves alone."""
    mode = CFG.get("place_windows")
    if mode == "no":
        return set()
    every = {app for app in (w["app"] for w in state["windows"])}
    if mode == "yes":
        return every
    rwp = rwp_config()
    if rwp is None:
        return every
    count = {}
    for w in state["windows"]:
        count[w["app"]] = count.get(w["app"], 0) + 1
    mine = {w["app"] for w in state["windows"] if not rwp_handles(rwp, w, count[w["app"]])}
    log("\"Remember Window Positions\" places %s; this tool places %s" % (
        ", ".join(sorted(every - mine)) or "nothing", ", ".join(sorted(mine)) or "nothing"))
    return mine


def do_restore(state=None):
    if state is None:
        if not os.path.exists(STATE):
            return
        with open(STATE) as f:
            state = json.load(f)
        os.replace(STATE, STATE + ".restored")
    age = (time.time() - state["saved"]) / 86400
    if age > float(CFG.get("max_age_days")):
        log("saved session is %.0f days old, not restored" % age)
        return
    log("restoring %d apps" % len(state["launch"]))
    kw = KWin()
    before = {w["id"] for w in kw.windows()["windows"]}
    bring_back(kw, state["launch"], state["windows"], before, placement_for(state),
               media_items=state.get("media", []), sound=state.get("sound"), pause_unknown=True, login=True)
    notify("Session restored", "%d apps started again" % len(state["launch"]))
    from . import autosave
    autosave.after("after the restore at login")


def bring_back(kw, launches, windows, ignore_ids, move, media_items=(), sound=None,
               timeout=None, settle=None, strict_ids=(), fixed=None, pause_unknown=False, login=False):
    """Start apps, then put windows in place (matched by app and title), seek
    and pause videos, select the sound output, and restore the stacking order.
    ignore_ids: windows that must not be matched (already open before)."""
    # videos of a browser with the extension: it puts them back itself, and
    # pauses the ones that start by themselves in tabs nobody clicked in
    by_ext = [m for m in media_items if m.get("via") == "extension"]
    from .browser_media import installed, put_back, resume
    # playing ones wait, paused at their moment, while the sound is off
    # (measured 2026-11-29: a live stream ran on silently for half a minute)
    waiting = any(m["status"] == "Playing" for m in by_ext)
    media = Media(kw.bus, [m for m in media_items if m.get("via") != "extension"])
    # videos that start by themselves but were not saved: paused (watched for a while,
    # a background tab can start late)
    watch = int(CFG.get("video_watch"))
    unknown = Unknown(kw.bus, [m["title"] for m in media_items]) \
        if pause_unknown and CFG.get("pause_unknown_videos") == "yes" and watch > 0 else None
    # Videos start playing as soon as their tab loads, before they can be
    # paused again (saved ones put back, unknown ones paused): keep the sound
    # off until then (at most mute_max).
    if settle is None:
        settle = seconds("window_wait")
    muting = media.pending() or bool(unknown and launches) or waiting
    if by_ext or (installed() and pause_unknown and CFG.get("pause_unknown_videos") == "yes"):
        put_back(by_ext, int(CFG.get("video_late")) or seconds("video_wait"),
                 # a fallback: resume() normally comes when the sound is on again
                 hold=seconds("mute_max") + 60 if muting and waiting else 0)
    if muting and login:
        wait_for_quiet()          # let the login sound finish
    muted = mute_outputs() if muting else []
    placer, own = None, set()
    if login:
        launches, own = dolphin_windows(kw, launches, windows)
    try:
        relaunch(launches, kw)
        unmute_at = time.time() + seconds("mute_max")      # counted from when all apps are started
        started = time.time()
        sound_until = 0                   # set when everything else is done
        watch_until = time.time() + watch if unknown else 0
        # they start within seconds (and the browser's saved playing videos are
        # put back, waiting, within seconds of its start)
        quiet_until = time.time() + min(watch, 12) if (unknown and launches) or waiting else 0
        placer = Placer(kw, {"windows": windows}, set(ignore_ids), move=move, strict_ids=strict_ids, fixed=fixed)
        placer.force |= own
        end = time.time() + (timeout or int(CFG.get("restore_timeout")))
        while time.time() < end:
            if sound and set_sound_output(sound):
                sound = None
            if muting:
                muted += mute_outputs(quiet=True)     # monitors that woke up late
            media.step()
            if unknown:
                unknown.step()
            if muting and ((not media.pending() and time.time() > quiet_until) or time.time() > unmute_at):
                unmute_outputs(muted)
                muted, muting = [], False
                if waiting:
                    resume()
                    waiting = False
            placer.step()
            # A saved video whose tab never appears (Chrome loads a window's
            # other tabs only when they are shown) is waited for until
            # video_wait after the last window appeared, not the whole time
            # limit (measured 2026-11-25: a Reload waited 2 minutes for one);
            # one whose window is not coming is not waited for at all (its
            # window is opened again, and the video put back then)
            media_until = max(placer.last_match, started) + seconds("video_wait")
            gone = [strip_caption(c["caption"]) for c in placer.given_up()]
            media_waits = time.time() < media_until and any(
                not any(similar(m["title"], g) >= 0.6 for g in gone) for m in media.todo)
            windows_done = not placer.waiting() or time.time() - placer.last_match > placer.settle(settle)[0]
            # the sound output's monitor may still be waking up: waited for
            # sound_wait once the windows and videos are done
            if sound and not media_waits and windows_done and time.time() > watch_until:
                sound_until = sound_until or time.time() + seconds("sound_wait")
                if time.time() > sound_until:
                    set_sound_output(sound, final=True)
                    sound = None
            report_wait(placer, media, len(windows) + len(fixed or {}), end, settle,
                        unmute_at if muting else 0, watch_until, media_until if media_waits else 0,
                        sound_until if sound else 0)
            # done, or no further window for a while (an app may open fewer windows)
            if not sound and not media_waits and time.time() > watch_until and windows_done:
                break
            time.sleep(1.5 if launches else 0.4)
        if login:
            reopen_lost(kw, placer, launches)
        if sound:
            set_sound_output(sound, final=True)
    finally:
        unmute_outputs(muted)
        if waiting:
            resume()
    media.report()
    # given up only for now: a tab Chrome loads when it is shown can start its
    # video minutes later (videos of windows given up came back with them)
    watch_later(media.todo)
    if unknown:
        unknown.report()
    if placer:
        placer.report()
        if CFG.get("restore_stacking") == "yes":
            time.sleep(2 if launches else 0.3)    # let other scripts finish placing windows first
            placer.restack()
    return placer




def dolphin_windows(kw, launches, windows):
    """Dolphin itself brings back one window, and only when no other one is
    open: with more, each is opened with its folders. Returns the launches and
    the ids of these saved windows."""
    from .dolphin import PREFIX
    from .konsole import services
    from .reopen import command
    out, own = [], set()
    for launch in launches:
        app = launch["app"]
        wins = [w for w in windows if w["app"] == app]
        if app not in DOLPHIN or "cmd" in launch or not all(w.get("folders") for w in wins) or \
                (len(wins) < 2 and not services(kw.bus, PREFIX)):
            out.append(launch)
        elif not own:                # (once: put_back has a launch for every process)
            specs = [command(w, launch.get("desktop") or app) for w in wins]
            if all(specs):
                out += specs
                own = {w["id"] for w in wins}
            else:
                out.append(launch)
    return out, own


def reopen_lost(kw, placer, launches, wait=30):
    """Open again, with their pages or folders, the windows the browser or
    Dolphin did not restore itself, and place them."""
    from .reopen import command
    lost = placer.lost()
    specs = []
    for c in lost:
        desktop = next((l.get("desktop") for l in launches if l["app"] == c["app"]), None) or c["app"]
        spec = command(c, desktop)
        if spec:
            specs.append(spec)
            placer.force.add(c.get("id"))
    if not specs:
        return
    log("%d window%s did not come back; opening %s again: %s" % (
        len(specs), "s" if len(specs) > 1 else "", "it" if len(specs) == 1 else "them",
        "; ".join(c["caption"][:40] for c in lost)))
    progress("opening %d window%s again" % (len(specs), "s" if len(specs) > 1 else ""))
    relaunch(specs, kw)
    end = time.time() + wait
    while time.time() < end and any(c in sum(placer.todo.values(), []) for c in lost):
        placer.step()
        time.sleep(1)


def report_wait(placer, media, total, end, settle, unmute_at, watch_until, media_until=0, sound_until=0):
    """What bring_back is waiting for, for the progress bar (settings app or
    desktop): each wait names the setting that decides how long it is."""
    now = time.time()
    placed = len(placer.matched)
    videos = "%d video%s" % (len(media.todo), "s" if len(media.todo) > 1 else "")

    def limit(until, key):            # the time limit, unless the overall one comes first
        return (end, "restore_timeout") if end < until else (until, key)
    if media.todo and unmute_at:
        until, key = limit(unmute_at, "mute_max")
        progress("putting %s back at its place, sound off meanwhile (%s)" % (videos, setting(key)), until=until)
    elif placer.waiting():
        browsers = placer.browser_until()
        if browsers and browsers < placer.last_match + settle:
            until, key = limit(browsers, "browser_wait")
        else:
            wait, app = placer.settle(settle)
            until, key = limit(placer.last_match + wait, "window_wait")
            if app and key == "window_wait":
                name = app_name(app)
                progress("waiting for windows: %d of %d in place (%s)" % (
                    placed, total, rule_setting(name, "window", wait)), placed, total, until=until)
                return
        progress("waiting for windows: %d of %d in place (%s)" % (placed, total, setting(key)), placed, total,
                 until=until)
    elif media_until > now:
        until, key = limit(media_until, "video_wait")
        progress("waiting for %s to appear (%s)" % (videos, setting(key)), until=until)
    elif watch_until > now:
        progress("watching for videos that start by themselves (%s)" % setting("video_watch"), until=watch_until)
    elif sound_until > now:
        progress("waiting for the sound output, its monitor may still wake up (%s)" % setting("sound_wait"),
                 until=sound_until)
    else:
        progress("windows in place", placed, total)


class Placer:
    """Match new windows to saved ones (same app, most similar title), move them
    (if move) and, at the end, stack them in the saved order."""

    def __init__(self, kw, state, ignore_ids, move=(), strict_ids=(), fixed=None):
        """move: the app ids whose windows are moved; the others are only
        matched (for the stacking order)."""
        self.kw, self.ignore, self.move = kw, ignore_ids, move
        # windows that were open before: matched only when the title fits, never
        # "the remaining window of that app" (that is for freshly started apps)
        self.strict = set(strict_ids)
        self.matched = []    # (saved window, new window id)
        self.last_match = time.time()
        self.first_seen = {}  # app -> when its first window was matched
        self.todo = {}
        for w in state["windows"]:
            self.todo.setdefault(w["app"], []).append(w)
        self.seen = {}       # window id -> passes seen without a good match
        # pairs decided beforehand (window id -> saved window): placed at once
        self.fixed = dict(fixed or {})
        self.ignore |= set(self.fixed)
        self.front = {}      # window id -> saved window whose front tab is brought back
        self.force = set()   # saved window ids placed by this tool in any case (opened again by it)

    def pages_now(self, w, cache):
        """The pages of a browser window open now (from the browser's session
        file, by the window title), or None if not known."""
        if w["app"] not in BROWSER_APPS:
            return None
        if w["app"] not in cache:
            ff = sorted(firefox_profiles(w["pid"])) if w["app"] in FIREFOX and w["pid"] > 0 else []
            cache[w["app"]] = session_windows(w["app"], ff)
        hit = match_titles([w["caption"]], list(cache[w["app"]]))[0]
        return hit["urls"] if hit else None

    def by_pages(self, w, cands, cache):
        """(overlap, index, pages now) of the saved window with most of the
        same pages; pages now is None when they are not known (no saved pages
        to compare, or the browser has not written the window yet)."""
        if not any(c.get("urls") for c in cands):
            return 0.0, 0, None
        urls = self.pages_now(w, cache)
        if urls is None:
            return 0.0, 0, None
        if not urls:                     # known to have no pages (a New Tab window)
            return 0.0, 0, []
        return max((tab_overlap(c.get("urls", []), urls), i) for i, c in enumerate(cands)) + (urls,)

    def step(self):
        if self.front:
            self.fronts()
        if not self.todo and not self.fixed:
            return
        snap = self.kw.windows()
        moves = {}
        if self.fixed:
            for w in snap["windows"]:
                c = self.fixed.pop(w["id"], None)
                if c:
                    self.matched.append((c, w["id"]))
                    if c["app"] in self.move:
                        moves[w["id"]] = self.target(c, snap)
                        log("placing %s \"%s\" as \"%s\" (chosen)" % (w["app"], w["caption"][:40], c["caption"][:40]))
            self.fixed = {}
        cache = {}
        for w in snap["windows"]:
            if w["id"] in self.ignore or w["app"] not in self.todo:
                continue
            cands = self.todo[w["app"]]
            self.seen[w["id"]] = self.seen.get(w["id"], 0) + 1
            # (same titles: windows opened again by this tool appear in order)
            score, i = max(((similar(strip_caption(w["caption"]), strip_caption(c["caption"])), i)
                            for i, c in enumerate(cands)),
                           key=lambda m: (m[0], -m[1] if cands[m[1]].get("id") in self.force else m[1]))
            how, weak = "match %.2f" % score, score < 0.6
            if score < 0.6:
                # A browser window whose front tab is not the saved one (Chrome
                # puts "What's New" in front after an update: measured
                # 2026-11-25): matched by its pages
                overlap, j, urls = self.by_pages(w, cands, cache)
                if overlap >= 0.5:
                    score, i, how = 1.0, j, "by its pages, %d %%" % (overlap * 100)
                    self.front[w["id"]] = cands[j]
                elif urls is not None:
                    # A window opened meanwhile (by you) has none of the saved
                    # pages: never taken for a saved window that it shares none with
                    ok = [k for k, c in enumerate(cands) if not c.get("urls") or tab_overlap(c["urls"], urls) > 0]
                    if not ok:
                        continue
                    score, i = max((similar(strip_caption(w["caption"]), strip_caption(cands[k]["caption"])), k)
                                   for k in ok)
                    how = "match %.2f" % score
                elif any(c.get("urls") for c in cands) and w["app"] in BROWSER_APPS:
                    # its pages are not written yet (the browser saves with a
                    # delay): wait longer before taking the remaining one
                    if self.seen[w["id"]] < 12:
                        continue
            # Titles fill in after loading; wait a few passes for a good match
            if score < 0.6 and (w["id"] in self.strict or self.seen[w["id"]] < 4):
                continue
            c = cands.pop(i)
            if not cands:
                del self.todo[w["app"]]
            self.ignore.add(w["id"])
            self.matched.append((c, w["id"]))
            self.last_match = time.time()
            self.first_seen.setdefault(c["app"], self.last_match)
            # not recognized by its title: "Remember Window Positions" (which
            # goes by the title) has not placed it either
            if c["app"] not in self.move and not weak and c.get("id") not in self.force:
                continue
            moves[w["id"]] = self.target(c, snap)
            log("placing %s \"%s\" as \"%s\" (%s)" % (w["app"], w["caption"][:40], c["caption"][:40], how))
        if moves:
            self.kw.run(JS_PLACE % json.dumps(moves))

    def given_up(self):
        """Saved windows no longer waited for: a browser restores all its
        windows at once, so the ones missing 8 s after its first one are not
        coming (measured 2026-11-26: 30 s were spent waiting for them and for
        a video in one of them); they are opened again from their pages. The
        same for Dolphin, which restores only the window closed last."""
        now = time.time()
        return [c for app, cands in self.todo.items() if app in BROWSER_APPS | DOLPHIN
                and now - self.first_seen.get(app, now) > seconds("browser_wait") for c in cands]

    def browser_until(self):
        """When the browsers' missing windows are given up (0: none waited for)."""
        times = [self.first_seen[app] + seconds("browser_wait") for app in self.todo
                 if app in BROWSER_APPS | DOLPHIN and app in self.first_seen]
        return max(times) if times else 0

    def settle(self, general):
        """How long to wait for one more window: the general time, or longer
        while an app with its own (app_rules window=) still has windows to
        come. Returns (seconds, that app or None)."""
        best = (general, None)
        for c in self.waiting():
            own = app_rule(c["app"], "window")
            if own is not None and own > best[0]:
                best = (own, c["app"])
        return best

    def waiting(self):
        """Saved windows still expected to appear by themselves."""
        gone = self.given_up()
        return [c for cands in self.todo.values() for c in cands if not any(c is g for g in gone)]

    def fronts(self):
        """Bring the saved front tab to the front again in windows matched by
        their pages (also lets its video load, to be put back at its place)."""
        for wid, c in list(self.front.items()):
            if bring_tab_to_front(self.kw.bus, window_title(c["caption"])):
                log("brought \"%s\" to the front again" % c["caption"][:50])
                del self.front[wid]

    def lost(self):
        """Saved Dolphin windows that did not come back, and saved browser
        windows that did not and whose pages are not open anywhere: the
        browser lost them (it writes its session with a delay, and a window
        opened shortly before the restart is missing)."""
        out = []
        for app, cands in self.todo.items():
            if app in DOLPHIN:
                out += [c for c in cands if c.get("folders")]
                continue
            if app not in CHROME_DIRS:       # (Firefox: its session file needs the profile)
                continue
            open_now = [u for f in session_windows(app) for u in f["urls"]]
            out += [c for c in cands if c.get("urls") and tab_overlap(c["urls"], open_now) == 0
                    and not live_tabs(self.kw.bus, window_title(c["caption"]))]
        return out

    @staticmethod
    def target(c, snap):
        return {"geometry": target_geometry(c, snap.get("screens", [])),
                "desktops": c["desktops"], "maximize": c["maximize"], "fullscreen": c["fullscreen"],
                "keepAbove": c["keepAbove"], "minimized": c["minimized"]}

    def restack(self):
        progress("putting the windows in their saved order")
        order = [wid for c, wid in sorted(self.matched, key=lambda m: m[0]["stack"])]
        if order:
            n = self.kw.run(JS_RAISE % (json.dumps(order), json.dumps(not os.environ.get("PRW_FROM_APP"))))
            log("stacked %d windows in the saved order" % n)

    def report(self):
        if self.todo:
            log("not matched (window did not appear): " +
                ", ".join("%s x%d" % (a, len(c)) for a, c in self.todo.items()))
