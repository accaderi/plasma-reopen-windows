"""plasma-reopen-windows: a keyboard shortcut for an app menu entry.

Plasma keeps shortcuts for app menu entries in its shortcut service
(kglobalaccel), as the action "_launch" of the component named after the
entry's .desktop file (what System Settings > Keyboard > Shortcuts > Add
Application does).
"""

from gi.repository import Gio, GLib
from .config import log

# Qt key codes: modifiers and keys (Qt::KeyboardModifier, Qt::Key)
MODS = {"Meta": 0x10000000, "Shift": 0x02000000, "Ctrl": 0x04000000, "Alt": 0x08000000}
KEYS = {"End": 0x01000011, "Home": 0x01000010, "Del": 0x01000007, "Esc": 0x01000000}


def key_code(text):
    """"Meta+Shift+End" -> Qt's key code."""
    *mods, key = text.split("+")
    code = KEYS.get(key) or ord(key.upper())
    for m in mods:
        code |= MODS[m]
    return code


def _call(bus, method, args, sig):
    return bus.call_sync("org.kde.kglobalaccel", "/kglobalaccel", "org.kde.KGlobalAccel", method,
                         GLib.Variant(sig, args), None, 0, 5000).unpack()


def set_launch_shortcut(desktop, name, keys, bus=None):
    """Give the app menu entry desktop ("x.desktop") the shortcut keys
    ("Meta+Shift+End"), only if it has none yet and the keys are free.
    Returns what was done, for the installer to say."""
    bus = bus or Gio.bus_get_sync(Gio.BusType.SESSION)
    action = [desktop, "_launch", name, name]
    try:
        _call(bus, "doRegister", (action,), "(as)")
        have = [k for k in _call(bus, "shortcutKeys", (action,), "(as)")[0] if any(k[0])]
        if have:
            return "it has one already (kept)"
        code = key_code(keys)
        if not _call(bus, "globalShortcutAvailable", (([code, 0, 0, 0],), ""), "((ai)s)")[0]:
            return "%s is taken: none set (System Settings > Keyboard > Shortcuts)" % keys
        _call(bus, "setForeignShortcutKeys", (action, [([code, 0, 0, 0],)]), "(asa(ai))")
    except GLib.Error as e:
        return "no shortcut set (%s)" % e.message
    log("shortcut %s for \"%s\"" % (keys, name))
    return keys
