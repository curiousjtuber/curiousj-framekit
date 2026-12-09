"""beat-saber-recent -- the songs Beat Saber played in its recent
launches, in order, from Unity's Player.log and Player-prev.log in the
game's Proton prefix and from the songs recorded by the launch hook
below.

    beat-saber-recent [-n N | --all]
    beat-saber-recent --record
    beat-saber-recent --install-hook

Beat Saber writes a timestamped line when a level starts. Unity keeps
only two logs, the running launch's and the one before, so two launches
that played nothing push every song out of reach; PlayerData.dat has the
play counts for every song but no dates. --record copies the songs in
the two logs into ~/.local/state/curiousj-framekit/beat-saber-songs.tsv,
and the plain run shows that file and the two logs together: the last
launches that played a song, at least 2 of them and as many more as it
takes to show 15 songs. --record keeps the history the same way, at
least 15 launches and 150 songs, and drops the launches before those.
The four numbers are in the kit's config file,
~/.config/curiousj-framekit/config.toml:

  [beat-saber-recent]
  show_sessions = 2
  show_songs = 15
  keep_sessions = 15
  keep_songs = 150

A 0 leaves that number out of the count; with both of a pair at 0,
every launch is shown, or the history is never trimmed. -n N shows the
last N launches whatever they hold, --all every one recorded. To
record every launch, set this in the game's Properties > Launch Options
in Steam, which runs the hook before and after the game, so a launch is
kept even when its own hook was missed:

  ~/.local/bin/beat-saber-recent --record; %command%; ~/.local/bin/beat-saber-recent --record

--install-hook sets that for you, with this command's full path (Steam's
own PATH has no ~/.local/bin), through the running Steam client: on the
Frame, Steam runs with its Chromium debug port open on 127.0.0.1:8080
for the VR shell, and the client's own API sets a game's launch options
and saves them. Launch options that are already set are left alone and
shown, since there is no telling what to keep.

A line means the song started, not that it was finished. Custom maps
are shown by their name, with (custom); Valve's and Beat Games' own by
their level id, which is the title without spaces.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import click

from .. import cmdline, config, where
from ..cmdline import Options, pass_options
from ..frame import steam

APPID = 620980
SONG_LINE = re.compile(r"^\[(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)\] (.*) \[BeatmapLevel:.*$")
CUSTOM = re.compile(r"^custom_level_[0-9a-f]+ \((.*)\)$")
OLD_HIST = Path.home() / ".local/state/steam-frame-utils/beat-saber-songs.tsv"
SECTION = "beat-saber-recent"
DEFAULTS = {"show_sessions": 2, "show_songs": 15, "keep_sessions": 15, "keep_songs": 150}


def data_dir(home: Path | None = None) -> Path:
    home = home or Path.home()
    return (home / ".local/share/Steam/steamapps/compatdata" / str(APPID)
            / "pfx/drive_c/users/steamuser/AppData/LocalLow/Hyperbolic Magnetism/Beat Saber")


def history_path() -> Path:
    return config.state_dir() / "beat-saber-songs.tsv"


def songs_in(log_text: str) -> list[str]:
    """One line per song start, tab-separated: the launch's key, which is
    its first song's time, so the same log gives the same lines whenever
    it is read; the song's time; the log's own words."""
    out = []
    launch = None
    for line in log_text.splitlines():
        m = SONG_LINE.match(line)
        if not m:
            continue
        at, name = m.group(1), m.group(2)
        if launch is None:
            launch = at
        out.append(f"{launch}\t{at}\t{name}")
    return out


def songs_from_logs(directory: Path) -> list[str]:
    out = []
    for name in ("Player-prev.log", "Player.log"):
        try:
            text = (directory / name).read_text(errors="replace")
        except OSError:
            continue
        out += songs_in(text)
    return out


def read_history(*paths: Path) -> list[str]:
    out = []
    for p in paths:
        try:
            out += [ln for ln in p.read_text().splitlines() if ln]
        except OSError:
            pass
    return out


def minimum(key: str) -> int:
    """One of the section's numbers from the config file, or its
    default."""
    value = config.get(SECTION, key, DEFAULTS[key])
    if type(value) is not int or value < 0:
        raise cmdline.Error(f"[{SECTION}] {key} in {cmdline.tilde(config.config_path())} "
                            f"is {value!r}; it takes a whole number, 0 or more")
    return value


def newest(lines: list[str], sessions: int, songs: int) -> list[str]:
    """The lines, sorted and each once, of the last launches: at least
    `sessions` of them and at least `songs` songs. Both 0 is every
    line."""
    lines = sorted(set(lines))
    if not sessions and not songs:
        return lines
    launches = 0
    prev = None
    for i in range(len(lines) - 1, -1, -1):
        key = lines[i].split("\t", 1)[0]
        if key != prev:
            # lines[i + 1:] is whole launches; one more only if short
            if launches >= sessions and len(lines) - 1 - i >= songs:
                return lines[i + 1:]
            launches += 1
            prev = key
    return lines


def display(lines: list[str], sessions: int, songs: int = 0) -> str:
    """The last launches, as newest() picks them, grouped as sessions."""
    out = []
    prev = None
    for line in newest(lines, sessions, songs):
        key, at, name = (line.split("\t", 2) + ["", ""])[:3]
        if key != prev:
            if prev is not None:
                out.append("")
            out.append(f"Session of {key[:10]}")
            prev = key
        m = CUSTOM.match(name)
        if m:
            name = f"{m.group(1)} (custom)"
        out.append(f"{at[:10]} {at[11:16]}  {name}")
    return "\n".join(out)


def own_path() -> str:
    """This command's absolute path, for the launch options."""
    argv0 = sys.argv[0] if sys.argv else ""
    if os.path.basename(argv0) == "beat-saber-recent" and "/" in argv0:
        return os.path.abspath(argv0)
    return shutil.which("beat-saber-recent") or str(Path.home() / ".local/bin/beat-saber-recent")


def hook_for(path: str) -> str:
    return f"{path} --record; %command%; {path} --record"


def install_hook(hook: str) -> int:
    def by_hand(why: str):
        raise cmdline.Error(f"{why}; set the game's Launch Options in Steam by hand to:\n  {hook}")
    try:
        result = steam.launch_options(APPID, hook)
    except cmdline.Error as e:
        by_hand(str(e))
    if "now" not in result:
        was = result["was"]
        if "beat-saber-recent" in was and "--record" in was:
            print(f"launch options already have the hook: {was}")
            return 0
        by_hand(f"launch options are set to '{was}', left as they are")
    if result["now"] != hook:
        by_hand(f"the client did not take the launch options (it has '{result['now']}')")
    print(f"launch options set to: {hook}")
    return 0


def record(directory: Path) -> None:
    hist = history_path()
    hist.parent.mkdir(parents=True, exist_ok=True)
    lines = newest(read_history(hist, OLD_HIST) + songs_from_logs(directory),
                   minimum("keep_sessions"), minimum("keep_songs"))
    fd, tmp = tempfile.mkstemp(prefix=hist.name + ".", dir=hist.parent)
    with os.fdopen(fd, "w") as f:
        f.write("".join(ln + "\n" for ln in lines))
    os.replace(tmp, hist)


@click.command(cls=cmdline.Command, help=__doc__)
@click.option("-n", "count", type=int, default=None,
              help="The last N launches, whatever they hold.")
@click.option("--all", "all_", is_flag=True, help="Every launch recorded.")
@click.option("--record", "do_record", is_flag=True,
              help="Record the two logs' songs into the history.")
@click.option("--install-hook", "do_install", is_flag=True,
              help="Set the launch options through Steam.")
@pass_options
def cli(opts: Options, count: int | None, all_: bool, do_record: bool, do_install: bool) -> int:
    where.require_host("beat-saber-recent")
    if count is not None and count < 1:
        raise click.UsageError("-n takes a number of launches")
    if do_install:
        return install_hook(hook_for(own_path()))
    directory = data_dir()
    if not directory.is_dir():
        raise cmdline.Error(f"no Beat Saber data at {directory}")
    if do_record:
        record(directory)
        return 0
    lines = read_history(history_path(), OLD_HIST) + songs_from_logs(directory)
    if not lines:
        print("no songs: none in the Unity logs, none recorded (see --help)")
        return 0
    if all_:
        print(display(lines, 0))
    elif count is not None:
        print(display(lines, count))
    else:
        print(display(lines, minimum("show_sessions"), minimum("show_songs")))
    return 0


def main(argv: list[str] | None = None) -> int:
    return cmdline.run_main(cli, argv, "beat-saber-recent")


if __name__ == "__main__":
    sys.exit(main())
