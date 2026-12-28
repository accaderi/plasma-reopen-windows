"""Dolphin restores only the window closed last: the others are opened again."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import _isolated  # noqa: E402,F401  (before the package: temporary folders)
from plasma_reopen_windows import dolphin, reopen, session  # noqa: E402

APP = "org.kde.dolphin"


def win(wid, caption, folders=None, **more):
    w = {"id": wid, "app": APP, "pid": 7, "caption": caption + " — Dolphin", "desktops": [], "maximize": 0,
         "fullscreen": False, "keepAbove": False, "minimized": False, "output": "DP-1", "stack": 0,
         "x": 0, "y": 0, "width": 800, "height": 600}
    if folders:
        w["folders"] = folders
    return dict(w, **more)


class TestDolphin(unittest.TestCase):
    def test_folders_go_to_the_right_window(self):
        """Both windows have Downloads open; their titles decide."""
        wins = [win("one", "Downloads"), win("two", "Documents")]
        found = [("Documents", ["/h/Documents", "/h/Downloads"], "left"),
                 ("Downloads", ["/h/Downloads"], None)]
        with mock.patch.object(reopen, "recent_folders", return_value=[]), \
                mock.patch.object(reopen, "dolphin_windows", return_value=found):
            out = reopen.details(None, wins, {})
        self.assertEqual(out, {"one": {"folders": ["/h/Downloads"]},
                               "two": {"folders": ["/h/Documents", "/h/Downloads"], "split": "left"}})

    def test_folder_in_front_is_opened_last(self):
        with mock.patch.object(reopen, "exec_args", return_value=["dolphin"]):
            cmd = reopen.command(win("one", "Documents", ["/h/Documents", "/h/Downloads"]), APP)["cmd"]
        self.assertEqual(cmd, ["dolphin", "--new-window", "file:///h/Downloads", "file:///h/Documents"])

    def test_split_view(self):
        def cmd(folders, split):
            with mock.patch.object(reopen, "exec_args", return_value=["dolphin"]):
                spec = reopen.command(win("one", "Documents", folders, split=split), APP)
            return [a.removeprefix("file:///h/") for a in spec["cmd"][2:]], spec.get("front")
        two = ["/h/Documents", "/h/Downloads"]                    # Documents in front
        self.assertEqual(cmd(two, "right"), (["--split", "Downloads", "Documents"], None))
        self.assertEqual(cmd(two, "left"), (["--split", "Documents", "Downloads"], "/h/Documents"))
        self.assertEqual(cmd(two[:1], "right"), (["--split", "Documents", "Documents"], None))
        self.assertEqual(cmd(two + ["/h/c"], "right")[0][0], "Downloads")     # edited: tabs

    def test_split_only_with_one_tab(self):
        def ask(**now):
            def call(bus, service, path, iface, method, args, sig):
                return (now[path.rsplit("/", 1)[1] + "_" + args.unpack()[1]],)
            with mock.patch.object(reopen, "_call", call):
                return reopen.dolphin_split(None, "s", "/dolphin/Dolphin_1")
        texts = {"popout_split_view_text": "Pop out Left View"}
        self.assertEqual(ask(popout_split_view_enabled=True, activate_next_tab_enabled=False, **texts), "left")
        self.assertIsNone(ask(popout_split_view_enabled=True, activate_next_tab_enabled=True, **texts))
        self.assertIsNone(ask(popout_split_view_enabled=False, activate_next_tab_enabled=False, **texts))

    def test_missing_window_opened_again(self):
        kw = mock.Mock()
        kw.windows.return_value = {"windows": [win("{a}", "Documents")], "screens": []}
        saved = [win("s1", "Documents", ["/h/Documents"]), win("s2", "Downloads", ["/h/Downloads"])]
        placer = session.Placer(kw, {"windows": saved}, set(), move=set())
        placer.step()
        self.assertEqual([c["id"] for c in placer.lost()], ["s2"])

        def appear(specs, kw):
            kw.windows.return_value["windows"].append(win("{b}", "Downloads"))
        with mock.patch.object(reopen, "exec_args", return_value=["dolphin"]), mock.patch("time.sleep"), \
                mock.patch.object(session, "relaunch", side_effect=appear) as relaunch:
            session.reopen_lost(kw, placer, [{"app": APP, "desktop": APP}], wait=5)
        self.assertEqual(relaunch.call_args[0][0][0]["cmd"][-1], "file:///h/Downloads")
        self.assertEqual(placer.matched[-1], (saved[1], "{b}"))

    def test_session_file(self):
        with tempfile.NamedTemporaryFile("w", suffix="x") as f:
            f.write("[1]\nActive Tab Index=1\nTab Count=2\n\n"
                    "[1][Tabs][0]\nState=\\x00\\x04%5B[x]\nUrls=file:///h/a%20b,file:///h/c\n\n"
                    "[1][Tabs][1]\nUrls=file:///h/d\n\n[Number]\nNumberOfWindows=1\n")
            f.flush()
            self.assertEqual(dolphin.read_tabs(f.name), ([["/h/a b", "/h/c"], ["/h/d"]], 1))
        self.assertIsNone(dolphin.read_tabs("/does/not/exist"))

    def test_exact_tabs(self):
        w = win("one", "Downloads", ["/h/Documents", "/h/Downloads", "/h/c"],
                panes=[["/h/c"], ["/h/Downloads", "/h/Documents"]], active_tab=1)
        with mock.patch.object(reopen, "exec_args", return_value=["dolphin"]):
            spec = reopen.command(w, APP)
            right = reopen.command(dict(w, caption="Documents — Dolphin"), APP)
        self.assertEqual(spec["cmd"], ["dolphin", "--new-window", "file:///h/c"])
        self.assertEqual((spec["panes"], spec["active_tab"], spec["front"]), (w["panes"], 1, "/h/Downloads"))
        self.assertEqual(right["front"], "/h/Documents")

    def test_two_windows_are_opened_by_this_tool(self):
        launches = [{"app": "org.a"}, {"app": APP, "desktop": APP}]
        two = [win("s1", "Documents", ["/h/Documents"]), win("s2", "c", ["/h/c"])]
        with mock.patch.object(reopen, "exec_args", return_value=["dolphin"]), \
                mock.patch("plasma_reopen_windows.konsole.services", return_value=set()):
            out, own = session.dolphin_windows(mock.Mock(), launches, two)
            self.assertEqual([s.get("cmd", ["-"])[-1] for s in out], ["-", "file:///h/Documents", "file:///h/c"])
            self.assertEqual(own, {"s1", "s2"})
            # one window: Dolphin does it, with everything it remembers
            self.assertEqual(session.dolphin_windows(mock.Mock(), launches, two[:1]), (launches, set()))
            # a window whose folder is not known: as before
            unknown = [two[0], win("s3", "x")]
            self.assertEqual(session.dolphin_windows(mock.Mock(), launches, unknown), (launches, set()))

    def test_same_titles_keep_their_order(self):
        kw = mock.Mock()
        kw.windows.return_value = {"windows": [win("{%d}" % i, "Documents") for i in range(3)], "screens": []}
        saved = [win("s%d" % i, "Documents", ["/h/Documents"]) for i in range(3)]
        placer = session.Placer(kw, {"windows": saved}, set(), move=set())
        placer.force = {"s0", "s1", "s2"}
        placer.step()
        self.assertEqual([(c["id"], wid) for c, wid in placer.matched], [("s0", "{0}"), ("s1", "{1}"), ("s2", "{2}")])


if __name__ == "__main__":
    unittest.main()
