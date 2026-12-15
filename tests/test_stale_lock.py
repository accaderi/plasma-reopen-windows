"""A Chrome lock left under an earlier name of this computer is removed before
the browser starts; any other lock is left alone (fake browser folder)."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import _isolated  # noqa: E402,F401  (before the package: temporary folders)
from plasma_reopen_windows import browser_copy as bc  # noqa: E402

BOOT = 1_000_000


class TestStaleLock(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        os.makedirs(bc.STATE_DIR, exist_ok=True)
        with open(bc.HOST_NAMES, "w") as f:
            json.dump(["DESKTOP-OLD", "now-name"], f)
        patches = [mock.patch.object(bc.socket, "gethostname", return_value="now-name"),
                   mock.patch.object(bc, "boot_time", return_value=BOOT)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def lock(self, host, made=BOOT - 3600):
        for n, target in (("SingletonLock", "%s-4708" % host), ("SingletonCookie", "123"),
                          ("SingletonSocket", "/tmp/com.google.Chrome.x/SingletonSocket")):
            os.symlink(target, os.path.join(self.dir, n))
        os.utime(os.path.join(self.dir, "SingletonLock"), (made, made), follow_symlinks=False)

    def exists(self):
        return [n for n in ("SingletonLock", "SingletonSocket", "SingletonCookie")
                if os.path.lexists(os.path.join(self.dir, n))]

    def test_earlier_name_before_boot_is_removed(self):
        self.lock("DESKTOP-OLD")
        self.assertTrue(bc.clear_stale_lock(self.dir))
        self.assertEqual(self.exists(), [])

    def test_current_name_is_left_to_the_browser(self):
        self.lock("now-name")
        self.assertFalse(bc.clear_stale_lock(self.dir))
        self.assertEqual(len(self.exists()), 3)

    def test_unknown_computer_is_never_touched(self):
        self.lock("other-pc")
        self.assertFalse(bc.clear_stale_lock(self.dir))
        self.assertEqual(len(self.exists()), 3)

    def test_lock_from_this_boot_is_kept(self):
        self.lock("DESKTOP-OLD", made=BOOT + 60)
        self.assertFalse(bc.clear_stale_lock(self.dir))
        self.assertEqual(len(self.exists()), 3)

    def test_no_lock(self):
        self.assertFalse(bc.clear_stale_lock(self.dir))

    def test_names_are_remembered_once(self):
        os.remove(bc.HOST_NAMES)
        bc.remember_host_name()
        bc.remember_host_name()
        self.assertEqual(bc.known_host_names(), ["now-name"])


if __name__ == "__main__":
    unittest.main()
