"""Offline fixtures, also run standalone on the three supported desktop systems."""
# ruff: noqa: PT009, PT027 -- stand-alone tests use only the Python standard library.

from datetime import UTC, datetime
import json
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from tools.collect_history import FN, collect, local_to_utc

STEAM = """[2024-05-01 23:58:00] AppID 10 adding PID 1
[2024-05-01 23:58:20] AppID 10 adding PID 2
[2024-05-01 23:59:00] AppID 10 no longer tracking PID 1
[2024-05-02 00:03:00] Remove 10 from running list
[2024-05-02 00:10:00] AppID 250820 adding PID 4
[2024-05-02 00:30:00] Remove 250820 from running list
[2024-05-02 02:00:00] AppID 10 adding PID 3
[2024-05-02 03:30:00] Client version 1234
[2024-05-02 03:32:00] Remove 10 from running list
"""
DAILY = """period_start,period_end,scope,app_id,play_seconds,flags
2024-05-01,2024-05-01,overall,,120,
2024-05-01,2024-05-01,app,10,120,coverage_edge
2024-05-02,2024-05-02,overall,,600,
2024-05-02,2024-05-02,app,10,300,
2024-05-02,2024-05-02,app,11,400,
"""
EVENT = {
    "time_basis": "start",
    "game": FN,
    "kind": "complete",
    "time_utc": "2024-01-01T23:58:00Z",
    "duration_ms": 300000,
}


class CollectorTest(unittest.TestCase):
    """Personal files never enter these tests."""

    def test_standalone(self):
        """Two copies of a log only contribute one interval and no paths."""
        with TemporaryDirectory() as folder:
            base = Path(folder)
            for name in ("gameprocess_log.txt", "gameprocess_log.previous.txt"):
                (base / name).write_text(STEAM)
            cli = [sys.executable, str(Path(__file__).with_name("collect_history.py").resolve()), "."]
            subprocess.run(cli, cwd=base, check=True, capture_output=True)
            output = base / "gameledger-history.json"
            self.assertEqual(
                json.loads(output.read_text()),
                {
                    "format": "gameledger-days-1",
                    "rows": [["steam", "10", "2024-05-01", 120], ["steam", "10", "2024-05-02", 180]],
                },
            )
            self.assertNotEqual(subprocess.run(cli, cwd=base, check=False, capture_output=True).returncode, 0)

    def test_archives(self):
        """Combine reports, deduplicate overlapping replays and skip incomplete events."""
        with TemporaryDirectory() as folder:
            path = Path(folder) / "report.zip"
            events = [
                {"kind": "replay", "time_basis": "start"},
                EVENT,
                dict(EVENT, kind="replay", time_utc="2024-01-02T00:00:00Z"),
                dict(EVENT, kind="launch"),
                dict(EVENT, warning="unfinished", duration_ms=800000),
            ]
            with ZipFile(path, "w") as archive:
                archive.writestr("history/daily.csv", DAILY)
                archive.writestr("verified/events.jsonl", "\n".join(map(json.dumps, events)))
                archive.writestr("../unrelated.txt", "ignore")
            result = collect([path, path], UTC)
            self.assertEqual(
                result.rows(),
                [
                    ["epic", "Fortnite", "2024-01-01", 120],
                    ["epic", "Fortnite", "2024-01-02", 300],
                    ["steam", "10", "2024-05-01", 120],
                ],
            )
            self.assertEqual(result.issues["overlapping or conflicting dates"], 1)

    def test_launcher_does_not_hide_the_game_it_started(self):
        """Count only the child game in client logs and daily summaries."""
        with TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "gameprocess_log.txt"
            path.write_text(
                "[2024-01-01 11:00:00] AppID 2828500 adding PID 7\n"
                "[2024-01-01 11:00:10] AppID 11 adding PID 8\n"
                "[2024-01-01 11:02:10] Remove 11 from running list\n"
                "[2024-01-01 11:03:00] Remove 2828500 from running list\n"
            )
            self.assertEqual(collect([path], UTC).rows(), [["steam", "11", "2024-01-01", 120]])
            archive = root / "history.zip"
            with ZipFile(archive, "w") as z:
                z.writestr("history/daily.csv", DAILY.replace("app,11,400", "app,2828500,600"))
            result = collect([archive], UTC)
            self.assertEqual(result.rows(), [["steam", "10", "2024-05-01", 120], ["steam", "10", "2024-05-02", 300]])

    def test_extended_archive(self):
        """Only direct records qualify, even when a longer mixed report comes first."""
        with TemporaryDirectory() as folder:
            root = Path(folder)
            direct = root / "report/direct_only"
            direct.mkdir(parents=True)
            extended = (
                DAILY
                + DAILY.splitlines(keepends=True)[1].replace("2024", "2020")
                + DAILY.splitlines(keepends=True)[2].replace("2024", "2020")
            )
            mixed = extended.replace("2020", "2019")
            (direct / "daily.csv").write_text(extended)
            (direct.parent / "daily.csv").write_text(mixed)
            path = root / "export.zip"
            with ZipFile(path, "w") as archive:
                archive.writestr("report/daily.csv", mixed)
                archive.writestr("report/direct_only/daily.csv", extended)
            older = root / "older.zip"
            with ZipFile(older, "w") as archive:
                archive.writestr("history/daily.csv", DAILY)
            expected = [["steam", "10", "2020-05-01", 120], ["steam", "10", "2024-05-01", 120]]
            self.assertEqual(collect([older, path], UTC).rows(), expected)
            self.assertEqual(collect([root], UTC).rows(), expected)
            self.assertEqual(collect([direct.parent / "daily.csv"], UTC).rows(), [])
            (direct / "daily.csv").write_text(DAILY.replace("120", "90"))
            self.assertEqual(collect([root, path], UTC).rows(), expected[:1])

    def test_game_files(self):
        """Read a timed replay, malformed replay, and a finished Rocket League log."""
        with TemporaryDirectory() as folder:
            root = Path(folder)
            logs = root / "TAGame/Logs"
            logs.mkdir(parents=True)
            (logs / "Launch.log").write_bytes(
                b"Log file open, 20/03/2024 11:00:00\nLog file closed, 20/03/2024 11:15:00"
            )
            demos = root / "FortniteGame/Saved/Demos"
            demos.mkdir(parents=True)
            (demos / "bad.replay").write_bytes(b"bad")
            ticks = (datetime(2024, 4, 2) - datetime(1, 1, 1)).days * 864000000000
            (demos / "test.replay").write_bytes(
                struct.pack("<IIIIII IQ", 0x1CA2E27F, 6, 180000, 0, 0, 0, 0, ticks) + b"x"
            )
            result = collect([root], UTC)
            self.assertEqual(
                result.rows(), [["epic", "Fortnite", "2024-04-02", 180], ["epic", "Sugar", "2024-03-20", 900]]
            )
            self.assertEqual(result.issues["unreadable or incomplete files"], 1)

    def test_rocket_replay(self):
        """Ignore the replay body and reject missing time evidence."""

        def tag(text):
            return struct.pack("<I", len(text) + 1) + text.encode() + b"\x00"

        def prop(name, kind, value):
            return tag(name) + tag(kind + "Property") + struct.pack("<II", len(value), 0) + value

        def file(header):
            header += tag("None")
            return struct.pack("<II", len(header), 0) + header + struct.pack("<II", 1, 0) + b"x"

        with TemporaryDirectory() as folder:
            root = Path(folder) / "DemosEpic"
            root.mkdir()
            header = prop("Date", "Str", tag("2024-04-01 01-30-00")) + prop("Id", "Str", tag("example"))
            (root / "missing.replay").write_bytes(file(header))
            header += prop(
                "MatchStartEpoch", "QWord", struct.pack("<Q", int(datetime(2024, 4, 1, 1, tzinfo=UTC).timestamp()))
            )
            header += prop("TotalSecondsPlayed", "Float", struct.pack("<f", 1200))
            (root / "one.replay").write_bytes(file(header))
            result = collect([root], UTC)
            self.assertEqual(result.rows(), [["epic", "Sugar", "2024-04-01", 1200]])
            self.assertEqual(result.issues["unverified Epic events"], 1)

    def test_dst(self):
        """Skip ambiguous and nonexistent clock times when a time zone database is present."""
        try:
            zone = ZoneInfo("America/New_York")
        except ZoneInfoNotFoundError:
            self.skipTest("No system time zone database")
        for wall in [datetime(2024, 3, 10, 2, 30), datetime(2024, 11, 3, 1, 30)]:
            with self.assertRaises(ValueError):
                local_to_utc(wall, zone)
