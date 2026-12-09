"""cjf krdpd -- the PC's own krdpserver, telling a viewer where its pointer is.

    cjf krdpd install [--port N] [--version V] [--prefix DIR] [--force] [--no-verify] [--no-enable]
    cjf krdpd start
    cjf krdpd stop
    cjf krdpd firewall [open|close]
    cjf krdpd status
    cjf krdpd uninstall [--no-enable]

KRdp sends a viewer the pointer's shape to draw at its own pointer, so
KRDC on the Frame never shows where the PC's mouse is. This is KDE's
krdpserver built from the krdp release of the Plasma this PC runs,
with the kit's four patches, installed under ~/.local as a second
server on port 3390 beside the distribution's on 3389: it sends the
pointer's position with its shape, and KRDC from `cjf install krdc`
on the Frame paints the pointer there when its Local Cursor is off.

install    build it, write the user unit krdpserver-framekit for
           --port (default 3390), then start; run again after a Plasma
           update or a kit update, and it rebuilds when the Plasma
           release or one of the kit's patches has changed
start      enable the unit, now and at login, and open its port in ufw
           or firewalld when it is closed (sudo, only then)
stop       disable the unit; the firewall rule stays
firewall   whether the port is open; open or close it (sudo)
status     the unit, the port, the firewall, and whether the build
           matches the Plasma running and the kit's patches, which it
           names
uninstall  stop, close the port, remove the unit, the binary, the
           library and the build cache

The work is one bash script, shipped with the kit, which says the rest
in its header (`cjf -v krdpd status` logs its path). It asks nothing
before it acts, so --yes changes nothing, and under --check only
status and a bare firewall run: the others are named and not run. This
is not `cjf rdp`, which is the Frame's server and runs there. `cjf
krdc` shows this server's desktop on the Frame.
"""

from __future__ import annotations

import re
import shlex
from importlib import resources
from pathlib import Path

import click

from .. import cmdline, where
from ..cmdline import Entry, Options, pass_options

ACTIONS = ("install", "start", "stop", "firewall", "status", "uninstall")

MENU = [
    Entry("status", ("status",), "the unit, the port, the firewall, the build against Plasma and the patches"),
    Entry("start", ("start",), "enable the unit and open its port"),
    Entry("stop", ("stop",), "disable the unit"),
    Entry("firewall", ("firewall",), "whether the port is open"),
    Entry("install", ("install",), "build it and start it; again after a Plasma or kit update"),
    Entry("uninstall", ("uninstall",), "stop it and remove what install put there"),
]


UNIT = "krdpserver-framekit.service"


def unit_path() -> Path:
    return Path.home() / ".config/systemd/user" / UNIT


def unit_port(text: str) -> int | None:
    """The port the unit was written for, as the script reads it."""
    m = re.search(r"^ExecStart=.*--port (\d+)", text, re.M)
    return int(m.group(1)) if m else None


def script() -> Path:
    return Path(str(resources.files("curiousj_framekit") / "data" / "krdpd" / "krdpd.sh"))


def changes(args: tuple[str, ...]) -> bool:
    """Whether the script would change something with args: all but
    status and a firewall with nothing after it."""
    return not (args[0] == "status" or args == ("firewall",))


@click.command("krdpd", cls=cmdline.Command, help=__doc__, pc=True, menu=MENU,
               short_help="the PC's own krdpserver, telling a viewer where its pointer is",
               context_settings={"ignore_unknown_options": True, "allow_interspersed_args": False})
@click.argument("args", nargs=-1, type=click.UNPROCESSED, metavar="COMMAND [OPTIONS]...")
@pass_options
def krdpd(opts: Options, args: tuple[str, ...]) -> int:
    where.require_pc("krdpd")
    if not args or args[0] not in ACTIONS:
        raise click.UsageError(f"krdpd takes one of: {', '.join(ACTIONS)}")
    # bash by name: a wheel's files need not keep their exec bit.
    argv = ["bash", str(script()), *args]
    if opts.check and changes(args):
        cmdline.say("would run", shlex.join(argv))
        return 0
    return cmdline.run(opts, argv, check=False).returncode
