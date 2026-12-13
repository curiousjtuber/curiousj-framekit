import contextlib
import hashlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from curiousj_framekit import cli, cmdline, where
from curiousj_framekit.cmdline import Options
from curiousj_framekit.pc import krdc, krdpd, ssh

DEST = "steamos@frame.local"
REMOTE_BIN = 'env PATH="$HOME/.local/bin:$PATH" "$HOME/.local/bin/waypipe"'
BATCH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", DEST]
ALL = {"cjf", "waypipe", "xwayland-satellite"}
# The PC server's patches, in the order krdpd.sh applies them.
PATCHES = ("krdp-pointer-cache-check.patch", "krdp-repeated-move.patch",
           "krdp-cursor-position.patch", "krdp-cursor-position-own-moves.patch")


class Argv(unittest.TestCase):
    def test_waypipe(self):
        self.assertEqual(ssh.waypipe_argv(DEST, None, True, True),
                         ["waypipe", "--xwls", "--remote-bin", REMOTE_BIN, "ssh", "-t", DEST])
        self.assertEqual(ssh.waypipe_argv(DEST, "bsmanager --x 'a b'", False, False),
                         ["waypipe", "--remote-bin", REMOTE_BIN, "ssh", DEST, "bsmanager --x 'a b'"])

    def test_plain(self):
        self.assertEqual(ssh.plain_argv(DEST, None, True), ["ssh", "-t", DEST])
        self.assertEqual(ssh.plain_argv(DEST, "cjf status", False),
                         ["ssh", DEST, 'export PATH="$HOME/.local/bin:$PATH"; cjf status'])


class Probe(unittest.TestCase):
    def test_what_the_frame_has(self):
        with mock.patch.object(ssh.cmdline, "output", return_value="cjf\nwaypipe") as output:
            self.assertEqual(ssh.probe(Options(), DEST), {"cjf", "waypipe"})
        argv = output.call_args.args[1]
        self.assertEqual(argv[:-1], BATCH)
        self.assertTrue(argv[-1].endswith("; :"), argv[-1])
        self.assertIn('[ -x "$HOME/.local/bin/$f" ]', argv[-1])

    def test_words_of_a_noisy_rc_file_are_not_taken(self):
        with mock.patch.object(ssh.cmdline, "output", return_value="welcome to cjf-land\nwaypipe"):
            self.assertEqual(ssh.probe(Options(), DEST), {"waypipe"})

    def test_no_answer(self):
        with mock.patch.object(ssh.cmdline, "output", return_value=None):
            self.assertIsNone(ssh.probe(Options(), DEST))
        with mock.patch.object(ssh.cmdline, "output", return_value=""):
            self.assertEqual(ssh.probe(Options(), DEST), set())


class Session(unittest.TestCase):
    def session(self, have, waypipe="/usr/bin/waypipe", display="wayland-1", plain=False, command=None):
        err = io.StringIO()
        with mock.patch.object(ssh.shutil, "which", return_value=waypipe), \
             mock.patch.object(ssh.where, "wayland_display", return_value=display), \
             mock.patch.object(ssh, "probe", return_value=have) as probe, \
             contextlib.redirect_stderr(err):
            argv = ssh.session_argv(Options(), DEST, command, plain, True)
        return argv, err.getvalue(), probe

    def test_both_ends_have_it(self):
        argv, err, _ = self.session(ALL)
        self.assertEqual(argv, ["waypipe", "--xwls", "--remote-bin", REMOTE_BIN, "ssh", "-t", DEST])
        self.assertEqual(err, "")

    def test_x11_apps_need_xwayland_satellite_on_the_frame(self):
        argv, err, _ = self.session({"cjf", "waypipe"})
        self.assertEqual(argv[:2], ["waypipe", "--remote-bin"])
        self.assertIn("cjf install xwayland-satellite", err)

    def test_what_is_missing_is_said_and_ssh_is_plain(self):
        for kw, said in (({"have": {"cjf"}}, "cjf install waypipe"),
                         ({"have": None}, "cjf ssh setup"),
                         ({"have": ALL, "waypipe": None}, "no waypipe on this PC"),
                         ({"have": ALL, "display": None}, "no Wayland display here")):
            argv, err, _ = self.session(**kw)
            self.assertEqual(argv, ["ssh", "-t", DEST], kw)
            self.assertIn(said, err)

    def test_plain_asks_the_frame_nothing(self):
        argv, err, probe = self.session(ALL, plain=True, command="htop")
        self.assertEqual(argv, ["ssh", "-t", DEST, 'export PATH="$HOME/.local/bin:$PATH"; htop'])
        self.assertEqual(err, "")
        probe.assert_not_called()


class Commands(unittest.TestCase):
    def run_cjf(self, argv, tty=False):
        """cjf on a PC with every ssh mocked: status, what ran, output."""
        out = io.StringIO()
        ran = []

        def run(opts, argv, **kw):
            ran.append(argv)
            return mock.Mock(returncode=self.status)
        with mock.patch.object(where, "is_pc", return_value=True), \
             mock.patch.object(where, "require_pc"), \
             mock.patch.object(ssh.cmdline, "run", side_effect=run), \
             mock.patch.object(ssh.remote, "destination", return_value=(DEST, "the default")), \
             mock.patch("sys.stdin", mock.Mock(isatty=lambda: tty)), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main(list(argv))
        return code, ran, out.getvalue()

    def setUp(self):
        self.status = 0

    def test_bare_is_the_shell_and_the_status_is_ssh_s(self):
        self.status = 9
        with mock.patch.object(ssh, "session_argv", return_value=["ssh", DEST]) as session, \
             mock.patch.object(ssh, "frame_shell", return_value=None):
            code, ran, _ = self.run_cjf(["ssh"])
            self.assertEqual((code, ran), (9, [["ssh", DEST]]))
            self.assertEqual(session.call_args.args[2:], (None, False, False))
            self.run_cjf(["ssh", "--plain"])
            self.assertEqual(session.call_args.args[2:], (None, True, False))
            self.run_cjf(["ssh", "shell", "--plain"], tty=True)
            self.assertEqual(session.call_args.args[2:], (None, True, True))

    def test_a_command_goes_as_one_quoted_line(self):
        with mock.patch.object(ssh, "session_argv", return_value=["ssh", DEST]) as session:
            self.run_cjf(["ssh", "shell", "sh", "-c", "echo a b", "--plain"])
        self.assertEqual(session.call_args.args[2:], ("sh -c 'echo a b' --plain", False, False))

    def test_the_configured_shell_is_the_command_when_none_is_given(self):
        with mock.patch.object(ssh, "session_argv", return_value=["ssh", DEST]) as session, \
             mock.patch.object(ssh.kit_config, "get", return_value="/home/linuxbrew/.linuxbrew/bin/zsh"):
            self.run_cjf(["ssh"])
        self.assertEqual(session.call_args.args[2], "/home/linuxbrew/.linuxbrew/bin/zsh")
        with mock.patch.object(ssh.kit_config, "get", return_value=7):
            code, _, output = self.run_cjf(["ssh"])
        self.assertEqual(code, 1)
        self.assertIn("is not a command line", output)

    def test_check_names_the_session_and_opens_none(self):
        with mock.patch.object(ssh, "session_argv", return_value=["waypipe", "ssh", DEST]), \
             mock.patch.object(ssh, "frame_shell", return_value=None):
            code, ran, output = self.run_cjf(["--check", "ssh"])
        self.assertEqual((code, ran), (0, []))
        self.assertIn("would run", output)

    def test_setup_with_everything_there_runs_nothing(self):
        with mock.patch.object(ssh, "key_login", return_value=True), \
             mock.patch.object(ssh, "probe", return_value=ALL):
            code, ran, output = self.run_cjf(["ssh", "setup"])
        self.assertEqual((code, ran), (0, []))
        self.assertEqual(output.split(), f"ok the key gets in to {DEST} ok the kit on {DEST}".split())

    def test_setup_makes_a_key_copies_it_and_installs_the_kit(self):
        with mock.patch.object(ssh, "key_login", side_effect=[False, True]), \
             mock.patch.object(ssh, "public_keys", return_value=[]), \
             mock.patch.object(ssh, "probe", return_value={"waypipe"}):
            code, ran, output = self.run_cjf(["--yes", "ssh", "setup"], tty=True)
        self.assertEqual(code, 0, output)
        self.assertEqual(ran, [["ssh-keygen", "-t", "ed25519"], ["ssh-copy-id", DEST],
                               ["ssh", "-t", DEST, ssh.INSTALLER]])
        self.assertIn("install.sh | sh", ssh.INSTALLER)

    def test_setup_keeps_a_key_that_is_there(self):
        with mock.patch.object(ssh, "key_login", side_effect=[False, True]), \
             mock.patch.object(ssh, "public_keys", return_value=[Path.home() / ".ssh/id_ed25519.pub"]), \
             mock.patch.object(ssh, "probe", return_value=ALL):
            code, ran, output = self.run_cjf(["--yes", "ssh", "setup"])
        self.assertEqual((code, ran), (0, [["ssh-copy-id", DEST]]))
        self.assertIn("an ssh key, ~/.ssh/id_ed25519.pub", output)

    def test_setup_under_check_runs_nothing(self):
        with mock.patch.object(ssh, "key_login", return_value=False), \
             mock.patch.object(ssh, "public_keys", return_value=[]), \
             mock.patch.object(ssh, "probe") as probe:
            code, ran, output = self.run_cjf(["--check", "ssh", "setup"])
        self.assertEqual((code, ran), (0, []))
        self.assertIn("would run      ssh-keygen -t ed25519", output)
        self.assertIn(f"would run      ssh-copy-id {DEST}", output)
        probe.assert_not_called()
        with mock.patch.object(ssh, "key_login", return_value=True), \
             mock.patch.object(ssh, "probe", return_value=set()):
            code, ran, output = self.run_cjf(["--check", "ssh", "setup"])
        self.assertEqual((code, ran), (0, []))
        self.assertIn("install.sh | sh", output)

    def test_setup_says_when_the_key_still_does_not_get_in(self):
        with mock.patch.object(ssh, "key_login", return_value=False), \
             mock.patch.object(ssh, "public_keys", return_value=[Path("/k.pub")]):
            code, ran, output = self.run_cjf(["--yes", "ssh", "setup"])
        self.assertEqual(code, 1)
        self.assertIn(f"cjf: the key does not get in to {DEST}", output)

    def test_status(self):
        with mock.patch.object(ssh, "probe", return_value={"cjf", "waypipe"}), \
             mock.patch.object(ssh.shutil, "which", return_value="/usr/bin/waypipe"), \
             mock.patch.object(ssh.where, "wayland_display", return_value="wayland-1"):
            code, _, output = self.run_cjf(["ssh", "status"])
        self.assertEqual(code, 0)
        lines = [" ".join(line.split()) for line in output.splitlines()]
        self.assertEqual(lines, [
            f"frame {DEST} (the default)",
            "key login ok",
            "kit cjf on the Frame",
            "waypipe here /usr/bin/waypipe; on the Frame",
            "x11 apps xwayland-satellite missing on the Frame (cjf install xwayland-satellite)"])
        with mock.patch.object(ssh, "probe", return_value=None), \
             mock.patch.object(ssh.shutil, "which", return_value=None):
            code, _, output = self.run_cjf(["ssh", "status"])
        self.assertEqual(code, 1)
        self.assertIn("cjf ssh setup", output)

    def test_public_keys(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(ssh.public_keys(Path(d)), [])
            (Path(d) / ".ssh").mkdir()
            for name in ("id_rsa.pub", "id_ed25519.pub", "id_ed25519", "known_hosts"):
                (Path(d) / ".ssh" / name).touch()
            self.assertEqual([p.name for p in ssh.public_keys(Path(d))], ["id_ed25519.pub", "id_rsa.pub"])


class OnTheFrame(unittest.TestCase):
    def test_the_pcs_commands_refuse(self):
        for argv, what in ((["ssh"], "ssh"), (["ssh", "status"], "ssh"), (["krdpd", "status"], "krdpd"),
                           (["krdc"], "krdc")):
            err = io.StringIO()
            with mock.patch.object(where, "is_frame", return_value=True), \
                 mock.patch.object(where, "in_container", return_value=False), \
                 mock.patch.object(cmdline, "run") as run, mock.patch.object(cmdline, "output") as output, \
                 contextlib.redirect_stderr(err):
                code = cli.main(argv)
            self.assertEqual(code, 1)
            self.assertEqual(err.getvalue(), f"cjf: {what} runs on a PC, not on the Frame\n")
            run.assert_not_called()
            output.assert_not_called()


class Krdpd(unittest.TestCase):
    def run_cjf(self, argv, status=0):
        out = io.StringIO()
        with mock.patch.object(where, "is_pc", return_value=True), \
             mock.patch.object(where, "require_pc"), \
             mock.patch.object(krdpd.cmdline, "run", return_value=mock.Mock(returncode=status)) as run, \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main(list(argv))
        return code, run, out.getvalue()

    def test_the_script_and_its_patches_ship_with_the_kit(self):
        script = krdpd.script()
        self.assertTrue(script.is_file(), script)
        for patch in PATCHES:
            self.assertTrue((script.parent / patch).is_file(), patch)
            self.assertIn(f"\n  {patch}\n", script.read_text())
        # A patch file the script's list leaves out would never be applied.
        self.assertEqual(sorted(p.name for p in script.parent.glob("*.patch")), sorted(PATCHES))
        self.assertNotIn("--embed-all", script.read_text())

    def status_of(self, record):
        """The script's status line about the patches, for an install
        whose record of them is the given lines (None: no record)."""
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp, "prefix")
            lib = prefix / "lib" / "krdpserver-framekit"
            lib.mkdir(parents=True)
            (prefix / "bin").mkdir()
            binary = prefix / "bin" / "krdpserver-framekit"
            binary.write_text("#!/bin/sh\n")
            binary.chmod(0o755)
            (lib / "version").write_text("6.8.4\n")
            if record is not None:
                (lib / "patches").write_text("".join(line + "\n" for line in record))
            env = dict(os.environ, XDG_CONFIG_HOME=str(Path(tmp, "config")),
                       XDG_CACHE_HOME=str(Path(tmp, "cache")))
            done = subprocess.run(["bash", str(krdpd.script()), "status", "--prefix", str(prefix)],
                                  env=env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.splitlines()[1]

    def record(self):
        folder = krdpd.script().parent
        return [f"{hashlib.sha256((folder / p).read_bytes()).hexdigest()} {p} applied" for p in PATCHES]

    def test_status_names_the_patches_the_build_was_made_with(self):
        line = self.status_of(self.record())
        self.assertIn("built with the kit's 4 patches: krdp-pointer-cache-check, ", line)
        self.assertNotIn("run install", line)
        upstream = [self.record()[0].replace(" applied", " upstream"), *self.record()[1:]]
        self.assertIn("krdp-pointer-cache-check (its krdp had it already), ", self.status_of(upstream))

    def test_status_says_when_the_kit_has_other_patches_than_the_build(self):
        good = self.record()
        last = PATCHES[-1].removesuffix(".patch")
        self.assertIn(f"(new: {last}): run install to rebuild", self.status_of(good[:-1]))
        stale = ["0" * 64 + good[0][64:], *good[1:], "abcd krdp-gone.patch applied"]
        self.assertIn("(changed: krdp-pointer-cache-check; dropped: krdp-gone): run install",
                      self.status_of(stale))
        self.assertIn("built before the kit kept a record of its patches (it has 4): run install",
                      self.status_of(None))

    def test_install_rebuilds_when_the_patches_differ(self):
        # Both ways of leaving a build alone ask that nothing drifted.
        text = krdpd.script().read_text()
        install = text[text.index("\ndo_install() {"):]
        kept = install[:install.index("build_release")]
        self.assertEqual(kept.count('[ "$force" -eq 0 ] && [ -z "$drift" ]; then'), 2)
        self.assertIn('cp "$cache/patches.built" "$libdir.new/patches"', text)

    def test_the_script_takes_over_from_its_earlier_name(self):
        # Both would want the same port, so the earlier name's unit has
        # to be stopped before this one starts.
        text = krdpd.script().read_text()
        self.assertIn("\nname=krdpserver-framekit\n", text)
        self.assertIn("\nold_name=krdpserver-embed-cursor\n", text)
        start = text[text.index("\ndo_start() {"):text.index("\ndo_stop() {")]
        self.assertLess(start.index("retire_old"), start.index("reenable"))

    def test_the_arguments_go_to_the_script_as_typed(self):
        code, run, _ = self.run_cjf(["krdpd", "install", "--port", "3392", "--force"], status=4)
        self.assertEqual(code, 4)
        self.assertEqual(run.call_args.args[1],
                         ["bash", str(krdpd.script()), "install", "--port", "3392", "--force"])
        self.assertEqual(run.call_args.kwargs, {"check": False})

    def test_check_runs_only_what_reads(self):
        for argv in (["status"], ["firewall"]):
            code, run, _ = self.run_cjf(["--check", "krdpd", *argv])
            self.assertEqual(run.call_args.args[1][2:], argv)
        for argv in (["install"], ["start"], ["stop"], ["uninstall"], ["firewall", "open"]):
            code, run, output = self.run_cjf(["--check", "krdpd", *argv])
            self.assertEqual(code, 0)
            run.assert_not_called()
            self.assertIn("would run", output)
            self.assertIn(" ".join(argv), output)

    def test_an_unknown_action_is_a_usage_error(self):
        for argv in (["krdpd"], ["krdpd", "restart"]):
            code, run, output = self.run_cjf(argv)
            self.assertEqual(code, 2)
            self.assertIn("krdpd takes one of: install, start, stop, firewall, status, uninstall", output)
            run.assert_not_called()

    def test_the_help_names_every_action(self):
        code, run, output = self.run_cjf(["krdpd", "--help"])
        self.assertEqual(code, 0)
        for action in krdpd.ACTIONS:
            self.assertRegex(output, rf"\n    cjf krdpd {action}\b")
            self.assertRegex(krdpd.script().read_text(), rf"\n  {action}\) do_{action} ;;")
        self.assertEqual(sorted(e.label for e in krdpd.MENU), sorted(krdpd.ACTIONS))


class Krdc(unittest.TestCase):
    # kscreen-doctor -j, cut to what is read: three screens in a row,
    # the middle one taller, and one that is off.
    SCREENS = {"outputs": [
        {"enabled": True, "pos": {"x": 0, "y": 360}, "size": {"width": 1920, "height": 1080}},
        {"enabled": True, "pos": {"x": 1920, "y": 0}, "size": {"width": 2560, "height": 1440}},
        {"enabled": False, "pos": {"x": 1920, "y": 720}, "size": {"width": 2560, "height": 1600}},
        {"enabled": True, "pos": {"x": 4480, "y": 360}, "size": {"width": 1920, "height": 1080}},
    ]}

    def run_krdc(self, argv, unit="ExecStart=/x/krdpserver-framekit --plasma --port 3390\n",
                 screens=None):
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / krdpd.UNIT
            if unit is not None:
                path.write_text(unit)
            text = json.dumps(self.SCREENS if screens is None else screens)
            with mock.patch.object(where, "is_pc", return_value=True), \
                 mock.patch.object(where, "require_pc"), \
                 mock.patch.object(krdpd, "unit_path", return_value=path), \
                 mock.patch.object(krdc.socket, "gethostname", return_value="desk.lan"), \
                 mock.patch.object(krdc.getpass, "getuser", return_value="me"), \
                 mock.patch.object(krdc.cmdline, "output", return_value=text) as probe, \
                 mock.patch.object(krdc.remote, "forward", return_value=0) as forward, \
                 contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = cli.main(["krdc", *argv])
        return code, forward, probe, out.getvalue()

    def test_it_starts_krdc_in_a_panel_of_the_desktops_size(self):
        code, forward, _, _ = self.run_krdc([])
        self.assertEqual(code, 0)
        self.assertEqual(forward.call_args.args[1:],
                         ("panel", ["start", "--size", "6400x1440", "--pad-height", "80", "--fullscreen", "--name", "krdc-desk",
                                    "--", "krdc", "rdp://me@desk.local:3390"]))

    def test_a_virtual_monitor_counts(self):
        # krfb-virtualmonitor's screen, as kscreen-doctor lists it: no
        # "enabled" key at all.
        screens = {"outputs": [
            {"enabled": True, "pos": {"x": 0, "y": 0}, "size": {"width": 1920, "height": 1080}},
            {"pos": {"x": 1920, "y": 0}, "size": {"width": 2560, "height": 1440}},
        ]}
        code, forward, _, _ = self.run_krdc([], screens=screens)
        self.assertEqual(forward.call_args.args[2][2:5], ["4480x1440", "--pad-height", "80"])

    def test_it_takes_the_host_the_user_the_rows_and_the_name(self):
        code, forward, _, _ = self.run_krdc(["--host", "10.0.0.2", "--user", "you", "--pad-height", "0",
                                             "--name", "pc"],
                                            unit="ExecStart=/x/k --plasma --port 3392\n")
        self.assertEqual(forward.call_args.args[2],
                         ["start", "--size", "6400x1440", "--fullscreen", "--name", "pc",
                          "--", "krdc", "rdp://you@10.0.0.2:3392"])

    def test_with_a_size_asks_no_screens_and_still_pads(self):
        for argv, sent in ((["--size", "3840x1080"], ["3840x1080", "--pad-height", "80", "--fullscreen"]),
                           (["--size", "QHD", "--pad-height", "40", "--pad-width", "16"],
                            ["2560x1440", "--pad-height", "40", "--pad-width", "16", "--fullscreen"]),
                           (["--size", "dfhd", "--pad-height", "0"], ["3840x1080", "--fullscreen"])):
            code, forward, probe, _ = self.run_krdc(argv)
            self.assertEqual(code, 0, argv)
            self.assertEqual(forward.call_args.args[2][2:2 + len(sent)], sent, argv)
            probe.assert_not_called()

    def test_a_size_that_is_none_is_refused(self):
        code, forward, _, output = self.run_krdc(["--size", "wide"])
        self.assertEqual(code, 1)
        self.assertIn("--size wants", output)
        forward.assert_not_called()

    def test_it_refuses_without_the_unit_or_the_screens(self):
        for kw, said in (({"unit": None}, "cjf krdpd install"),
                         ({"unit": "ExecStart=/x/k --plasma\n"}, "cjf krdpd install"),
                         ({"screens": {"outputs": []}}, "no enabled screen"),
                         ({"screens": ["odd"]}, "--size WxH")):
            code, forward, _, output = self.run_krdc([], **kw)
            self.assertEqual(code, 1, kw)
            self.assertIn(said, output)
            forward.assert_not_called()
