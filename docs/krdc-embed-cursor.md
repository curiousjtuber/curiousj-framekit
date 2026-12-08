# KRDC with the Remote pointer option

KRDC, KDE's RDP and VNC client, with one option added per RDP host:
"Remote pointer: drawn into the picture by the remote computer". It is
the viewer side
of [the PC's krdpserver-embed-cursor](../pc/README.md): a headset that
watches a PC's desktop wants to see where the PC's mouse is, and KRdp
sends only the pointer's shape, for the viewer to draw at its own
pointer. RDP has no flag for "paint it for me". What it has is the
list of static virtual channels a client asks for when it connects,
which a server reads and otherwise ignores for names it does not
know. With the option on, KRDC lists one named `krdpptr`; nothing is
sent on it, listing it is the request. The patched KRdp paints its own
pointer into the video for that client, and any other server serves
it as usual. Off, the client is upstream's exactly.

Until 2026-12-08 the option asked another way, by advertising no
pointer cache, which says the client cannot draw shapes. The patched
KRdp still answers that, but a KRdp without the patches refuses such
a client, and releases up to 6.8 crash on it, so the option was safe
only against a server known to be patched.

The patches are meant for upstream, KRdp and KRDC, so they stay
small: one preference on the client, one condition on the server, and
a channel name between them. Until then the kit builds the client, two
ways from one patch. On the Frame it is the `krdc` catalog item, a
package for `~/.local` from the kit's PKGBUILD
(`src/curiousj_framekit/data/pkgbuilds/krdc/`), like Emacs:

```bash
cjf install krdc
```

in place of the flatpak the item used to install. The host lacks
extra-cmake-modules and qtkeychain, so the PKGBUILD carries both, the
first for the build only. It carries FreeRDP as well, 3.33.1 where
SteamOS 0.5.8 has 3.23.0: the three libraries KRDC links, beside it
under `~/.local/lib/krdc-embed-cursor`, with the host's left alone.
That FreeRDP has a patch of the kit's too, `freerdp-h264-v4l2m2m.patch`,
which decodes the session's H.264 on the Frame's hardware decoder
(a V4L2 device, which stock FreeRDP has no path to) and falls back to
software when it can't. VNC is in the package as well, since
2026-11-12: the host has no libvncclient, so the PKGBUILD builds
LibVNCServer 0.9.15 and installs its client library in the same
directory; the kit's patches are all RDP's, and a `vnc://` host is
stock KRDC. ffmpeg's line `[h264_v4l2m2m @ ...] Using
device /dev/video-dec0` in `journalctl --user` says it is in use
(FreeRDP's own `Using V4L2` line is at a level KRDC doesn't show), a
`decoding in software` warning says why it is not, and
`FREERDP_H264_V4L2M2M=0` in KRDC's environment turns it off. The
launcher also sets `QTKEYCHAIN_BACKEND=kwallet6`, so that passwords
are saved and read in Gaming Mode and in a `cjf panel` as they are in
Desktop Mode: there qtkeychain would otherwise ask the Secret Service,
which nothing has started outside a Plasma session. A third
patch, `krdc-bgrx-buffer.patch`, has KRDC keep the picture in the byte
order RDP sends it in, which makes FreeRDP's copy of each update a
plain one; on ARM the copy with red and blue swapped was the larger
cost of a session, more than the decoding. A fourth,
`krdc-fullscreen-toolbar.patch`, shows KRDC's full-screen toolbar in a
`cjf panel`: it slides in at the top centre when full screen starts
and leaves a thin tab there to point at, which stock KRDC never drew
in a window that was already the size of the screen. A fifth,
`krdc-clipboard-thread.patch`, is KRDC 26.12's fix for a crash, taken
ahead of that release: a copy on the remote side could end KRDC with
a segmentation fault, most easily in a `cjf panel`, because the RDP
backend set the clipboard from its own thread. `cjf installed` shows pacman-home's version
and says outdated once the PKGBUILD's moves on (a new release, or a
`pkgrel` bump for a changed patch); `cjf update` rebuilds it then; `cjf uninstall krdc` is `pacman-home -R krdc`, and leaves the
flatpak, if any, as the menu's KRDC again. On the PC, where `cjf
install` is sent on to the Frame, the script does the same build from
the checkout, on any distribution with KDE Frameworks 6 and FreeRDP 3:

```bash
src/curiousj_framekit/data/krdc-embed-cursor/krdc-embed-cursor.sh install
```

It downloads krdc 26.08.2 (`--version` for another), checks the
signature against the KDE Gear release keys (fetching a missing one by
fingerprint), applies the patch, and builds into
`~/.local/lib/krdc-embed-cursor`, a prefix of its own, the layout the
package has too: KRDC's RDP
and VNC backends are Qt plugins that Qt finds only through
`QT_PLUGIN_PATH`, so `~/.local/bin/krdc` is a launcher that sets it and
runs the build's binary. The launcher shadows a distribution's `krdc`
on PATH, and `~/.local/share/applications/org.kde.krdc.desktop` shadows
the distribution's or the flatpak's menu entry, so KRDC from the menu
is this one. A flatpak KRDC's hosts and bookmarks are copied to
`~/.config/krdcrc` and `~/.local/share/krdc` when there are none yet,
by the package's launcher on its first run and by the script at
install; the passwords are in the wallet, which both use. The flatpak
itself stays until you remove it (`flatpak --user uninstall
org.kde.krdc`). The script's `status` says what is installed and what
the menu and PATH run; its `uninstall` puts the distribution's or the
flatpak's KRDC back and keeps the configuration; `--help` lists the
options. On the PC the build needs the
distribution's development packages for Qt 6, KF6, FreeRDP 3, libssh
and qtkeychain, plus extra-cmake-modules; when cmake can't find one,
the script prints the package list for Arch, Fedora or Debian/Ubuntu.

Then, in the PC's host entry (port 3390), Settings → Remote pointer →
Drawn into the picture by the remote computer (if the server supports
it), and View → Show Local Cursor off unless you want your own pointer
drawn over the PC's. The
server's journal (`journalctl --user -u krdpserver-embed-cursor.service`)
says "Client asked for the host's pointer in the video" for the
connection. Against the stock server on 3389 the option does nothing:
KRdp 6.8.4 serves the client as it does with the option off. Other
servers are untested.

After a KDE Gear update on the PC, `install` again builds the release
the script names; `--version` builds another, as long as the patch
still applies. On the Frame a new release is a `pkgver` bump and a new
sum in the PKGBUILD (`_freerdp` and its sum for a new FreeRDP), then
`cjf install krdc` again.
