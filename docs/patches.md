# The kit's patches and their upstreams

Every patch the kit applies to someone else's source, what applies it,
and where it stands with the project it changes. Each patch file opens
with its own account of the bug or the feature and how it was measured;
this page is the index and the state, as of 2026-11-14. A line here
that disagrees with upstream is out of date: check upstream, then fix
the line.

The patches are of four kinds, and the kind says what happens to one
at the next version bump:

- **ours, not upstream**: written here, upstream lacks it. It stays
  until upstream takes it, and is worth sending.
- **ours, upstream since**: written here, and upstream has the change
  now, merged from here or made there on its own. It goes when the
  version built has it.
- **backport**: upstream's own commit, carried because the version
  built here is older than the fix. It goes when the version built
  has it.
- **upstream's draft**: someone else's open merge request, carried
  before it is merged, as it is or with fixes of ours. It goes when
  the version built has it; fixes of ours are worth offering there.

## Being sent upstream

In the order they depend on each other. Two have been through
already. KPipeWire's cursor bitmap size, sent as
[!285](https://invent.kde.org/plasma/kpipewire/-/merge_requests/285)
and merged 2026-10-13 as `d5dbf359`: in 6.8.1, 6.7.6 and 6.6.7, the
last being what the `krdpserver` package builds, so nothing carries
the patch any more. And KRdp's pointer cache check, sent as
[!292](https://invent.kde.org/plasma/krdp/-/merge_requests/292) and
merged 2026-12-08 as `5f4ac9f`, unchanged: on master, which becomes
6.9, and not picked to `Plasma/6.8`, so no release has it yet and
the PC's script still applies the patch.

| Patch | To | State |
|---|---|---|
| `krdc-remote-cursor-position.patch` | KRDC, `network/krdc` | sent as [!311](https://invent.kde.org/network/krdc/-/merge_requests/311) on 2026-12-09, open. It is [!228](https://invent.kde.org/network/krdc/-/merge_requests/228), Kai Uwe Broulik's draft of 2026-06, with five changes of ours: four that answer its open review and its TODOs, and the local pointer leading while it is used on the viewer (the patch's header lists them). !311 carries his commit and four of the five as commits on top; the fifth, keeping a scaling host's scaled picture, master has no use for, since it scales only what it repaints. In !311 only, as a fifth commit of ours: the pointer in the extra windows of an all-screens full screen, which 26.08.3 doesn't have. Until 2026-12-13 both ignored any position within 400 ms of a pointer event on the viewer, in case a server sent that movement back; no server known does, and the wait only hid the PC's mouse, so it is gone from the kit's patch and from !311. On this branch only, the kit's patch has a check in its place: a position that is the viewer's own movement coming back is known by its place (the session keeps where its last pointer events sent the pointer); `dev` and !311 have none. Its server half is [!307](https://invent.kde.org/plasma/krdp/-/merge_requests/307) |
| `freerdp-h264-v4l2m2m.patch` | FreeRDP, on GitHub | [#14183](https://github.com/FreeRDP/FreeRDP/pull/14183), opened 2026-11-14 from branch `h264-v4l2m2m` of the fork `curiousjtuber/FreeRDP`; independent of the others. Reworked 2026-11-15 at the maintainer's request, and its fallback hardened 2026-11-17 after a review of our own; the branch is at `a4886d674`, on master `4f4bd4c75`, awaiting review. That version is not the kit's, which is for 3.34.2 and decodes on a path of its own: upstream's tries the decoder where the codec is chosen, at the context's size, converts the frame with the swscale code already there, and is compiled under `WITH_FFMPEG_HWACCEL` with `useHwDecoder` as its switch. Under that option FreeRDP asks for hardware decoding only from a client that turns `FreeRDP_SoftwareGdi` off, which KRDC does not, so the kit taking upstream's version means a change to KRDC as well |

## Every patch

Paths are under `src/curiousj_framekit/data/`. The `krdp` Flatpak and
its two patches left the kit on 2026-11-14, and the embedded pointer
and its three (`krdp-embed-cursor.patch`,
`krdp-embed-cursor-channel.patch`, `krdc-embed-cursor.patch`) on
2026-12-08, for the pointer KRDC paints from the server's position
updates. Their upstream side stays as it was left: plasma/krdp
[!303](https://invent.kde.org/plasma/krdp/-/merge_requests/303) is
open, and the channel versions sit unsent on the forks (branches
`embed-cursor-channel` of `curiousj/krdp`, `embed-cursor` and
`embed-cursor-zero-cache` of `curiousj/krdc`).

### KRdp (the RDP server)

| Patch | Applied by | Kind | Upstream |
|---|---|---|---|
| `krdpd/krdp-pointer-cache-check.patch` | the PC's `cjf krdpd install` (`krdpd.sh`), on the host's Plasma release | ours, upstream since | sent as [!292](https://invent.kde.org/plasma/krdp/-/merge_requests/292), merged 2026-12-08 as `5f4ac9f`: on master for 6.9, in no release yet, and not in `Plasma/6.8` (6.8.4 lacks it). It goes when the host's Plasma has it |
| `krdpd/krdp-repeated-move.patch` | the same script, after the check | ours, upstream since | sent as [!306](https://invent.kde.org/plasma/krdp/-/merge_requests/306), merged 2026-12-09 as `a3adfda`: on master for 6.9, in no release yet, and not in `Plasma/6.8`. A move to where the viewer's pointer already is, which Microsoft's client for macOS sends while the PC's mouse moves, is dropped: passed on, it pulled the PC's pointer back to the Mac's. Stock krdp has the fault, seen with the Mac on the distribution's 6.8.4. It goes when the host's Plasma has it |
| `krdpd/krdp-cursor-position.patch` | the same script, after the two fixes | upstream's draft, unchanged | [!184](https://invent.kde.org/plasma/krdp/-/merge_requests/184) (Kai Uwe Broulik, a draft since 2026-06), carried on since 2026-12-09 by our [!307](https://invent.kde.org/plasma/krdp/-/merge_requests/307), open, with his commit as it was: the maintainer asked for a new merge request on !303, and he agreed. It goes when the host's Plasma has it |
| `krdpd/krdp-cursor-position-own-moves.patch` | the same script, last, on the position patch and the repeated-move fix | ours, not upstream | sent in [!307](https://invent.kde.org/plasma/krdp/-/merge_requests/307) on 2026-12-09, open, as the commit on top of the draft's. A viewer is not sent the position its own mouse made: sent, it pulls back a viewer that moves its pointer where the update says (measured with mstsc and with FreeRDP's SDL client). The server knows such a position by the place: it keeps the positions a viewer moved the pointer to until the stream has shown them. Until 2026-12-13 the commit, and this patch, held positions back for half a second after the viewer's pointer events instead; the maintainer objected to a timer, and it left a resting mstsc with about two positions a second. It goes when the host's Plasma has it |
| `pkgbuilds/krdpserver/krdp-ext-security.patch` | `krdpserver` package, krdp 6.6.7 | backport | one line of `f868133` (Plasma/6.8 as `31824f9`); in 6.8 |
| `pkgbuilds/krdpserver/krdp-plasma-stream.patch` | `krdpserver` package | backport, rebased | `429f584c`, not in the 6.6 releases, with the server side upstream changed separately |
| `pkgbuilds/krdpserver/krdp-fake-input-authenticate.patch` | `krdpserver` package | ours, not upstream | not sent: 6.8 sends input through KWin's EIS interface instead. The 6.6 Plasma session never authenticates its fake input device, and KWin drops such a device's events |
| `pkgbuilds/krdpserver/krdp-fake-input-fixed-position.patch` | `krdpserver` package, after the one above | ours, not upstream | not sent, for the same reason. The 6.6 Plasma session passes the pointer's position as doubles where the protocol takes fixed point, so KWin reads 1/256 of it and the pointer stays in the top left corner |

### KRDC (the RDP and VNC client)

All in `pkgbuilds/krdc/`, applied by the `krdc` package to KRDC
26.08.3. The three that upstream has are all in `v26.11.80`, the 26.12
pre-release, so the bump to 26.12 drops them together.

| Patch | Kind | Upstream |
|---|---|---|
| `krdc-bgrx-buffer.patch` | ours, upstream since | `69d12dc5` (2026-08-21), in 26.12 |
| `krdc-fullscreen-toolbar.patch` | ours, upstream since | `1c398732` (2026-09-23), in 26.12 |
| `krdc-clipboard-thread.patch` | backport, the thread check alone | part of `b9b97695` (2026-09-15), in 26.12 |
| `krdc-remote-cursor-position.patch` | upstream's draft, with five changes of ours | [!228](https://invent.kde.org/network/krdc/-/merge_requests/228), carried on by our [!311](https://invent.kde.org/network/krdc/-/merge_requests/311), open; see above |

### FreeRDP

| Patch | Applied by | Kind | Upstream |
|---|---|---|---|
| `pkgbuilds/krdc/freerdp-h264-v4l2m2m.patch` | `krdc` package, to its own FreeRDP 3.34.2 | ours, not upstream | being sent, see above |

### gamescope

None now. `flat-texture-clear.patch`, ours, went upstream as
`2fbaae9b` (2026-10-23) and is in 3.17.0; the `gamescope-panel`
package builds a release with it since 2026-11-26, 3.17.1 now.
3.16.31 lacks it.

### libfuse 2

| Patch | Applied by | Kind | Upstream |
|---|---|---|---|
| `pkgbuilds/fuse2/clean-includes.patch` | `fuse2` package, 2.9.9 | backport | Arch's patch; libfuse 2 has no further releases |
| `pkgbuilds/fuse2/conditionally-define-closefrom.patch` | `fuse2` package | backport | Arch's patch, from Gentoo |

These two stay for as long as the package does.

### WayVR

| Patch | Applied by | Kind | Upstream |
|---|---|---|---|
| `pkgbuilds/wayvr/wvr-screen-res.patch` | `wayvr` package, 26.12.0 | ours, not upstream | not sent. Upstream asks that bug reports not be written with AI, so sending it is the user's to do |
| `pkgbuilds/wayvr/wayvr-bundled-beside-exe.patch` | `wayvr` package | ours, not upstream | not sent, as above |
| `pkgbuilds/wayvr/wayvr-anchor-before-spawn.patch` | `wayvr` package | ours, not upstream | not sent, as above; a bug fix, so the first worth reporting |

The package pins the commit of the 26.12.0 tag since 2026-12-08, and
a commit of `main` before it; the patches are small and are refreshed
at each bump. A third change the kit once
carried in a hand build, for a panic opening Settings on OpenVR,
upstream fixed itself (`3e7b27f`, `75f8d4e`, 2026-11-19 and -20).

## When a version is bumped

For each patch of the package: look it up here, and if the new version
has the change, remove the file, its `source` and b2sum lines, its
`patch` line in `prepare()`, its assertion in `tests/test_kinds.py`,
and its row here. A patch that is still needed and no longer applies
is refreshed against the new source and keeps its row.

A patch left in by mistake shows itself: `patch --forward` exits
non-zero on a change that is already there, as it does on one that no
longer applies, so the build stops in `prepare()`.

## Sending one to KDE

KRdp, KPipeWire and KRDC are on invent.kde.org, where a change goes in
as a merge request from a fork.

- The work is done in a clone of upstream outside this repository
  (`~/src/krdp` for KRdp), with the fork as a second remote. The kit's
  patch file is then that commit, exported, so the two are one change.
- KDE's server refuses a commit whose author is not a full name
  ("Non-full name"). The name is set with `git config user.name` in
  that clone alone; the kit's own commits are not affected.
- The commit message is written to stand as the merge request's
  description: the cause, the fix, and how it was reproduced.
- A fix goes on its own, ahead of a feature that builds on it, which
  is why KRdp's patch is two files.
- A stable branch gets a fix by a maintainer's cherry-pick; asking for
  it in the merge request is enough.

A KRdp build is tried without touching the PC's own servers on 3389
and 3390: run from its build directory on `127.0.0.1` and another
port, with `--plasma` and a throwaway `-u`/`-p`, against FreeRDP's
sample client (`client/Sample` in its source), which has no window.
For a client without a pointer cache, both pointer cache sizes are set
to zero in the sample's `PreConnect`. Stock KRdp's crash on such a
client needs a frame that carries a cursor image, so one quiet run
proves nothing.
