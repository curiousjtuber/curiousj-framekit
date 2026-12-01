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

STABLE = variants.Build("krdpserver-6.4", "a host with Qt before 6.10 (SteamOS stable)", "qt6-base<6.10")
BETA = variants.Build("krdpserver", "a host with Qt 6.10 or later (the SteamOS beta)")


def stable_host(dep):
    return dep == "qt6-base<6.10"


def beta_host(dep):
    return False


class Catalog(unittest.TestCase):
    def test_krdpserver_has_a_build_for_each_host(self):
        item = catalog.load()["krdpserver"]
        self.assertEqual(variants.builds(item), [STABLE, BETA])
        self.assertEqual(variants.build_for(item, stable_host), STABLE)
        self.assertEqual(variants.build_for(item, beta_host), BETA)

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

    def test_the_stable_build_is_what_it_was(self):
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
        self.assertEqual(variants.unchosen(items, stable_host), {"krdpserver"})
        self.assertEqual(variants.unchosen(items, beta_host), {"krdpserver-6.4"})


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
    """The beta's build on a stable host, and the other way round."""

    ON_STABLE = ("6.6.7-2 installed, the build for a host with Qt 6.10 or later (the SteamOS beta); "
                 "this is a host with Qt before 6.10 (SteamOS stable), which takes 6.4.5-3")
    ON_BETA = ("6.4.5-3 installed, the build for a host with Qt before 6.10 (SteamOS stable); "
               "this is a host with Qt 6.10 or later (the SteamOS beta), which takes 6.6.7-2")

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

    def test_the_betas_build_on_stable(self):
        status, check = self.on(stable_host, "6.6.7-2")
        self.assertEqual((status.state, status.detail), (State.OUTDATED, self.ON_STABLE))
        self.assertEqual(check, Check(Fresh.OUTDATED, "6.6.7-2", "6.4.5-3", "the kit's PKGBUILD", self.ON_STABLE))

    def test_stables_build_on_the_beta(self):
        status, check = self.on(beta_host, "6.4.5-3")
        self.assertEqual((status.state, status.detail), (State.OUTDATED, self.ON_BETA))
        self.assertEqual(check, Check(Fresh.OUTDATED, "6.4.5-3", "6.6.7-2", "the kit's PKGBUILD", self.ON_BETA))

    def test_each_hosts_own_build_is_ok(self):
        self.assertEqual(self.on(stable_host, "6.4.5-3")[0].state, State.OK)
        self.assertEqual(self.on(beta_host, "6.6.7-2")[0].state, State.OK)

    def test_an_older_release_of_the_hosts_own_build_is_a_plain_bump(self):
        status, check = self.on(beta_host, "6.6.7-1")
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
        self.assertIn("would build krdpserver 6.4.5-3, the build for a host with Qt before 6.10 "
                      "(SteamOS stable), replacing 6.6.7-2 (makepkg in ~/.cache/curiousj-framekit/"
                      "build/krdpserver-6.4, pacman-home -U)", self.install(stable_host, "6.6.7-2"))
        self.assertIn("would build krdpserver 6.6.7-2, the build for a host with Qt 6.10 or later "
                      "(the SteamOS beta) (makepkg in ~/.cache/curiousj-framekit/build/krdpserver,",
                      self.install(beta_host, None))
