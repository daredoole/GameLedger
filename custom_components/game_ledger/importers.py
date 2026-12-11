"""Real play history from files people already have, such as the Steam client's process log."""

from __future__ import annotations

from datetime import datetime, tzinfo
import re

from .const import MIN_VALID_TS
from .playnite import game_id as playnite_game_id

GAME_ACTIVITY = "game_activity"

NINTENDO_HISTORY = "nintendo_history"  # daily.source of days from Nintendo's daily summaries
STEAM_LOG = "steam_log"  # sessions.source of sessions read from gameprocess_log.txt
IMPORT_MAX_BYTES = 3_000_000  # Home Assistant's websocket takes messages up to 4 MiB
MERGE_GAP = 60  # seconds: a game relaunched within a minute is one session
MIN_SESSION = 60  # seconds: shorter is a launch that failed or a tool, not play
MAX_SESSION = 24 * 3600  # longer means an exit was never logged

_LINE = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\] (.*)$")
_ADD = re.compile(r"^AppID (\d+) adding PID (\d+) ")
_GONE = re.compile(r"^AppID (\d+) no longer tracking PID (\d+)")
_REMOVE = re.compile(r"^Remove (\d+) from running list")


def parse_steam_process_log(text: str, tz: tzinfo) -> list[tuple[str, int, int]]:
    """Sessions (app id, start, end) from Steam's logs/gameprocess_log.txt, in the computer's time zone.

    Steam logs each process of a game as it starts and stops; a session runs from the first process to
    the last one ending (or the game leaving Steam's running list). When Steam starts again with a game
    still open, Steam had stopped: the session ends at the last line before. A game still running at
    the end of the log is left out, its end unknown.
    """
    running: dict[str, tuple[int, set[str]]] = {}
    found: list[tuple[str, int, int]] = []
    last = 0

    def close(app: str, at: int) -> None:
        start, _pids = running.pop(app)
        found.append((app, start, at))

    for line in text.splitlines():
        match = _LINE.match(line.strip())
        if not match:
            continue
        try:
            ts = int(datetime.strptime(match[1], "%Y-%m-%d %H:%M:%S").replace(tzinfo=tz).timestamp())
        except ValueError:  # an impossible date
            continue
        message = match[2]
        if message.startswith("Client version"):
            for app in list(running):
                close(app, last)
        elif add := _ADD.match(message):
            app, pid = add[1], add[2]
            running.setdefault(app, (ts, set()))[1].add(pid)
        elif gone := _GONE.match(message):
            app = gone[1]
            if app in running:
                running[app][1].discard(gone[2])
                if not running[app][1]:
                    close(app, ts)
        elif (remove := _REMOVE.match(message)) and remove[1] in running:
            close(remove[1], ts)
        last = max(last, ts)
    return _tidy(found)


def _tidy(sessions: list[tuple[str, int, int]]) -> list[tuple[str, int, int]]:
    """Join relaunches a minute apart, then drop sessions too short to be play or too long to be real."""
    merged: list[tuple[str, int, int]] = []
    for app, start, end in sorted(sessions, key=lambda s: (s[0], s[1])):
        if merged and merged[-1][0] == app and start - merged[-1][2] <= MERGE_GAP:
            merged[-1] = (app, merged[-1][1], max(merged[-1][2], end))
        else:
            merged.append((app, start, end))
    return sorted(
        (s for s in merged if MIN_SESSION <= s[2] - s[1] <= MAX_SESSION and s[0] != "0"),
        key=lambda s: s[1],
    )


def game_activity_sessions(rows: list[list[str | int]], now: int) -> list[tuple[str, int, int]]:
    """Convert GameActivity's Id, DateSession and ElapsedSeconds to recorded PC sessions.

    Playnite saves the game start in UTC. A date without an offset is ambiguous, so
    do not substitute the Home Assistant server's time zone or a lifetime estimate.
    """
    sessions = []
    for identifier, date, seconds in rows:
        try:
            started = datetime.fromisoformat(str(date))
        except ValueError:
            continue
        if started.tzinfo is None:
            continue
        start = int(started.timestamp())
        end = start + int(seconds)
        if start >= MIN_VALID_TS and end <= now:
            sessions.append((playnite_game_id(str(identifier)), start, end))
    return sorted(sessions, key=lambda session: session[1])
