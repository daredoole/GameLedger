#!/usr/bin/env python3
"""Collect missing-day evidence for GameLedger. Python 3.11+, offline, standard library only."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
import io
import itertools
import json
import math
import os
from pathlib import Path
import re
import struct
import sys
from zipfile import BadZipFile, ZipFile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

RL, FN = "Rocket League", "Fortnite"
EPIC = {RL: "Sugar", FN: "Fortnite"}
TOOLS = {"223850", "250820", "431960", "992490", "993090", "1182480", "2828500", "3018410"}
STEAM_LOG = re.compile(
    r"gameprocess_log(?:[._ (\-].*)?\.txt(?:\.(?:\d+|old|bak|previous))?|gameprocess_log\.(?:old|bak|previous|\d+)",
    re.I,
)
LIMIT = 32 * 1024 * 1024
DAY = 86400


@dataclass(frozen=True)
class Event:
    """One local recording with a UTC start."""

    game: str
    kind: str
    start: datetime  # UTC
    ms: int | None = None
    warning: str = ""


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def local_to_utc(wall, zone):
    # Compare both folds so a repeated or skipped local hour isn't silently guessed.
    choices = set()
    for fold in (0, 1):
        aware = wall.replace(tzinfo=zone, fold=fold)
        utc = aware.astimezone(UTC)
        if utc.astimezone(zone).replace(tzinfo=None) == wall:
            choices.add(utc)
    require(len(choices) == 1, "ambiguous or nonexistent local time")
    return choices.pop()


def unreal_string(raw):
    n = struct.unpack_from("<i", raw)[0]
    require(n and len(raw) == 4 + (n if n > 0 else -2 * n), "invalid string length")
    text = raw[4:].decode("ascii" if n > 0 else "utf-16-le")
    require(text.endswith("\0"), "invalid string terminator")
    return text[:-1]


def property_bytes(header, name, kind):
    def tag(s):
        return struct.pack("<I", len(s) + 1) + s.encode("ascii") + b"\0"

    key = tag(name)
    i = header.find(key)
    if i == -1:
        return None
    marker = key + tag(kind + "Property")
    require(header.count(key) == 1 and header.startswith(marker, i), "unexpected property format for " + name)
    i += len(marker)
    size, index = struct.unpack_from("<II", header, i)
    require(index == 0 and i + 8 + size <= len(header), "invalid property size")
    return header[i + 8 : i + 8 + size]


def rocket_replay(stream, size, zone):
    length, _ = struct.unpack("<II", stream.read(8))
    require(9 <= length <= min(size - 16, 16 * 1024 * 1024), "bad Rocket League header size")
    header = stream.read(length)
    body, _ = struct.unpack("<II", stream.read(8))
    require(length + 16 + body == size and body > 0, "unexpected replay size")
    require(header.endswith(b"\x05\0\0\0None\0"), "incomplete Rocket League header")
    date = unreal_string(property_bytes(header, "Date", "Str") or b"")
    saved = datetime.strptime(date, "%Y-%m-%d %H-%M-%S")
    guid = property_bytes(header, "MatchGUID", "Str")
    rid = property_bytes(header, "Id", "Str")
    ident = (unreal_string(guid) if guid else "") or (unreal_string(rid) if rid else "")
    require(ident, "missing replay identifier")
    epoch = property_bytes(header, "MatchStartEpoch", "QWord")
    played = property_bytes(header, "TotalSecondsPlayed", "Float")
    if epoch is None or played is None:
        return Event(RL, "untimed", local_to_utc(saved, zone), None)
    start = datetime.fromtimestamp(struct.unpack("<Q", epoch)[0], UTC)
    seconds = struct.unpack("<f", played)[0]
    require(math.isfinite(seconds) and 0 < seconds <= 86400, "bad match duration")
    require(
        abs((start.astimezone(zone).replace(tzinfo=None) - saved).total_seconds()) < 172800,
        "inconsistent match and save dates",
    )
    return Event(RL, "replay", start, round(seconds * 1000))


def fortnite_replay(stream, size, zone):
    data = stream.read(65536)
    magic, version = struct.unpack_from("<II", data)
    require(magic == 0x1CA2E27F and version in (6, 7), "unsupported Fortnite replay format")
    pos = 8
    if version == 7:
        count = struct.unpack_from("<I", data, pos)[0]
        require(count <= 1024, "invalid custom version count")
        pos += 4 + count * 20
    ms, _, _, n = struct.unpack_from("<IIIi", data, pos)
    require(0 < ms <= 86400000, "bad Fortnite replay length")
    pos += 16 + (n if n >= 0 else -2 * n)
    live, ticks = struct.unpack_from("<IQ", data, pos)
    require(live in (0, 1) and size > pos + 12, "invalid Fortnite replay header")
    # FDateTime is stored as local wall time, in 100 ns ticks from year 1.
    wall = datetime(1, 1, 1) + timedelta(seconds=ticks // 10000000)
    require(wall.year >= 2017, "invalid replay timestamp")
    return Event(
        FN,
        "replay",
        local_to_utc(wall, zone),
        ms,
        warning="unfinished replay, recorded length only" if live else "",
    )


def game_log(data, game, zone):
    fmt = "%d/%m/%Y %H:%M:%S" if game == RL else "%m/%d/%y %H:%M:%S"

    def stamp(label):
        matches = re.findall(rb"Log file " + label + rb", (\d+/\d+/\d+ \d\d:\d\d:\d\d)", data)
        require(len(matches) <= 1, "multiple log boundaries")
        return local_to_utc(datetime.strptime(matches[0].decode(), fmt), zone) if matches else None

    start = stamp(b"open")
    require(start is not None, "missing log opening time")
    stop = stamp(b"closed")
    require(stop is not None, "incomplete log")
    return Event(game, "complete", start, round((stop - start).total_seconds() * 1000))


def client_runs(text, zone):
    """Only pair completed runs within a single Steam log. Never bridge drives or restarts."""
    active = {}
    last = None
    for line in text.splitlines():
        match = re.match(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\]\s*(.*)", line)
        if not match:
            continue
        try:
            stamp = local_to_utc(datetime.fromisoformat(match[1]), zone)
        except (ValueError, OSError, OverflowError):
            active.clear()
            continue
        if last and stamp < last:
            active.clear()
        last = stamp
        message = match[2]
        if message.startswith("Client version"):
            active.clear()
        elif added := re.match(r"AppID ([0-9]+) adding PID ([0-9]+)\b", message):
            active.setdefault(added[1], (stamp, set()))[1].add(added[2])
        elif stop := re.match(
            r"Remove ([0-9]+) from running list|AppID ([0-9]+) no longer tracking PID ([0-9]+)", message
        ):
            app = stop[1] or stop[2]
            if app not in active:
                continue
            start, pids = active[app]
            if stop[3]:
                pids.discard(stop[3])
                if pids:
                    continue
            del active[app]
            if app not in TOOLS and 60 <= (stamp - start).total_seconds() < DAY and stamp <= datetime.now(UTC):
                yield app, start, stamp


def defaults():
    home = Path.home()
    yield home / "Documents/My Games/Rocket League/TAGame"
    yield Path(os.getenv("LOCALAPPDATA", home / "AppData/Local")) / "FortniteGame/Saved"
    for root in [
        home / ".steam/steam",
        home / ".local/share/Steam",
        home / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
        home / "Library/Application Support/Steam",
        home / "snap/steam/common/.local/share/Steam",
    ]:
        yield root / "logs"
    if sys.platform == "win32":
        for drive in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            for sub in ["Steam", "Program Files (x86)/Steam", "Program Files/Steam"]:
                yield Path(drive + ":/") / sub / "logs"


def read_small(path):
    with path.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    require(len(data) <= LIMIT, "oversized file")
    return data


class Collector:
    """Merge intervals before rounding. Never add summaries to underlying recordings."""

    def __init__(self, zone):
        self.zone = zone
        self.intervals = defaultdict(list)
        self.daily = {}
        self.issues = Counter()
        self.ambiguous = set()

    def event(self, event):
        """Keep only timed, finished sessions and matches."""
        if event.kind not in ("replay", "complete") or event.warning:
            self.issues["unverified Epic events"] += 1
            return
        require(
            event.game in EPIC
            and type(event.ms) is int
            and 0 < event.ms < DAY * 1000
            and event.start.tzinfo is not None,
            "invalid event",
        )
        start = event.start.astimezone(UTC)
        stop = start + timedelta(milliseconds=event.ms)
        require(datetime(2003, 9, 12, tzinfo=UTC) <= start < stop <= datetime.now(UTC), "event out of range")
        self.intervals["epic", EPIC[event.game]].append((start, stop))

    def summary(self, text):
        """Use only measured Steam seconds, checked against the overall day."""
        reader = csv.DictReader(io.StringIO(text))
        require(
            {"period_start", "period_end", "scope", "app_id", "play_seconds", "flags"} <= set(reader.fieldnames or []),
            "not a Steam daily report",
        )
        totals = {}
        apps = {}
        for row in reader:
            if not row["play_seconds"]:
                continue
            day = row["period_start"]
            require(day == row["period_end"] == date.fromisoformat(day).isoformat(), "expected daily dates")
            seconds = int(row["play_seconds"])
            require(0 <= seconds <= DAY, "bad duration")
            if row["scope"] == "overall":
                if totals.setdefault(day, seconds) != seconds:
                    self.ambiguous.add(("steam", day))
                continue
            app = row["app_id"]
            if (
                row["scope"] != "app"
                or app in TOOLS
                or not re.fullmatch("[0-9]{1,10}", app)
                or set(row["flags"].split(",")) - {"", "unmatched", "coverage_edge"}
            ):
                self.issues["excluded Steam rows"] += 1
                continue
            if apps.setdefault((day, app), seconds) != seconds:
                self.ambiguous.add(("steam", day))
        combined = Counter()
        for (day, app), seconds in apps.items():
            combined[day] += seconds
            key = ("steam", app, day)
            if self.daily.setdefault(key, seconds) != seconds:
                self.ambiguous.add(("steam", day))
        for day, total in combined.items():
            if total > totals.get(day, 0):
                self.ambiguous.add(("steam", day))

    def report(self, name, data):
        """Read a supported data file without extracting any archive."""
        text = data.decode("utf-8-sig")
        if name == "daily.csv":
            self.summary(text)
            return
        for line in text.splitlines():
            try:
                item = json.loads(line)
                require(
                    isinstance(item, dict)
                    and item.get("time_basis") == "start"
                    and item.get("kind") in ("replay", "complete"),
                    "unverified event",
                )
                self.event(
                    Event(
                        item["game"],
                        item["kind"],
                        datetime.fromisoformat(item["time_utc"]),
                        item["duration_ms"],
                        warning=item.get("warning"),
                    )
                )
            except (ValueError, TypeError, KeyError, OverflowError):
                self.issues["unverified Epic events"] += 1

    def read(self, path):
        """Select known data formats by filename."""
        name = path.name.lower()
        if name.endswith(".zip"):
            with ZipFile(path) as z:
                entries = [
                    i
                    for i in z.infolist()
                    if i.filename.replace("\\", "/").lower()
                    # The extended report's top-level daily.csv mixes direct evidence and estimates.
                    in {
                        "history/daily.csv",
                        "report/direct_only/daily.csv",
                        "direct_only/daily.csv",
                        "verified/events.jsonl",
                        "events.jsonl",
                    }
                ]
                require(
                    0 < len(entries) <= 2 and all(i.file_size <= LIMIT for i in entries), "missing or oversized report"
                )
                for info in entries:
                    self.report(re.split(r"[\\/]", info.filename)[-1].lower(), z.read(info))
        elif name == "events.jsonl" or (name == "daily.csv" and path.parent.name.lower() in ("history", "direct_only")):
            self.report(name, read_small(path))
        elif STEAM_LOG.fullmatch(name):
            for app, start, end in client_runs(read_small(path).decode("utf-8-sig", "replace"), self.zone):
                self.intervals["steam", app].append((start, end))
        elif name.endswith(".replay") and path.parent.name.lower() in ("demosepic", "demos"):
            parser = rocket_replay if path.parent.name.lower() == "demosepic" else fortnite_replay
            with path.open("rb") as stream:
                self.event(parser(stream, path.stat().st_size, self.zone))
        elif name.endswith(".log") and path.parent.name.lower() == "logs":
            if "tagame" in str(path).lower() and name.startswith("launch"):
                self.event(game_log(read_small(path), RL, self.zone))
            elif "fortnitegame" in str(path).lower() and name.startswith("fortnitegame"):
                self.event(game_log(read_small(path), FN, self.zone))

    def rows(self):
        """Return one duration per completed game-day."""
        today = datetime.now(self.zone).date().isoformat()
        daily = dict(self.daily)
        ambiguous = set(self.ambiguous)
        ends = {}
        for (platform, app), spans in sorted(self.intervals.items()):
            seconds = Counter()
            previous = None
            for start, end in sorted(spans):
                if previous:
                    start = max(start, previous)
                if start >= end:
                    continue
                previous = end
                while start < end:
                    local = start.astimezone(self.zone)
                    day = local.date().isoformat()
                    midnight = datetime.combine(local.date() + timedelta(days=1), datetime.min.time())
                    try:
                        stop = min(end, local_to_utc(midnight, self.zone))
                    except ValueError:
                        ambiguous.add((platform, day))
                        break
                    seconds[day] += (stop - start).total_seconds()
                    ends.setdefault((platform, day), []).append((start, stop))
                    start = stop
            for day, secs in seconds.items():
                key = platform, app, day
                if daily.setdefault(key, int(secs)) != int(secs):
                    ambiguous.add((platform, day))
        for key, spans in ends.items():
            ordered = sorted(spans)
            if any(b[0] < a[1] for a, b in itertools.pairwise(ordered)):
                ambiguous.add(key)
        combined = Counter()
        for (platform, _, day), secs in daily.items():
            combined[platform, day] += secs
        ambiguous.update(key for key, value in combined.items() if value > DAY)
        self.issues["overlapping or conflicting dates"] = len(ambiguous)
        return [
            [platform, app, day, secs]
            for (platform, app, day), secs in sorted(daily.items())
            if (platform, day) not in ambiguous and "2003-09-12" <= day < today and 60 <= secs <= DAY
        ]


def collect(paths, zone):
    result = Collector(zone)
    for root in paths:
        files = root.rglob("*") if root.is_dir() else [root]
        for path in files:
            if root != path and path.suffix.lower() == ".zip":
                continue
            if path.is_symlink() or not path.is_file():
                continue
            try:
                result.read(path)
            except (
                OSError,
                ValueError,
                OverflowError,
                TypeError,
                KeyError,
                AttributeError,
                struct.error,
                BadZipFile,
                csv.Error,
                RuntimeError,
            ):
                result.issues["unreadable or incomplete files"] += 1
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "paths",
        type=Path,
        nargs="*",
        help="Steam logs, game folders, ZIPs, history/daily.csv or direct_only/daily.csv or Epic events.jsonl",
    )
    parser.add_argument("--timezone", help="IANA zone of the gaming PC, e.g. America/New_York (default: local)")
    parser.add_argument("-o", "--output", type=Path, default=Path("gameledger-history.json"))
    args = parser.parse_args()
    try:
        zone = ZoneInfo(args.timezone) if args.timezone else None
    except (ValueError, ZoneInfoNotFoundError):
        parser.error("Unknown zone. Install tzdata or use the original computer's local zone.")
    result = collect(args.paths or defaults(), zone)
    rows = result.rows()
    for reason, count in result.issues.items():
        print(f"{reason}: {count}")
    if not rows:
        parser.error("No measured days found. Select Steam logs, game folders or a supported export.")
    if len(rows) > 5000:
        parser.error("Choose fewer folders. Upload up to 5,000 game-days at a time.")
    try:
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump({"format": "gameledger-days-1", "rows": rows}, stream, separators=(",", ":"))
    except FileExistsError:
        parser.error("Output already exists. Use --output and a new filename.")
    print(f"{len(rows)} game-days. Choose {args.output.name} in Games > Settings > History and data.")


if __name__ == "__main__":
    main()
