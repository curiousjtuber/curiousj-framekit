import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from curiousj_framekit import cmdline, remote
from curiousj_framekit.cmdline import Options

LINE = ('PATH="$HOME/.local/bin:$PATH"; command -v cjf >/dev/null || exit 127; '
        "exec cjf ")


class Destination(unittest.TestCase):
    def config(self, text):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        path = Path(d.name) / "config.toml"
        if text is not None:
            path.write_text(text)
        return path

    def test_the_default(self):
        self.assertEqual(remote.destination({}, self.config(None)),
                         ("steamos@frame.local", "the default"))

    def test_the_config_file_then_the_environment(self):
        path = self.config('[frame]\nhost = "deck@frame.lan"\n')
        dest, source = remote.destination({}, path)
        self.assertEqual(dest, "deck@frame.lan")
        self.assertEqual(source, f"[frame] host in {cmdline.tilde(path)}")
        self.assertEqual(remote.destination({"CJF_FRAME": "steamos@100.64.0.7"}, path),
                         ("steamos@100.64.0.7", "$CJF_FRAME"))
        self.assertEqual(remote.destination({"CJF_FRAME": ""}, path)[0], "deck@frame.lan")

    def test_what_ssh_would_take_as_an_option_is_refused(self):
        for bad in ("-oProxyCommand=x", "steamos@frame.local -v", " frame"):
            with self.assertRaises(cmdline.Error) as cm:
                remote.destination({"CJF_FRAME": bad}, self.config(None))
            self.assertIn("$CJF_FRAME is not a name ssh can take", str(cm.exception))
        with self.assertRaises(cmdline.Error):
            remote.destination({}, self.config("[frame]\nhost = 22\n"))


class Argv(unittest.TestCase):
    def test_the_line_puts_the_kit_on_the_path_and_quotes_the_arguments(self):
        self.assertEqual(remote.ssh_argv("steamos@frame.local", ["rdp", "start", "--port", "3391"], True),
                         ["ssh", "-t", "-o", "LogLevel=error", "steamos@frame.local",
                          LINE + "rdp start --port 3391"])
        self.assertEqual(remote.ssh_argv("f", ["panel", "start", "--", "sh", "-c", "echo $HOME; it's"], False),
                         ["ssh", "f", LINE + "panel start -- sh -c 'echo $HOME; it'\"'\"'s'"])
        self.assertEqual(remote.ssh_argv("f", ["uninstall", ""], False)[-1], LINE + "uninstall ''")

    def test_the_global_options(self):
        self.assertEqual(remote.global_args(Options()), [])
        self.assertEqual(remote.global_args(Options(yes=True, check=True, verbose=2)),
                         ["-v", "-v", "--yes", "--check"])


class Forward(unittest.TestCase):
    def forward(self, status, opts=None, tty=False, env=None):
        err = io.StringIO()
        with mock.patch.object(remote.cmdline, "run", return_value=mock.Mock(returncode=status)) as run, \
             mock.patch.object(remote, "destination", return_value=("steamos@frame.local", "the default")), \
             mock.patch("sys.stdin", mock.Mock(isatty=lambda: tty)), \
             contextlib.redirect_stderr(err):
            code = remote.forward(opts or Options(), "wifi", ["--all"])
        return code, run, err.getvalue()

    def test_runs_ssh_and_returns_its_status(self):
        code, run, err = self.forward(3, Options(check=True, verbose=1))
        self.assertEqual(code, 3)
        self.assertEqual(run.call_args.args[1],
                         ["ssh", "steamos@frame.local", LINE + "-v --check wifi --all"])
        self.assertEqual(run.call_args.kwargs, {"check": False})
        self.assertEqual(err, "")

    def test_a_terminal_gets_a_pty_and_nothing_else_does(self):
        self.assertEqual(self.forward(0, tty=True)[1].call_args.args[1][:2], ["ssh", "-t"])
        self.assertEqual(self.forward(0, tty=False)[1].call_args.args[1][:2],
                         ["ssh", "steamos@frame.local"])

    def test_no_kit_on_the_frame_is_said_in_one_line(self):
        with self.assertRaises(cmdline.Error) as cm:
            self.forward(127)
        self.assertEqual(str(cm.exception),
                         "the kit is not installed on steamos@frame.local "
                         "(no cjf in its ~/.local/bin); cjf ssh setup installs it")
        self.assertEqual(cm.exception.code, 127)

    def test_an_ssh_failure_says_how_to_name_another_frame(self):
        code, run, err = self.forward(255)
        self.assertEqual(code, 255)
        self.assertIn("note: ssh could not run wifi on steamos@frame.local (the default)", err)
        self.assertIn("CJF_FRAME=USER@HOST", err)
        self.assertIn("cjf ssh setup", err)
