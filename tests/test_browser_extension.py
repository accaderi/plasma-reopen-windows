"""The browser extension's helper and this tool's side of it: every video
of every tab is saved with its page, and handed back to the extension at a
restore (measured 2026-11-29: Chrome showed the desktop only the video that
started last; a paused one in another window was not saved, and played by
itself after the restore)."""
import json
import os
import struct
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import _isolated  # noqa: E402,F401  (before the package: temporary folders)
from plasma_reopen_windows import browser_host, browser_media  # noqa: E402

TABS = [  # what the extension reports: a playing video, a paused one, a preview never started
    {"url": "https://youtube.com/watch?v=1", "title": "Song - YouTube", "window": 1, "position": 120.0,
     "duration": 200.0, "paused": False, "at": 0, "width": 800, "height": 450},
    {"url": "https://youtube.com/watch?v=2", "title": "Talk - YouTube", "window": 2, "position": 300.0,
     "duration": 900.0, "paused": True, "at": 0, "width": 800, "height": 450},
    {"url": "https://youtube.com/", "title": "YouTube", "window": 2, "position": 0.0,
     "duration": 30.0, "paused": True, "at": 0, "width": 300, "height": 170},
]


class FakeExtension:
    """The extension's side of the helper's stdin/stdout."""

    def __init__(self):
        self.to_host_r, self.to_host_w = os.pipe()
        self.from_host_r, self.from_host_w = os.pipe()
        self.got = []

    def send(self, msg):
        data = json.dumps(msg).encode()
        os.write(self.to_host_w, struct.pack("<I", len(data)) + data)

    def loop(self):
        f = os.fdopen(self.from_host_r, "rb")
        while True:
            head = f.read(4)
            if len(head) < 4:
                return
            msg = json.loads(f.read(struct.unpack("<I", head)[0]))
            self.got.append(msg)
            if msg["type"] == "list":
                self.send({"type": "list", "id": msg["id"], "media": TABS})
            elif msg["type"] == "plan" and msg["id"]:
                self.send({"type": "plan", "id": msg["id"], "ok": True})


class TestExtension(unittest.TestCase):
    def setUp(self):
        self.ext = FakeExtension()
        with mock.patch.object(browser_host, "browser_app", return_value="google-chrome"):
            self.host = browser_host.Host(os.fdopen(self.ext.to_host_r, "rb"), os.fdopen(self.ext.from_host_w, "wb"))
        threading.Thread(target=self.host.run, daemon=True).start()
        threading.Thread(target=self.ext.loop, daemon=True).start()
        for _ in range(50):
            if browser_media.hosts():
                break
            time.sleep(0.05)

    def tearDown(self):
        os.close(self.ext.to_host_w)       # the browser ends: the helper ends and removes its socket
        for _ in range(50):
            if not browser_media.hosts():
                break
            time.sleep(0.05)

    def test_every_video_saved_with_its_page(self):
        saved = browser_media.saved_videos(now=10)
        self.assertEqual(saved["google-chrome"], [
            {"title": "Song - YouTube", "url": "https://youtube.com/watch?v=1", "app": "google-chrome",
             "position": 130000000, "status": "Playing", "live": False, "edge": False, "via": "extension"},   # played on 10 s
            {"title": "Talk - YouTube", "url": "https://youtube.com/watch?v=2", "app": "google-chrome",
             "position": 300000000, "status": "Paused", "live": False, "edge": False, "via": "extension"}])

    def test_handed_back_at_a_restore(self):
        items = browser_media.saved_videos(now=0)["google-chrome"]
        with mock.patch.object(browser_media, "log"):
            self.assertEqual(browser_media.put_back(items, 600), 1)
        plan = [m for m in self.ext.got if m["type"] == "plan"][-1]
        self.assertEqual([(i["url"], i["position"], i["paused"]) for i in plan["items"]],
                         [("https://youtube.com/watch?v=1", 120.0, False), ("https://youtube.com/watch?v=2", 300.0, True)])
        self.assertGreater(plan["until"], time.time() + 590)
        with open(browser_media.PLAN) as f:          # for a browser started after this
            self.assertEqual(len(json.load(f)["items"]), 2)

    def test_log_from_the_extension(self):
        with mock.patch.object(browser_host, "log") as log:
            self.ext.send({"type": "log", "text": "paused \"Talk\": it started by itself"})
            for _ in range(50):
                if log.called:
                    break
                time.sleep(0.05)
        log.assert_called_with("google-chrome extension: paused \"Talk\": it started by itself")

    def test_resume_reaches_the_extension(self):
        with mock.patch.object(browser_media, "log"):
            browser_media.put_back(browser_media.saved_videos(now=0)["google-chrome"], 600, hold=90)
        browser_media.resume()
        plan = [m for m in self.ext.got if m["type"] == "plan"][-1]
        self.assertGreater(plan["hold_until"], time.time() + 80)
        self.assertEqual(self.ext.got[-1]["type"], "resume")


class TestRestoreWithExtension(unittest.TestCase):
    def test_playing_video_waits_for_the_sound(self):
        """A saved playing video waits at its moment while the sound is off,
        and plays when it is on again (measured 2026-11-29: a live stream ran
        on silently for half a minute)."""
        from plasma_reopen_windows import session
        video = {"title": "Song - YouTube", "url": "u", "app": "google-chrome", "position": 5000000,
                 "status": "Playing", "live": False, "via": "extension"}
        kw = mock.Mock()
        kw.windows.return_value = {"windows": [], "screens": []}
        calls = []
        shift = []
        real = time.time
        with mock.patch("plasma_reopen_windows.browser_media.put_back",
                        side_effect=lambda items, secs, hold=0: calls.append(("plan", len(items), hold))), \
                mock.patch("plasma_reopen_windows.browser_media.resume", side_effect=lambda: calls.append("resume")), \
                mock.patch.object(session, "mpris_players", return_value=[]), \
                mock.patch("plasma_reopen_windows.media.mpris_players", return_value=[]), \
                mock.patch.object(session, "relaunch"), mock.patch.object(session, "wait_for_quiet"), \
                mock.patch.object(session, "mute_outputs", side_effect=lambda quiet=False: [] if quiet else ["out"]), \
                mock.patch.object(session, "unmute_outputs", side_effect=lambda n: calls.append("sound on")), \
                mock.patch.object(session.time, "sleep", side_effect=shift.append), \
                mock.patch.object(session.time, "time", side_effect=lambda: real() + sum(shift)):
            session.bring_back(kw, [{"app": "google-chrome"}], [], set(), set(), media_items=[video],
                               timeout=60, settle=2, login=True)
        self.assertEqual(calls[0][:2], ("plan", 1))
        self.assertGreater(calls[0][2], 0)                      # waits while the sound is off
        self.assertEqual(calls[1:3], ["sound on", "resume"])    # and plays when it is on


class TestPlanAtStart(unittest.TestCase):
    def test_plan_given_when_the_browser_starts(self):
        with open(browser_media.PLAN, "w") as f:
            json.dump({"until": time.time() + 60, "items": [{"url": "u", "position": 5, "paused": True}]}, f)
        out = []
        host = browser_host.Host(mock.Mock(), mock.Mock())
        with mock.patch.object(host, "send", side_effect=out.append):
            host.give_plan()
        self.assertEqual(out[0]["type"], "plan")
        with open(browser_media.PLAN, "w") as f:
            json.dump({"until": time.time() - 1, "items": []}, f)
        out.clear()
        with mock.patch.object(host, "send", side_effect=out.append):
            host.give_plan()
        self.assertEqual(out, [])                    # an old plan is not used


class TestChannel(unittest.TestCase):
    def test_logging_does_not_break_the_channel(self):
        """The helper as the browser starts it: a log line from the extension
        must not reach the browser (measured 2026-11-29: it was printed to
        stdout, Chrome read it as a 1.7 GB message and ended the helper every
        10 s, and every new helper put the videos back again)."""
        import subprocess
        script = os.path.join(os.path.dirname(__file__), "..", "src", "plasma-reopen-windows-browser-host")
        p = subprocess.Popen([sys.executable, script, "chrome-extension://test/"], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        data = json.dumps({"type": "log", "text": "paused it"}).encode()
        p.stdin.write(struct.pack("<I", len(data)) + data)
        p.stdin.flush()
        time.sleep(1)
        self.assertIsNone(p.poll())                      # still running
        p.stdin.close()
        out, err = p.communicate(timeout=10)
        while out:                                       # only whole messages on stdout
            n = struct.unpack("<I", out[:4])[0]
            json.loads(out[4:4 + n])
            out = out[4 + n:]
        self.assertIn(b"paused it", err)


if __name__ == "__main__":
    unittest.main()
