"""The `pacman-home` kind: a package under ~/.local in pacman-home's
database, either relocated from Arch Linux ARM's binary package
(waypipe) or built here with makepkg from the kit's own PKGBUILD
(emacs, krdc, fuse2, krdpserver, gamescope-panel; data/pkgbuilds/NAME
in the package, so every install has them). An item can have a second
PKGBUILD for a host the first does not build on (krdpserver: Qt before
6.10), and variants.build_for says which is this host's. The work is
frame/pkg.py's; this kind maps the catalog entry onto it. A build runs
in ~/.cache/curiousj-framekit/build/NAME, a copy of the PKGBUILD's
directory, not inside the package.

A package built here is outdated when pacman-home's version differs
from the PKGBUILD's pkgver-pkgrel, which `installed` sees without the
network; so is any package, built or relocated, with a program or
library that the host can no longer load, which is what a SteamOS
update that bumps a soname leaves (0.5.7: libxml2 under emacs), and
`cjf update` builds it again. An installed version that is the other
host's build, as after the SteamOS update that brings Qt 6.10, is
outdated the same way, and
the detail says which build it is. `outdated` asks Arch
Linux ARM, and the AUR for a package it lacks, as `pacman-home outdated` does: a relocated package is outdated
when they have a newer one; a built one is behind when they have a
newer one than the PKGBUILD, which is a bump here, not an install."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from ... import cmdline
from ...cmdline import Error, Options
from ...frame import pkg, rdp
from .. import variants
from ..catalog import Check, Fresh, Item, State, Status
from .base import Base, require_commands

_synced: set[str] = set()
_sync_lock = threading.Lock()


def synced_paths() -> pkg.Paths:
    """Paths with Arch Linux ARM's databases synced once per run, for
    the checks that run together."""
    p = paths()
    with _sync_lock:
        if str(p.home) not in _synced:
            pkg.sync_alarm(p)
            _synced.add(str(p.home))
    return p


def paths() -> pkg.Paths:
    p = pkg.Paths()
    p.write_confs()
    return p


def owned(p: pkg.Paths, path: Path) -> bool:
    return pkg.pacman(p, p.conf, "-Qo", str(path), check=False).returncode == 0


def pkg_install(file: Path) -> None:
    """pacman-home -U FILE, in a child so that its exec stays contained."""
    proc = subprocess.run([sys.executable, "-c",
                           "from curiousj_framekit.frame.pkg import pacman_home_main as m; import sys; "
                           "sys.exit(m(sys.argv[1:]))", "-U", str(file), "--noconfirm"])
    if proc.returncode != 0:
        raise Error("pacman-home -U failed")


class Kind(Base):
    def status(self, item: Item, opts: Options) -> Status:
        p = pkg.Paths()
        if not os.access(p.pacman, os.X_OK):
            # No pacman, no database to ask, and nothing to write under
            # ~/.local for the question.
            return Status(State.UNKNOWN, f"no pacman here ({p.pacman})")
        try:
            p.write_confs()
            have = pkg.query_version(p, item["package"])
        except Error as e:
            return Status(State.UNKNOWN, str(e))
        if not have:
            return Status(State.MISSING)
        if item.get("pkgbuild"):
            build = variants.build_for(item)
            want = variants.version(build)
            if want and want != have:
                other = variants.other_build(item, have, build)
                if other:
                    return Status(State.OUTDATED, f"{have} installed, the build for {other.host}; "
                                  f"this is {build.host}, which takes {want}")
                return Status(State.OUTDATED, f"{have} installed, {want} in the PKGBUILD")
        broken = pkg.broken_libs(p, item["package"])
        if broken:
            libs = sorted({lib for _, lib in broken})
            again = "relocate it again, or build it" if item.get("relocate") else "rebuild it"
            return Status(State.OUTDATED, f"{have} installed, but the host no longer has "
                          f"{', '.join(libs)} (a SteamOS update): {again}")
        return Status(State.OK, have)

    def check(self, item: Item, opts: Options, status: Status) -> Check:
        if status.state == State.UNKNOWN:
            return Check(Fresh.UNKNOWN, note=status.detail)
        p = synced_paths()
        have = pkg.query_version(p, item["package"]) or ""
        found = pkg.upstream_version(p, item["package"])
        if item.get("relocate"):
            if not found:
                return Check(Fresh.UNKNOWN, have, note="not found upstream")
            if pkg.vercmp(p, found[0], have.rsplit("-", 1)[0]) > 0:
                return Check(Fresh.OUTDATED, have, found[0], found[1])
            return Check(Fresh.CURRENT, have, source=found[1])
        build = variants.build_for(item)
        _, ver, rel, _ = pkg.pkgbuild_info(pkg.pkgbuilds_dir() / build.pkgbuild)
        behind = ""
        if found and pkg.vercmp(p, found[0], ver) > 0:
            snapshot = ", a git snapshot" if pkg.is_snapshot(found[0]) else ""
            behind = f"the PKGBUILD has {ver}: bump data/pkgbuilds/{build.pkgbuild}/PKGBUILD"
        if status.state == State.OUTDATED:
            # What is here is what cjf update can do: a build of the
            # PKGBUILD as it is, which comes before the bump upstream
            # asks for. The same version again is a rebuild, for a
            # library the host lost; its reason is the note. So is the
            # reason for another host's build, which the two versions
            # alone would show as a downgrade.
            note = (status.detail if have == f"{ver}-{rel}" or variants.other_build(item, have, build)
                    else "")
            if behind:
                note += ("; " if note else "") + f"and {found[0]} is out ({found[1]}{snapshot}): " + behind
            return Check(Fresh.OUTDATED, have, f"{ver}-{rel}", "the kit's PKGBUILD", note)
        if behind:
            return Check(Fresh.BEHIND, have, found[0], found[1] + snapshot, behind)
        return Check(Fresh.CURRENT, have, source=found[1] if found else "the kit's PKGBUILD",
                     note="" if found else "not found upstream")

    def install(self, item: Item, opts: Options, args: list[str]) -> bool:
        self.no_args(item, args)
        require_commands("pacman", "fakeroot", "bsdtar")
        status = self.status(item, opts)
        p = paths()
        if item.get("relocate"):
            if status.state == State.OK:
                cmdline.say("ok", f"{item['package']} {status.detail} from Arch Linux ARM, "
                                  "in pacman-home's database")
            if not pkg.have_keyring(p):
                cmdline.say("would install" if opts.check else "install",
                            "Arch Linux ARM's signing keys into pacman-home's keyring")
                if not opts.check:
                    pkg.ensure_keyring(p)
            bin_ = Path.home() / ".local/bin" / item["package"]
            if (bin_.exists() or bin_.is_symlink()) and not owned(p, bin_):
                dest = bin_.with_name(f"{bin_.name}.bak-{cmdline.stamp()}")
                cmdline.say("would back up" if opts.check else "back up",
                            f"{cmdline.tilde(bin_)}, not pacman-home's -> {cmdline.tilde(dest)}")
                if not opts.check:
                    shutil.move(bin_, dest)
            cmdline.say("would relocate" if opts.check else "relocate",
                        f"{item['package']} from Arch Linux ARM under ~/.local, when its version "
                        "differs (pacman-home relocate)")
            if opts.check:
                return True
            found = pkg.fetch(p, item["package"])
            if found is None:
                return False
            pkg_install(pkg.relocate_pkg(p, found, allow=False))
            return True

        build = variants.build_for(item)
        directory = pkg.pkgbuilds_dir() / build.pkgbuild
        name, ver, rel, _ = pkg.pkgbuild_info(directory)
        want = f"{ver}-{rel}"
        if status.state == State.OK:
            cmdline.say("ok", f"{name} {status.detail}, in pacman-home's database")
            return self.menu_entry(item, opts)
        bin_ = Path.home() / ".local/bin" / ("emacs" if name == "emacs-wayland" else name)
        if status.state == State.MISSING and (bin_.exists() or bin_.is_symlink()) and not owned(p, bin_):
            cmdline.say("skip", f"{cmdline.tilde(bin_)} exists and isn't pacman-home's; left alone")
            return False
        have = pkg.query_version(p, name)
        cmdline.say("would build" if opts.check else "build",
                    f"{name} {want}{', the build for ' + build.host if build.host else ''}"
                    f"{', replacing ' + have if have else ''} "
                    f"(makepkg in {cmdline.tilde(pkg.build_dir() / build.pkgbuild)}, pacman-home -U)")
        if opts.check:
            return True
        if not cmdline.confirm(opts, f"build {name}? (a few minutes)"):
            return False
        pkg.build(opts, directory, clean=False if opts.yes else None, extra=[])
        self.menu_entry(item, opts)
        if item.get("menu_entry") == "krdp":
            print("start it with: cjf rdp start   (see cjf rdp --help)")
        elif name == "gamescope-panel":
            print("run an app in a panel with: cjf panel start --size WxH -- COMMAND   (see cjf panel --help)")
        return True

    def menu_entry(self, item: Item, opts: Options) -> bool:
        """The KRdp Server menu entry for an item that says menu_entry =
        "krdp" (krdpserver): cjf rdp gui."""
        if item.get("menu_entry") != "krdp":
            return False
        return cmdline.write_file(opts, rdp.menu_entry_path(), rdp.menu_entry_text())

    def uninstall(self, item: Item, opts: Options) -> bool:
        p = paths()
        have = pkg.query_version(p, item["package"])
        if not have:
            return False
        cmdline.say("would remove" if opts.check else "remove",
                    f"{item['package']} {have} (pacman-home -R)")
        if opts.check or not cmdline.confirm(opts, f"pacman-home -R {item['package']}?"):
            return opts.check
        proc = pkg.pacman(p, p.conf, "-R", item["package"], "--noconfirm", root=True, check=False,
                          capture=False)
        if proc.returncode == 0 and item.get("menu_entry") == "krdp":
            cmdline.remove_file(opts, rdp.menu_entry_path(), "the KRdp Server menu entry")
        return proc.returncode == 0
