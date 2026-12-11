"""cjf krdc -- this PC's desktop on the Frame: KRDC in a panel of its size.

    cjf krdc [--host NAME] [--user NAME] [--size WxH] [--pad ROWS] [--name NAME]

Starts KRDC on the Frame, over ssh, in a `cjf panel` the size of this
PC's desktop, connected to the server `cjf krdpd` runs here. Nothing
about the PC is typed, so no PC needs a script of its own on the
Frame: it is `cjf panel start --size WxH --fullscreen --name NAME --
krdc rdp://USER@HOST:PORT` there, with each part worked out here.

--size  the panel's size outright. Default: every enabled screen side
        by side as KWin arranges them, from kscreen-doctor, plus --pad
        rows, so the picture is shown pixel for pixel, never scaled.
--pad   rows beyond the desktop's, for KRDC's toolbar: default 80.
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
import re
import socket

import click

from .. import cmdline, remote, where
from ..cmdline import Error, Options, pass_options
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
                    "(it needs the Plasma session's environment); --size WxH gives the panel's size")
    try:
        return desktop_size(json.loads(text))
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Error("kscreen-doctor -j was not what the kit reads; --size WxH gives the panel's size") from None


def short_name() -> str:
    return socket.gethostname().split(".")[0]


def local_name() -> str:
    """This PC as the Frame finds it on the LAN: its name over mDNS."""
    return short_name() + ".local"


def panel_argv(size: tuple[int, int], name: str, url: str) -> list[str]:
    """What follows `cjf panel` on the Frame."""
    return ["start", "--size", f"{size[0]}x{size[1]}", "--fullscreen", "--name", name, "--", "krdc", url]


@click.command("krdc", cls=cmdline.Command, help=__doc__, pc=True,
               short_help="this PC's desktop on the Frame: KRDC in a panel of its size")
@click.option("--host", default=None, help="This PC as the Frame reaches it; default its name with .local.")
@click.option("--user", default=None, help="The login name KRDC gives; default yours here.")
@click.option("--size", default=None, help="The panel's size, WxH, in place of the desktop's plus --pad.")
@click.option("--pad", type=click.IntRange(0), default=PAD_ROWS, show_default=True,
              help="Rows beyond the desktop's, for KRDC's toolbar.")
@click.option("--name", default=None, help="The panel's name; default krdc- and this PC's name.")
@pass_options
def krdc(opts: Options, host: str | None, user: str | None, size: str | None, pad: int,
         name: str | None) -> int:
    where.require_pc("krdc")
    try:
        port = krdpd.unit_port(krdpd.unit_path().read_text())
    except OSError:
        port = None
    if port is None:
        raise Error(f"no {cmdline.tilde(krdpd.unit_path())} with a port: cjf krdpd install")
    if size:
        m = re.fullmatch(r"(\d+)[xX](\d+)", size.strip())
        if not m:
            raise Error(f"--size wants WIDTHxHEIGHT in pixels, like 3840x1160; got {size!r}")
        wh = int(m.group(1)), int(m.group(2))
    else:
        w, h = detect_size(opts)
        wh = w, h + pad
    url = f"rdp://{user or getpass.getuser()}@{host or local_name()}:{port}"
    return remote.forward(opts, "panel", panel_argv(wh, name or f"krdc-{short_name()}", url))
