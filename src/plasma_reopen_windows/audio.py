"""plasma-reopen-windows: sound outputs (PipeWire/WirePlumber)."""

import json
import os
import re
import subprocess
import time
from .config import STATE_DIR, log

# the output last chosen (by you, or put back by this tool): saved instead of
# a fallback the sound system picked because the chosen one was not there
CHOSEN = os.path.join(STATE_DIR, "sound-chosen.json")
# the outputs muted by this tool now, and by which process: the sound system
# remembers a muted output, so one left muted by a process that was killed
# stays silent after every restart (measured 2026-12-28)
MUTED = os.path.join(STATE_DIR, "sound-muted.json")


def sinks():
    try:
        data = json.loads(subprocess.run(["pw-dump"], capture_output=True, text=True, timeout=10).stdout or "[]")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    out = []
    for o in data:
        p = o.get("info", {}).get("props", {}) if o.get("type") == "PipeWire:Interface:Node" else {}
        if p.get("media.class") == "Audio/Sink":
            out.append({"id": o["id"], "name": p.get("node.name", ""), "nick": p.get("node.nick", ""),
                        "description": p.get("node.description", "")})
    return out


def wait_for_quiet(least=3, most=8):
    """Wait until no app plays sound (the login sound), within least..most s."""
    start = time.time()
    time.sleep(least)
    while time.time() - start < most:
        try:
            data = json.loads(subprocess.run(["pw-dump"], capture_output=True, text=True,
                                             timeout=10).stdout or "[]")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return
        playing = [o for o in data if o.get("type") == "PipeWire:Interface:Node"
                   and o.get("info", {}).get("props", {}).get("media.class") == "Stream/Output/Audio"
                   and o.get("info", {}).get("state") == "running"]
        if not playing:
            return
        time.sleep(0.5)


def process_mark(pid):
    """Names a process across restarts, or "" when it is not there."""
    try:
        with open("/proc/%d/stat" % pid) as f, open("/proc/sys/kernel/random/boot_id") as b:
            return b.read().strip() + " " + f.read().rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError):
        return ""


def noted():
    try:
        with open(MUTED) as f:
            d = json.load(f)
        return {"names": list(d["names"]), "pid": int(d["pid"]), "mark": d["mark"]}
    except (OSError, ValueError, KeyError, TypeError):
        return {"names": [], "pid": 0, "mark": ""}


def note(names, own=True):
    """Remember the muted outputs (own: this process turns them on again)."""
    try:
        if not names:
            if os.path.exists(MUTED):
                os.remove(MUTED)
            return
        os.makedirs(STATE_DIR, exist_ok=True)
        pid = os.getpid() if own else 0
        with open(MUTED + ".tmp", "w") as f:
            json.dump({"names": sorted(set(names)), "pid": pid, "mark": process_mark(pid) if own else ""}, f)
        os.replace(MUTED + ".tmp", MUTED)
    except OSError as e:
        log("muted outputs not noted: %s" % e)


def unmute_left():
    """Turn on again what a process of this tool muted that was killed before
    it could do so. Outputs that are not there now stay noted."""
    d = noted()
    if not d["names"] or (d["mark"] and process_mark(d["pid"]) == d["mark"]):
        return                       # nothing, or it is still at work
    there = [n for n in d["names"] if n in {s["name"] for s in sinks()}]
    if there:
        log("sound was left off by a stopped command: %s" % ", ".join(there))
        unmute_outputs(there)


def mute_outputs(quiet=False):
    """Mute every sound output that is not muted yet; returns their names.
    Names, not ids: an output that reconnects (Bluetooth) gets a new id."""
    names = []
    for s in sinks():
        r = subprocess.run(["wpctl", "get-volume", str(s["id"])], capture_output=True, text=True, check=False)
        if "MUTED" not in r.stdout:
            note(noted()["names"] + [s["name"]])        # first: it may be killed any time
            subprocess.run(["wpctl", "set-mute", str(s["id"]), "1"], check=False)
            names.append(s["name"])
    if names and not quiet:
        log("sound muted until videos are back at their position or paused")
    return names


def unmute_outputs(names):
    """Unmute the outputs muted by mute_outputs, under their current ids."""
    if not names:
        return
    done = set()
    for s in sinks():
        if s["name"] in names:
            subprocess.run(["wpctl", "set-mute", str(s["id"]), "0"], check=False)
            done.add(s["name"])
    # one that disappeared meanwhile (a monitor asleep) is turned on later
    note([n for n in noted()["names"] if n not in done], own=False)
    log("sound on again")


def default_sink():
    try:
        r = subprocess.run(["wpctl", "inspect", "@DEFAULT_AUDIO_SINK@"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r'node\.name = "([^"]*)"', r.stdout)
    return next((s for s in sinks() if m and s["name"] == m.group(1)), None)


def configured_sink_name():
    """The output chosen as default (WirePlumber's "configured" default). The
    current default differs from it when that output is not there: a monitor
    still asleep, or one that came back on another port number."""
    try:
        r = subprocess.run(["pw-metadata", "0", "default.configured.audio.sink"], capture_output=True, text=True,
                           timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r"key:'default\.configured\.audio\.sink' value:'\{\s*\"name\"\s*:\s*\"([^\"]+)\"", r.stdout)
    return m.group(1) if m else None


def chosen_sink():
    """The sound output to save: the current one when it is the chosen one,
    else the one chosen last (measured 2026-11-27: after a restart the LG's
    output came on another port, the sound system fell back to the laptop
    speaker, and the speaker was saved and selected at the next restore)."""
    cur = default_sink()
    conf = configured_sink_name()
    if cur and (conf is None or conf == cur["name"]):
        try:
            os.makedirs(STATE_DIR, exist_ok=True)
            with open(CHOSEN, "w") as f:
                json.dump(cur, f)
        except OSError:
            pass
        return cur
    try:
        with open(CHOSEN) as f:
            chosen = json.load(f)
    except (OSError, ValueError):
        return cur
    if cur and chosen.get("name") != cur["name"]:
        log("sound output: %s is only standing in for %s, which is not there now; %s is saved" % (
            cur["description"] or cur["name"], chosen.get("description") or chosen.get("name"),
            chosen.get("description") or chosen.get("name")))
    return chosen


def set_sound_output(saved, final=False):
    """Select the saved output again. Monitors (HDMI/DisplayPort) are found by
    the monitor's name: their port numbers can change between boots."""
    all_sinks = sinks()
    # HDMI/DisplayPort outputs change numbers between boots: find them by the
    # monitor's name. Others (Bluetooth, USB, built-in) keep their name.
    # A generic nick ("HDMI 0") means the monitor had not told its name when
    # it was saved (measured 2026-11-25): then only the port name is known.
    named = saved["nick"] and not re.fullmatch(r"(HDMI|DP|DisplayPort)[ -]?\d*", saved["nick"])
    if re.search(r"HDMI|DisplayPort|\.DP", saved["name"]) and named:
        by_nick = [s for s in all_sinks if s["nick"] == saved["nick"]]
        target = by_nick[0] if len(by_nick) == 1 else None
    else:
        target = next((s for s in all_sinks if s["name"] == saved["name"]), None)
    if target is None:
        if not final:
            return False      # the monitor may still be waking up
        target = next((s for s in all_sinks if s["name"] == saved["name"]), None)
        if target is None:
            log("sound output %s not found" % (saved["nick"] or saved["name"]))
            return False
    cur = default_sink()
    if cur and cur["id"] == target["id"]:
        log("sound output: %s (already selected)" % (target["description"] or target["name"]))
    else:
        subprocess.run(["wpctl", "set-default", str(target["id"])], check=False)
        log("sound output: %s selected again" % (target["description"] or target["name"]))
    try:
        with open(CHOSEN, "w") as f:
            json.dump(target, f)
    except OSError:
        pass
    return True
