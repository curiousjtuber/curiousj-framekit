import os
import tempfile
import unittest
from pathlib import Path

from curiousj_framekit.frame import rdp


class Parsing(unittest.TestCase):
    def test_info(self):
        self.assertEqual(rdp.parse_info("desktop=/run/user/1000/nested_plasma\nport=3391\n"),
                         {"desktop": "/run/user/1000/nested_plasma", "port": "3391"})
        self.assertEqual(rdp.parse_info("server=home\npid=4242\n"), {"server": "home", "pid": "4242"})


class HomeServer(unittest.TestCase):
    """The ~/.local server is running when the pid start recorded still
    runs the package's binary, read from /proc."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proc = Path(self.tmp.name)
        self.binary = Path("/home/steamos/.local/lib/krdpserver/bin/krdpserver")

    def tearDown(self):
        self.tmp.cleanup()

    def cmdline(self, pid: str, argv: list[str]) -> None:
        (self.proc / pid).mkdir()
        (self.proc / pid / "cmdline").write_bytes(b"\0".join(os.fsencode(a) for a in argv) + b"\0")

    def test_the_recorded_pid_runs_the_binary(self):
        self.cmdline("4242", [str(self.binary), "--plasma", "--port", "3391"])
        info = {"server": "home", "pid": "4242"}
        self.assertEqual(rdp.home_pid(info, self.proc, self.binary), "4242")

    def test_gone_or_reused_pid(self):
        info = {"server": "home", "pid": "4242"}
        self.assertIsNone(rdp.home_pid(info, self.proc, self.binary))
        self.cmdline("4242", ["/usr/bin/sleep", "60"])
        self.assertIsNone(rdp.home_pid(info, self.proc, self.binary))

    def test_a_record_without_server_is_this(self):
        self.cmdline("4242", [str(self.binary)])
        self.assertEqual(rdp.home_pid({"pid": "4242"}, self.proc, self.binary), "4242")

    def test_an_old_flatpak_record_is_not_this(self):
        self.cmdline("4242", [str(self.binary)])
        self.assertIsNone(rdp.home_pid({"server": "flatpak", "pid": "4242"}, self.proc, self.binary))
        self.assertIsNone(rdp.home_pid({"server": "home"}, self.proc, self.binary))

    def test_desktop_label(self):
        self.assertEqual(rdp.desktop_label("/run/user/1000/nested_plasma"), "the stock desktop")
        self.assertEqual(rdp.desktop_label("/tmp/other/"), "other")

    def test_the_stock_desktop_unless_a_dir_is_named(self):
        stock = rdp.desktops.desktops()["stock"].runtime
        self.assertEqual(stock.name, "nested_plasma")
        self.assertEqual(rdp.resolve_desktop(None), stock)
        self.assertEqual(rdp.resolve_desktop("stock"), stock)
        self.assertEqual(rdp.resolve_desktop("/run/user/1000/other"), Path("/run/user/1000/other"))


class Addresses(unittest.TestCase):
    def test_every_address(self):
        self.assertEqual(rdp.addresses("3391", "0.0.0.0", "frame", "192.168.1.5", "100.84.3.21"),
                         "frame.local:3391  192.168.1.5:3391  100.84.3.21:3391 (tailnet)")
        self.assertEqual(rdp.addresses("3391", "", "frame", "", ""), "frame.local:3391")

    def test_one_address(self):
        self.assertEqual(rdp.addresses("3391", "100.84.3.21", "frame", "x", "y"), "100.84.3.21:3391")


class Password(unittest.TestCase):
    def test_shape(self):
        pw = rdp.make_password()
        self.assertEqual(len(pw), 20)
        self.assertTrue(pw.isalnum())


class ServerEnv(unittest.TestCase):
    def test_steams_libraries_stay_out(self):
        # Desktop Mode's shells have Steam's runtime there, and its
        # libavcodec has no H.264 encoder for the server.
        from unittest import mock
        shell = {"LD_LIBRARY_PATH": "/home/steamos/.local/share/Steam/steamrtarm64",
                 "XDG_CONFIG_HOME": "/run/user/1000/nested_plasma/config", "PATH": "/usr/bin"}
        with mock.patch.dict(os.environ, shell, clear=True):
            env = rdp.server_env(Path("/run/user/1000/nested_plasma/wayland-0"))
        self.assertNotIn("LD_LIBRARY_PATH", env)
        self.assertNotIn("XDG_CONFIG_HOME", env)
        self.assertEqual(env["WAYLAND_DISPLAY"], "/run/user/1000/nested_plasma/wayland-0")
        self.assertEqual(env["QT_QPA_PLATFORM"], "wayland")
        self.assertEqual(env["PATH"], "/usr/bin")
