"""Konsole's split views: read as a tree, written as Konsole's layout file."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import _isolated  # noqa: E402,F401  (before the package: temporary folders)
from plasma_reopen_windows import apps, konsole  # noqa: E402

# as measured with Konsole 26.12: a split in a split, and a plain second tab
HIERARCHY = ["(0)[0|(1){1|2}]", "(2)[3]"]
SESSIONS = ["3", "2", "1", "4"]
FOLDERS = {"1": "/left", "2": "/top", "3": "/bottom", "4": "/second"}
SIZES = {0: [70.4, 29.6], 1: [50.0, 50.0]}
TREE = {"split": "Horizontal", "sizes": [71, 29],
        "parts": ["/left", {"split": "Vertical", "sizes": [50, 50], "parts": ["/top", "/bottom"]}]}


def fake_call(hierarchy):
    def call(bus, service, path, method, args=None, reply=None, iface=None):
        return hierarchy if method == "viewHierarchy" else SIZES[args.unpack()[0]]
    return call


class TestRead(unittest.TestCase):
    def read(self, hierarchy, sessions=SESSIONS):
        with mock.patch.object(konsole, "call", fake_call(hierarchy)), mock.patch.object(konsole, "log"):
            return konsole.read_splits(None, "s", "/Windows/1", sessions, FOLDERS)

    def test_split_in_a_split(self):
        self.assertEqual(self.read(HIERARCHY), [TREE, "/second"])

    def test_no_split(self):
        self.assertIsNone(self.read(["(0)[0]", "(1)[1]"], ["1", "2"]))

    def test_unknown_answers_fall_back_to_tabs(self):
        for h in (["(0)<0|1>"], ["(0)[0|"], ["nonsense"], ["(0)[0|1|2|3|4]"]):
            self.assertIsNone(self.read(h))


class TestWrite(unittest.TestCase):
    def test_layout_file(self):
        w = konsole.layout(TREE)
        self.assertEqual((w["Orientation"], w["Widgets"][1]["Orientation"]), ("Horizontal", "Vertical"))
        self.assertEqual(w["Widgets"][1]["Widgets"][0]["WorkingDirectory"], "/top")
        self.assertEqual(len(konsole.layout("/second")["Widgets"]), 1)

    def test_percents_are_accepted_by_konsole(self):
        for sizes in ([1, 1, 1], [70.4, 29.6], [1000, 1], [3, 3, 3, 3, 3, 3, 3]):
            p = konsole.percents(sizes)
            self.assertEqual((sum(p), min(p) >= 1), (100, True))
        self.assertEqual(konsole.percents([]), [])


class TestStart(unittest.TestCase):
    def start(self, tabs, splits):
        t = konsole.Tabs(tabs)
        t.splits = splits
        spec = apps.launch_spec("org.kde.konsole", "konsole", [{"pid": 5}], {5: [t]}, {})
        with mock.patch.object(apps, "open_window") as split, mock.patch.object(apps.subprocess, "Popen") as plain, \
                mock.patch.object(apps, "progress"), mock.patch.object(apps, "log"), \
                mock.patch.object(apps.time, "sleep"):
            apps.relaunch([spec])
        return spec, split, plain

    def test_split_window(self):
        spec, split, plain = self.start(["/bottom", "/top", "/left", "/second"], [TREE, "/second"])
        split.assert_called_once_with([TREE, "/second"])
        plain.assert_not_called()

    def test_plain_window_as_before(self):
        spec, split, plain = self.start(["/a"], None)
        self.assertEqual(spec, {"app": "org.kde.konsole", "konsole": [["/a"]]})
        split.assert_not_called()
        plain.assert_called_once()

    def test_edited_folders_decide(self):
        spec, split, plain = self.start(["/new", "/top", "/left", "/second"], [TREE, "/second"])
        split.assert_not_called()


if __name__ == "__main__":
    unittest.main()
