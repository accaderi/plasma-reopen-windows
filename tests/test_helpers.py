"""Pure helper functions: paths, titles, similarity."""
import os
import sys
import tempfile
import unittest
import unittest.mock
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import _isolated  # noqa: E402,F401  (before the package: temporary folders)
from plasma_reopen_windows import apps, media, session  # noqa: E402


class TestHelpers(unittest.TestCase):
    def test_real_path(self):
        self.assertEqual(apps.real_path("/run/user/1000/kio-fuse-AbC/file/mnt/x/a b.mkv"), "/mnt/x/a b.mkv")
        self.assertEqual(apps.real_path("/run/user/1000/kio-fuse-AbC/smb/host/share/f"), "smb://host/share/f")
        self.assertEqual(apps.real_path("/home/user/f.txt"), "/home/user/f.txt")

    def test_strip_caption(self):
        self.assertEqual(session.strip_caption("README.md - proj - Visual Studio Code"), "readme.md - proj")
        self.assertEqual(session.strip_caption("Models : bash — Konsole"), "models : bash")

    def test_similar(self):
        self.assertGreater(media.similar("Dark City (1998)", "dark city (1998) "), 0.95)
        self.assertLess(media.similar("YouTube", "Dark City"), 0.6)

    def test_recent_file(self):
        with tempfile.TemporaryDirectory() as home:
            os.makedirs(home + "/.local/share")
            pics = [home + "/" + n for n in ("photo 08.jpg", "scan - 10x15.png")]
            for p in pics:
                open(p, "w").close()
            with open(home + "/.local/share/recently-used.xbel", "w") as f:
                f.write("<xbel>%s</xbel>" % "".join(
                    '<bookmark href="file://%s" modified="2026"><application name="gwenview"/></bookmark>'
                    % urllib.parse.quote(p) for p in pics))
            with unittest.mock.patch.dict(os.environ, {"HOME": home}):
                for caption, want in (("photo 08.jpg - 1920x1080 - 100% — Gwenview", pics[0]),
                                      ("photo 08.jpg - 1920x1080 — Gwenview", pics[0]),
                                      ("photo 08.jpg — Gwenview", pics[0]),
                                      ("scan - 10x15.png - 800x600 - 33% — Gwenview", pics[1]),
                                      ("other.jpg - 1920x1080 - 100% — Gwenview", None)):
                    self.assertEqual(apps.recent_file("org.kde.gwenview", caption), want, caption)

    def test_title_of_a_file_without_a_title_tag(self):
        def titles(metadata):
            answers = {"ListNames": ([media.MPRIS + ".vlc"],), "GetAll": ({"Metadata": metadata},),
                       "GetConnectionUnixProcessID": (1,)}
            bus = unittest.mock.Mock()
            bus.call_sync.side_effect = lambda *a: unittest.mock.Mock(unpack=lambda: answers[a[3]])
            return [p["title"] for p in media.mpris_players(bus)]
        self.assertEqual(titles({"xesam:url": "file:///v/my%20film.mkv"}), ["my film.mkv"])
        self.assertEqual(titles({"xesam:url": "file:///v/a.mkv", "xesam:title": "Film"}), ["Film"])
        self.assertEqual(titles({"xesam:url": "https://example.org/ad"}), [""])      # an ad stays without

    @unittest.skipUnless(apps.desktop_exists("org.kde.konsole"), "Konsole not installed")
    def test_command_with_file(self):
        cmd = apps.command_with_file("org.kde.konsole", "/tmp/x")
        self.assertEqual(cmd[-1], "/tmp/x")
        self.assertFalse(any(a.startswith("%") for a in cmd))


if __name__ == "__main__":
    unittest.main()


class TestKWinShared(unittest.TestCase):
    def test_one_connection_per_process(self):
        from plasma_reopen_windows import kwin
        with unittest.mock.patch.object(kwin.Gio, "bus_get_sync") as bus, \
                unittest.mock.patch.object(kwin.tempfile, "mkdtemp", return_value="/tmp/x"):
            kwin.KWin._shared = None
            a, b = kwin.KWin(), kwin.KWin()
            self.assertIs(a, b)
            self.assertEqual(bus.return_value.register_object.call_count, 1)
            kwin.KWin._shared = None
