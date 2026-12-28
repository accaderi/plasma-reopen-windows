"""plasma-reopen-windows: Dolphin windows with several tabs, some of them split.

Dolphin tells over D-Bus which folders are open, but not in which tab. It
writes the exact tabs to its session file, one file for all its windows, when
a window closes. So the windows are closed one after another, and the file is
read each time (measured with Dolphin 26.12)."""

import configparser
import os
import subprocess
import time
import urllib.parse
from gi.repository import Gio, GLib
from .config import log
from .konsole import services

PATH = "/dolphin/Dolphin_1"
PREFIX = "org.kde.dolphin-"


def session_file():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "session", "dolphin_dolphin_dolphin")


def written():
    try:
        return os.stat(session_file()).st_mtime_ns
    except OSError:
        return 0


def read_tabs(path):
    """([[folder] or [left, right] per tab], number of the tab in front), or
    None if the file has no local folders or is written in another way."""
    cp = configparser.RawConfigParser(delimiters=("=",), comment_prefixes=("#",), strict=False)
    cp.optionxform = str
    # KConfig's groups in groups: "[1][Tabs][0]" is "1][Tabs][0" for configparser
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            cp.read_file(f)
        tabs = []
        for i in range(cp.getint("1", "Tab Count")):
            urls = [urllib.parse.urlsplit(u) for u in cp.get("1][Tabs][%d" % i, "Urls").split(",")]
            if not 1 <= len(urls) <= 2 or any(u.scheme != "file" for u in urls):
                return None
            tabs.append([urllib.parse.unquote(u.path) for u in urls])
        return (tabs, cp.getint("1", "Active Tab Index")) if tabs else None
    except (OSError, configparser.Error, ValueError):
        return None


def trigger(kw, service, action):
    kw.call(service, PATH + "/actions/" + action, "org.qtproject.Qt.QAction", "trigger")


def enabled(bus, service, action):
    return bus.call_sync(service, PATH + "/actions/" + action, "org.freedesktop.DBus.Properties", "Get",
                         GLib.Variant("(ss)", ("org.qtproject.Qt.QAction", "enabled")), GLib.VariantType("(v)"),
                         0, 3000, None).unpack()[0]


def title(bus, service):
    return bus.call_sync(service, PATH, "org.freedesktop.DBus.Properties", "Get",
                         GLib.Variant("(ss)", ("org.qtproject.Qt.QWidget", "windowTitle")), GLib.VariantType("(v)"),
                         0, 3000, None).unpack()[0]


def quit_window(kw, w, wait=4):
    """Ask the Dolphin of this window to quit; with several tabs, w["panes"]
    and w["active_tab"] are then what each tab showed."""
    service, before = PREFIX + str(w["pid"]), written()
    try:
        several = enabled(kw.bus, service, "activate_next_tab")
        if several:                  # it writes the file only after a change
            trigger(kw, service, "activate_next_tab")
            trigger(kw, service, "activate_prev_tab")
    except GLib.Error:
        several = False
    trigger(kw, service, "file_quit")
    if not several:
        return
    end = time.time() + wait         # (it may ask something: then without the tabs)
    while time.time() < end and os.path.exists("/proc/%d" % w["pid"]):
        time.sleep(0.05)
    found = read_tabs(session_file()) if written() != before else None
    known = set(w.get("folders") or [])
    if found and known <= {f for tab in found[0] for f in tab}:
        w["panes"], w["active_tab"] = found
        w["folders"] = list(dict.fromkeys(f for tab in found[0] for f in tab))
    else:
        log("Dolphin: tabs of \"%s\" not known exactly" % w["caption"][:40])


def uri(folder):
    return Gio.File.new_for_path(folder).get_uri()


def open_window(kw, spec, wait=10):
    """Start Dolphin with the first tab, add the others, bring the right tab
    and side to the front."""
    before = services(kw.bus, PREFIX)
    subprocess.Popen(["kstart", "--desktopfile", spec["desktop"], "--"] + spec["cmd"])
    panes, end = spec.get("panes") or [], time.time() + wait
    while time.time() < end:
        time.sleep(0.5)
        for service in services(kw.bus, PREFIX) - before:
            try:
                enabled(kw.bus, service, "activate_next_tab")
            except GLib.Error:
                continue             # its window is not there yet
            try:
                shown = set(panes[0]) if panes else set()
                for tab in panes[1:]:
                    trigger(kw, service, "activate_last_tab")      # (a new tab comes after the one in front)
                    if len(tab) == 2 and tab[0] in shown:
                        tab = tab[::-1]        # Dolphin opens no tab for a folder it shows already
                    kw.bus.call_sync(service, PATH, "org.kde.dolphin.MainWindow", "openDirectories",
                                     GLib.Variant("(asb)", ([uri(f) for f in tab], len(tab) == 2)), None, 0, 5000, None)
                    shown |= set(tab)
                if len(panes) > 1 and 0 <= spec.get("active_tab", 0) < 9:
                    trigger(kw, service, "activate_tab_%d" % spec["active_tab"])
                if spec.get("front"):
                    # which side of a split view starts in front depends on how
                    # it was opened: the window's title tells
                    time.sleep(0.4)
                    if title(kw.bus, service) != os.path.basename(spec["front"]):
                        trigger(kw, service, "focus_inactive_split_view")
            except GLib.Error as e:
                log("Dolphin: not all tabs restored (%s)" % e.message)
            return
    log("Dolphin did not answer, only its first tab came back")
