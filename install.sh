#!/bin/bash
# Installs plasma-reopen-windows for the current user (no root needed).
# Run from this folder:  bash install.sh
set -eu
cd "$(dirname "$0")"
[ "$(id -u)" != 0 ] || { echo "Run as your normal user, not with sudo."; exit 1; }

BIN=$HOME/.local/bin/plasma-reopen-windows
LIB=$HOME/.local/lib/plasma-reopen-windows
APPS=$HOME/.local/share/applications
AUTO=$HOME/.config/autostart

missing=""
for c in python3 kstart kdialog notify-send; do command -v $c >/dev/null || missing="$missing $c"; done
python3 -c 'import gi; gi.require_version("Gio", "2.0")' 2>/dev/null || missing="$missing python3-gobject"
[ -z "$missing" ] || { echo "Missing:$missing  (Fedora: sudo dnf install python3-gobject kdialog libnotify)"; exit 1; }

# run the tests first: a broken version is never installed
python3 -m unittest discover -s tests -q || { echo "Tests failed, nothing installed."; exit 1; }
find . -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

rm -rf "$LIB/plasma_reopen_windows"
mkdir -p "$LIB"
cp -r src/plasma_reopen_windows "$LIB/"
install -D -m 755 src/plasma-reopen-windows "$BIN"

# the settings app, only where PySide6 is available
if python3 -c 'import PySide6.QtWidgets' 2>/dev/null; then
    install -D -m 755 src/plasma-reopen-windows-settings "$HOME/.local/bin/plasma-reopen-windows-settings"
    install -D -m 644 desktop/plasma-reopen-windows-settings.desktop "$APPS/plasma-reopen-windows-settings.desktop"
    sed -i "s|@SETTINGS@|$HOME/.local/bin/plasma-reopen-windows-settings|" "$APPS/plasma-reopen-windows-settings.desktop"
    UI=yes
else
    UI=no
fi
for f in shutdown reboot save-now restore-autosave; do
    install -D -m 644 desktop/plasma-reopen-windows-$f.desktop "$APPS/plasma-reopen-windows-$f.desktop"
    sed -i "s|@BIN@|$BIN|" "$APPS/plasma-reopen-windows-$f.desktop"
done
# Save & Update & Restart: only where PackageKit is (offline updates)
if command -v pkcon >/dev/null; then
    install -D -m 644 desktop/plasma-reopen-windows-update.desktop "$APPS/plasma-reopen-windows-update.desktop"
    sed -i "s|@BIN@|$BIN|" "$APPS/plasma-reopen-windows-update.desktop"
    UPDATE=', "Save & Update & Restart"'
else
    rm -f "$APPS/plasma-reopen-windows-update.desktop"
    UPDATE=""
fi
install -D -m 644 desktop/plasma-reopen-windows-restore.desktop "$AUTO/plasma-reopen-windows-restore.desktop"
sed -i "s|@BIN@|$BIN|" "$AUTO/plasma-reopen-windows-restore.desktop"
# autosave: a user timer looks every 5 minutes whether one is due (setting autosave)
UNITS=$HOME/.config/systemd/user
for u in service timer; do
    install -D -m 644 systemd/plasma-reopen-windows-autosave.$u "$UNITS/plasma-reopen-windows-autosave.$u"
done
sed -i "s|@BIN@|$BIN|" "$UNITS/plasma-reopen-windows-autosave.service"
systemctl --user daemon-reload 2>/dev/null || true
systemctl --user enable --now plasma-reopen-windows-autosave.timer >/dev/null 2>&1 || \
    echo "Note: could not start the autosave timer (systemctl --user); autosave will not run."
# browser extension "Reopen Windows: videos" (every video of every tab): its
# files, and the helper the browser starts for it, made known to every
# Chromium-based browser that is set up for this user. The extension itself is
# added once in the browser (see the README: "Videos in every tab").
EXT=$HOME/.local/share/plasma-reopen-windows/browser-extension
rm -rf "$EXT"
mkdir -p "$EXT"
cp -r browser-extension/chrome "$EXT/"
HOST=$HOME/.local/bin/plasma-reopen-windows-browser-host
install -D -m 755 src/plasma-reopen-windows-browser-host "$HOST"
EXT_ID=nlokcoggldjappkhakdafiaaoiolgfbm      # fixed by the key in manifest.json
BROWSERS=""
for d in google-chrome chromium BraveSoftware/Brave-Browser vivaldi microsoft-edge; do
    [ -d "$HOME/.config/$d" ] || continue
    mkdir -p "$HOME/.config/$d/NativeMessagingHosts"
    cat > "$HOME/.config/$d/NativeMessagingHosts/org.plasma_reopen_windows.browser.json" <<JSON
{
  "name": "org.plasma_reopen_windows.browser",
  "description": "plasma-reopen-windows: videos of every tab",
  "path": "$HOST",
  "type": "stdio",
  "allowed_origins": ["chrome-extension://$EXT_ID/"]
}
JSON
    BROWSERS="$BROWSERS $d"
done

# the app's own line icon (follows the colour scheme, light or dark)
# (no dash in its name: Plasma shortens a name it does not find at the dashes, and
# "plasma-reopen-windows" became Breeze's coloured "plasma" icon)
rm -f "$HOME/.local/share/icons/hicolor/scalable/apps/plasma-reopen-windows.svg"
install -D -m 644 icons/reopenwindows.svg "$HOME/.local/share/icons/hicolor/scalable/apps/reopenwindows.svg"
gtk-update-icon-cache -q "$HOME/.local/share/icons/hicolor" 2>/dev/null || true

# panel widget "Reopen Windows" (best placed right next to the system tray)
WIDGET=no
if command -v kpackagetool6 >/dev/null; then
    W=$(mktemp -d)
    cp -r plasmoid "$W/"
    sed -i "s|@BIN@|$BIN|; s|@SETTINGS@|$HOME/.local/bin/plasma-reopen-windows-settings|" "$W/plasmoid/contents/ui/main.qml"
    if kpackagetool6 -t Plasma/Applet -s org.plasma_reopen_windows.widget >/dev/null 2>&1; then
        kpackagetool6 -t Plasma/Applet -u "$W/plasmoid" >/dev/null && WIDGET=yes
    else
        kpackagetool6 -t Plasma/Applet -i "$W/plasmoid" >/dev/null && WIDGET=yes
    fi
    rm -rf "$W"
fi

# keyboard shortcut for Save & Shut Down (only if free and none set yet)
kbuildsycoca6 2>/dev/null || true
SHORTCUT=$("$BIN" shortcut 2>/dev/null || true)

# settings file: current explanations, your values kept (old file: .old)
"$BIN" config upgrade
update-desktop-database "$APPS" 2>/dev/null || true
kbuildsycoca6 2>/dev/null || true

echo "Installed. In the app menu: \"Save & Shut Down\", \"Save & Restart\"$UPDATE, \"Save Windows Now\", \"Restore Last Autosave\"."
if [ "$UI" = yes ]; then
    echo "Settings app: \"Reopen Windows\" in the app menu."
else
    echo "Settings app not installed: it needs PySide6 (Fedora: sudo dnf install python3-pyside6,"
    echo "Arch: sudo pacman -S pyside6, Debian/Ubuntu: sudo apt install python3-pyside6.qtwidgets); then run this again."
fi
echo "Try it without powering off:  $BIN save   (then: $BIN restore)"
[ -n "$SHORTCUT" ] && echo "Save & Shut Down shortcut: $SHORTCUT (change it in System Settings > Keyboard > Shortcuts)."
if [ "$WIDGET" = yes ]; then
    echo "Panel widget: right click on the panel > Add or Manage Widgets > \"Reopen Windows\","
    echo "  drag it next to the system tray (a new widget is listed after a new login)."
fi
if [ -n "$BROWSERS" ]; then
    echo "Browser extension (every video of every tab):$BROWSERS can use it once you add it:"
    echo "  in the browser open chrome://extensions, switch on Developer mode, Load unpacked,"
    echo "  and choose $EXT/chrome"
fi
