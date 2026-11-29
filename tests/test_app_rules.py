"""Apps with times of their own (app_rules): DaVinci Resolve needs about 2
minutes to close and starts slowly; other apps can get such times too."""
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import _isolated  # noqa: E402,F401  (before the package: temporary folders)
from plasma_reopen_windows import apps, config, session  # noqa: E402

RESOLVE = "resolve"


class TestParse(unittest.TestCase):
    def test_default_has_resolve(self):
        rules = config.parse_rules(config.DEFAULTS["app_rules"])
        self.assertEqual(rules[RESOLVE], {"close": 120, "late": 15, "window": 60})

    def test_normalised_and_checked(self):
        st = config.find_setting("app_rules")
        self.assertEqual(config.check_value(st, " org.x  window=40 close=60 ;; org.y late=5 "),
                         "org.x close=60 window=40; org.y late=5")
        for bad in ("close=60", "org.x close=abc", "org.x wait=5", "org.x close=5000"):
            with self.assertRaises(ValueError):
                config.check_value(st, bad)

    def test_lenient_when_reading(self):
        self.assertEqual(config.parse_rules("org.x close=abc window=30"), {"org.x": {"window": 30}})


class TestUse(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(config.CFG, {"app_rules": "org.slow close=90 late=7 window=45"})
        p.start()
        self.addCleanup(p.stop)

    def test_close_time_of_its_own(self):
        kw = mock.Mock()
        waited = {}
        with mock.patch.object(session, "launch_spec", return_value={"app": "x"}), \
                mock.patch.object(session, "quit_app", return_value=[]), \
                mock.patch.object(session, "find_desktop", return_value=None), \
                mock.patch.object(session, "progress") as prog, \
                mock.patch.object(session, "wait_closed", side_effect=lambda kw, app, k, ws, p, limit:
                                  waited.setdefault(app, limit) or True):
            session.close_apps(kw, {"org.slow": [{}], "org.fast": [{}]}, {}, {})
        self.assertEqual(waited, {"org.slow": 90, "org.fast": 30})
        texts = [c[0][0] for c in prog.call_args_list]
        self.assertTrue(any("of " in t and "= 90 s" in t for t in texts), texts)
        self.assertTrue(any("“Seconds an app may take to close” = 30 s" in t for t in texts), texts)

    def test_started_last_and_later(self):
        order, slept = [], []
        with mock.patch.object(apps.subprocess, "Popen", side_effect=lambda cmd, **k: order.append(cmd)), \
                mock.patch.object(apps, "progress"), mock.patch.object(apps, "log"), \
                mock.patch.object(apps.time, "sleep", side_effect=slept.append):
            apps.relaunch([{"app": "org.slow", "desktop": "org.slow"}, {"app": "org.fast", "desktop": "org.fast"}])
        self.assertEqual([c[-1] for c in order], ["org.fast", "org.slow"])
        self.assertIn(7, slept)

    def test_waits_longer_for_its_window(self):
        kw = mock.Mock()
        kw.windows.return_value = {"windows": [], "screens": []}
        slow = {"id": "s", "app": "org.slow", "caption": "Project"}
        fast = {"id": "f", "app": "org.fast", "caption": "Doc"}
        placer = session.Placer(kw, {"windows": [fast, slow]}, set())
        self.assertEqual(placer.settle(20), (45, "org.slow"))
        placer.todo["org.slow"] = []
        self.assertEqual(placer.settle(20), (20, None))       # its window is there: the general time

    def test_progress_names_the_app_rule(self):
        placer = mock.Mock(matched=[], last_match=time.time(), todo={"org.slow": [1]})
        placer.waiting.return_value = [1]
        placer.browser_until.return_value = 0
        placer.settle.return_value = (45, "org.slow")
        texts = []
        with mock.patch.object(session, "progress", side_effect=lambda t, *a, **k: texts.append(t)), \
                mock.patch.object(session, "app_name", return_value="Slow App"):
            session.report_wait(placer, mock.Mock(todo=[]), 2, time.time() + 100, 20, 0, 0)
        self.assertIn("(“Seconds to wait for its window” of Slow App = 45 s)", texts[0])


if __name__ == "__main__":
    unittest.main()
