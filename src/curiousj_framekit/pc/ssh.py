"""cjf ssh -- a shell on the Frame from the PC, with its windows here.

    cjf ssh [--plain]
    cjf ssh shell [--plain] [COMMAND [ARGS...]]
    cjf ssh setup
    cjf ssh status

shell   A shell on the Frame, or COMMAND there (`cjf ssh shell
        bsmanager`), under waypipe when this PC has it and a Wayland
        display and the Frame has it too (`cjf install waypipe`): an
        app started from that shell opens its window on the PC. X11
        apps come along when the Frame has xwayland-satellite (`cjf
        install xwayland-satellite`). Without waypipe it is a plain
        ssh, and a note says what is missing. --plain is a plain ssh
        without asking the Frame anything. The shell is the Frame's
        login shell, or the command line in `shell` under [frame] in
        the kit's config file, such as /home/linuxbrew/.linuxbrew/bin/zsh.
        Bare `cjf ssh` is `cjf ssh shell`.
setup   What the rest needs, each step asked first: an ssh key when
        ~/.ssh has none (ssh-keygen -t ed25519), the key on the Frame
        (ssh-copy-id, which asks for the Frame's password: the Frame
        needs one, `passwd`, and sshd, `sudo systemctl enable --now
        sshd`), and the kit on the Frame when it has no cjf, by the
        kit's installer run there.
status  The Frame's ssh name and where it came from, whether the key
        gets in, and what is there: the kit, waypipe,
        xwayland-satellite.

The Frame is steamos@frame.local, or $CJF_FRAME, or `host` under
[frame] in the kit's config file. What the Frame has is asked on each
run, one short ssh, and not kept: the answer changes with an install
there. ~/.local/bin is put on PATH for what runs on the Frame, which a
non-interactive ssh leaves out.
"""

from __future__ import annotations

import shlex
import shutil
import sys
from pathlib import Path

import click

from .. import cmdline, remote, where
from .. import config as kit_config
from ..cmdline import Error, Options, pass_options

INSTALLER = ("curl -LsSf https://raw.githubusercontent.com/curiousjtuber/"
             "curiousj-framekit/main/install.sh | sh")

# No question on a terminal (a password, a new host key would hang a
# probe), and an end to waiting for a Frame that is off.
BATCH = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=5"]

ON_FRAME = ("cjf", "waypipe", "xwayland-satellite")
PROBE = ('for f in ' + " ".join(ON_FRAME) + '; do [ -x "$HOME/.local/bin/$f" ] && echo "$f"; done; :')

# waypipe's server on the Frame, with ~/.local/bin on the PATH it gives
# xwayland-satellite and the shell; ssh hands this to the Frame's shell,
# which is what expands it.
REMOTE_WAYPIPE = f'env {remote.REMOTE_PATH} "$HOME/.local/bin/waypipe"'


def probe(opts: Options, dest: str) -> set[str] | None:
    """Which of ON_FRAME the Frame has in ~/.local/bin; None when the
    key does not get in or the Frame does not answer."""
    out = cmdline.output(opts, ["ssh", *BATCH, dest, PROBE], timeout=15)
    return None if out is None else {w for w in out.split() if w in ON_FRAME}


def key_login(opts: Options, dest: str) -> bool:
    return cmdline.output(opts, ["ssh", *BATCH, dest, "true"], timeout=15) is not None


def waypipe_argv(dest: str, command: str | None, xwls: bool, tty: bool) -> list[str]:
    """`waypipe ssh` to dest: command is one string, a command line for
    the Frame's shell."""
    return ["waypipe", *(["--xwls"] if xwls else []), "--remote-bin", REMOTE_WAYPIPE,
            "ssh", *(["-t"] if tty else []), dest, *([command] if command else [])]


def plain_argv(dest: str, command: str | None, tty: bool) -> list[str]:
    line = [f"export {remote.REMOTE_PATH}; {command}"] if command else []
    return ["ssh", *(["-t"] if tty else []), dest, *line]


def frame_shell() -> str | None:
    """[frame] shell, a command line; None for the Frame's login shell."""
    value = kit_config.get("frame", "shell")
    if value is not None and not (isinstance(value, str) and value.strip()):
        raise Error(f"shell under [frame] in {cmdline.tilde(kit_config.config_path())} "
                    f"is not a command line: {value!r}")
    return value


def session_argv(opts: Options, dest: str, command: str | None, plain: bool, tty: bool) -> list[str]:
    """The command that opens the session: waypipe's when both ends can,
    else ssh's, with a note of what is missing."""
    if plain:
        return plain_argv(dest, command, tty)
    if not shutil.which("waypipe"):
        cmdline.note("no waypipe on this PC: a plain ssh, the Frame's windows stay there")
        return plain_argv(dest, command, tty)
    if not where.wayland_display():
        cmdline.note("no Wayland display here: a plain ssh")
        return plain_argv(dest, command, tty)
    have = probe(opts, dest)
    if have is None:
        cmdline.note(f"{dest} did not answer a key login, so what it has is not known: "
                     f"a plain ssh (cjf ssh setup for the key)")
        return plain_argv(dest, command, tty)
    if "waypipe" not in have:
        cmdline.note(f"no waypipe on {dest}: a plain ssh; cjf install waypipe puts it there")
        return plain_argv(dest, command, tty)
    if "xwayland-satellite" not in have:
        cmdline.note(f"no xwayland-satellite on {dest}: its X11 apps won't show here; "
                     f"cjf install xwayland-satellite")
    return waypipe_argv(dest, command, "xwayland-satellite" in have, tty)


@click.group(cls=cmdline.Group, help=__doc__, pc=True, invoke_without_command=True,
             short_help="a shell on the Frame under waypipe, the ssh key, what the Frame has")
@click.option("--plain", is_flag=True, help="A plain ssh, without waypipe.")
@click.pass_context
def ssh(ctx: click.Context, plain: bool) -> int | None:
    where.require_pc("ssh")
    if ctx.invoked_subcommand is not None:
        return None
    return ctx.invoke(shell, plain=plain)


@ssh.command(cls=cmdline.Command, help="A shell on the Frame, or COMMAND there, under waypipe.",
             context_settings={"ignore_unknown_options": True, "allow_interspersed_args": False})
@click.option("--plain", is_flag=True, help="A plain ssh, without waypipe.")
@click.argument("command", nargs=-1, type=click.UNPROCESSED)
@pass_options
@click.pass_context
def shell(ctx: click.Context, opts: Options, plain: bool, command: tuple[str, ...]) -> int:
    plain = plain or bool(ctx.parent and ctx.parent.params.get("plain"))
    dest, _ = remote.destination()
    line = shlex.join(command) if command else frame_shell()
    argv = session_argv(opts, dest, line, plain, sys.stdin.isatty())
    if opts.check:
        cmdline.say("would run", shlex.join(argv))
        return 0
    return cmdline.run(opts, argv, check=False).returncode


def public_keys(home: Path | None = None) -> list[Path]:
    return sorted(((home or Path.home()) / ".ssh").glob("id_*.pub"))


def step(opts: Options, question: str, argv: list[str]) -> bool:
    """One of setup's commands, shown, asked about, then run on the
    terminal; False when it was not run, which --check always is."""
    cmdline.say("would run" if opts.check else "run", shlex.join(argv))
    if not cmdline.confirm(opts, question):
        return False
    cmdline.run(opts, argv)
    return True


@ssh.command(cls=cmdline.Command, help="An ssh key, the key on the Frame, the kit on the Frame.")
@pass_options
def setup(opts: Options) -> int:
    dest, _ = remote.destination()
    if key_login(opts, dest):
        cmdline.say("ok", f"the key gets in to {dest}")
    else:
        if public_keys():
            cmdline.say("ok", f"an ssh key, {cmdline.tilde(public_keys()[0])}")
        elif not step(opts, "make an ssh key?", ["ssh-keygen", "-t", "ed25519"]) and not opts.check:
            return 1
        copied = step(opts, f"copy the key to {dest} (it asks for the Frame's password)?",
                      ["ssh-copy-id", dest])
        if opts.check:
            cmdline.say("would check", f"the kit on {dest}, once the key gets in")
            return 0
        if not copied or not key_login(opts, dest):
            raise Error(f"the key does not get in to {dest}; `ssh {dest}` shows why")
        cmdline.say("ok", f"the key gets in to {dest}")
    have = probe(opts, dest)
    if have is None:
        raise Error(f"{dest} stopped answering")
    if "cjf" in have:
        cmdline.say("ok", f"the kit on {dest}")
        return 0
    cmdline.say("missing", f"the kit on {dest}: no cjf in its ~/.local/bin")
    argv = ["ssh", *(["-t"] if sys.stdin.isatty() else []), dest, INSTALLER]
    if not step(opts, f"run the kit's installer on {dest}?", argv):
        return 0 if opts.check else 1
    return 0


@ssh.command(cls=cmdline.Command, help="The Frame's ssh name, the key, and what the Frame has.")
@pass_options
def status(opts: Options) -> int:
    dest, source = remote.destination()
    cmdline.say("frame", f"{dest} ({source})")
    local = shutil.which("waypipe")
    have = probe(opts, dest)
    if have is None:
        cmdline.say("key login", "no: the Frame is off, away, or has no key of this PC's (cjf ssh setup)")
        cmdline.say("waypipe", f"here {local or 'missing'}")
        return 1
    cmdline.say("key login", "ok")
    cmdline.say("kit", "cjf on the Frame" if "cjf" in have else "missing on the Frame: cjf ssh setup")

    def there(name: str) -> str:
        return "on the Frame" if name in have else f"missing on the Frame (cjf install {name})"
    display = "" if where.wayland_display() else ", but no Wayland display here"
    cmdline.say("waypipe", f"here {local or 'missing'}{display}; {there('waypipe')}")
    cmdline.say("x11 apps", f"xwayland-satellite {there('xwayland-satellite')}")
    return 0
