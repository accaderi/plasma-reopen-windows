"""An app started several times comes back as often, and with its files."""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import _isolated  # noqa: E402,F401  (before the package: temporary folders)
from plasma_reopen_windows import apps  # noqa: E402

KWRITE = "org.kde.kwrite"


def win(pid, caption="Welcome — KWrite"):
    return {"app": KWRITE, "pid": pid, "caption": caption, "id": str(pid)}


class TestSpec(unittest.TestCase):
    def spec(self, wins, known, apart=None):
        with mock.patch.object(apps, "find_desktop", return_value=KWRITE), \
                mock.patch.object(apps, "doc_file", side_effect=lambda app, w: known.get(w["pid"])), \
                mock.patch.object(apps, "started_apart", return_value=apart or sorted({w["pid"] for w in wins})):
            return apps.launch_spec(KWRITE, "generic", wins, {}, {})

    def starts(self, spec):
        with mock.patch.object(apps, "command_with_file", side_effect=lambda d, f: ["kwrite", f]), \
                mock.patch.object(apps.subprocess, "Popen") as run, mock.patch.object(apps, "progress"), \
                mock.patch.object(apps, "log"), mock.patch.object(apps.time, "sleep"):
            apps.relaunch([spec])
        return [c[0][0][-1] for c in run.call_args_list]

    def test_two_without_a_file(self):
        self.assertEqual(self.starts(self.spec([win(1), win(2)], {})), [KWRITE, KWRITE])

    def test_one_with_and_one_without(self):
        self.assertEqual(self.starts(self.spec([win(1), win(2)], {2: "/a.txt"})), ["/a.txt", KWRITE])

    def test_both_with_a_file(self):
        self.assertEqual(self.starts(self.spec([win(1), win(2)], {1: "/a", 2: "/b"})), ["/a", "/b"])

    def test_two_windows_of_one_process_start_it_once(self):
        spec = self.spec([win(1), win(1)], {})
        self.assertNotIn("empty", spec)
        self.assertEqual(self.starts(spec), [KWRITE])

    def test_helper_process_is_not_started(self):
        self.assertEqual(self.starts(self.spec([win(1), win(2)], {}, apart=[1])), [KWRITE])


class TestProcesses(unittest.TestCase):
    def test_apart_or_child(self):
        a, b = (subprocess.Popen(["sleep", "30"]) for _ in range(2))
        c = subprocess.Popen(["cat"], stdin=subprocess.PIPE)
        try:
            self.assertEqual(apps.started_apart({a.pid, b.pid}), sorted([a.pid, b.pid]))
            self.assertEqual(apps.started_apart({a.pid, c.pid}), [])          # two different programs
        finally:
            for p in (a, b, c):
                p.kill()
                p.wait()
            c.stdin.close()


class TestFile(unittest.TestCase):
    def test_star_of_unsaved_changes(self):
        for name in ("a b.txt", "a b.txt *", "*a b.txt", " a b.txt * "):
            self.assertEqual(apps.title_name(name), "a b.txt")

    def test_file_from_the_command_line(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "a b.txt")
            with open(path, "w") as f:
                f.write("x")
            p = subprocess.Popen(["tail", "-f", path], stdout=subprocess.DEVNULL)
            try:
                with mock.patch.object(apps, "recent_file", return_value=None):
                    self.assertEqual(apps.doc_file(KWRITE, win(p.pid, "a b.txt * — KWrite")), path)
                    self.assertIsNone(apps.doc_file(KWRITE, win(p.pid, "other.txt — KWrite")))
            finally:
                p.kill()
                p.wait()


if __name__ == "__main__":
    unittest.main()
