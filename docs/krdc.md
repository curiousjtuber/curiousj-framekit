# KRDC with the remote pointer painted in place

KRDC, KDE's RDP and VNC client, built by the kit so that a headset
watching a PC's desktop sees where the PC's mouse is. KRdp sends a
viewer only the pointer's shape, for the viewer to draw at its own
pointer, so a mouse moved at the PC shows in the picture as focus
changes and nothing else. Here the server sends the pointer's
position too, and KRDC paints the shape there. It is the viewer side
of [the PC's `cjf krdpd`](../pc/README.md), and both halves are
upstream drafts by Kai Uwe Broulik: plasma/krdp!184 for the server,
with one change of the kit's on top, and network/krdc!228 for KRDC,
with five (`krdc-remote-cursor-position.patch` says which). Nothing is
asked of the server, and one that sends no position, a Windows host
or a stock KRdp, is shown as stock KRDC shows it: the remote shape on
the local pointer.

Until 2026-12-08 the kit did this another way: a per-host option,
"Remote pointer", asked the PC's patched KRdp to paint its pointer
into the video. Tried side by side on the Frame, the two cost the
same on both ends, and the painted pointer needs no request, no
private channel and two fewer patches, and is where KRdp's maintainer
pointed when the embedding was proposed (plasma/krdp!303). So the
option is gone; a host entry that still has `embeddedCursor` in
`krdcrc` is read as any other. The names went with it on the same
day: the package's directory was `~/.local/lib/krdc-embed-cursor`,
the PC's server `krdpserver-embed-cursor`, and this page
`krdc-embed-cursor.md`.

On the Frame KRDC is the `krdc` catalog item, a package for `~/.local`
from the kit's PKGBUILD
(`src/curiousj_framekit/data/pkgbuilds/krdc/`), like Emacs:

```bash
cjf install krdc
```

in place of the flatpak the item used to install. The host lacks
extra-cmake-modules and qtkeychain, so the PKGBUILD carries both, the
first for the build only. It carries FreeRDP as well, 3.34.2 where
SteamOS 0.5.8 has 3.23.0: the three libraries KRDC links, beside it
under `~/.local/lib/krdc-framekit`, with the host's left alone.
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
which nothing has started outside a Plasma session. Another
patch, `krdc-bgrx-buffer.patch`, has KRDC keep the picture in the byte
order RDP sends it in, which makes FreeRDP's copy of each update a
plain one; on ARM the copy with red and blue swapped was the larger
cost of a session, more than the decoding. A third,
`krdc-fullscreen-toolbar.patch`, shows KRDC's full-screen toolbar in a
`cjf panel`: it slides in at the top centre when full screen starts
and leaves a thin tab there to point at, which stock KRDC never drew
in a window that was already the size of the screen. A fourth,
`krdc-clipboard-thread.patch`, is KRDC 26.12's fix for a crash, taken
ahead of that release: a copy on the remote side could end KRDC with
a segmentation fault, most easily in a `cjf panel`, because the RDP
backend set the clipboard from its own thread. `cjf installed` shows pacman-home's version
and says outdated once the PKGBUILD's moves on (a new release, or a
`pkgrel` bump for a changed patch); `cjf update` rebuilds it then; `cjf uninstall krdc` is `pacman-home -R krdc`, and leaves the
flatpak, if any, as the menu's KRDC again.

Under `~/.local/lib/krdc-framekit` the package has a prefix of
its own: KRDC's RDP and VNC backends are Qt plugins that Qt finds
only through `QT_PLUGIN_PATH`, so `~/.local/bin/krdc` is a launcher
that sets it and runs the build's binary, and
`~/.local/share/applications/org.kde.krdc.desktop` shadows the
flatpak's menu entry, so KRDC from the menu is this one. A flatpak
KRDC's hosts and bookmarks are copied to `~/.config/krdcrc` and
`~/.local/share/krdc` by the launcher on its first run, when there
are none yet; the passwords are in the wallet, which both use. The
flatpak itself stays until you remove it (`flatpak --user uninstall
org.kde.krdc`). The kit no longer builds this KRDC on a PC: the
script that did went with the option it was for.

To see the PC's pointer, connect to the PC's port 3390, the server
`cjf krdpd` builds, and leave Local Cursor off in KRDC's toolbar: on,
KRDC shows the Frame's own pointer and paints nothing.

The pointer is painted when it moves at the PC. While you move it
from the Frame, with a mouse or a controller's pointer on the
window, the Frame's own pointer has the PC's shape and nothing is
painted, so it doesn't trail behind your hand; the server on its side
doesn't send a viewer the movement that viewer made. The painted
pointer is back with the PC's next move. Against the
stock server on 3389, which sends no position, the pointer is the
remote shape at the Frame's pointer, as in stock KRDC.

One cost to know of: with Scale on, KRDC scales the whole picture
again for every frame, in stock KRDC as here. A 6400x1440 desktop
shrunk by a few rows to fit under the toolbar took about 145% of a
core that way on the Frame. A panel some 80 rows taller than the
desktop, with Scale off, avoids it.

A new KDE Gear release is a `pkgver` bump and a new sum in the
PKGBUILD (`_freerdp` and its sum for a new FreeRDP), then `cjf install
krdc` again.
