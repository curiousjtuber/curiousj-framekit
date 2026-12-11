# A SteamVR panel of any size: `cjf panel` and the gamescope-panel package

`cjf panel start --size 3840x1080 -- COMMAND` runs an app in a SteamVR
panel of its own, with a screen of exactly that size. Written for KRDC
showing a PC's two 1920x1080 monitors side by side, pixel for pixel; it
runs any app. It needs `cjf install gamescope-panel` first (about ten
minutes on the Frame) and SteamVR up, which Game Mode is.

## Why Game Mode's own gamescope can't

Game Mode is one gamescope (`/usr/lib/steamos/gamescope-session`) on
its OpenVR backend, drawing every app into one 1920x1080 overlay:
`--output-width 1920 --output-height 1080`, in the read-only image,
with no override. An app's own screen size is a separate matter: the
default is 1280x720 (`--nested-width`), Steam's per-game Game
Resolution changes it, and `--virtual-connector-strategy PerAppId`
gives each app ID its own, so a non-Steam shortcut can have a
3840x1080 screen. But whatever its size, the result is scaled to fit
the 1080p overlay: 3840x1080 arrives as 1920x540 with black bars.

Frametop sidesteps this with its own compositor, ft-screens, which
gives each Plasma screen any size as its own overlay. A panel does the
same with much less: a second gamescope on the OpenVR backend, one app
inside, at the size asked for. Frametop's first version did exactly
that (its gamescope backend, still in its session script) and found
the one thing in the way.

## The one thing in the way, and the fix

Checked on 2026-11-07 (SteamOS 0.5.8, gamescope 3.16.30), with a second
gamescope started through the user manager beside Game Mode:

| `gamescope --backend openvr -W ... -H ...` | result |
|---|---|
| 1920x1080 | starts and runs |
| 2560x1440 | aborts at start |
| 3840x1080 | aborts at start |

The abort is an assertion in gamescope's Vulkan code: `uploadBufferData`
in `src/rendervulkan.hpp`, whose scratch buffer is `1920 * 1080 * 4`
bytes, a constant. When the OpenVR backend starts it makes a flat
black texture the size of its output as the backing behind the app
(`m_pBlackTexture` in `src/Backends/OpenVRBackend.cpp`), and
`vulkan_create_flat_texture` fills it through that buffer, so any output
over 1080p's worth of pixels overflows it. Nothing else in gamescope
sizes an upload by the output; frames reach SteamVR as Vulkan
textures, with no size limit.

The fix makes `vulkan_create_flat_texture` clear the texture on the
GPU (`vkCmdClearColorImage`, which gamescope already loads for its
ReShade path) instead of filling it from the buffer. The kit carried
it as a patch to 3.16.30; upstream took it as `2fbaae9b`, and
gamescope has it since 3.17.0. SteamOS still ships 3.16.30 (0.5.11),
so the package builds a newer release, 3.17.1, as it is.

## The package

`cjf install gamescope-panel` builds gamescope 3.17.1 from the kit's
PKGBUILD (`src/curiousj_framekit/data/pkgbuilds/gamescope-panel/`),
newer than the host's package: the tag's commit from GitHub, the
seven submodules it records
(wlroots, libliftoff, vkroots, openvr, libdisplay-info, reshade,
SPIRV-Headers) as git sources pinned to those commits, glm and stb
fetched by meson at the revisions gamescope's wrap files pin. Every
other library is the host's, which has them all with headers; so are
meson, ninja, glslang and cmake. libdisplay-info is the submodule's,
linked in, since 3.17.1 asks for 0.4.0 and the host has 0.3.0. The
Vulkan layer isn't built (the host's serves this gamescope too), nor
the tests and the benchmark.

It installs under `~/.local/lib/gamescope-panel` as a `pacman-home`
package, with `~/.local/bin/gamescope-panel` to run the binary from a
shell. `gamescope` on PATH stays the host's. `cjf installed` reports it
and `cjf update` rebuilds it after a SteamOS update that breaks a
library it links, as with the other home packages
([home-packages.md](home-packages.md)).

## How a panel runs

`cjf panel start` runs the kit's gamescope with `--backend openvr`, the
output and nested sizes both set to `--size`, an overlay key and name
from `--name` (default the command's name), the physical width from
`--width` (default a panel 1.5 m tall, so 2.67 m for 16:9, which is the
session's own, and 5.33 m for 3840x1080), SteamVR's control bar with
its keyboard and close buttons, and the host's cursor image. The app is
the child, as in Game Mode.

It starts as a transient user service, `cjf-panel-NAME`, through
`systemd-run --user`, for two reasons: the user manager's environment
has what the OpenVR runtime needs to find SteamVR (a shell over SSH
does not, and the session gamescope's environment isn't readable), and
the panel then outlives the terminal that started it. `status` lists
the panels, `log` reads a panel's journal. The command is resolved on
the calling shell's PATH, since the service's is the system's;
`~/.local/bin/krdc` is found that way. From a Konsole inside Desktop
Mode or Frametop, `XDG_RUNTIME_DIR` is the nested desktop's own
directory, where systemd-run would look for the user manager's socket
in vain ("Failed to connect to user scope bus"); the panel commands
run systemd-run, systemctl and journalctl with the real one, so they
work from either desktop as from Game Mode or SSH.

Ending a panel took a workaround. gamescope on the OpenVR backend
keeps running after its child exits (it logs "Primary child shut
down!" and stays, with the host's binary as with the kit's) and
ignores SIGTERM and SIGINT, before and after. So the app runs under a
shell that stops the unit when the app exits, and the unit has a stop
timeout of three seconds: a stop, from that shell or from `cjf panel
stop`, sends SIGTERM, which ends the app, and SIGKILL three seconds
later, which is what ends gamescope. Nothing in a compositor overlay
needs a graceful exit.

A panel also ends with the VR session. Its unit is bound to
`gamescope-session.target` (`BindsTo=`), which stops when Steam or
SteamVR is restarted. Before 2026-12-11 a panel outlived that: it
belonged to a vrserver that was gone, showed nowhere, and still held
its name and, for `cjf panel desktop`, Desktop Mode's socket, so the
next start was refused until `cjf panel stop`. Start the panel again
after such a restart.

The app sees X11 through gamescope's Xwayland. Qt apps get
`QT_QPA_PLATFORM=xcb`, the path gamescope is built around; `--wayland`
offers xdg-shell instead (`--expose-wayland`) and leaves Qt alone.
`XCURSOR_SIZE=32` replaces the session's 256, which would cover a good
part of the panel; `--env` adds or overrides variables.

## Sizes by name

`--size`, and `[panel] size` in the config file, take a name in place
of `WxH`, in either case: `cjf panel start --size qhd -- COMMAND`.

| Name | Size |
| --- | --- |
| `hd`, `720p` | 1280x720 |
| `fhd`, `1080p` | 1920x1080 |
| `qhd`, `1440p` | 2560x1440 |
| `uhd`, `4k`, `2160p` | 3840x2160 |
| `5k` | 5120x2880 |
| `uwfhd` | 2560x1080 |
| `uwqhd` | 3440x1440 |
| `dfhd` | 3840x1080, two `fhd` side by side |
| `dqhd` | 5120x1440, two `qhd` side by side |

There is no `2k`: it is said of 2560x1440 and of 2048x1080 both.

`--pad-height ROWS` on `cjf panel start` makes the panel that many
rows taller than `--size`: `--size dfhd --pad-height 80` is a
3840x1160 panel. It is for an app that shows a picture of `--size`
under a bar of its own, as KRDC does under its toolbar
([krdc.md](krdc.md)). `--pad-width COLS` makes it wider the same way.

## SteamOS's Desktop Mode in a panel

```sh
cjf panel desktop --size 3840x1080
```

Steam's Desktop entry runs `/usr/bin/steamos-nested-desktop`: a
runtime directory of its own (`nested_plasma`), a `kwin_wayland_wrapper`
of its own that gives KWin a windowed size of 1280x800, and
`startplasma-wayland` under a D-Bus session. Nothing in it needs Steam,
so `cjf panel desktop` copies it to `~/.cache/curiousj-framekit/panel/`
with KWin's size replaced by the panel's and runs the copy in a panel
named `desktop`, every window the panel's size. The copy is refused when the
script no longer has the one line the kit expects. It is the same
desktop, with the same settings and runtime directory, so the command
refuses while Steam's Desktop is up, and Steam's must not be started
while the panel's runs: the script empties that directory as it
starts. Log out from Plasma's menu to end it, which ends the panel,
or `cjf panel stop desktop`, which ends Plasma abruptly. For larger
text on a big panel, set the scale in Plasma's display settings; KWin's
own `--scale` on that line was tried and does nothing, since KScreen
applies the saved screen configuration, scale 1, over it.

One thing differs from `start`: the environment carries
`QT_QPA_PLATFORM=wayland`, not `xcb`. The script passes the
environment on to Plasma, and a plasmashell on xcb under the nested
KWin draws the desktop and its icons but makes no panel windows at
all (KWin's window list showed the one desktop window), which is how
this was found. Checked at 3840x1080 on 2026-11-07: KWin lists the
desktop and both docks, and a screenshot through `gamescopectl` of
the panel's gamescope shows them.

## Limits

- One size for every window in a panel: a second app wants a second
  panel. `--fullscreen` makes every window that size, dialogs included,
  so it is for apps that open none.
- SteamVR's dashboard owns the panel's placement: grab its bar to move
  it. No curving, pinning or saved layout as in Frametop.
- A wide panel is a wide object: 3840x1080 at 1.5 m tall is 5.33 m
  wide. Frametop's notes put a 5120x1440 remote display at about 51
  pixels per degree when it spans 100 degrees, which read as too small;
  sit a wide panel close, or give `--width` less and accept the pixels
  go unseen.

## KRDC at a PC's two monitors

```sh
cjf panel start --size 3840x1080 --fullscreen -- krdc --fullscreen rdp://HOST
```

With Resolution set to "Match screen" in KRDC's settings for that host,
it asks the server for 3840x1080, which KRdp on the PC serves as its
two monitors side by side ([apps.md](apps.md#apps)); each remote pixel
is one panel pixel. KRDC's `--fullscreen` wants exactly one URL.

At a PC that runs the kit's server, `cjf krdc` writes this line
itself, with the PC's size, `--pad-height 80`, name and port, and runs it
here
([the PC side](../pc/README.md)).
