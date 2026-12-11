import contextlib
import io
import unittest
from unittest import mock

from click.testing import CliRunner

from curiousj_framekit import cli, cmdline, remote, where
from curiousj_framekit.frame import versions

FRAME = {"ID": "steamos", "VARIANT_ID": "vr", "VERSION_ID": "0.5.6", "BUILD_ID": "1"}
CACHY = {"ID": "cachyos", "PRETTY_NAME": "CachyOS Linux"}


class Help(unittest.TestCase):
    def test_help_lists_status(self):
        result = CliRunner().invoke(cli.cli, ["--help"])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("cjf -- curiousj's kit for the Steam Frame.", result.output)
        self.assertRegex(result.output, r"\n    status +the versions")
        for name in ("cursor", "wifi", "vr", "controllers", "rdp", "panel"):
            self.assertRegex(result.output, rf"\n    {name} +\S")
            self.assertIn(name, cli.cli.commands)
        self.assertIn("--check", result.output)

    def test_help_lists_the_pcs_own_commands_apart(self):
        result = CliRunner().invoke(cli.cli, ["--help"])
        frame, _, pc = result.output.partition("On a PC each of those runs on the Frame")
        for name in ("ssh", "krdpd", "krdc"):
            self.assertRegex(pc, rf"\n    {name} +\S")
            self.assertNotRegex(frame, rf"\n    {name} +\S")
            self.assertTrue(cli.cli.commands[name].pc)
        self.assertEqual([n for n, c in cli.cli.commands.items() if c.pc], ["ssh", "krdpd", "krdc"])

    def test_menu_lines_for_the_picker(self):
        lines = cli.menu_lines(cli.entries(cli.cli))
        self.assertTrue(any(line.startswith("status  ") for line in lines))
        self.assertTrue(any(line.startswith("uninstall NAME  ") for line in lines))


def picks(*lines):
    """A pick.choose that answers with the item whose label is next in
    lines, and records each menu's prompt and header."""
    it = iter(lines)
    seen = []

    def choose(items, prompt, header=""):
        seen.append((prompt, header))
        want = next(it)
        return next(i for i in items if i.split("  ")[0].rstrip() == want)
    choose.seen = seen
    return choose


TTY = mock.Mock(isatty=lambda: True)


class Menu(unittest.TestCase):
    def pick(self, choose, ask=None):
        with mock.patch("sys.stdin", TTY), mock.patch.object(cli.pick, "choose", choose):
            ctx = cli.cli.make_context("cjf", [], resilient_parsing=True)
            return cli.pick_argv(ctx, ask or (lambda name: self.fail(f"asked for {name}")))

    def run_bare(self, choose, argv=()):
        """cjf run bare with the picks given: status, stdout, stderr."""
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.stdin", TTY), mock.patch.object(cli.pick, "choose", choose), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_a_plain_command_runs_as_it_is(self):
        self.assertEqual(self.pick(picks("status")), ["status"])

    def test_a_group_gets_a_second_menu(self):
        choose = picks("rdp", "start")
        self.assertEqual(self.pick(choose), ["rdp", "start"])
        self.assertEqual(choose.seen[0][0], "cjf>")
        self.assertEqual(choose.seen[0][1].splitlines(),
                         ["cjf -- curiousj's kit for the Steam Frame.", "ENTER runs the command"])
        self.assertEqual(choose.seen[1][0], "cjf rdp>")
        self.assertEqual(choose.seen[1][1].splitlines(),
                         ["cjf rdp -- serve Desktop Mode on the Frame over RDP",
                          "ENTER runs the command"])

    def test_vr_offers_its_actions(self):
        self.assertEqual(self.pick(picks("vr", "status")), ["vr"])
        self.assertEqual(self.pick(picks("vr", "off left")), ["vr", "off", "left"])

    def test_help_at_either_level(self):
        self.assertEqual(self.pick(picks("help")), ["--help"])
        self.assertEqual(self.pick(picks("pkg", "help")), ["pkg", "--help"])

    def test_a_required_argument_is_asked_for(self):
        asked = []

        def ask(name):
            asked.append(name)
            return "emacs"
        self.assertEqual(self.pick(picks("uninstall NAME"), ask), ["uninstall", "emacs"])
        self.assertEqual(self.pick(picks("cursor", "theme NAME"), ask), ["cursor", "theme", "emacs"])
        self.assertEqual(self.pick(picks("controllers", "off NAME"), ask),
                         ["controllers", "off", "emacs"])
        self.assertEqual(asked, ["NAME"] * 3)

    def test_leaving_a_menu_or_a_question_aborts(self):
        with self.assertRaises(cmdline.Abort):
            self.pick(lambda items, prompt, header="": None)
        with self.assertRaises(cmdline.Abort), mock.patch("builtins.input", return_value=""):
            self.pick(picks("uninstall NAME"), cli.ask_value)
        with self.assertRaises(cmdline.Abort), mock.patch("builtins.input", side_effect=EOFError):
            self.pick(picks("uninstall NAME"), cli.ask_value)
        with mock.patch("builtins.input", return_value=" emacs "):
            self.assertEqual(self.pick(picks("uninstall NAME"), cli.ask_value),
                             ["uninstall", "emacs"])

    def test_the_menu_lists_every_command_with_its_required_arguments(self):
        labels = [e.label for e in cli.entries(cli.cli)]
        self.assertEqual(labels, sorted(labels))
        self.assertIn("uninstall NAME", labels)
        self.assertEqual([e.label for e in cli.entries(cli.cli.commands["cursor"])],
                         ["apply", "size", "software", "theme NAME"])
        self.assertEqual([e.label for e in cli.entries(cli.cli.commands["pkg"])],
                         ["build", "homeify NAME", "outdated"])
        self.assertIsNone(cli.entries(cli.cli.commands["status"]))

    def test_bare_runs_the_pick_and_says_what_ran(self):
        from curiousj_framekit.install import status as status_mod
        with mock.patch.object(where, "os_release", return_value=FRAME), \
             mock.patch.object(where, "in_container", return_value=False), \
             mock.patch.object(versions, "rows", return_value=[]), \
             mock.patch.object(status_mod, "kit_line", return_value="kit"), \
             mock.patch.object(status_mod, "live_lines", return_value=[]):
            code, out, err = self.run_bare(picks("status"))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(err, "ran: cjf status\n")

    def test_help_entry_prints_the_help(self):
        code, out, err = self.run_bare(picks("rdp", "help"))
        self.assertEqual(code, 0, out + err)
        self.assertIn("cjf rdp -- serve SteamOS's Desktop Mode", out)
        self.assertEqual(err, "ran: cjf rdp --help\n")
        code, out, err = self.run_bare(picks("help"))
        self.assertEqual(code, 0, out + err)
        self.assertIn("cjf -- curiousj's kit for the Steam Frame.", out)
        self.assertEqual(err, "ran: cjf --help\n")

    def test_the_options_reach_the_picked_command(self):
        # rdp stop hands its options to the log line for the kill: a
        # server that runs for one look, then is gone.
        seen = {}
        with mock.patch.object(where, "require_host", side_effect=lambda *a: None), \
             mock.patch.object(where, "is_pc", return_value=False), \
             mock.patch("curiousj_framekit.frame.rdp.running", side_effect=["4242", None, None]), \
             mock.patch("curiousj_framekit.frame.rdp.os.kill"), \
             mock.patch("curiousj_framekit.frame.rdp.cmdline.log",
                        side_effect=lambda opts, text: seen.setdefault("opts", opts)):
            code, out, err = self.run_bare(picks("rdp", "stop"), ["--yes", "-v"])
        self.assertEqual(code, 0, out + err)
        self.assertTrue(seen["opts"].yes)
        self.assertEqual(seen["opts"].verbose, 1)
        self.assertEqual(out, "stopped\n")
        self.assertEqual(err, "ran: cjf rdp stop\n")

    def test_a_failure_still_says_what_ran(self):
        with mock.patch.object(where, "os_release", return_value=CACHY), \
             mock.patch.object(where, "in_container", return_value=True):
            code, out, err = self.run_bare(picks("vr", "off"))
        self.assertEqual(code, 1)
        self.assertEqual(err.splitlines(),
                         ["ran: cjf vr off",
                          "cjf: vr runs on the Frame's host, not in a container; "
                          "from a distrobox: distrobox-host-exec cjf vr"])

    def test_on_a_pc_the_pick_runs_on_the_frame(self):
        with mock.patch.object(where, "is_pc", return_value=True), \
             mock.patch.object(remote, "forward", return_value=255) as forward:
            code, out, err = self.run_bare(picks("vr", "off"), ["--check"])
        self.assertEqual(code, 255)
        opts, name, args = forward.call_args.args
        self.assertEqual((name, args), ("vr", ["off"]))
        self.assertTrue(opts.check)
        self.assertEqual(err, "ran: cjf vr off\n")

    def test_the_menu_offers_the_pcs_commands_only_on_a_pc(self):
        def labels():
            return [e.label for e in cli.entries(cli.cli)]
        with mock.patch.object(where, "is_pc", return_value=True):
            self.assertIn("ssh", labels())
            self.assertIn("krdpd", labels())
            self.assertIn("status", labels())
            self.assertEqual([e.label for e in cli.entries(cli.cli.commands["krdpd"])][:2],
                             ["status", "start"])
        with mock.patch.object(where, "is_pc", return_value=False):
            self.assertNotIn("ssh", labels())
            self.assertNotIn("krdpd", labels())
            self.assertIn("status", labels())

    def test_leaving_the_menu_runs_nothing_and_says_nothing(self):
        code, out, err = self.run_bare(lambda items, prompt, header="": None)
        self.assertEqual(code, 130)
        self.assertEqual(out + err, "")


class Routing(unittest.TestCase):
    """On a PC a command of the Frame's is sent there with its
    arguments as typed; on the Frame, in a container, for --help and
    for completion the command itself answers."""

    def run_cjf(self, argv, pc=True, status=0):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(where, "is_pc", return_value=pc), \
             mock.patch.object(remote, "forward", return_value=status) as forward, \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, forward, out.getvalue() + err.getvalue()

    def sent(self, argv):
        code, forward, output = self.run_cjf(argv)
        self.assertEqual(code, 0, output)
        opts, name, args = forward.call_args.args
        return opts, name, args

    def test_the_arguments_arrive_as_typed(self):
        _, name, args = self.sent(["rdp", "start", "--port", "3391"])
        self.assertEqual((name, args), ("rdp", ["start", "--port", "3391"]))
        _, name, args = self.sent(["install", "emacs", "--", "-x"])
        self.assertEqual((name, args), ("install", ["emacs", "--", "-x"]))
        _, name, args = self.sent(["status"])
        self.assertEqual((name, args), ("status", []))

    def test_the_global_options_go_along(self):
        opts, name, args = self.sent(["-vv", "--check", "--yes", "update"])
        self.assertEqual((name, args), ("update", []))
        self.assertEqual((opts.verbose, opts.check, opts.yes), (2, True, True))

    def test_the_frames_exit_status_is_cjfs(self):
        code, forward, _ = self.run_cjf(["wifi"], status=7)
        self.assertEqual(code, 7)

    def test_help_is_answered_here(self):
        for argv in (["rdp", "--help"], ["rdp", "start", "-h"], ["--help"]):
            code, forward, output = self.run_cjf(argv)
            self.assertEqual(code, 0, output)
            forward.assert_not_called()
        self.assertIn("cjf rdp start", self.run_cjf(["rdp", "--help"])[2])

    def test_an_apps_own_help_after_the_dashes_is_sent(self):
        _, name, args = self.sent(["panel", "start", "--", "krdc", "--help"])
        self.assertEqual((name, args), ("panel", ["start", "--", "krdc", "--help"]))

    def test_on_the_frame_nothing_is_sent(self):
        with mock.patch.object(where, "require_host", side_effect=cmdline.Error("ran here")):
            code, forward, output = self.run_cjf(["wifi"], pc=False)
        self.assertEqual(code, 1)
        self.assertIn("cjf: ran here", output)
        forward.assert_not_called()

    def test_a_container_keeps_its_refusal(self):
        with mock.patch.object(where, "os_release", return_value=CACHY), \
             mock.patch.object(where, "in_container", return_value=True), \
             mock.patch.object(remote, "forward") as forward:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = cli.main(["wifi"])
        self.assertEqual(code, 1)
        self.assertIn("distrobox-host-exec cjf wifi", err.getvalue())
        forward.assert_not_called()

    def test_the_pcs_own_commands_are_not_sent(self):
        with mock.patch("curiousj_framekit.pc.krdpd.cmdline.run",
                        return_value=mock.Mock(returncode=0)) as run, \
             mock.patch.object(where, "require_pc"):
            code, forward, output = self.run_cjf(["krdpd", "status"])
        self.assertEqual(code, 0, output)
        forward.assert_not_called()
        self.assertEqual(run.call_args.args[1][0], "bash")

    def test_completion_sees_the_real_commands(self):
        with mock.patch.object(where, "is_pc", return_value=True):
            ctx = cli.cli.make_context("cjf", ["rdp"], resilient_parsing=True)
            name, cmd, rest = cli.cli.resolve_command(ctx, ["rdp", "st"])
        self.assertIs(cmd, cli.cli.commands["rdp"])

    def test_an_unknown_command_is_a_usage_error_here(self):
        code, forward, output = self.run_cjf(["nope"])
        self.assertEqual(code, 2)
        self.assertIn("No such command", output)
        forward.assert_not_called()

    def test_ctrl_c_is_130(self):
        with mock.patch.object(where, "is_pc", return_value=True), \
             mock.patch.object(remote, "forward", side_effect=KeyboardInterrupt), \
             contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["wifi"]), 130)
