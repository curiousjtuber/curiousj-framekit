# The PC side

What a PC does for a Steam Frame, as far as this kit is concerned. The
kit's `cjf` runs on the PC too ([README](../README.md#on-a-pc)): every
command of the Frame's is sent there over ssh, and three are the PC's
own, `cjf ssh`, `cjf krdpd` and `cjf krdc`. The PC runs Plasma 6 on Wayland;
`cjf krdpd` builds on any distribution.

## `cjf krdpd`: krdpserver-framekit

krdpserver, KDE's RDP server, patched to tell a viewer where the PC's
pointer is, built from the krdp release that matches your Plasma and
installed under `~/.local` as a second server beside the
distribution's `krdp`, on its own port. KRdp sends a viewer the
pointer's shape, which the viewer draws at its own pointer, so moving
the mouse at the PC shows in the stream on the Frame only as focus
changes. This build sends the pointer's position as well (upstream's
draft plasma/krdp!184), and
[the kit's KRDC](../docs/krdc.md) paints the shape
there, so the headset sees where the PC's mouse is. A viewer is not
sent the movement its own mouse made, only what moved the pointer at
the PC or from another viewer: a viewer that moves its pointer where
the server says, as FreeRDP's SDL client does, was pulled back
otherwise. Until 2026-12-08 the build painted the
pointer into the video for a viewer that asked, with an `EmbedCursor`
key in `krdpserverrc` and `install --embed-all`; both are gone, and
the key, if it is still in the file, is read by nothing. It was
installed as `krdpserver-embed-cursor` then; `cjf krdpd install`
stops that server, takes over its port and removes its unit, binary,
library and build cache. For the Frame + Deskflow + Frametop + KRDC
scenario; any distribution with Plasma 6 on Wayland.

Two servers, not a switch: the distribution's
`app-org.kde.krdpserver.service` keeps port 3389 as it is, and the
user unit the script writes, `krdpserver-framekit.service`,
listens on 3390 for the viewer that wants to see the pointer. A
viewer picks by port, and the stock unit is never touched. Both read
`krdpserverrc`, so users, passwords and the certificate are shared,
and each puts its own RDP Server icon in the tray.

```bash
cjf krdpd install
```

(`cjf krdpd` runs the kit's script,
`src/curiousj_framekit/data/krdpd/krdpd.sh`,
with what follows it; under `cjf --check` only `status` and a bare
`firewall` run.) It
downloads the krdp release `krdpserver --version` reports, checks its
signature against the Plasma release keys (fetching a missing one by
fingerprint), applies the four patches
(`krdp-pointer-cache-check.patch`, the fix for a crash on a viewer
without a pointer cache, `krdp-cursor-position.patch`, the position
updates, `krdp-cursor-position-own-moves.patch`, which keeps a
viewer's own mouse movement from being sent back to it, and
`krdp-repeated-move.patch`, which stops a Mac viewer from pulling the
PC's pointer back to its own), builds, installs
the binary and its
private `libKRdp` under `~/.local`, writes the unit, and runs `start`.
`--port N` picks another port, `--help` lists the rest. When a new
Plasma's krdp rejects a patch or doesn't build, `install` falls back
to the release pinned in the script (6.8.3, by its sha256), built
against the new libraries, and `status` says so until the patches are
refreshed. `install` also keeps a record of the patches it built with,
each by its sha256, in `~/.local/lib/krdpserver-framekit/patches`.
After a kit update, `cjf krdpd status` names the patches the server
has, and the new, changed or dropped ones when the kit's are no longer
those; `cjf krdpd install` then rebuilds without `--force`, as it does
after a Plasma update. The build needs
the distribution's development packages for Qt 6, KF6, FreeRDP 3,
kpipewire, libei, xkbcommon, PAM and qtkeychain, plus
extra-cmake-modules and plasma-wayland-protocols; when cmake can't
find one, the script prints the package list for Arch, Fedora or
Debian/Ubuntu. KRDC on the Frame then connects to the PC's port 3390,
with Local Cursor off in its toolbar unless you want the Frame's own
pointer in place of the PC's.

`start` enables the unit, now and at login; `stop` disables it; `status`
shows the unit, the port, the firewall, and whether the installed build
still matches the Plasma running and the kit's patches. The firewall
is handled apart from the unit: a PC that lets 3389 in usually has a
rule for it and none
for 3390, and the server logs nothing for a packet it never gets.
`start` checks and opens the port when it is closed, in ufw or
firewalld, the one step that needs root (sudo, so run it in a
terminal; when sudo can't ask, the script prints the command for you).
`stop` leaves the rule, so stopping and starting again asks for no
password; `firewall close` removes it, `firewall open` adds it, and
`firewall` alone says which it is. Another firewall is yours to open.

The unit passes `--plasma`: without it, KRdp goes through the desktop
portal, whose permission prompt shows on the PC's screen while KRDC on
the Frame sees a blank blue screen. The stock server needs the same,
through a drop-in of its own:

```bash
d=~/.config/systemd/user/app-org.kde.krdpserver.service.d
```

```bash
mkdir -p "$d" && printf '[Service]\nExecStart=\nExecStart=/usr/bin/krdpserver --plasma\n' > "$d/plasma.conf"
```

```bash
systemctl --user daemon-reload && systemctl --user restart app-org.kde.krdpserver.service
```

**The desktop on the Frame, in one command.** At the PC:

```bash
cjf krdc
```

starts KRDC on the Frame in a [`cjf panel`](../docs/panel.md) of this
PC's size, connected to this server. Nothing about the PC is typed:
the size is every enabled screen side by side as KWin arranges them,
read from `kscreen-doctor -j`, plus 80 rows for KRDC's toolbar, so the
picture is shown pixel for pixel and never scaled (`--pad-height
ROWS` for another number, `--pad-width COLS` for columns as well,
`--size` for another desktop size, as `WxH` or one of
[`cjf panel`'s names](../docs/panel.md#sizes-by-name), which the
padding is added to as well); the
address is `rdp://USER@NAME.local:PORT`, with your login name here
(`--user`), the PC's host name (`--host` for another name or an
address, when the Frame can't resolve `NAME.local`) and the port in
the unit. So for three screens making 6400x1440 it runs, on the
Frame, `cjf panel start --size 6400x1440 --pad-height 80 --fullscreen
--name krdc-NAME -- krdc rdp://USER@NAME.local:3390`, which any PC on the
Frame's network with the kit can do for itself. `cjf --check krdc`
says what it would start. `cjf panel stop` ends it. KRDC keeps
its settings per address, so a PC's first connection asks for them
once: Resolution "Match screen", Scale off.

**After a Plasma update.** The private `libKRdp` is built against that
release's kpipewire, so run `install` again: it sees the installed
version differ from Plasma's and rebuilds, then restarts the unit
(`status` says when). If the patch no longer applies, upstream moved
the code and the patch needs refreshing. `uninstall` stops the server,
closes the port and removes everything `install` put in place. The
script's header has the layout decisions (a private library directory
with a RUNPATH, so the patched library loads rather than the
distribution's `libKRdp.so.6`). An earlier form of this was an Arch
package, `krdpserver-embed-cursor` beside `krdp`, pinned to krdp's
version; if it is still installed, `install` disables its unit, which
would hold the same port, and `sudo pacman -R krdpserver-embed-cursor`
removes it.

## `cjf ssh`: a shell on the Frame, its windows on the PC

```bash
cjf ssh
```

opens a shell on the Frame under waypipe, so an app started from it
shows its window on the PC's Wayland desktop, X11 apps included when
the Frame has xwayland-satellite. It is this line, put together from
what both ends have, asked with one short ssh at each run:

```bash
waypipe --xwls --remote-bin 'env PATH="$HOME/.local/bin:$PATH" "$HOME/.local/bin/waypipe"' ssh -t steamos@frame.local
```

- **It needs** waypipe on the PC, and on the Frame `cjf install
  waypipe` and, for X11 apps, `cjf install xwayland-satellite` (both
  run from the PC). Without waypipe at either end it is a plain ssh,
  with a note of what is missing; `--plain` asks for that.
- **The shell** is the Frame's login shell, bash. Another goes in the
  PC's `~/.config/curiousj-framekit/config.toml`:

  ```toml
  [frame]
  shell = "/home/linuxbrew/.linuxbrew/bin/zsh"
  ```

- **One command** instead of a shell: `cjf ssh shell COMMAND`.
- **`cjf ssh setup`** is the first run: an ssh key when `~/.ssh` has
  none, `ssh-copy-id` to the Frame (which needs a password, `passwd`,
  and sshd, `sudo systemctl enable --now sshd`), and the kit's
  installer on a Frame without the kit, each asked first.
- **`cjf ssh status`** says which Frame, whether the key gets in, and
  whether the kit, waypipe and xwayland-satellite are there.

## Other commands the Frame's docs assume on the PC

- **BSManager in a window on the PC**, through waypipe (the Frame needs
  `cjf install waypipe`, `cjf install fuse2` and BSManager, by
  [its own installer](../docs/simple-installs.md#bsmanager)):

  ```bash
  cjf ssh shell bsmanager
  ```

- **The Frame's desktop on the PC**: `cjf rdp start`, at the PC or on
  the Frame, then KRDC to `frame.local:3391`; see
  [docs/apps.md](../docs/apps.md).
- **The PC's mouse and keyboard on the Frame's desktop** (Desktop
  Mode, or Frametop's): Deskflow's
  server on the PC (it needs the InputCapture portal, which Plasma 6.7
  offers), and on the Frame `flatpak --user install flathub
  org.deskflow.deskflow`
  ([simple-installs.md](../docs/simple-installs.md#flatpak-apps)).
