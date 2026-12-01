"""The Frame from a PC: which machine it is, and a cjf command line run
on it over ssh.

The destination is what ssh is given: $CJF_FRAME, else `host` under
[frame] in the kit's config file, else steamos@frame.local. Anything
more about the connection (a port, a key, a jump host) belongs in
~/.ssh/config under that name.

A non-interactive ssh on the Frame starts bash with the system's PATH
alone, which has no ~/.local/bin, so the command line sent puts it
there before it runs cjf."""

from __future__ import annotations

import os
import shlex
import sys
from pathlib import Path

import click

from . import cmdline, config
from .cmdline import Error, Options

DEFAULT = "steamos@frame.local"
ENV = "CJF_FRAME"

# ssh's own "could not connect", and the shell's "command not found",
# which the line sent returns itself when the Frame has no cjf.
EXIT_SSH = 255
EXIT_NO_KIT = 127

REMOTE_PATH = 'PATH="$HOME/.local/bin:$PATH"'


def destination(env: os._Environ | dict = os.environ,
                path: Path | None = None) -> tuple[str, str]:
    """The Frame as ssh names it, and where that came from, for
    messages."""
    dest, source = env.get(ENV), f"${ENV}"
    if not dest:
        path = path or config.config_path()
        dest, source = config.get("frame", "host", path=path), f"[frame] host in {cmdline.tilde(path)}"
    if not dest:
        return DEFAULT, "the default"
    # A leading - would be read by ssh as an option.
    if not isinstance(dest, str) or dest.startswith("-") or dest != dest.strip() or " " in dest:
        raise Error(f"{source} is not a name ssh can take: {dest!r}")
    return dest, source


def global_args(opts: Options) -> list[str]:
    """opts as cjf's own options again, for the Frame's cjf."""
    return ["-v"] * opts.verbose + ["--yes"] * opts.yes + ["--check"] * opts.check


def remote_line(argv: list[str]) -> str:
    """What the Frame's shell is given, to run `cjf ARGV`."""
    return (f"{REMOTE_PATH}; command -v cjf >/dev/null || exit {EXIT_NO_KIT}; "
            f"exec cjf {shlex.join(argv)}")


# With a pty ssh ends every run with "Connection to HOST closed.", which
# is no part of the command's output; its errors are still shown.
PTY = ["-t", "-o", "LogLevel=error"]


def ssh_argv(dest: str, argv: list[str], tty: bool) -> list[str]:
    return ["ssh", *(PTY if tty else []), dest, remote_line(argv)]


def forward(opts: Options, name: str, args: list[str]) -> int:
    """Run `cjf NAME ARGS` on the Frame under opts; its exit status.

    A terminal on stdin gets a pty there, also when the output is
    piped, so the Frame's cjf asks its questions, opens its pickers and
    sudo can ask for a password. Without one there is none: -tt would
    force it, and a question would then wait for an answer nobody can
    type."""
    dest, source = destination()
    argv = ssh_argv(dest, [*global_args(opts), name, *args], sys.stdin.isatty())
    code = cmdline.run(opts, argv, check=False).returncode
    if code == EXIT_NO_KIT:
        raise Error(f"the kit is not installed on {dest} (no cjf in its ~/.local/bin); "
                    f"cjf ssh setup installs it", EXIT_NO_KIT)
    if code == EXIT_SSH:
        cmdline.note(f"ssh could not run {name} on {dest} ({source}); another Frame: "
                     f"{ENV}=USER@HOST, or host under [frame] in "
                     f"{cmdline.tilde(config.config_path())}; the key: cjf ssh setup")
    return code


class Forward(click.Command):
    """What the command line resolves to on a PC in place of a command
    of the Frame's: the arguments are kept whole, a `--` included, for
    the Frame's cjf to parse."""

    def parse_args(self, ctx: click.Context, args: list[str]) -> list[str]:
        ctx.args = list(args)
        return ctx.args

    def invoke(self, ctx: click.Context) -> int:
        return forward(ctx.find_object(Options) or Options(), self.name, ctx.args)
