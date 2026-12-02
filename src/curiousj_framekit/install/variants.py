"""Which of an item's builds is for this host.

SteamOS releases differ in what they can build: krdp 6.6.7 asks for
Qt 6.10, which SteamOS has from 0.5.11 (its betas from 0.5.7) and
0.5.6 had not. An item whose PKGBUILD depends on that keeps one for
each, as directories of data/pkgbuilds, and says in the catalog when
the other applies:

    [item.krdpserver]
    pkgbuild = "krdpserver"
    host = "a host with Qt 6.10 or later (SteamOS 0.5.11, betas since 0.5.7)"

    [[item.krdpserver.variant]]
    when = "qt6-base<6.10"
    pkgbuild = "krdpserver-6.4"
    host = "a host with Qt before 6.10 (SteamOS 0.5.6 and earlier)"

`when` is a dependency as pacman writes one, asked of the host's own
packages (pacman -T), so the question is what the build needs and not
which channel the Frame follows: when 0.5.11 went from beta to stable
no answer changed. The first variant whose `when` holds is the build,
else the item's own `pkgbuild`. `host` names who a build is for, in
the message that says the installed package is the other one: by what
the build needs and the releases that have it, never by a channel's
name, which is true of a release only for a while.

Every build of an item is the same package under the same name, so
installing one replaces the other, and they must differ in version:
that is how `cjf installed` tells which is there."""

from __future__ import annotations

import functools
import subprocess
from collections.abc import Callable
from dataclasses import dataclass

from ..cmdline import Error
from ..frame import pkg
from .catalog import Item


@dataclass(frozen=True)
class Build:
    pkgbuild: str        # a directory of data/pkgbuilds
    host: str = ""       # who it is for; "" when the item has one build
    when: str = ""       # the dependency the host must satisfy; "" for
                         # the item's own, taken when no variant's holds


@functools.cache
def host_has(dep: str) -> bool:
    """Whether the host's packages satisfy dep, `qt6-base<6.10`. False
    where there is no pacman to ask."""
    try:
        return subprocess.run([pkg.HOST_PACMAN, "-T", dep], capture_output=True).returncode == 0
    except OSError:
        return False


def builds(item: Item) -> list[Build]:
    """The item's builds, in the order they are tried: its variants,
    then its own."""
    found = []
    for entry in item.get("variant", []):
        if not all(isinstance(entry.get(k), str) and entry[k] for k in ("when", "pkgbuild", "host")):
            raise Error(f"the catalog's variant of {item.name} needs when, pkgbuild and host")
        found.append(Build(entry["pkgbuild"], entry["host"], entry["when"]))
    return [*found, Build(item["pkgbuild"], item.get("host", ""))]


def build_for(item: Item, has: Callable[[str], bool] | None = None) -> Build:
    """The build for this host."""
    has = has or host_has
    *variants, own = builds(item)
    return next((b for b in variants if has(b.when)), own)


def version(build: Build) -> str | None:
    """pkgver-pkgrel of the build's PKGBUILD; None when it doesn't
    read."""
    try:
        _, ver, rel, _ = pkg.pkgbuild_info(pkg.pkgbuilds_dir() / build.pkgbuild)
    except Error:
        return None
    return f"{ver}-{rel}"


def other_build(item: Item, have: str, chosen: Build) -> Build | None:
    """The build that installed version `have` is, when it is one of the
    item's builds and not the one for this host."""
    return next((b for b in builds(item) if b != chosen and version(b) == have), None)


def unchosen(items: dict[str, Item], has: Callable[[str], bool] | None = None) -> set[str]:
    """The PKGBUILD directories that are builds for another host."""
    out: set[str] = set()
    for item in items.values():
        if item.get("variant"):
            chosen = build_for(item, has)
            out |= {b.pkgbuild for b in builds(item) if b != chosen}
    return out
