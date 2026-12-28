"""shutdown --yes and --remote: decisions about apps that stay open, from outside."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import _isolated  # noqa: E402,F401  (before the package: temporary folders)
from plasma_reopen_windows import cli, session  # noqa: E402
from plasma_reopen_windows.remote import Remote  # noqa: E402


def win(app, caption="doc"):
    return {"app": app, "id": app, "pid": 1, "caption": caption, "stack": 0}


class RemoteCase(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        self.asked = []          # the blockers of every question, in order

    def answers(self, *replies):
        """Somebody outside: answers one question after the other."""
        def run():
            seen = set()
            for reply in replies:
                while True:
                    try:
                        with open(os.path.join(self.dir, "state.json")) as f:
                            s = json.load(f)
                    except (OSError, ValueError):
                        s = {}
                    if s.get("state") == "waiting" and s["token"] not in seen:
                        break
                    time.sleep(0.02)
                seen.add(s["token"])
                self.asked.append([b["app"] for b in s["blockers"]])
                with open(os.path.join(self.dir, "a.tmp"), "w") as f:
                    json.dump(dict({"token": s["token"]}, **reply), f)
                os.replace(os.path.join(self.dir, "a.tmp"), os.path.join(self.dir, "answer.json"))
        t = threading.Thread(target=run, daemon=True)
        t.start()
        self.addCleanup(t.join, 5)


class TestDecide(RemoteCase):
    def test_wrong_token_is_ignored(self):
        with open(os.path.join(self.dir, "answer.json"), "w") as f:
            json.dump({"token": "old", "close": ["x"]}, f)
        with mock.patch("plasma_reopen_windows.remote.ANSWER_TIME", 0.1):
            self.assertIsNone(Remote(self.dir).decide([{"app": "x"}]))

    def test_only_listed_apps_can_be_ended(self):
        self.answers({"close": ["x", "other"]})
        self.assertEqual(Remote(self.dir).decide([{"app": "x"}]), {"x"})


class TestCloseApps(RemoteCase):
    def close(self, stubborn, twice=()):
        """close_apps_remote with apps of which these stay open until ended."""
        self.open = {"org.a", "org.b", "org.c"}
        self.ended = []

        def wait_closed(kw, app, kind, ws, pids, limit):
            if app not in stubborn:
                self.open -= set(pids)
            return not self.open & set(pids)

        def end_app(pids):
            self.ended += pids
            self.open -= set(pids)

        with mock.patch.object(session, "launch_spec", side_effect=lambda app, *a: {"app": app}), \
                mock.patch.object(session, "quit_app", side_effect=lambda kw, app, k, ws: [w["pid"] for w in ws]), \
                mock.patch.object(session, "find_desktop", return_value=None), \
                mock.patch.object(session, "app_name", side_effect=lambda a: a), \
                mock.patch.object(session, "wait_closed", side_effect=wait_closed), \
                mock.patch.object(session, "end_app", side_effect=end_app), \
                mock.patch.object(session, "placement_for", return_value=set()), \
                mock.patch.object(session, "bring_back") as self.back:
            apps = {a: [dict(win(a), pid=a)] for a in sorted(self.open)}
            for a in twice:
                apps[a].append(dict(win(a), pid=a + "2", id=a + "2"))
                self.open.add(a + "2")
            kw = mock.Mock()
            kw.windows.side_effect = lambda: {"windows": [{"id": i} for i in sorted(self.open) + ["open-now"]]}
            st = {"apps": apps, "konsole": {}, "files": {}, "sound": None, "wins": sum(apps.values(), []),
                  "media": [{"app": "org.a"}, {"app": "org.b"}]}
            return session.close_apps_remote(kw, st, Remote(self.dir))

    def test_all_blockers_together_then_one_by_one(self):
        self.answers({"close": ["org.c"]}, {"close": ["org.b"]})
        launches = self.close({"org.b", "org.c"})
        self.assertEqual(self.asked, [["org.b", "org.c"], ["org.b"]])
        self.assertEqual(self.ended, ["org.c", "org.b"])
        self.assertEqual([l["app"] for l in launches], ["org.a", "org.b", "org.c"])

    def test_cancel_reopens_only_what_was_closed(self):
        self.answers({"cancel": True})
        self.assertIsNone(self.close({"org.b"}))
        self.assertEqual(self.ended, [])
        (_, specs, windows, ignore, _), kw = self.back.call_args
        self.assertEqual([l["app"] for l in specs], ["org.a", "org.c"])
        self.assertEqual([w["app"] for w in windows], ["org.a", "org.c"])
        self.assertEqual((ignore, kw["media_items"]), ({"org.b", "open-now"}, [{"app": "org.a"}]))

    def test_app_started_twice(self):
        self.answers({"close": ["org.b:org.b2"]}, {"cancel": True})
        self.assertIsNone(self.close({"org.b"}, twice=["org.b"]))
        self.assertEqual(self.asked, [["org.b:org.b", "org.b:org.b2"], ["org.b:org.b"]])
        self.assertEqual([l["app"] for l in self.back.call_args[0][1]], ["org.a", "org.b", "org.c"])
        self.assertEqual([w["pid"] for w in self.back.call_args[0][2]], ["org.a", "org.b2", "org.c"])

    def test_nothing_in_the_way(self):
        self.assertEqual(len(self.close(set())), 3)


class TestMenu(unittest.TestCase):
    """The same from the menu: one app stays open, the shutdown ends there."""

    def test_closed_apps_go_back_to_their_places(self):
        now = {"org.a", "org.b", "org.c"}
        wins = [dict(win(a), pid=a) for a in sorted(now)]
        kw = mock.Mock()
        kw.windows.side_effect = lambda: {"windows": [{"id": i} for i in now]}

        def wait_closed(kw, app, *a):
            if app != "org.b":
                now.discard(app)
            return app != "org.b"

        st = {"apps": {w["app"]: [w] for w in wins}, "wins": wins, "konsole": {}, "files": {}, "media": [],
              "sound": None}
        with mock.patch.object(session, "launch_spec", side_effect=lambda app, *a: {"app": app}), \
                mock.patch.object(session, "quit_app", return_value=[]), \
                mock.patch.object(session, "find_desktop", return_value=None), \
                mock.patch.object(session, "notify"), mock.patch.object(session, "progress"), \
                mock.patch.object(session, "wait_closed", side_effect=wait_closed), \
                mock.patch.object(session, "placement_for", return_value=set()), \
                mock.patch.object(session, "bring_back") as back:
            self.assertIsNone(session.close_apps(kw, st["apps"], {}, {},
                                                 undo=lambda done: session.put_back(kw, st, done)))
        # org.c was not asked to close yet, org.b stayed open
        self.assertEqual([s["app"] for s in back.call_args[0][1]], ["org.a"])
        self.assertEqual([w["app"] for w in back.call_args[0][2]], ["org.a"])


class TestSave(RemoteCase):
    def save(self, busy, **kw):
        st = {"apps": {}, "busy": busy, "media": [], "sound": None, "konsole": {}, "files": {},
              "wins": [], "tabs": {}, "snap": {"outputs": [], "screens": []}}
        with mock.patch.object(session, "KWin"), mock.patch.object(session, "snapshot", return_value=st), \
                mock.patch.object(session, "close_only_apps", return_value=None), \
                mock.patch.object(session, "notify"), mock.patch.object(session, "write_json"), \
                mock.patch.object(session.subprocess, "run") as self.dialog:
            self.dialog.return_value.returncode = 0
            return session.do_save(**kw)

    def test_question_on_the_screen_only_without_yes(self):
        self.assertIsNotNone(self.save([]))
        self.dialog.assert_called_once()
        self.assertIsNotNone(self.save([], yes=True))
        self.dialog.assert_not_called()

    def test_yes_alone_still_stops_at_a_running_program(self):
        self.assertIsNone(self.save([("/tmp", "make")], yes=True))

    def test_running_program_is_a_decision(self):
        self.answers({"close": ["org.kde.konsole"]})
        self.assertIsNotNone(self.save([("/tmp", "make")], remote=Remote(self.dir)))
        self.dialog.assert_not_called()


class TestCommand(RemoteCase):
    def state(self):
        with open(os.path.join(self.dir, "state.json")) as f:
            return json.load(f)["state"]

    def test_shuts_down_only_when_saved(self):
        for saved, state in (({}, "off"), (None, "cancelled")):
            with mock.patch.object(cli, "do_save", return_value=saved), mock.patch.object(cli, "power") as power:
                cli.leave("shutdown", ["--remote", self.dir])
            self.assertEqual(power.called, saved is not None)
            self.assertEqual(self.state(), state)

    def test_unknown_option(self):
        with self.assertRaises(SystemExit), mock.patch.object(cli, "do_save") as save:
            cli.leave("shutdown", ["--force"])
        save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
