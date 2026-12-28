"""plasma-reopen-windows: Konsole's split views.

A tab with split views is kept as a tree; a plain tab as its folder:
  {"split": "Horizontal" | "Vertical", "parts": [folder or tree, ...], "sizes": [percent, ...]}
Horizontal: side by side; Vertical: one above the other (Konsole's own words)."""

import json
import os
import re
import subprocess
import tempfile
import time
from gi.repository import Gio, GLib
from .config import STATE_DIR, log

WINDOW = "org.kde.konsole.Window"


class Tabs(list):
    """The folder of every terminal of a window; splits: its tabs with their
    split views, or None when no tab is split."""
    splits = None


def call(bus, service, path, method, args=None, reply=None, iface=WINDOW):
    r = bus.call_sync(service, path, iface, method, args, GLib.VariantType(reply) if reply else None, 0, 5000, None)
    return r.unpack()[0] if reply else None


def parse(text):
    """Konsole's viewHierarchy of one tab, "(0)[0|(1){1|2}]": splitter 0 with
    view 0 beside splitter 1, which has view 1 above view 2.
    -> {"id", "split", "parts": [view number or the same again]}"""
    tokens = re.findall(r"\d+|[()\[\]{}|]", text)
    if "".join(tokens) != text:
        raise ValueError("unknown layout %r" % text)

    def node():
        if tokens[0] != "(":
            return int(tokens.pop(0))
        tokens.pop(0)
        n = {"id": int(tokens.pop(0))}
        if tokens.pop(0) != ")":
            raise ValueError("unknown layout %r" % text)
        n["split"] = {"[": "Horizontal", "{": "Vertical"}[tokens.pop(0)]
        n["parts"] = [node()]
        while tokens.pop(0) == "|":
            n["parts"].append(node())
        return n
    try:
        tree = node()
    except (IndexError, KeyError):
        raise ValueError("unknown layout %r" % text) from None
    if tokens or isinstance(tree, int):
        raise ValueError("unknown layout %r" % text)
    return tree


def views(tree):
    return [tree] if isinstance(tree, int) else [v for p in tree["parts"] for v in views(p)]


def percents(sizes):
    """Whole numbers that add up to 100, each at least 1 (Konsole refuses others)."""
    if not sizes or sum(sizes) <= 0:
        return []
    out = [max(1, int(s * 100 / sum(sizes))) for s in sizes]
    out[out.index(max(out))] += 100 - sum(out)
    return out


def build(tree, folder_of, size_of):
    if isinstance(tree, int):
        return folder_of[tree]
    if len(tree["parts"]) == 1:
        return build(tree["parts"][0], folder_of, size_of)
    return {"split": tree["split"], "sizes": percents(size_of(tree["id"])),
            "parts": [build(p, folder_of, size_of) for p in tree["parts"]]}


def read_splits(bus, service, window, sessions, folders):
    """The tabs of a window with their split views, or None (none is split, or
    not known: then every terminal comes back as a tab of its own).
    sessions: Konsole's sessionList; folders: session -> folder."""
    try:
        trees = [parse(t) for t in call(bus, service, window, "viewHierarchy", reply="(as)")]
        if all(len(views(t)) == 1 for t in trees):
            return None
        size_of = lambda i: call(bus, service, window, "getSplitProportions", GLib.Variant("(i)", (i,)), "(ad)")
        out, rest = [], list(sessions)
        for t in trees:
            # the sessions are listed tab by tab, but in any order within one;
            # both numbers grow with every new terminal, so sorted they match
            mine, rest = rest[:len(views(t))], rest[len(views(t)):]
            folder_of = {v: folders[s] for v, s in zip(sorted(views(t)), sorted(mine, key=int), strict=True)}
            out.append(build(t, folder_of, size_of))
        return out
    except (GLib.Error, ValueError, KeyError) as e:
        log("Konsole: split views not known (%s)" % e)
        return None


def flat(tab):
    return [tab] if isinstance(tab, str) else [f for p in tab["parts"] for f in flat(p)]


def layout(tab):
    """Konsole's layout file (View > Save Tab Layout) for one tab."""
    def widget(t):
        if isinstance(t, str):
            return {"SessionRestoreId": 0, "WorkingDirectory": t, "Command": ""}
        return {"Orientation": t["split"], "Widgets": [widget(p) for p in t["parts"]]}
    return widget(tab) if isinstance(tab, dict) else {"Orientation": "Horizontal", "Widgets": [widget(tab)]}


def resize(bus, service, window, node, tab):
    if isinstance(tab, str) or isinstance(node, int):
        return
    if len(tab.get("sizes") or []) == len(node["parts"]):
        call(bus, service, window, "resizeSplits", GLib.Variant("(iad)", (node["id"], tab["sizes"])), "(b)")
    for n, t in zip(node["parts"], tab["parts"]):
        resize(bus, service, window, n, t)


def services(bus, prefix="org.kde.konsole-"):
    names = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames", None,
                          GLib.VariantType("(as)"), 0, 5000, None).unpack()[0]
    return {n for n in names if n.startswith(prefix)}


def open_window(tabs, wait=15):
    """Start Konsole with one window of these tabs, split views included."""
    files = []
    for tab in tabs:
        fd, path = tempfile.mkstemp(prefix="konsole-tabs-", suffix=".json", dir=STATE_DIR)
        with os.fdopen(fd, "w") as f:
            json.dump(layout(tab), f)
        files.append(path)
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    before = services(bus)
    subprocess.Popen(["kstart", "--", "konsole", "--separate", "--layout", files[0]])
    # the other tabs and the sizes: only the running Konsole can be told
    end, window = time.time() + wait, "/Windows/1"
    while time.time() < end:
        time.sleep(0.3)
        for service in services(bus) - before:
            try:
                if not call(bus, service, window, "sessionCount", reply="(i)"):
                    continue
                for path in files[1:]:
                    call(bus, service, window, "loadLayout", GLib.Variant("(s)", (path,)))
                time.sleep(0.5)
                trees = [parse(t) for t in call(bus, service, window, "viewHierarchy", reply="(as)")]
                for node, tab in zip(trees, tabs):
                    resize(bus, service, window, node, tab)
                return True
            except GLib.Error as e:
                if time.time() + 1 > end:
                    log("Konsole: %s" % e.message)
            except ValueError as e:
                log("Konsole: sizes of the split views not restored (%s)" % e)
                return True
    log("Konsole did not answer, only its first tab came back")
    return False
