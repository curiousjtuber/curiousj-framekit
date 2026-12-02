"""An item with a build for each host: which one this host gets, and
what `cjf installed` and `cjf outdated` say when the other is there."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from curiousj_framekit.cmdline import Error, Options
from curiousj_framekit.frame import pkg
from curiousj_framekit.install import catalog, variants
from curiousj_framekit.install.catalog import Check, Fresh, Item, State
from curiousj_framekit.install.kinds import pacman_home

OLD_QT = variants.Build("krdpserver-6.4", "a host with Qt before 6.10 (SteamOS 0.5.6 and earlier)",
                        "qt6-base<6.10")
NEW_QT = variants.Build("krdpserver", "a host with Qt 6.10 or later (SteamOS 0.5.11, betas since 0.5.7)")


def old_qt_host(dep):
    return dep == "qt6-base<6.10"


def new_qt_host(dep):
    return False


class Catalog(unittest.TestCase):
    def test_krdpserver_has_a_build_for_each_host(self):
        item = catalog.load()["krdpserver"]
        self.assertEqual(variants.builds(item), [OLD_QT, NEW_QT])
        self.assertEqual(variants.build_for(item, old_qt_host), OLD_QT)
        self.assertEqual(variants.build_for(item, new_qt_host), NEW_QT)

    def test_every_build_is_a_pkgbuild_of_the_items_package_with_a_version_of_its_own(self):
        for item in catalog.load().values():
            if not item.get("pkgbuild"):
                continue
            seen = {}
            for build in variants.builds(item):
                name, ver, rel, _ = pkg.pkgbuild_info(pkg.pkgbuilds_dir() / build.pkgbuild)
                self.assertEqual(name, item["package"], build.pkgbuild)
                self.assertNotIn(f"{ver}-{rel}", seen, f"{build.pkgbuild} and {seen.get(f'{ver}-{rel}')}")
                seen[f"{ver}-{rel}"] = build.pkgbuild
                if len(variants.builds(item)) > 1:
                    self.assertTrue(build.host, f"{build.pkgbuild}: who is it for?")

    def test_the_6_4_build_is_what_it_was(self):
        directory = pkg.pkgbuilds_dir() / "krdpserver-6.4"
        name, ver, rel, deps = pkg.pkgbuild_info(directory)
        self.assertEqual((name, ver), ("krdpserver", "6.4.5"))
        self.assertEqual(sorted(p.name for p in directory.glob("*.patch")),
                         ["kpipewire-cursor-bitmap-size.patch", "kpipewire-ffmpeg-profiles.patch",
                          "krdp-ext-security.patch", "krdp-plasma-stream.patch"])
        self.assertFalse(any(p.is_symlink() for p in directory.glob("*.patch")))

    def test_an_item_with_one_build(self):
        item = catalog.load()["emacs"]
        self.assertEqual(variants.builds(item), [variants.Build("emacs")])
        self.assertEqual(variants.build_for(item, lambda dep: self.fail("nothing to ask")),
                         variants.Build("emacs"))

    def test_a_variant_says_when_what_and_for_whom(self):
        item = Item("x", "pacman-home", "x", data={"pkgbuild": "x", "variant": [{"when": "qt6-base<6.10"}]})
        with self.assertRaises(Error) as cm:
            variants.builds(item)
        self.assertEqual(str(cm.exception), "the catalog's variant of x needs when, pkgbuild and host")

    def test_the_first_variant_that_holds_wins(self):
        item = Item("x", "pacman-home", "x", data={"pkgbuild": "x", "variant": [
            {"when": "a<1", "pkgbuild": "x-a", "host": "a"}, {"when": "b<1", "pkgbuild": "x-b", "host": "b"}]})
        self.assertEqual(variants.build_for(item, lambda dep: True).pkgbuild, "x-a")
        self.assertEqual(variants.build_for(item, lambda dep: dep == "b<1").pkgbuild, "x-b")
        self.assertEqual(variants.build_for(item, lambda dep: False).pkgbuild, "x")

    def test_the_other_hosts_directories(self):
        items = catalog.load()
        self.assertEqual(variants.unchosen(items, old_qt_host), {"krdpserver"})
        self.assertEqual(variants.unchosen(items, new_qt_host), {"krdpserver-6.4"})


class HostHas(unittest.TestCase):
    def setUp(self):
        variants.host_has.cache_clear()
        self.addCleanup(variants.host_has.cache_clear)

    def test_asks_the_hosts_pacman(self):
        with mock.patch.object(variants.subprocess, "run", return_value=mock.Mock(returncode=127)) as run:
            self.assertFalse(variants.host_has("qt6-base<6.10"))
        self.assertEqual(run.call_args.args[0], ["/usr/bin/pacman", "-T", "qt6-base<6.10"])
        variants.host_has.cache_clear()
        with mock.patch.object(variants.subprocess, "run", return_value=mock.Mock(returncode=0)):
            self.assertTrue(variants.host_has("qt6-base<6.10"))

    def test_no_pacman_is_no(self):
        with mock.patch.object(pkg, "HOST_PACMAN", "/nonexistent/pacman"):
            self.assertFalse(variants.host_has("qt6-base<6.10"))


class Mismatch(unittest.TestCase):
    """The build for the newer Qt on a host with the older, and the
    other way round."""

    ON_OLD_QT = ("6.6.7-2 installed, the build for a host with Qt 6.10 or later (SteamOS 0.5.11, betas since 0.5.7); "
                 "this is a host with Qt before 6.10 (SteamOS 0.5.6 and earlier), which takes 6.4.5-3")
    ON_NEW_QT = ("6.4.5-3 installed, the build for a host with Qt before 6.10 (SteamOS 0.5.6 and earlier); "
                 "this is a host with Qt 6.10 or later (SteamOS 0.5.11, betas since 0.5.7), which takes 6.6.7-2")

    def on(self, host, have):
        """The krdpserver item's status and check on a host, with
        version `have` installed."""
        item = catalog.load()["krdpserver"]
        stack = contextlib.ExitStack()
        tmp = stack.enter_context(tempfile.TemporaryDirectory())
        for patch in (mock.patch.dict("os.environ", {"HOME": tmp}),
                      mock.patch.object(variants, "host_has", host),
                      mock.patch.object(pkg, "query_version", return_value=have),
                      mock.patch.object(pkg, "broken_libs", return_value=[]),
                      mock.patch.object(pkg, "upstream_version", return_value=None),
                      mock.patch.object(pacman_home, "synced_paths", return_value=pkg.Paths(Path(tmp)))):
            stack.enter_context(patch)
        with stack:
            status = pacman_home.Kind().status(item, Options())
            return status, catalog.check_of(item, Options(), status)

    def test_the_newer_build_on_the_older_qt(self):
        status, check = self.on(old_qt_host, "6.6.7-2")
        self.assertEqual((status.state, status.detail), (State.OUTDATED, self.ON_OLD_QT))
        self.assertEqual(check, Check(Fresh.OUTDATED, "6.6.7-2", "6.4.5-3", "the kit's PKGBUILD", self.ON_OLD_QT))

    def test_the_older_build_on_the_newer_qt(self):
        status, check = self.on(new_qt_host, "6.4.5-3")
        self.assertEqual((status.state, status.detail), (State.OUTDATED, self.ON_NEW_QT))
        self.assertEqual(check, Check(Fresh.OUTDATED, "6.4.5-3", "6.6.7-2", "the kit's PKGBUILD", self.ON_NEW_QT))

    def test_each_hosts_own_build_is_ok(self):
        self.assertEqual(self.on(old_qt_host, "6.4.5-3")[0].state, State.OK)
        self.assertEqual(self.on(new_qt_host, "6.6.7-2")[0].state, State.OK)

    def test_an_older_release_of_the_hosts_own_build_is_a_plain_bump(self):
        status, check = self.on(new_qt_host, "6.6.7-1")
        self.assertEqual(status.detail, "6.6.7-1 installed, 6.6.7-2 in the PKGBUILD")
        self.assertEqual(check, Check(Fresh.OUTDATED, "6.6.7-1", "6.6.7-2", "the kit's PKGBUILD"))

    def install(self, host, have):
        item = catalog.load()["krdpserver"]
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict("os.environ", {"HOME": tmp}), \
                mock.patch.object(variants, "host_has", host), \
                mock.patch.object(pkg, "query_version", return_value=have), \
                mock.patch.object(pkg, "broken_libs", return_value=[]), \
                mock.patch.object(pacman_home, "require_commands"), \
                mock.patch.object(pacman_home, "owned", return_value=True), \
                contextlib.redirect_stdout(out):
            pacman_home.Kind().install(item, Options(check=True), [])
        return " ".join(out.getvalue().split())

    def test_install_builds_this_hosts(self):
        self.assertIn(f"would build krdpserver 6.4.5-3, the build for {OLD_QT.host}, replacing "
                      "6.6.7-2 (makepkg in ~/.cache/curiousj-framekit/build/krdpserver-6.4, "
                      "pacman-home -U)", self.install(old_qt_host, "6.6.7-2"))
        self.assertIn(f"would build krdpserver 6.6.7-2, the build for {NEW_QT.host} "
                      "(makepkg in ~/.cache/curiousj-framekit/build/krdpserver,",
                      self.install(new_qt_host, None))

    def test_a_build_is_named_by_what_it_needs_not_by_a_channel(self):
        # 0.5.11 went from beta to stable, and "the beta's build" was
        # then the wrong name for the one stable takes.
        for item in catalog.load().values():
            for build in variants.builds(item) if item.get("pkgbuild") else ():
                self.assertNotRegex(build.host, r"(?i)\b(beta|stable)\)", build.pkgbuild)
