# Reopen windows when logging back in, for KDE Plasma

**Shut down or restart, and get your apps and windows back.** Every Chrome
window with its tabs, every VS Code window, Konsole and Dolphin with their tabs
and split views, each on its screen, in its place, in the same order on top of each
other. Like macOS's *"Reopen windows when logging back in"*, which KDE Plasma
on Wayland does only in part so far, plus named profiles, a visual editor,
autosave and undo. The restart-proof alternative to hibernation.

Adds entries to the app menu: **Save & Shut Down**, **Save & Restart** and
**Save & Update & Restart** (installs the system updates during the restart).

<p align="center"><a href="https://youtu.be/PbAtl_iuqC4"><img src="docs/video-play.jpg" alt="Watch the video on YouTube: reopen all your windows after a restart on KDE Plasma" width="720"></a><br>
<a href="https://youtu.be/PbAtl_iuqC4"><b>▶ Watch the video on YouTube (4 min)</b></a></p>

<p align="center"><img src="docs/demo.gif" alt="Demo: one click on Save and Restart, the desktop is empty after the login, then every window comes back in its place" width="900"></p>

```bash
git clone https://github.com/accaderi/plasma-reopen-windows.git
cd plasma-reopen-windows
bash install.sh      # for your user only, no root needed
```

Details and the steps after installing: [Install](#install).

---

## Contents

1. [Screenshots](#screenshots)
2. [Why](#why)
3. [Hibernation or Save & Shut Down?](#hibernation-or-save--shut-down)
4. [What comes back](#what-comes-back)
5. [Tested on](#tested-on)
6. [Install](#install)
7. [Use](#use)
8. [The settings app](#the-settings-app)
9. [Profiles](#profiles)
10. [Autosave](#autosave)
11. [Save & Update & Restart](#save--update--restart)
12. [Videos in every tab (browser extension)](#videos-in-every-tab-browser-extension)
13. [Hibernation](#hibernation)
14. [From another device](#from-another-device)
15. [At login](#at-login)
16. [Settings](#settings)
17. [How it works](#how-it-works)
18. [Troubleshooting](#troubleshooting)
19. [Uninstall](#uninstall)
20. [Development](#development)
21. [License](#license)

---

## Screenshots

![Two screens after the restart: browser windows, VS Code, Dolphin, KWrite and Konsole back in their places](docs/desktop.png)

**After the restart**: every window on its screen, in its place, in the same order.

![The settings app: a map of both screens with the windows of the profile Work](docs/profiles.png)

**[Profiles](#profiles)**: save whole workspaces, edit them on a map of your screens, switch without a restart.

| | |
|---|---|
| ![App menu with Save & Restart, Save Windows Now, Save & Shut Down, Save & Update & Restart, Restore Last Autosave](docs/menu.png) | ![Panel widget with the menu of profiles](docs/widget.png) |
| **App menu**: type "save" | **[Panel widget](#the-panel-widget)**: load a profile from the panel |
| ![Question at login: bring back the windows of the last autosave?](docs/autosave.png) | ![KWrite asks whether to save the changed document](docs/unsaved.png) |
| **[Autosave](#autosave)**: after a crash, the next login offers your windows | **Unsaved documents**: nothing is killed, nothing restarts until you answer |

## Why

On a normal log-out, Plasma closes the windows of every app **one by one**.
Apps that restore their own windows (Chrome, VS Code, Dolphin) then only
remember the window that was closed last, so after a restart you get one
Chrome window instead of three. On Wayland, apps also cannot place their own
windows, so whatever comes back lands stacked in the middle of one screen,
and Plasma's own session restore does not bring back most apps at all.

This tool does it the other way round: it records every window, quits each
app **as a whole** (as Ctrl+Shift+Q does in Chrome), so it saves all its
windows, then shuts down. At the next login it starts the apps again and
puts every window back.

## Hibernation or Save & Shut Down?

| | Hibernation | Save & Shut Down / Restart |
|---|---|---|
| What comes back | everything, exactly: running programs, terminal output, unsaved work, every tab and every video | apps and windows on their screens, in their order; the content as far as each app restores it (browser tabs, open files, terminal folders); one video per browser at its position |
| Unsaved work | kept as it is | the app asks before closing; the shutdown waits until you answer |
| Limit | the image must fit in about half of the RAM; what decides is the memory that cannot be swapped out, mostly the graphics drivers' (2–3 GB with three screens on a 16 GB laptop), so it can be refused at one try and work at the next | none |
| When it goes wrong | refused: nothing happens, you keep working. Rarely the machine hangs while writing the image: then the session is lost (once in about 40 attempts while testing) | an app that does not close stops the shutdown, and the apps closed so far open again |
| Kernel and system updates | not applied | applied: it is a real restart |
| Setup | swap partition at least as big as the RAM, kernel and driver settings, Secure Boot off; depends on the hardware | per user, no system changes |
| Time | about 1 minute to hibernate and 1 to wake | a normal shutdown; after login the apps take their normal start time |
| Power while off | none | none |

Use hibernation for "continue exactly here" after a short break. Use Save &
Shut Down / Restart for updates, longer breaks, and whenever hibernation is
refused or not available. With both installed: hibernate, and if it is
refused, Save & Shut Down.

For hibernation that works (zram, NVIDIA, AMD; tested on Fedora), see
[linux-hibernation-fix](https://github.com/accaderi/linux-hibernation-fix).

## What comes back

| App or part | What comes back |
|---|---|
| **Chrome** (also Chromium, Brave, Edge, Vivaldi) | all windows with their tabs. A window Chrome itself loses (it writes its session with a delay, so a window opened in the last seconds before the restart can be missing) is opened again by this tool with its pages, or at least its front page ([how windows are recognized](#how-a-browser-window-is-recognized-after-a-restart)) |
| **VS Code** (also VSCodium) | all windows; unsaved changes through VS Code's own backup |
| **Konsole** | every window with its tabs and split views (same arrangement and sizes), each terminal in its folder |
| **Dolphin** | every window with its tabs and split views, the same tab and side in front. A single window comes back through Dolphin's own "restore last session"; several are opened by this tool, because Dolphin restores only one (the two sides of a split view are then equally wide, and a folder open twice in one window may come back once) |
| **Firefox** | all windows with their tabs (the tool makes Firefox restore its last session once, whatever its startup setting) |
| **VLC** and other media players that report their file | the file reopened, at the same position, paused if it was paused |
| **Gwenview, Okular, Kate, KWrite** | the open file, found from the window title and the recent-files list. An app started several times (two KWrites) comes back as often |
| **DaVinci Resolve** | started again (last, 15 s after the others); with its own "load last project" setting on, the project opens |
| **Any other app** with a menu entry | started again; what it shows depends on the app |
| **Window placement** | screen, position, size, virtual desktop, minimized/maximized/full screen |
| **Window order** | which window lies on top of which, on every screen |
| **Videos** (YouTube and most sites) | with the [browser extension](#videos-in-every-tab-browser-extension) (Chrome and other Chromium browsers): every video in every tab, at the same moment, paused or playing as it was; playing ones wait at their moment while the sound is off. Without it: the one video the browser tells the desktop about, the one started last |
| **Sound output** | the same device again, found by name (HDMI/DisplayPort monitors swap numbers between boots) |

Not possible: programs running inside a terminal, terminal scrollback, and
the inside state of apps that do not save it themselves. For that, use
hibernation.

### Limits

There is no memory limit (it is a real shutdown, not a copy of RAM), so any
number of apps is fine. The practical limits:

- Every app gets 30 s to close (`close_timeout`; DaVinci Resolve 120 s, see
  `app_rules`). An
  app that asks "save changes?" stops the shutdown until you answer.
- A program still running in a Konsole tab stops the shutdown too, on purpose.
- After login the tool waits up to 2 minutes for windows (`restore_timeout`);
  a window that takes longer appears, but is not placed. It stops waiting
  much sooner when nothing more is coming: 20 s after the last window
  appeared; for a browser, which restores all its windows at once, 8 s after
  its first window (the missing ones are then opened from their pages, and
  their videos put back then); a saved video whose tab does not show up 20 s
  after the last window; and the sound output at most 20 s after all that.
  Each of these is a setting (see [Settings](#settings)).
- Apps without a menu entry (some AppImages, scripts) are not started again.
- Never touched, so never saved, closed, moved or started again: the parts
  of Plasma itself (panels, KRunner, KWin, the password wallet, Spectacle,
  …) and the **Reopen Windows** settings app. It stays where you put it while
  its commands run, and it does not open by itself after a restart: open it
  from the app menu when you need it. Your own additions:
  `exclude` (see [Settings](#settings)).

**Safety:** nothing is killed on its own. If an app does not close by itself
(for example because it asks to save a document), or a program is still running
in a Konsole tab, the shutdown is cancelled with a notification, and the apps
closed so far are opened again, with their windows in their places. The only
exception is your own decision [from another device](#from-another-device):
there you can choose, app by app, to end one that stays open.

## Tested on

Fedora 44, KDE Plasma 6.7 on Wayland, three screens (laptop + 2 monitors),
2026-11-21 and 22. A real Save & Restart brought back 11 apps with 15 windows:
Chrome (3 windows, one profile), Firefox (2 windows), VS Code, Konsole
(2 windows), Dolphin, DaVinci Resolve, VLC (file reopened, paused), Gwenview,
qBittorrent, OBS Studio, System Settings, plus a paused YouTube video and a
Bluetooth speaker as sound output. Window placement tested with the KWin script
"Remember Window Positions" both on and off.

Fedora 45, KDE Plasma 6.8 on Wayland, three screens, 2026-12-28: Konsole and
Dolphin 26.12 with split views and several windows, several KWrites (one with a
file), and shutdowns started from a phone, with a decision for each app that
stayed open: one cancelled (the windows came back), one finished.

**Not tested yet:** the windows' places after a shutdown cancelled from the menu
(only with simulated apps), several Chrome profiles open at once, Okular/Kate
reopening a file, older versions of Konsole and Dolphin with split views
(if they do not report them, the folders come back as tabs),
Electron apps such as Obsidian, Slack or Discord (they may come back with only
one window), X11 sessions, other distributions. It should work on any Plasma 6
desktop; reports are welcome.

### Will it work on my computer?

It does not depend on the hardware: it talks to KWin, the apps and the
browsers' files, not to drivers.

| Part | Needs | Elsewhere |
|---|---|---|
| Everything | **KDE Plasma 6** (KWin), Python 3 with PyGObject, any distribution | not for GNOME, Xfce, Cinnamon ...: KWin is what lists and places the windows. Tested on Wayland; X11 not yet |
| The settings app | PySide6 | without it, all of it works from the menu entries and the command line |
| Save & Update & Restart | PackageKit (`pkcon`; Fedora, openSUSE, Ubuntu, ...) | not offered without it; its download progress was measured with Fedora's dnf5 |
| Browser sessions (all tabs with their history) | Chrome, Chromium, Brave, Edge, Vivaldi, Firefox (also as Flatpak) | other browsers come back as they restore themselves |
| Minimizing windows when hibernation is short of memory | [hibernate-prepare](https://github.com/accaderi/linux-hibernation-fix), or your own sleep hook | helps on graphics that share the RAM (AMD, Intel); with only a separate graphics card it frees little |

## Install

Needs Python 3 with PyGObject, `kdialog` and `notify-send` (on Fedora KDE
all present by default; otherwise `sudo dnf install python3-gobject kdialog
libnotify`).

```bash
git clone https://github.com/accaderi/plasma-reopen-windows.git
cd plasma-reopen-windows
bash install.sh
```

Installs for your user only, no root needed:

- `~/.local/bin/plasma-reopen-windows` and `~/.local/lib/plasma-reopen-windows/`: the tool
- "Save & Shut Down" and "Save & Restart" in the app menu, and "Save & Update &
  Restart" where PackageKit is installed (`pkcon`; Fedora, openSUSE, Ubuntu, ...)
- `~/.config/autostart/plasma-reopen-windows-restore.desktop`: restores at login
- `~/.config/plasma-reopen-windows.conf`: settings, all commented out
- the panel widget "Reopen Windows" (`~/.local/share/plasma/plasmoids/`), its
  icon, and the shortcut Meta+Shift+End for Save & Shut Down (if free)
- the browser extension's files in `~/.local/share/plasma-reopen-windows/browser-extension/`,
  and its helper `~/.local/bin/plasma-reopen-windows-browser-host`, made known
  to the Chromium-based browsers set up for your user; the extension itself is
  added once in the browser: [Videos in every tab](#videos-in-every-tab-browser-extension)

**After installing** (each step once):

1. **Plasma's own restore off** (recommended): System Settings → Session →
   Desktop Session → *When logging in: Start with an empty session*.
   Otherwise Plasma's restore also runs at login, next to this tool's.
2. **The panel widget**: right click on the panel → Add or Manage Widgets →
   search "Reopen Windows" → drag it onto the panel (for example next to the
   system tray). After the first install, log out and in once if it is not
   listed yet. See [The panel widget](#the-panel-widget).
3. **The Chrome extension** (every video of every tab; Chrome, Chromium,
   Brave, Vivaldi, Edge): open `chrome://extensions`, switch on **Developer
   mode** (top right), click **Load unpacked**, choose
   `~/.local/share/plasma-reopen-windows/browser-extension/chrome`. See
   [Videos in every tab](#videos-in-every-tab-browser-extension).
4. **Try it once without powering off:**

   ```bash
   plasma-reopen-windows save      # closes the apps and saves the session
   plasma-reopen-windows restore   # opens them again
   ```

5. **Settings**: the "Reopen Windows" app (app menu, or the widget's last
   icon), page Settings; or `~/.config/plasma-reopen-windows.conf`. The
   defaults fit most people; every setting is explained in
   [Settings](#settings).

**Updating** later: `git pull`, then `bash install.sh` again (your settings,
profiles and saved sessions are kept), and press the reload arrow on the
extension in `chrome://extensions`.

## Use

- App menu → **Save & Shut Down** or **Save & Restart** (search "Save").
  A dialog lists the open apps; confirm, and they close within a few seconds,
  then the computer shuts down or restarts.
- After the next login, wait 10–30 s: the apps start one after another and
  the windows move into place.
- **Meta+Shift+End** is Save & Shut Down from anywhere. `install.sh` sets it
  only when those keys are free and the entry has no shortcut yet; change it
  in System Settings → Keyboard → Shortcuts (it is listed there like any
  application's).
- **Panel widget** "Reopen Windows" (two windows with a circular arrow): see
  [The panel widget](#the-panel-widget).
- The normal **Shut Down** in the menu is unchanged and does not save
  anything: Plasma starts closing windows before any tool can step in.
- Recommended: System Settings → Session → Desktop Session → *When logging
  in: Start with an empty session*. Otherwise Plasma's own restore also runs
  at login and starts apps that were left running (for example a Spectacle
  in the background). After a normal Shut Down, the autosave question at
  login brings the windows back instead, in their places.
- Spectacle is closed before the restart (an unsaved screenshot is asked
  about first) and not started again: a started Spectacle takes a new
  screenshot.

### Commands

```bash
plasma-reopen-windows status    # what is saved, changes nothing
plasma-reopen-windows widget    # the panel widget's status (JSON), changes nothing
plasma-reopen-windows windows   # open windows as the tool sees them (app ids for "exclude")
plasma-reopen-windows save chrome konsole   # save and close only these (for testing)
plasma-reopen-windows shutdown --yes        # Save & Shut Down without the question (reboot: the same)
cat ~/.local/state/plasma-reopen-windows/log
```

### The panel widget

A small icon in the panel (put it next to the system tray, or at its end).
A click opens a popup just as big as its content:

- the last autosave (or "Working…" while something runs: the progress is in
  the desktop notification, and the buttons are off meanwhile);
- **Save & Shut Down**, the large button (it asks first when "Ask before
  closing all apps" is on);
- a row of icons, each with a tip when you point at it: Restore Last Autosave,
  Undo the last load, **Load profile** (a menu of your profiles), Save &
  Restart, Save & Update & Restart, the settings app.

A right click has **Save Windows Now** besides Plasma's own entries.

**Adding it**: `install.sh` installs it; then right click on the panel → Add
or Manage Widgets → "Reopen Windows", and drag it where you want it (after
the first install, a new login may be needed before it is listed).

It is a panel widget, not a system tray entry, on purpose: the tray gives
every entry its own header and the same large popup, which here would be
mostly empty. Everything it does runs the command-line tool, as the menu
entries do; it only reads the status (`plasma-reopen-windows widget`, every
minute, every 3 s while its popup is open or something runs).

Its icon is drawn in the panel's text colour. The same icon, in blue, is the
settings app's (`~/.local/share/icons/hicolor/scalable/apps/reopenwindows.svg`;
no dash in the name, or Plasma shortens it to Breeze's coloured "plasma" icon).

## The settings app

If PySide6 is installed (Fedora: `sudo dnf install python3-pyside6`), the
installer adds **Reopen Windows** to the app menu. Everything in it can also be
done with the command line; the app only reads and writes the same files.

- **Overview**: the saved session, and the buttons Save & Shut Down, Save &
  Restart, Save & Update & Restart, Save without restarting, Restore now.
- **Profiles**: a drawing of your screens with the profile's windows (each
  app in its own color, numbers = layer on each screen; pointing at a row of
  the tables highlights its windows); switch apps on/off, start delays, the
  pages of each browser window; New from screen, Write over from screen,
  **Unite Screen and Existing**, **Reload Existing**, **Arrange Existing on
  Screen**, **Undo**, Save changes, Discard changes, Use at login, Rename, Import/Export,
  Delete. Unticking an app switches it off (kept, greyed out); the trash can
  removes it and its windows from the profile. Edits are saved together with
  **Save changes** (blue while something is unsaved), which then reloads the
  profile onto the screens (switched-off and removed apps close, ticked ones
  start, windows go to their places); **Discard changes** forgets unsaved
  edits. The undo button names what it takes back (**Undo Save changes**,
  **Undo Unite**, **Undo Reload**, **Undo Arrange**). Like in an editor, undo
  never saves: it puts the screens back, and if the profile had changed, its
  previous version is shown as unsaved edits, to keep with Save changes or
  drop with Discard changes (which then reloads the saved version onto the
  screens, so the window and the screens always show the same). Every button explains itself in a tooltip. After
  a command, the app comes back on top. Closed while a command runs, the window
  only disappears; the command finishes.
- **Settings**: every setting with its explanation; the file's comments are kept.
- **Where to show it**: per entry (Save & Shut Down, Save & Restart, Save &
  Update & Restart, each
  profile, the app itself) a favorite in the Application Launcher, a desktop
  icon, a panel button, and a keyboard shortcut (a combination used elsewhere is
  refused, with its owner). The fixed power row of the Application Launcher
  (Sleep, Restart, Shut Down) is built into Plasma and cannot be extended.
- **Log**, with "Copy for an issue report".

Without PySide6 nothing is missing except this window.

## Profiles

A profile is a named arrangement of apps and windows, like "Work" or "Video
editing". Saving one closes nothing; loading one does not need a restart.
Profiles, autosaves and Save Windows Now save the same things: windows and
places, browser pages, Konsole and Dolphin folders, open files, videos, and a
copy of each browser's own session (all windows and tabs with their history;
see [Autosave](#autosave)). When a load starts a browser, it gets that
session back; a browser whose windows or pages you changed in the editor
restores its own instead.

**Export / Import** carry a profile as a file: a backup, another computer, or
editing by hand. Screens are matched by monitor model and serial and scaled
if the resolution differs.

- *Profile only* (`.json`): everything except the tab history; browser
  windows open from their saved pages.
- *With browser sessions* (`.zip`): also the session copy, so every tab
  comes back with its Back/Forward history. It holds your browsing history:
  keep the file private. On another computer, Chrome's session goes into the
  same Chrome profile folder there and Firefox's into its default profile.

```bash
plasma-reopen-windows profile export Work ~/Backup --with-sessions   # Work.zip
plasma-reopen-windows profile import ~/Backup/Work.zip
```

```bash
plasma-reopen-windows profile save Work      # what is open now, with every window's place
                                             # (asks before replacing an existing "Work")
plasma-reopen-windows profile load Work      # unite or reload (setting profile_load)
plasma-reopen-windows profile list
```

| Command | What it does |
|---|---|
| `unite NAME` | **Unite Screen and Existing**: both ways. Starts the profile's apps that are not open, opens its missing windows and puts all its windows in place; and adds the windows that are open but not in the profile to it, where they are (an app switched off but open is switched on). Closes nothing |
| `reload NAME` | **Reload Existing**: closes the apps that are not in the profile, then unites |
| `arrange NAME` | **Arrange Existing on Screen**: only puts the profile's open windows back in place and order (also minimized ones); starts and closes nothing |
| `undo` | **Undo …**: undoes the last thing done, once, on the screens: an unite, reload or arrange (apps it started close, apps it closed start again, windows go back), or the last change saved in the settings app. The profile file is never written (in the settings app, the previous version is shown as unsaved edits) |
| `plan NAME` | shows, as JSON, which open window would be taken for which saved one; changes nothing |
| `show`, `edit`, `rename`, `delete`, `export`, `import` | look at, edit (opens the file in your text editor), share between computers |
| `clean` | deletes the automatic "Before NAME" profiles that older versions made |

- Every profile also appears in the app menu as **Load profile: NAME**, so it
  can be found by search (KRunner) and given a keyboard shortcut.
- Monitors are recognised by their identity (serial number or model), not by
  the connector, so windows land on the right monitor even if it is plugged
  into another port; a smaller monitor gets the windows scaled down.
- **Every window is saved with what it shows**, so a missing window can be
  opened again even while its app is running:

  | App | Saved per window |
  |---|---|
  | Chrome, Chromium, Brave, Edge, Vivaldi, Firefox | the open pages and the tab in front, read from the browser's own session file (read only; no extension needed). Reopened, the window gets its pages in order with the same tab in front (Firefox: the first tab, it cannot add pages to a chosen window) |
  | Konsole | the folder of every terminal, with tabs and split views |
  | Dolphin | the open folders; a split view if it is the window's only tab (with more tabs, Dolphin tells how they are split only when it closes, so a profile or an autosave opens each folder as a tab) |
  | VS Code (also OSS, VSCodium) | the project folder |
  | Kate, KWrite, Okular, Gwenview, media players | the open file |

  Other apps are started as a whole when they are not running; a missing
  extra window of a running app of this kind cannot be opened again.
- **Windows are recognised by their title.** A browser window's title is its
  front tab, so after switching tabs it may not be recognised any more. When a
  saved window is not found but its app has other windows open, a window asks
  what to do, per saved window: open the saved one again, use one of the open
  windows (it is moved to the saved place), or leave it out. The setting
  `when_unsure` can answer this always the same way instead (`open`, `use`,
  `skip`). New windows that are not in the profile are never moved.
- Profiles are plain files in `~/.local/share/plasma-reopen-windows/profiles/`.
  Per app you can set `"enabled": false` (leave it out) or `"start_delay"`
  (seconds); per window the list of pages, `"urls": ["https://…"]`, tabs,
  folders or file can be edited by hand.
- Saving a profile again keeps these edits; the tabs are read again from the
  browser (a window whose tabs cannot be read keeps its earlier list).
- Videos (YouTube, VLC, …) are saved with their position and paused/playing
  state; when a profile starts their app or opens their window again, they go
  back there, with the sound off until they are. A video that is open already
  is not touched. (A browser only loads a video in the tab in front, which is
  why the front tab is saved too.)
- **A saved video that has not appeared when the load ends** (its tab loads
  only when you show it) is watched for in the background for 10 more
  minutes (`video_late`): when its tab is shown and it starts, it is put back
  at its place, paused if it was paused.
- **Without the [browser extension](#videos-in-every-tab-browser-extension),
  only one video per browser comes back at its place.** Chrome and Firefox
  each tell the desktop about one video only, the one started last (Firefox:
  only one that makes sound), so that is the one saved. Other videos that start
  by themselves after a restore or profile load are paused instead of playing
  out loud (settings `pause_unknown_videos`, `video_watch`), and so is a
  player without a title, most likely an ad before a video; if several start at the same
  moment (several windows with a video in front), only one of them can be
  paused, as the browser shows just one.
- If an app started by a profile brings back fewer windows than it had (for
  example Chrome after a hard power-off), the missing ones are opened from
  what was saved for them.

## Autosave

Save & Shut Down only helps when it is used. Every 30 minutes (setting
`autosave_minutes`), a snapshot of the open apps and windows is taken, the
same as a profile: screens, places, order, browser pages with the tab in
front, Konsole and Dolphin folders, open files. Nothing is closed or moved,
and it is written only when something changed. It brings the windows back
after a hang or a long press, an empty battery, a crash, or the normal Shut
Down (which closes a browser window by window, so only its last window
would come back).

- **Save Windows Now** (app menu, the settings app, or a shortcut you give it
  in "Where to show it") takes one at once, also with autosave switched off.
- **Restore Last Autosave** brings the windows back like a profile's Unite:
  missing apps and windows start, nothing is closed, Undo works.
- In the settings app, both autosaves are also at the end of the profile
  list: the drawing and tables show what they would bring back, Unite,
  Reload and Arrange work on them, and **Keep as profile…** turns one into
  a normal profile with a name (autosaves are replaced as new ones come).
- The **last two** are kept: a snapshot taken while a normal shutdown was
  closing the apps is half empty, and the one before it is the good one.
  Switching autosave off keeps them.
- **Saved sooner when it matters**, always into the newest autosave (only
  the 30-minute interval moves the newest one to the earlier place, so a few
  quick changes never push out the earlier one):
  - an app was opened or closed: at the next timer run (within 5 minutes),
    not after the interval;
  - right after a Unite, Reload, Arrange or a restore at login;
  - right before a hibernation, when the hibernation fix
    ([linux-hibernation-fix](https://github.com/accaderi/linux-hibernation-fix))
    is installed: should the hibernation or the resume fail, the autosave
    offered at the next login is what was open a moment before.
- No snapshot is taken while a load or restore is running.
- At login, after a session that did not end with Save & Shut Down, one
  question offers them (setting `autosave_ask`; once per snapshot).
- An autosave holds the same as a profile, videos included (one per
  browser), and like a profile a **copy of each browser's own session file**
  (Chrome and Chromium-based browsers: `Sessions/`, Firefox:
  `recovery.jsonlz4`), taken while the browser runs. When a restore starts a
  browser, the copy is put back first, so the browser brings back every
  window and tab itself, with each tab's back/forward history, as after Save
  & Restart. The files it replaces are moved to
  `~/.local/state/plasma-reopen-windows/browser-sessions/replaced/`, never
  deleted; a browser that is already running is left alone (its missing
  windows open from their page addresses).
- **After a freeze or a long press**, Chrome's own session was written up to
  that moment and is newer than the autosave's copy: then Chrome's own is
  kept, not the copy. Either way the profile is marked as closed properly
  first, because after a crash Chrome restores nothing by itself: it opens an
  empty New Tab window and only offers "Restore pages?". An empty window
  like that is never taken for a saved window that had pages.
- Not in an autosave: unsaved work and terminal output (only hibernation
  keeps those).

```bash
plasma-reopen-windows autosave now            # save now
plasma-reopen-windows autosave list           # 1 = newest, 2 = earlier
plasma-reopen-windows autosave restore 2      # bring back the earlier one
plasma-reopen-windows autosave delete
```

`plasma-reopen-windows hibernate save` saves into the newest autosave
without a notification (the hibernation fix runs it).

A user timer looks every 5 minutes whether one is due
(`systemctl --user status plasma-reopen-windows-autosave.timer`).

## Save & Update & Restart

Updates the system the way Discover's "Update and restart" does (PackageKit
offline updates), and keeps the windows:

1. The updates are downloaded while every app stays open (the settings app
   shows the progress, the app menu entry a notification). No updates, or the
   download fails: nothing is closed. Nothing is closed either when a new
   kernel is among them and `/boot` has no room for it: PackageKit would
   cancel the whole update at the restart (see Troubleshooting).
2. The apps close and are saved, as for Save & Restart (an app that does not
   close stops it; the downloaded updates stay for later).
3. The update is armed for the next boot and Plasma restarts. The computer
   boots once into the update, installs it, and restarts again.
4. At the login the windows come back, and a notification says whether the
   updates were installed, or why not (PackageKit installs all or nothing:
   one failing package leaves the system as it was).

No password: PackageKit lets the user at the screen download and install
updates. Flatpaks are not updated (Discover or `flatpak update` does that
while you work). After a kernel or NVIDIA driver update, the first login can
take a minute longer while the driver module is built.

```bash
plasma-reopen-windows update
pkcon offline-get-prepared      # what is downloaded and waiting
pkcon offline-status            # how the last update at a restart went
```

### Keeping a kernel that works

A new kernel can break something that worked: on the laptop this was
developed on, kernel 7.3.4 hung at every resume from hibernation, 7.2.9
worked. Fedora can keep the working kernel as the one that starts and install
new ones next to it, to be tried first:

```bash
sudo sed -i 's/^UPDATEDEFAULT=yes/UPDATEDEFAULT=no/' /etc/sysconfig/kernel   # new kernels do not become the default
sudo grubby --set-default /boot/vmlinuz-$(uname -r)                          # the one running now starts
```

and in `/etc/dnf/dnf.conf` `installonly_limit=3`, so a new kernel does not
push the working one out (each kernel takes about 210 MB of `/boot`).

This tool then helps in two ways:

- **At login**, when a kernel newer than every installed one is available,
  one notification says so, once: Save & Update installs it next to the one
  that starts, and how to try it then.
- **At login**, when a kernel newer than the running one has been installed
  (by any update), one notification says so, once, with how to try it:
  restart and choose it in the boot menu (with the hibernation fix: `sudo
  hibernate-prepare calibrate`, then one real hibernation, choosing it again
  when starting), and if it works, `sudo grubby --set-default
  /boot/vmlinuz-VERSION`.
- **Save & Update & Restart** stops before closing anything when the update
  would remove a kernel while you choose which kernel starts
  (`UPDATEDEFAULT=no`): remove one you do not need yourself, or allow one
  more. With Fedora's normal setting it lets dnf remove the oldest, as usual.

How to try a new kernel step by step, why a test hibernation alone is not
enough, and how to find which driver hangs:
[After a kernel or driver update](https://github.com/accaderi/linux-hibernation-fix#after-a-kernel-or-driver-update)
in the hibernation fix's README.

## Videos in every tab (browser extension)

A browser tells the desktop about one video only, the one started last. So
without help, a paused video in another window is not saved, and after a
restart it can start playing by itself (measured: YouTube starts a restored
tab's video as soon as the tab is shown). The extension **"Reopen Windows:
videos"** sees every video in every tab and puts each back itself.

**Install it once** (Chrome, Chromium, Brave, Vivaldi, Edge; Chrome 111 or newer):

1. Run `install.sh` (it copies the extension and sets up its helper).
2. In the browser open `chrome://extensions`, switch on **Developer mode**
   (top right), click **Load unpacked** and choose
   `~/.local/share/plasma-reopen-windows/browser-extension/chrome`.

It is not in the Chrome Web Store, so it is loaded from that folder; the
browser may mention developer-mode extensions at its start. After running
`install.sh` again, press the reload arrow on the extension in
`chrome://extensions`.

**What it does**

- **Saving** (Save & Shut Down / Restart, profiles, autosave): every tab's
  video with its moment and whether it is paused or playing. A video never
  started (a preview on a home page) is not saved.
- **Restoring**: each saved video goes back to its moment, paused or playing.
  A tab the browser loads only when you click it gets its video back then,
  however late. Playing videos wait at their moment while the sound is still
  off, and start when it comes back on (`mute_max` at most), so nothing is
  missed.
- **Videos that start by themselves** in a restored page you have not clicked
  in yet are kept from starting, for `video_late` seconds (10 minutes) after
  the restore, or a minute after a tab put back late. The page's own "play" is
  refused the way the browser refuses autoplay, so not even a split second is
  heard. A click or a key in the page, or the site's play button, always
  plays. A site that keeps starting a video again is left alone after 10
  tries (written to the log).
- **Live streams**: watched at the live edge, they come back live; watched
  behind it, they come back at that moment as long as the site still keeps
  it, else where the site starts them (the log says so). A stream that has
  ended meanwhile and was kept as a video comes back at the same moment.
- **A video that is gone** (deleted, private, a stream not kept): the page has
  no video, so nothing is put back and nothing plays; the tab stays as the
  browser restored it.

The log shows each step, for example *google-chrome extension: "♟ Chess …"
back at 13626 s, waiting for the sound*, then *… playing now (the sound is on
again)*.

**What it may access**: it reads, in every page, the videos' moment, length
and paused/playing state, and the tab's address and title; and it can seek,
pause and play those videos. Chrome therefore asks for "read and change all
your data on all websites". It sends nothing anywhere but to its helper on
this computer, which only this tool's commands reach (a socket in
`$XDG_RUNTIME_DIR`, for your user only). It has no network access of its own.

**How it works**: Chrome starts the helper for the extension ("native
messaging"). At a save this tool asks the helper for the list; at a restore it
writes the plan before starting the browser (the helper hands it over when
the browser starts) and sends it to a browser already running (profiles), and
tells it when the sound is on again. Firefox is not supported yet: there,
videos are handled as without the extension.

## Hibernation

When the computer hibernates, the graphics memory of every shown window stays
in RAM and goes into the hibernation image; it cannot be moved to swap first.
On a graphics chip that shares the RAM (Radeon, Intel), KWin keeps it there
for every screen, external monitors included. Minimized, a playing video
window gives back about 100 MiB, in one step 20-30 s later (measured); the
desktop shown instead costs about 45 MiB.

A small gain that takes half a minute, so
[hibernate-prepare](https://github.com/accaderi/linux-hibernation-fix)
asks for it only when the image would not fit otherwise: it minimizes the
windows, waits, and decides again. They come back after waking, in the same
order. The setting `hibernate_minimize` (off by default; a tick box on the
Overview page) allows it; `hibernate_minimize_wait` (15-60 s, default 30) is
how long it waits. Below about 25 s it often frees nothing.

```bash
plasma-reopen-windows hibernate before 30   # minimize, wait at least 30 s and until the memory is freed
plasma-reopen-windows hibernate after       # show the same windows again
```

## From another device

`shutdown` and `reboot` can also be started where nobody sits at the screen,
for example over SSH or from a chat bot:

```bash
plasma-reopen-windows shutdown --yes          # without the question before closing all apps
plasma-reopen-windows shutdown --remote DIR   # decisions about apps that stay open come from outside
```

With `--remote`, an app that stays open (for example because it asks to save
something) does not end the shutdown. The others are closed first, then all
open ones are listed together in `DIR/state.json`, and the tool waits up to 15
minutes for an answer in `DIR/answer.json`. Programs still running in Konsole
are asked about in the same way, before anything is closed:

```
state.json   {"state": "waiting", "token": "4f1c22ab", "blockers": [{"app": "org.kde.kwrite", "name": "KWrite", "why": "..."}]}
answer.json  {"token": "4f1c22ab", "close": ["org.kde.kwrite"]}    end it anyway, its unsaved work is lost
             {"token": "4f1c22ab", "cancel": true}                 keep the computer on, put the closed windows back
```

Write the answer to another file first and rename it. Keep `DIR` private, for
example below `$XDG_RUNTIME_DIR`: who can write there can close your apps. Start it
with `systemd-run --user`, so that it does not end with your connection.

## At login

What comes back is the setting `on_login`:

- `last` (default): the session saved by Save & Shut Down / Restart; if
  there is none (the session ended otherwise), the last autosave is offered.
- `ask`: a notification with buttons: restore the last session, the last
  autosave, load a profile, or nothing. Without an answer, the last session
  comes back after `ask_timeout` seconds.
- `profile:NAME`: always that profile (for example `profile:Work`).
- `nothing`: start empty. A saved session is kept aside, not deleted.

```bash
plasma-reopen-windows config set on_login ask
```

While the windows come back, one notification shows what is going on, with
a bar: "waiting for windows: 5 of 8 in place", "putting 1 video back at its
place (sound off meanwhile)", "waiting for 1 video to appear – up to 20 s".
At the end it turns into the result ("Restore autosave: started …; put 8
windows in place"): that is when it is done. The same appears when a profile
or an autosave is loaded from the app menu; the settings app shows it in its
own window instead.

### Which sound output is used

The sound output that comes back is the one in use when the windows were
saved: a monitor by its name, Bluetooth and the laptop by their device name.
If it is not there (a monitor unplugged, a speaker off), the sound stays
where it is. When the output in use is only standing in for the one
you chose (after a restart a monitor's output can come back under another
port number, and the sound system then falls back to the laptop speaker),
the one you chose is saved, not the stand-in.

What plays when that output is not there is decided by the sound system
(WirePlumber, read in its rules of version 0.5.19): it remembers the outputs you
selected, newest first, and uses the first one that is there. For example:

| What happens | Where the sound goes |
|---|---|
| Nothing was ever selected | the output the system ranks highest, often a monitor |
| You selected the monitor, later the Bluetooth speaker | the speaker; when it is off, the monitor; the speaker again when it connects |
| A new Bluetooth speaker connects | the sound stays where it is; select the speaker once, and it comes first from then on |
| You select the monitor while the speaker is off | now the monitor comes first: the speaker does not take over when it connects, until you select it again |

While videos are put back, all outputs are muted for a moment (`mute_max`). If
the command is stopped halfway, the next autosave, login or load turns the ones
it muted on again; outputs you muted yourself stay muted.

## Settings

`~/.config/plasma-reopen-windows.conf`:

| Setting | Default | Meaning |
|---|---|---|
| `confirm` | yes | Ask before closing all apps. Show a dialog listing the open apps before Save & Shut Down / Restart closes them. |
| `close_timeout` | 30 | Seconds an app may take to close. If an app is still open after this (often because it asks to save something), the shutdown is cancelled and the apps closed so far are opened again. An app can have its own time under Apps. |
| `exclude` | empty | Apps to leave alone. These apps are neither closed nor started again (for example a torrent client that should keep running in the tray). Give their app ids, space separated; an id looks like org.qbittorrent.qBittorrent or google-chrome. The first column of "plasma-reopen-windows windows" shows the id of every open app; the settings app has a picker. |
| `place_windows` | auto | Put windows back in place. Screen, position, size, desktop, minimized/maximized. auto = when the KWin script "Remember Window Positions" is on, leave the apps it handles to it and place the others (its blacklist, for example System Settings) here, so the two never move the same window. |
| `restore_stacking` | yes | Restore the window order. Put windows back in the same order on top of each other, on every screen. |
| `pause_unknown_videos` | yes | Pause videos that were not saved. A browser tells the desktop about one video only, so only that one comes back at its place. Other videos that start by themselves after a restore or profile load are paused instead of playing out loud. What was playing before is left alone. |
| `max_age_days` | 7 | Oldest session to restore (days). A saved session older than this is ignored at login. |
| `restore_timeout` | 120 | Seconds to wait for windows at most. The upper limit for a restore or a profile load; it normally ends much sooner (see the settings below). Windows that appear later are not placed. |
| `window_wait` | 20 | Seconds to wait for one more window. Apps that were started may still open windows: the restore ends when no new window appeared for this long (and every saved window that is still missing is opened again, where the app allows). |
| `browser_wait` | 8 | Seconds a browser gets to restore all its windows. Chrome and Firefox restore all their windows at once: the windows still missing this long after the browser's first one are not coming, and are opened again from their saved pages (their videos are put back then). |
| `video_wait` | 20 | Seconds to wait for a saved video to appear. A saved video whose tab has not shown up this long after the last window appeared is given up (a browser loads a window's other tabs only when shown). |
| `mute_max` | 30 | Seconds the sound may stay off. The sound is off while videos are put back at their place (they start playing as soon as their tab loads); it comes back on when they are done, at the latest after this. |
| `sound_wait` | 20 | Seconds to wait for the sound output. A monitor's sound output appears only when the monitor has woken up: it is waited for this long after the windows and videos are done, then the sound stays where it is. |
| `video_watch` | 10 | Seconds to watch for videos that start by themselves. After a load starts apps or opens windows, videos that were not saved and start by themselves are paused for this long (with “Pause videos that were not saved” on, under Restoring); the sound stays off meanwhile (at most 12 s of it). 0 = do not watch. |
| `video_late` | 600 | Seconds to keep watching for a saved video after a load. A saved video that did not appear in time (its tab loads only when shown) is watched for this long after the load ends, in the background, and put back at its place and paused or playing when it appears. 0 = do not watch. |
| `app_rules` | resolve close=120 late=15 window=60 | Apps with their own times. Per app, in place of the general setting: close = seconds it may take to close (“Seconds an app may take to close”), late = seconds after the other apps it is started (a heavy app does not slow the others down), window = seconds a restore waits for its windows (“Seconds to wait for one more window”). Entries are separated by ;, each an app id and its times; a time left out uses the general setting. DaVinci Resolve needs about 2 minutes to close and starts slowly. |
| `on_login` | last | What comes back at login. last = the session saved by Save & Shut Down / Restart (if there is one); ask = a notification with the choices (last session, a profile, nothing); profile:NAME = always load that profile; nothing = start empty. |
| `ask_timeout` | 20 | Seconds to answer the login question. With on_login = ask: without an answer, the last session is restored (or nothing, if there is none). |
| `autosave` | yes | Save the open windows every while. A snapshot of the open apps and windows (nothing is closed or moved), for a hang, an empty battery, a crash, or the normal Shut Down. The last two are kept; switching this off keeps them, and "Save now" still works. |
| `autosave_minutes` | 30 | Minutes between autosaves. Written only when something changed since the last one. |
| `autosave_ask` | yes | Offer the autosave at login. After a session that ended without Save & Shut Down (with on_login = last or ask): one question to bring the windows of the last autosave back. |
| `profile_load` | unite | What loading a profile does outside the app. For the menu entries "Load profile: NAME" (app menu, or a shortcut, favorite or panel button from "Where to show it") and for profile:NAME at login. unite = like "Unite Screen and Existing": start the profile's apps and windows that are missing and arrange all of them, closing nothing; reload = like "Reload Existing": also close the apps that are not in the profile. Undo works for both. |
| `when_unsure` | ask | A saved window is not clearly found. When a saved window's title matches none of the open windows, but its app has other windows open (for example a browser window with another tab in front): ask = show a window to choose, per saved window; open = open the saved one again; use = move an open window of that app to its place; skip = leave it out. |
| `hibernate_minimize` | no | When hibernation would be refused for memory, minimize the windows first. Graphics memory of shown windows stays in RAM and goes into the hibernation image. Minimized, a playing video window gives back about 100 MiB after 20-30 s (measured on a Radeon). hibernate-prepare tries this only when the image would not fit otherwise; the windows come back after waking, in the same order. |
| `hibernate_minimize_wait` | 30 | Seconds to wait after minimizing. Longer if the memory is still shrinking (up to 10 s more). Chrome gave a minimized video's memory back only 20-26 s later (measured): below about 25 s it often frees nothing. |

The waits (`restore_timeout` to `video_watch`) decide how long a restore or
a profile load can take (`video_late` runs in the background after it); it ends as soon as nothing more is coming. While it
runs, the progress text (in the settings app's bar, or the notification on
the desktop) names the setting that decides the current wait, as the
settings app shows it, with its value now, for example *waiting for windows:
6 of 8 in place (“Seconds to wait for one more window” = 20 s) – up to 12 s*:
that is the one to lower if the wait is longer than you need.

**Apps with their own times** (`app_rules`, the table under Apps in the
settings app): an app that needs longer to close, should be started after the
others, or opens its windows slowly gets its own seconds for that, in place
of the general setting; for the other apps nothing changes. DaVinci Resolve
has them by default, under its window id `resolve` (120 s to close, started 15 s after the others, 60 s for
its window). The progress text then names the app's own time, for example
*closing DaVinci Resolve (“Seconds to close” of DaVinci Resolve = 120 s)*.
In the settings file:

```
app_rules = resolve close=120 late=15 window=60; org.kde.kdenlive close=60
```

Change settings in the file, or with
`plasma-reopen-windows config set NAME VALUE` (keeps the comments; checks the
value). `plasma-reopen-windows config` shows them all.

## How it works

1. **Save:** a small KWin script lists every window (app, screen, geometry,
   desktop, state, stacking order). Konsole reports each terminal's folder
   and its split views over D-Bus. Playing or paused videos are read over MPRIS, the default sound
   output from PipeWire.
2. **Close:** each app is quit as a whole: browsers and VS Code with SIGTERM
   (their clean quit), Dolphin window by window with its Quit action (each
   writes its tabs and split views to Dolphin's session file, which is read
   before the next one closes), Konsole after its tabs are recorded, other apps by closing their windows like the ✕ button.
3. **Shut down / restart** through Plasma (`org.kde.Shutdown`), so Plasma
   saves nothing of its own on top. For Save & Update & Restart the updates
   are downloaded first (`pkcon update --only-download`) and armed after the
   apps closed (`pkcon offline-trigger`).
4. **Restore at login:** starts the apps (Konsole and Dolphin with their tabs and
   split views), matches the
   new windows to the saved ones by app and title (a browser window whose
   title changed, for example because Chrome put its "What's New" tab in
   front after an update, by its pages; then this tool also places it and
   brings the saved tab to the front again), moves them back, restores
   the stacking order, seeks and pauses the videos, and selects the sound
   output again. Browser windows Chrome did not bring back are opened again
   (see below).

### How a browser window is recognized after a restart

Every save records each browser window's pages: from the browser's session
file, and, with Plasma Browser Integration, the pages open at that moment
(the browser writes its file with a delay; a window opened shortly before the
save can be missing from it). After the restart each browser window that
appears is compared with the saved ones:

| The window that appears | Is taken as |
|---|---|
| has the saved window's title (its front tab) | that saved window. "Remember Window Positions", if it handles the browser, places it; otherwise this tool |
| has another title, but **at least half** of a saved window's pages | that saved window. This tool places it (the script, which goes by the title, cannot) and brings the saved front tab to the front again, so its video can be put back too |
| has another title and some, but less than half, of a saved window's pages | that saved window only if it is the last one of the browser still missing, after a wait |
| has **none** of the saved window's pages | a new window, never a saved one: left where it opened |

Only the saved pages count, not the new ones: tabs you added, or Chrome's
"What's New" tab after an update, change nothing. A window with 3 saved pages
that still has 2 of them is recognized, however many new tabs it has; one
with 1 of them only as the last missing window; one with none of them is a
new window. A window whose pages the browser has not written yet waits about
18 s before it is taken as the last missing one.

A saved window that has not appeared when the others are done, and whose
pages are open nowhere (the browser lost it), is opened again by this tool
with its pages, or at least the front page, and placed. Firefox: recognized
by its pages too, but a lost Firefox window is not opened again (its session
file needs the profile, which only a running Firefox tells).

## Troubleshooting

| What you see | What to do |
|---|---|
| "Shutdown cancelled: X did not close" | X probably asks to save something: answer it or close X, then try again |
| "Programs are still running in Konsole" | finish or stop them, then try again |
| Apps came back, windows not in place | with "Remember Window Positions" on, that script places the apps it handles and this tool the rest (the log says which); to let this tool place everything, set `place_windows = yes` and turn the script off |
| After a Chrome update a window is on the wrong screen, with "What's New" in front | Chrome adds that tab after an update, so the window's title is not the saved one. This tool then recognizes the window by its pages; that needs the window's pages in the save, which saves made before this version lack. The tab search of Plasma Browser Integration (the browser extension) makes it more reliable: with it, the tool also finds pages Chrome had not written down yet |
| Chrome asks "The profile appears to be in use by another Google Chrome process ... on another computer" | the computer's name changed since the last session: without a fixed name, Linux takes the one the network gives (or `fedora`), and Chrome's lock holds the old one. This tool removes such a lock before starting the browser if the name is one this computer had (it notes its names at every save) and the lock is from before the current start. For good: give the computer a fixed name, `sudo hostnamectl hostname <name>`. Clicking *Unlock Profile and Relaunch* is safe when no other computer uses this home folder |
| Nothing came back | `plasma-reopen-windows status` and the log; the autostart entry must exist in `~/.config/autostart/` |
| An app should not be touched | add its id to `exclude` |
| An app you did not open (Spectacle, the settings app) starts at login | Plasma's own session restore started it (its list: `~/.local/state/plasmasessionrestorestaterc`): choose *Start with an empty session* (see Use) |
| "Update cancelled: the new kernel needs about N MB on /boot" | `/boot` is full of old kernels (on Fedora about 200 MB each with its boot image; a 1 GB `/boot` holds three plus the rescue one). Remove the oldest kernel (`sudo dnf remove kernel*-<old version>`, never the running one, `uname -r`) and keep two from now on: add `installonly_limit=2` under `[main]` in `/etc/dnf/dnf.conf` |
| "Update cancelled: the updates could not be downloaded" | no network, or another update is running (Discover): wait and try again; the log has pkcon's last lines |
| No sound after a restart, the output is shown as muted | versions before 1.0.1 could leave the outputs muted when the settings app was closed during a load, and the sound system remembers that. Turn them on once in the volume applet, and update |
| Bluetooth speaker or headset silent after login, or sounds like a phone call | an app that records (OBS, DaVinci Resolve, video calls) is using the speaker's built-in microphone, which forces it into headset mode. Pick the laptop microphone as default input (speaker icon → microphone), then reconnect the speaker. To stop the automatic switch for good, see below |
| DaVinci Resolve hangs at "Loading Projects" | same cause: its audio input is the Bluetooth device's microphone. Fix as above; it is not caused by this tool |

**Keep Bluetooth speakers in music mode.** Create
`~/.config/wireplumber/wireplumber.conf.d/51-bluetooth-no-headset-autoswitch.conf`:

```
wireplumber.settings = {
  bluetooth.autoswitch-to-headset-profile = false
}
```

then `systemctl --user restart wireplumber`. Apps that want a microphone then
use the laptop's, and the speaker stays in music mode. Delete the file to undo
it.

## Uninstall

```bash
bash uninstall.sh
```

Removes the tool, the menu entries and the autostart entry, and asks before
deleting the settings and the saved session.

## Development

The code is a small Python package in `src/plasma_reopen_windows/` (`config`,
`kwin`, `apps`, `session`, `konsole`, `dolphin`, `remote`, `media`, `audio`,
`cli` and more), started by
`src/plasma-reopen-windows`. Tests use only the standard library:

```bash
python3 -m unittest discover -s tests -v
```

`install.sh` runs them first and installs nothing if one fails.

## License

MIT, see [LICENSE](LICENSE).
