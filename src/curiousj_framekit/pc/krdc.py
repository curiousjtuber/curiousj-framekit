"""cjf krdc -- this PC's desktop on the Frame: KRDC in a panel of its size.

    cjf krdc [--host NAME] [--user NAME] [--size WxH|NAME] [--pad-height ROWS] [--pad-width COLS] [--name NAME]

Starts KRDC on the Frame, over ssh, in a `cjf panel` the size of this
PC's desktop, connected to the server `cjf krdpd` runs here. Nothing
about the PC is typed, so no PC needs a script of its own on the
Frame: it is `cjf panel start --size WxH --pad-height ROWS
--fullscreen --name NAME -- krdc rdp://USER@HOST:PORT` there, with
each part worked out here.

--size  the desktop's size, as WxH or one of `cjf panel`'s names
        (qhd, 4k, dfhd, ...). Default: every enabled screen side by
        side as KWin arranges them, from kscreen-doctor.
--pad-height  rows the panel gets beyond --size's, for KRDC's
        toolbar: default 80. The panel is W by H plus these, so the
        picture is shown pixel for pixel, never scaled.
--pad-width  columns the panel gets beyond --size's: default none.
--user  the login name KRDC gives: default yours here.
--host  this PC as the Frame reaches it: default its host name with
        .local; another name or an address when the Frame can't
        resolve that.
--name  the panel's name: default krdc- and this PC's name, so two PCs
        can show at once.

The port is the one in the unit `cjf krdpd install` wrote. `cjf panel
stop` ends the panel, `cjf panel log` is its journal, and `cjf --check
krdc` says what would start. KRDC keeps its settings per address, so a
PC's first connection asks for them once: Resolution "Match screen",
Scale off. The Frame needs `cjf install krdc` and `cjf install
gamescope-panel`.
"""

from __future__ import annotations

import getpass
import json
import socket

import click

from .. import cmdline, remote, where
from ..cmdline import Error, Options, pass_options
from ..frame import panel
from . import krdpd

# Rows a panel gets beyond the desktop's own. KRDC's full-screen
# toolbar leaves a tab at the top; a panel no taller than the desktop
# makes KRDC scale every frame to fit under it, about 145% of a core
# on the Frame at 6400x1440 (docs/krdc.md).
PAD_ROWS = 80


def desktop_size(doc: dict) -> tuple[int, int]:
    """The desktop as KRdp serves it under --plasma, from
    `kscreen-doctor -j`: the box around the enabled screens, each at
    the size KWin lays it out with (a scaled or turned screen's own,
    not its mode's). A screen with no "enabled" at all is on: a
    virtual one, krfb-virtualmonitor's, is listed that way, and is
    part of the desktop KRdp streams."""
    right = bottom = 0
    for out in doc.get("outputs", []):
        if not out.get("enabled", True):
            continue
        right = max(right, out["pos"]["x"] + out["size"]["width"])
        bottom = max(bottom, out["pos"]["y"] + out["size"]["height"])
    if not right or not bottom:
        raise Error("kscreen-doctor lists no enabled screen")
    return right, bottom


def detect_size(opts: Options) -> tuple[int, int]:
    text = cmdline.output(opts, ["kscreen-doctor", "-j"])
    if not text:
        raise Error("kscreen-doctor did not say what screens this desktop has "
                    "(it needs the Plasma session's environment); --size WxH gives the desktop's size")
    try:
        return desktop_size(json.loads(text))
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Error("kscreen-doctor -j was not what the kit reads; --size WxH gives the desktop's size") from None


def short_name() -> str:
    return socket.gethostname().split(".")[0]


def local_name() -> str:
    """This PC as the Frame finds it on the LAN: its name over mDNS."""
    return short_name() + ".local"


def panel_argv(size: tuple[int, int], pad_width: int, pad_height: int, name: str, url: str) -> list[str]:
    """What follows `cjf panel` on the Frame. The size is the
    desktop's and the padding is the panel's to add."""
    pad = (["--pad-height", str(pad_height)] if pad_height else []) + \
          (["--pad-width", str(pad_width)] if pad_width else [])
    return ["start", "--size", f"{size[0]}x{size[1]}", *pad, "--fullscreen", "--name", name, "--", "krdc", url]


@click.command("krdc", cls=cmdline.Command, help=__doc__, pc=True,
               short_help="this PC's desktop on the Frame: KRDC in a panel of its size")
@click.option("--host", default=None, help="This PC as the Frame reaches it; default its name with .local.")
@click.option("--user", default=None, help="The login name KRDC gives; default yours here.")
@click.option("--size", default=None, help="The desktop's size, WxH or a name such as qhd or 4k; default what kscreen-doctor says.")
@click.option("--pad-height", type=click.IntRange(0), default=PAD_ROWS, show_default=True, metavar="ROWS",
              help="Rows the panel gets beyond --size's, for KRDC's toolbar.")
@click.option("--pad-width", type=click.IntRange(0), default=0, metavar="COLS",
              help="Columns the panel gets beyond --size's; default none.")
@click.option("--name", default=None, help="The panel's name; default krdc- and this PC's name.")
@pass_options
def krdc(opts: Options, host: str | None, user: str | None, size: str | None, pad_height: int, pad_width: int,
         name: str | None) -> int:
    where.require_pc("krdc")
    try:
        port = krdpd.unit_port(krdpd.unit_path().read_text())
    except OSError:
        port = None
    if port is None:
        raise Error(f"no {cmdline.tilde(krdpd.unit_path())} with a port: cjf krdpd install")
    wh = panel.parse_size(size) if size else detect_size(opts)
    url = f"rdp://{user or getpass.getuser()}@{host or local_name()}:{port}"
    return remote.forward(opts, "panel", panel_argv(wh, pad_width, pad_height, name or f"krdc-{short_name()}", url))
