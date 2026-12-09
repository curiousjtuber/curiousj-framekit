import tempfile
import unittest
from unittest import mock
from pathlib import Path

from curiousj_framekit.beatsaber import recent

LOG = """\
Mono path[0] = 'Z:/x'
[2026-10-28T18:13:43] custom_level_32dff (Queencard - eurnkung) [BeatmapLevel: -1/BeatmapLevelData: 1]
some other line
[2026-10-28T18:16:57] Overkill [BeatmapLevel: 0/BeatmapLevelData: 1]
"""
PREV = "[2026-10-27T20:00:00] Ghost [BeatmapLevel: 0/x]\n"


class Songs(unittest.TestCase):
    def test_lines_keyed_by_the_launch(self):
        self.assertEqual(recent.songs_in(LOG), [
            "2026-10-28T18:13:43\t2026-10-28T18:13:43\tcustom_level_32dff (Queencard - eurnkung)",
            "2026-10-28T18:13:43\t2026-10-28T18:16:57\tOverkill",
        ])
        self.assertEqual(recent.songs_in("nothing\n"), [])

    def test_both_logs_prev_first(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "Player-prev.log").write_text(PREV)
            (Path(d) / "Player.log").write_text(LOG)
            lines = recent.songs_from_logs(Path(d))
            self.assertEqual(len(lines), 3)
            self.assertTrue(lines[0].startswith("2026-10-27T20:00:00\t"))


class Display(unittest.TestCase):
    lines = recent.songs_in(PREV) + recent.songs_in(LOG)

    def test_sessions_and_custom_names(self):
        self.assertEqual(recent.display(self.lines, 0), """\
Session of 2026-10-27
2026-10-27 20:00  Ghost

Session of 2026-10-28
2026-10-28 18:13  Queencard - eurnkung (custom)
2026-10-28 18:16  Overkill""")

    def test_last_n(self):
        self.assertEqual(recent.display(self.lines, 1), """\
Session of 2026-10-28
2026-10-28 18:13  Queencard - eurnkung (custom)
2026-10-28 18:16  Overkill""")
        self.assertEqual(recent.display(self.lines, 5), recent.display(self.lines, 0))

    def test_songs_reach_back(self):
        self.assertEqual(recent.display(self.lines, 1, 2), recent.display(self.lines, 1))
        self.assertEqual(recent.display(self.lines, 1, 3), recent.display(self.lines, 0))
        self.assertEqual(recent.display(self.lines, 0, 1), recent.display(self.lines, 1))
        self.assertEqual(recent.display(self.lines, 1, 99), recent.display(self.lines, 0))

    def test_duplicates_collapse(self):
        self.assertEqual(recent.display(self.lines + self.lines, 0), recent.display(self.lines, 0))


class Config(unittest.TestCase):
    def at(self, text):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        path = self.dir / "config.toml"
        if text is not None:
            path.write_text(text)
        for name, value in (("config_path", path), ("state_dir", self.dir / "state")):
            patch = mock.patch.object(recent.config, name, return_value=value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_defaults_without_a_file_or_key(self):
        self.at(None)
        self.assertEqual([recent.minimum(k) for k in recent.DEFAULTS], [2, 15, 15, 150])
        self.at("[beat-saber-recent]\nshow_sessions = 3\n")
        self.assertEqual(recent.minimum("show_sessions"), 3)
        self.assertEqual(recent.minimum("show_songs"), 15)

    def test_refuses_what_is_not_a_count(self):
        for bad in ("-1", '"3"', "true", "2.5"):
            self.at(f"[beat-saber-recent]\nkeep_songs = {bad}\n")
            with self.assertRaises(recent.cmdline.Error):
                recent.minimum("keep_songs")

    def record(self, text):
        self.at(text)
        logs = self.dir / "logs"
        logs.mkdir()
        (logs / "Player-prev.log").write_text(PREV)
        (logs / "Player.log").write_text(LOG)
        with mock.patch.object(recent, "OLD_HIST", self.dir / "none"):
            recent.record(logs)
            recent.record(logs)
        return recent.history_path().read_text().splitlines()

    def test_record_keeps_all_by_default_and_at_zero(self):
        self.assertEqual(len(self.record(None)), 3)
        self.assertEqual(len(self.record("[beat-saber-recent]\nkeep_sessions = 0\nkeep_songs = 0\n")), 3)

    def test_record_trims_to_the_minimums(self):
        kept = self.record("[beat-saber-recent]\nkeep_sessions = 1\nkeep_songs = 2\n")
        self.assertEqual(kept, recent.songs_in(LOG))
        self.assertEqual(len(self.record("[beat-saber-recent]\nkeep_sessions = 1\nkeep_songs = 3\n")), 3)


class Hook(unittest.TestCase):
    def test_shape(self):
        self.assertEqual(recent.hook_for("/home/steamos/.local/bin/beat-saber-recent"),
                         "/home/steamos/.local/bin/beat-saber-recent --record; %command%; "
                         "/home/steamos/.local/bin/beat-saber-recent --record")

    def test_history_missing_files(self):
        self.assertEqual(recent.read_history(Path("/nonexistent/a"), Path("/nonexistent/b")), [])
