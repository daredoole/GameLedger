"""SQLite history store. Synchronous by design: the ledger calls it in the executor."""

from __future__ import annotations

from bisect import bisect_left, bisect_right, insort
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta, tzinfo
from hashlib import sha256
from itertools import groupby, pairwise
import json
import math
from pathlib import Path
import secrets
import sqlite3
import threading
import time
from typing import Any

from . import accounting, records
from .const import (
    BONUS_MAX,
    CHORES_KEPT,
    EPIC,
    GOG,
    MIN_VALID_TS,
    NINTENDO,
    PC,
    PLAYNITE_PREFIX,
    PSN,
    REQUEST_WAIT,
    RETRO,
    STEAM,
    XBOX,
)
from .parsers import steam_art

SCHEMA = """
CREATE TABLE IF NOT EXISTS games(
  platform TEXT, game_id TEXT, name TEXT, cover_urls TEXT, hero_urls TEXT,
  minutes_total INTEGER DEFAULT 0, last_played INTEGER, ach_unlocked INTEGER,
  ach_total INTEGER, score_unlocked INTEGER, score_total INTEGER, devices TEXT,
  ach_synced_at INTEGER, ach_sig TEXT, first_seen INTEGER, updated INTEGER,
  PRIMARY KEY(platform, game_id));
CREATE TABLE IF NOT EXISTS samples(platform TEXT, game_id TEXT, ts INTEGER, minutes_total INTEGER);
CREATE INDEX IF NOT EXISTS samples_game ON samples(platform, game_id, ts);
CREATE TABLE IF NOT EXISTS daily(
  platform TEXT, game_id TEXT, day TEXT, minutes REAL, source TEXT, PRIMARY KEY(platform, game_id, day));
CREATE TABLE IF NOT EXISTS sessions(
  id INTEGER PRIMARY KEY, platform TEXT, game_id TEXT, name TEXT,
  start INTEGER, end INTEGER, open INTEGER DEFAULT 1, source TEXT DEFAULT 'live', device TEXT);
CREATE INDEX IF NOT EXISTS sessions_time ON sessions(start);
CREATE TABLE IF NOT EXISTS session_edits(
  session_id INTEGER PRIMARY KEY, corrected_end INTEGER, revision INTEGER NOT NULL);
CREATE TRIGGER IF NOT EXISTS forget_session_edit AFTER DELETE ON sessions
  BEGIN DELETE FROM session_edits WHERE session_id=OLD.id; END;
CREATE TABLE IF NOT EXISTS achievements(
  platform TEXT, game_id TEXT, ach_id TEXT, name TEXT, description TEXT,
  icon_url TEXT, unlocked INTEGER, unlocked_at INTEGER, rarity REAL, score INTEGER, tier TEXT,
  PRIMARY KEY(platform, game_id, ach_id));
CREATE INDEX IF NOT EXISTS ach_time ON achievements(unlocked_at);
CREATE TABLE IF NOT EXISTS profile(
  platform TEXT PRIMARY KEY, name TEXT, avatar_url TEXT, score INTEGER, updated INTEGER);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS estimates(
  platform TEXT, game_id TEXT, day TEXT, minutes REAL, kind TEXT DEFAULT 'evidence',
  PRIMARY KEY(platform, game_id, day));
CREATE TABLE IF NOT EXISTS friends(
  platform TEXT, friend_id TEXT, name TEXT, avatar_url TEXT, online INTEGER, status TEXT,
  game_id TEXT, game_name TEXT, last_seen INTEGER, since INTEGER, score INTEGER, private INTEGER DEFAULT 0,
  library_hidden INTEGER DEFAULT 0, games_synced_at INTEGER, updated INTEGER,
  PRIMARY KEY(platform, friend_id));
CREATE TABLE IF NOT EXISTS friend_games(
  platform TEXT, friend_id TEXT, game_id TEXT, name TEXT, cover_url TEXT, minutes INTEGER, last_played INTEGER,
  ach_unlocked INTEGER, ach_total INTEGER, score_unlocked INTEGER, score_total INTEGER,
  PRIMARY KEY(platform, friend_id, game_id));
CREATE INDEX IF NOT EXISTS friend_games_game ON friend_games(platform, game_id);
CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY, value TEXT, fetched_at INTEGER);
CREATE TABLE IF NOT EXISTS game_notes(
  platform TEXT, game_id TEXT, status TEXT, rating INTEGER, notes TEXT, price REAL, updated INTEGER,
  status_since INTEGER, currency TEXT, PRIMARY KEY(platform, game_id));
"""

EXPORT_FORMAT = "gameledger"
IMPORT_COLUMNS = {
    "games": (
        "platform", "game_id", "name", "minutes_total", "last_played", "ach_unlocked", "ach_total",
        "score_unlocked", "score_total", "first_seen", "updated",
    ),
    "daily": ("platform", "game_id", "day", "minutes", "source"),
    "achievements": (
        "platform", "game_id", "ach_id", "name", "description", "unlocked", "unlocked_at", "rarity", "score", "tier",
    ),
    "game_notes": ("platform", "game_id", "status", "rating", "notes", "price", "status_since", "updated", "currency"),
}  # fmt: skip
EXPORT_VERSION = 1
EST_DAY_CAP = 300  # minutes per game per day; overflow stays undated
EST_GAP_DAYS = 14  # days between two evidence days that may share the time
EST_GAP_WEIGHT = 0.25  # weight of an in-between day relative to an evidence day
REPLAY_DAY_CAP = 720
LIVE_WINDOW = 420  # an open session older than this is not "now playing"
STREAK_MINUTES = 5  # tracked minutes that make a day count as played, as on the Games page
STREAK_MAX_DAYS = 4096
TABLES_PER_GAME = ("games", "samples", "daily", "sessions", "estimates", "achievements")


def now() -> int:
    """Current epoch seconds (patched in tests)."""
    return int(time.time())


def iter_days(first: str, last: str) -> Iterable[str]:
    """Every YYYY-MM-DD from first to last inclusive."""
    day, end = datetime.strptime(first, "%Y-%m-%d"), datetime.strptime(last, "%Y-%m-%d")
    while day <= end:
        yield day.strftime("%Y-%m-%d")
        day += timedelta(days=1)


def month_bounds(year_month: str) -> tuple[str, str]:
    """First and last day of a YYYY-MM month."""
    year, month = map(int, year_month.split("-"))
    first = datetime(year, month, 1)
    following = datetime(year + (month == 12), month % 12 + 1, 1)
    return first.strftime("%Y-%m-%d"), (following - timedelta(days=1)).strftime("%Y-%m-%d")


def distribute(
    minutes: float,
    anchors: dict[str, int] | Iterable[str],
    exclude: Iterable[str] = (),
    window: tuple[str, str] | None = None,
    day_cap: float | None = None,
    max_days: int | None = None,
) -> tuple[dict[str, float], float]:
    """Spread minutes over evidence days and short gaps between them.

    anchors maps day to evidence count (unlocks); busier days get more time. Without
    a window two evidence days are needed. In a window, max_days (such as a month's
    session count) keeps the strongest evidence days and spaces the rest evenly.
    Returns ({day: minutes}, leftover).
    """
    if not isinstance(anchors, dict):
        anchors = dict.fromkeys(anchors, 1)
    excluded = set(exclude)
    strength = {
        day: 1.0 + math.log2(count) if count > 1 else 1.0 for day, count in anchors.items() if day not in excluded
    }
    days = sorted(strength)
    weights: dict[str, float] = {}
    if window:
        low, high = window
        for day in iter_days(low, high):
            if day not in excluded:
                weights[day] = strength.get(day, EST_GAP_WEIGHT)
    elif len(days) >= 2:
        weights.update({day: strength[day] for day in days})
        for first, second in pairwise(days):
            gap = list(iter_days(first, second))[1:-1]
            if len(gap) <= EST_GAP_DAYS:
                for day in gap:
                    if day not in excluded:
                        weights.setdefault(day, EST_GAP_WEIGHT)
    if window and max_days and len(weights) > max_days:
        kept = sorted((d for d in weights if d in strength), key=lambda d: (-strength[d], d))[:max_days]
        others = [d for d in weights if d not in strength]
        need = min(max_days - len(kept), len(others))
        stride = len(others) / need if need else 0
        kept += [others[int(i * stride + stride / 2)] for i in range(need)]
        weights = {d: weights[d] for d in sorted(kept)}
    top = max(weights.values(), default=1.0)
    cap = {day: (day_cap or EST_DAY_CAP) * min(1.0, 0.4 + 0.6 * weight / top) for day, weight in weights.items()}
    out: dict[str, float] = {}
    left = float(minutes)
    while True:  # water-fill under the per-day caps: each pass places everything or fills a day
        open_days = {d: w for d, w in weights.items() if out.get(d, 0) < cap[d] - 1e-6}
        total_weight = sum(open_days.values())
        if left < 0.5 or not total_weight:
            break
        placed = 0.0
        for day, weight in open_days.items():
            add = min(left * weight / total_weight, cap[day] - out.get(day, 0))
            out[day] = out.get(day, 0) + add
            placed += add
        left -= placed
    return out, max(0.0, left)


class Store:
    """Play history: lifetime samples, per-day minutes, sessions, achievements, estimates."""

    def __init__(self, path: Path, tz: tzinfo) -> None:
        """Open (and migrate) the database."""
        path.parent.mkdir(parents=True, exist_ok=True)
        self.tz = tz
        self.lock = threading.RLock()
        self.free_today: bool | None = None  # from a workday sensor when one is set; else weekends are free
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.create_function("excluded_app", 3, accounting.excluded, deterministic=True)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        self._migrate()
        # Keep raw intervals for overlap checks, live polling and the estimate budget.
        # Every display and report uses the same effective end, including after restart.
        self.db.execute(
            "CREATE TEMP VIEW play_sessions AS SELECT s.id,s.platform,s.game_id,s.name,s.start,"
            "COALESCE(e.corrected_end,s.end) AS end,s.open,s.source,s.device,"
            "CASE WHEN e.corrected_end IS NOT NULL THEN s.end END AS original_end,"
            "COALESCE(e.revision,0) AS revision FROM sessions s LEFT JOIN session_edits e ON s.id=e.session_id"
        )

    def _migrate(self) -> None:
        """Bring an older or imported database up to the current layout."""
        with self.lock:
            version = self.db.execute("PRAGMA user_version").fetchone()[0]
            if version < 1:
                # Some collectors stored objects and timestamps JSON-encoded twice.
                for key, raw in self.db.execute("SELECT key, value FROM meta").fetchall():
                    value = json.loads(raw)
                    if not isinstance(value, str):
                        continue
                    if value[:1] in ("{", "["):
                        fixed: Any = json.loads(value)
                    elif key.endswith("_at") and value.isdigit():
                        fixed = int(value)
                    else:
                        continue
                    self.db.execute("UPDATE meta SET value=? WHERE key=?", (json.dumps(fixed), key))
                self.db.execute("PRAGMA user_version=1")
            if version < 2:
                # PlayStation trophy tiers (bronze, silver, gold, platinum).
                columns = {r[1] for r in self.db.execute("PRAGMA table_info(achievements)")}
                if "tier" not in columns:
                    self.db.execute("ALTER TABLE achievements ADD COLUMN tier TEXT")
                self.db.execute("PRAGMA user_version=2")
            if version < 3:
                # When a game got its current status (0.5.0 kept only when its notes last changed).
                columns = {r[1] for r in self.db.execute("PRAGMA table_info(game_notes)")}
                if "status_since" not in columns:
                    self.db.execute("ALTER TABLE game_notes ADD COLUMN status_since INTEGER")
                self.db.execute("UPDATE game_notes SET status_since=updated WHERE status_since IS NULL")
                self.db.execute("PRAGMA user_version=3")
            if version < 4:
                # Where a day's play came from: NULL when tracked, or the history it was imported from.
                columns = {r[1] for r in self.db.execute("PRAGMA table_info(daily)")}
                if "source" not in columns:
                    self.db.execute("ALTER TABLE daily ADD COLUMN source TEXT")
                self.db.execute("PRAGMA user_version=4")
            if version < 5:
                # The device a session was played on (a console, Steam Deck, a streaming client).
                columns = {r[1] for r in self.db.execute("PRAGMA table_info(sessions)")}
                if "device" not in columns:
                    self.db.execute("ALTER TABLE sessions ADD COLUMN device TEXT")
                self.db.execute("PRAGMA user_version=5")
            if version < 6:
                # Legacy prices retain the existing Home Assistant currency convention.
                columns = {r[1] for r in self.db.execute("PRAGMA table_info(game_notes)")}
                if "currency" not in columns:
                    self.db.execute("ALTER TABLE game_notes ADD COLUMN currency TEXT")
                self.db.execute("PRAGMA user_version=6")

    def close(self) -> None:
        """Close the connection."""
        with self.lock:
            self.db.close()

    # ---- primitives -------------------------------------------------------------
    def q(self, sql: str, *args: Any) -> list[dict[str, Any]]:
        """All rows as dicts."""
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    def one(self, sql: str, *args: Any) -> dict[str, Any] | None:
        """First row as a dict, or None."""
        with self.lock:
            row = self.db.execute(sql, args).fetchone()
        return dict(row) if row else None

    def run(self, sql: str, *args: Any) -> None:
        """Execute one statement."""
        with self.lock:
            self.db.execute(sql, args)

    def meta(self, key: str, default: Any = None) -> Any:
        """Read a JSON meta value."""
        row = self.one("SELECT value FROM meta WHERE key=?", key)
        return json.loads(row["value"]) if row else default

    def set_meta(self, key: str, value: Any) -> None:
        """Write a JSON meta value."""
        self.run(
            "INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            key,
            json.dumps(value),
        )

    def day_of(self, ts: float) -> str:
        """Local calendar day of an epoch time."""
        return datetime.fromtimestamp(ts, self.tz).strftime("%Y-%m-%d")

    def day_start(self, day: str) -> int:
        """Epoch seconds of local midnight starting a day."""
        return int(datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=self.tz).timestamp())

    # ---- games and playtime -----------------------------------------------------
    def upsert_game(self, platform: str, game_id: str, **fields: Any) -> None:
        """Create a game row if needed and set the given non-None fields."""
        ts = now()
        values = {k: json.dumps(v) if isinstance(v, list | dict) else v for k, v in fields.items() if v is not None}
        with self.lock:
            self.db.execute(
                "INSERT OR IGNORE INTO games(platform,game_id,first_seen,updated) VALUES(?,?,?,?)",
                (platform, game_id, ts, ts),
            )
            if values:
                sets = ",".join(f"{k}=?" for k in values)
                self.db.execute(
                    f"UPDATE games SET {sets},updated=? WHERE platform=? AND game_id=?",  # noqa: S608
                    (*values.values(), ts, platform, game_id),
                )

    def record_total(self, platform: str, game_id: str, total: int, ts: int, discount: float = 0) -> int:
        """Store a lifetime-minutes reading; attribute any increase (less idle time) to days."""
        total = int(total or 0)
        with self.lock:
            last = self.one(
                "SELECT ts, minutes_total FROM samples WHERE platform=? AND game_id=? ORDER BY ts DESC LIMIT 1",
                platform,
                game_id,
            )
            if last and total == last["minutes_total"]:
                return 0
            self.db.execute(
                "INSERT INTO samples(platform,game_id,ts,minutes_total) VALUES(?,?,?,?)",
                (platform, game_id, ts, total),
            )
            self.db.execute(
                "UPDATE games SET minutes_total=? WHERE platform=? AND game_id=?",
                (total, platform, game_id),
            )
            if not last or total < last["minutes_total"]:
                return 0  # the first reading is the baseline; a decrease re-baselines
            delta = total - int(last["minutes_total"])
            counted = delta - min(delta, int(discount))
            if counted > 0:
                self.attribute(platform, game_id, last["ts"], ts, counted)
            return counted

    def attribute(self, platform: str, game_id: str, prev_ts: int, ts: int, minutes: int) -> None:
        """Spread minutes over the wall time just before ts (not before prev_ts), split at midnight."""
        start = max(prev_ts, ts - minutes * 60)
        if ts - start < 60:
            start = ts - 60
        span = ts - start
        cursor: float = start
        while cursor < ts:
            local = datetime.fromtimestamp(cursor, self.tz)
            midnight = (local.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).timestamp()
            segment_end = min(ts, midnight)
            self.run(
                "INSERT INTO daily(platform,game_id,day,minutes) VALUES(?,?,?,?) "
                "ON CONFLICT(platform,game_id,day) DO UPDATE SET minutes=minutes+excluded.minutes",
                platform,
                game_id,
                local.strftime("%Y-%m-%d"),
                minutes * (segment_end - cursor) / span,
            )
            cursor = segment_end

    def set_profile(self, platform: str, name: str | None, avatar: str | None = None, score: int | None = None) -> None:
        """Account name, avatar and score for a platform."""
        self.run(
            "INSERT INTO profile(platform,name,avatar_url,score,updated) VALUES(?,?,?,?,?) "
            "ON CONFLICT(platform) DO UPDATE SET name=excluded.name, "
            "avatar_url=COALESCE(excluded.avatar_url, profile.avatar_url), "
            "score=COALESCE(excluded.score, profile.score), updated=excluded.updated",
            platform,
            name,
            avatar,
            score,
            now(),
        )

    def export(self) -> dict[str, Any]:
        """The player's history as plain data, for keeping or taking elsewhere.

        Games, tracked and estimated play per day, finished sessions, achievements and notes.
        Friends (other people's data), caches and internal readings are left out.
        """
        return {
            "format": EXPORT_FORMAT,
            "version": EXPORT_VERSION,
            "exported_at": now(),
            "games": self.q(
                "SELECT platform, game_id, name, minutes_total, last_played, ach_unlocked, ach_total, "
                "score_unlocked, score_total, first_seen FROM games ORDER BY platform, game_id"
            ),
            "daily": self.q(
                "SELECT platform, game_id, day, minutes, source FROM daily WHERE minutes > 0 "
                "ORDER BY day, platform, game_id"
            ),
            "estimates": self.q(
                "SELECT platform, game_id, day, minutes, kind FROM estimates WHERE minutes > 0 "
                "ORDER BY day, platform, game_id"
            ),
            "sessions": [
                {key: value for key, value in row.items() if key != "original_end" or value is not None}
                for row in self.q(
                    "SELECT platform, game_id, name, start, end, source, device, original_end FROM play_sessions "
                    "WHERE open=0 AND end IS NOT NULL ORDER BY start"
                )
            ],
            "achievements": self.q(
                "SELECT platform, game_id, ach_id, name, description, unlocked, unlocked_at, rarity, score, tier "
                "FROM achievements ORDER BY platform, game_id, ach_id"
            ),
            "notes": self.q(
                "SELECT platform, game_id, status, rating, notes, price, status_since, updated, currency "
                "FROM game_notes "
                "ORDER BY platform, game_id"
            ),
        }

    def import_history(self, part: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
        """Add one part of a GameLedger export, never over what is already recorded.

        Games come first, so the rest can find them: rows for games this database does not know are skipped.
        Existing games, days, achievements and notes are kept as they are, and sessions that overlap time
        already recorded on that platform are skipped, so importing the same file twice adds nothing.
        Call `rebuild_estimates` once every part is in.
        """
        added = dict.fromkeys(("games", "days", "sessions", "achievements", "notes", "skipped"), 0)

        def insert(table: str, row: dict[str, Any], key: str) -> None:
            cols = IMPORT_COLUMNS[table]  # fixed names: nothing from the file reaches the SQL text
            before = self.db.total_changes
            self.run(
                f"INSERT OR IGNORE INTO {table}({', '.join(cols)}) VALUES({','.join('?' * len(cols))})",
                *(row.get(c) for c in cols),
            )
            added[key] += self.db.total_changes - before

        with self.lock:
            for g in part.get("games", []):
                insert("games", {**g, "updated": now(), "first_seen": g.get("first_seen") or now()}, "games")
            known = {
                (g["platform"], g["game_id"]): g["name"] for g in self.q("SELECT platform, game_id, name FROM games")
            }

            def keep(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
                found = [r for r in rows if (r["platform"], r["game_id"]) in known]
                added["skipped"] += len(rows) - len(found)
                return found

            for d in keep(part.get("daily", [])):
                insert("daily", d, "days")
            for a in keep(part.get("achievements", [])):
                insert("achievements", a, "achievements")
            for n in keep(part.get("notes", [])):
                insert("game_notes", n, "notes")
            spans: dict[str, list[tuple[int, int]]] = {}
            for x in keep(part.get("sessions", [])):
                taken = spans.get(x["platform"])
                if taken is None:
                    taken = spans[x["platform"]] = [
                        (r["start"], r["end"])
                        for r in self.q("SELECT start, end FROM sessions WHERE platform=? AND end>start", x["platform"])
                    ]
                original = x.get("original_end", x["end"])
                if any(start < original and x["start"] < end for start, end in taken):
                    added["skipped"] += 1
                    continue
                cursor = self.db.execute(
                    "INSERT INTO sessions(platform, game_id, name, start, end, open, source, device) "
                    "VALUES(?,?,?,?,?,0,?,?)",
                    (
                        x["platform"],
                        x["game_id"],
                        x.get("name") or known[(x["platform"], x["game_id"])],
                        x["start"],
                        original,
                        x.get("source") or "import",
                        x.get("device"),
                    ),
                )
                if "original_end" in x:
                    self.run("INSERT INTO session_edits VALUES(?,?,1)", cursor.lastrowid, x["end"])
                taken.append((x["start"], original))
                added["sessions"] += 1
        return added

    def profiles(self) -> dict[str, dict[str, Any]]:
        """Each account's profile with the picture chosen for it.

        `avatar_url` is what to show: the account's own picture, another account's, or an uploaded one.
        `own_avatar_url` is the account's own, and `avatar` says which was chosen (`None` for its own).
        An account with a chosen picture is listed even before its profile is known.
        """
        rows = {p["platform"]: p for p in self.q("SELECT * FROM profile")}
        choices: dict[str, dict[str, str]] = self.meta("avatars", {})
        out = {}
        for platform in {*rows, *choices}:
            row = rows.get(platform) or {"platform": platform, "name": None, "avatar_url": None, "score": None}
            choice = choices.get(platform) or {}
            if "image" in choice:
                shown = choice["image"]
            elif "use" in choice:
                shown = (rows.get(choice["use"]) or {}).get("avatar_url") or row["avatar_url"]
            else:
                shown = row["avatar_url"]
            out[platform] = {
                **row,
                "avatar_url": shown,
                "own_avatar_url": row["avatar_url"],
                "avatar": "upload" if "image" in choice else choice.get("use"),
            }
        return out

    def set_avatar(self, platform: str, use: str | None = None, image: str | None = None) -> dict[str, dict[str, Any]]:
        """Choose an account's picture: another account's (`use`), an uploaded image, or (neither) its own."""
        with self.lock:
            choices: dict[str, dict[str, str]] = self.meta("avatars", {})
            if image:
                choices[platform] = {"image": image}
            elif use and use != platform:
                choices[platform] = {"use": use}
            else:
                choices.pop(platform, None)
            self.set_meta("avatars", choices)
        return self.profiles()

    def forget_games(self, platform: str, game_ids: Iterable[str]) -> None:
        """Delete every trace of the given games."""
        with self.lock:
            for game_id in game_ids:
                for table in TABLES_PER_GAME:
                    self.db.execute(
                        f"DELETE FROM {table} WHERE platform=? AND game_id=?",  # noqa: S608
                        (platform, game_id),
                    )

    # ---- presence sessions --------------------------------------------------------
    def presence(
        self, platform: str, game_id: str | None, name: str | None, ts: int, max_gap: int, device: str | None = None
    ) -> list[tuple[str, dict[str, Any]]]:
        """Extend, close or open the platform's live session; returns the sessions that ended or started.

        `device` is where the game is played when known; a session keeps the last one seen.
        """
        changes: list[tuple[str, dict[str, Any]]] = []
        with self.lock:
            if game_id:
                self.upsert_game(platform, game_id, name=name)
            current = self.one("SELECT * FROM sessions WHERE platform=? AND open=1 ORDER BY id DESC LIMIT 1", platform)
            if current and (ts - current["end"] > max_gap or current["game_id"] != game_id):
                self.db.execute("UPDATE sessions SET open=0 WHERE id=?", (current["id"],))
                changes.append(("session_ended", current))
                current = None
            if game_id is None:
                return changes
            if current:
                self.db.execute(
                    "UPDATE sessions SET end=?, name=?, device=COALESCE(?, device) WHERE id=?",
                    (ts, name, device, current["id"]),
                )
            else:
                self.db.execute(
                    "INSERT INTO sessions(platform,game_id,name,start,end,open,device) VALUES(?,?,?,?,?,1,?)",
                    (platform, game_id, name, ts, ts, device),
                )
                started = {
                    "platform": platform,
                    "game_id": game_id,
                    "name": name,
                    "start": ts,
                    "end": ts,
                    "device": device,
                }
                changes.append(("session_started", started))
        return changes

    def end_session(self, platform: str, at: int) -> list[tuple[str, dict[str, Any]]]:
        """Close the platform's open session, ending it no later than `at`; returns it as ended."""
        with self.lock:
            rows = self.q("SELECT * FROM sessions WHERE platform=? AND open=1", platform)
            self.run(
                "UPDATE sessions SET open=0, end=MAX(start, MIN(end, ?)) WHERE platform=? AND open=1", at, platform
            )
        return [("session_ended", {**row, "end": max(row["start"], min(row["end"], at))}) for row in rows]

    # ---- achievements -------------------------------------------------------------
    def put_achievements(self, platform: str, game_id: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Upsert a game's achievement list and its unlocked/total/score counts.

        Returns the achievements that were known and locked before and are unlocked now, so a
        first sync of a game's history is not reported as new unlocks.
        """
        with self.lock:
            locked = {
                r["ach_id"]
                for r in self.q(
                    "SELECT ach_id FROM achievements WHERE platform=? AND game_id=? AND unlocked=0", platform, game_id
                )
            }
            fresh = [i for i in items if i.get("unlocked") and str(i["id"]) in locked]
            for item in items:
                self.db.execute(
                    "INSERT INTO achievements(platform,game_id,ach_id,name,description,icon_url,unlocked,"
                    "unlocked_at,rarity,score,tier) VALUES(?,?,?,?,?,?,?,?,?,?,?) "
                    "ON CONFLICT(platform,game_id,ach_id) DO UPDATE SET name=excluded.name, "
                    "description=excluded.description, icon_url=COALESCE(excluded.icon_url, achievements.icon_url), "
                    "unlocked=excluded.unlocked, unlocked_at=COALESCE(excluded.unlocked_at, achievements.unlocked_at), "
                    "rarity=COALESCE(excluded.rarity, achievements.rarity), "
                    "score=COALESCE(excluded.score, achievements.score), "
                    "tier=COALESCE(excluded.tier, achievements.tier)",
                    (
                        platform,
                        game_id,
                        item["id"],
                        item.get("name"),
                        item.get("description"),
                        item.get("icon"),
                        1 if item.get("unlocked") else 0,
                        item.get("unlocked_at"),
                        item.get("rarity"),
                        item.get("score"),
                        item.get("tier"),
                    ),
                )
            fields: dict[str, Any] = {
                "ach_unlocked": sum(1 for i in items if i.get("unlocked")),
                "ach_total": len(items),
                "ach_synced_at": now(),
            }
            scores = [i["score"] for i in items if i.get("score") is not None]
            if scores:
                fields["score_total"] = sum(scores)
                fields["score_unlocked"] = sum(i["score"] for i in items if i.get("unlocked") and i.get("score"))
            self.upsert_game(platform, game_id, **fields)
            game = self.one("SELECT name FROM games WHERE platform=? AND game_id=?", platform, game_id)
        return [{**item, "game_id": game_id, "game": (game or {}).get("name")} for item in fresh]

    # ---- platform writers -----------------------------------------------------------
    def apply_steam_owned(
        self,
        games: list[dict[str, Any]],
        assets: dict[str, dict[str, str]],
        ts: int,
        idle: dict[str, float],
    ) -> dict[str, float]:
        """Steam library plus lifetime totals; returns the idle minutes not yet consumed."""
        with self.lock:
            if self.meta("steam_2w_snapshot") is None:
                self.set_meta(
                    "steam_2w_snapshot",
                    {"ts": ts, "games": {g["game_id"]: g["recent"] for g in games if g["recent"]}},
                )
            left = dict(idle)
            for game in games:
                cover, hero = steam_art(game["game_id"], assets.get(game["game_id"]))
                before = self.one(
                    "SELECT minutes_total FROM games WHERE platform=? AND game_id=?", STEAM, game["game_id"]
                )
                self.upsert_game(
                    STEAM,
                    game["game_id"],
                    name=game["name"],
                    cover_urls=cover,
                    hero_urls=hero,
                    last_played=game["last_played"],
                    devices=["PC"],
                )
                discount = left.get(game["game_id"], 0)
                self.record_total(STEAM, game["game_id"], game["minutes"], ts, discount=discount)
                grew = game["minutes"] - ((before or {}).get("minutes_total") or 0)
                if discount and before and grew > 0:
                    left[game["game_id"]] = max(0.0, discount - grew)
            return {k: v for k, v in left.items() if v > 0}

    def pending_achievement_loads(self) -> int:
        """Played games whose achievements were never loaded (Steam loads them a batch at a time)."""
        row = self.one(
            "SELECT COUNT(*) n FROM games WHERE platform IN (?,?,?) AND minutes_total>0 AND ach_synced_at IS NULL",
            STEAM,
            XBOX,
            PSN,
        )
        return int((row or {}).get("n") or 0)

    def steam_achievement_queue(self, limit: int) -> list[dict[str, Any]]:
        """Played Steam games whose achievements changed or are a week old."""
        return self.q(
            "SELECT game_id, minutes_total FROM games WHERE platform=? AND minutes_total>0 "
            "AND (ach_sig IS NULL OR ach_sig != CAST(minutes_total AS TEXT) OR ach_synced_at < ?) "
            "ORDER BY ach_synced_at IS NOT NULL, last_played DESC LIMIT ?",
            STEAM,
            now() - 7 * 86400,
            limit,
        )

    def apply_xbox_titles(self, titles: list[dict[str, Any]]) -> None:
        """Xbox title history: names, art, devices, last played, achievement totals."""
        with self.lock:
            for title in titles:
                self.upsert_game(
                    XBOX,
                    title["game_id"],
                    name=title["name"],
                    cover_urls=title["cover"] or None,
                    hero_urls=title["hero"] or None,
                    last_played=title["last_played"],
                    devices=title["devices"],
                    score_total=title["score_total"],
                    score_unlocked=title["score_unlocked"],
                    ach_total=title["ach_total"],
                    ach_unlocked=title["ach_unlocked"],
                )

    def apply_psn_titles(self, titles: list[dict[str, Any]], ts: int) -> int:
        """PlayStation game list: names, art, devices, last played, then lifetime minutes."""
        return self.apply_titles(PSN, titles, ts)

    def apply_titles(self, platform: str, titles: list[dict[str, Any]], ts: int) -> int:
        """A game list with names, art, devices, last played, unlocked count and lifetime minutes."""
        with self.lock:
            for title in titles:
                self.upsert_game(
                    platform,
                    title["game_id"],
                    name=title["name"],
                    cover_urls=title["cover"] or None,
                    hero_urls=title["hero"] or None,
                    devices=title["devices"],
                    ach_unlocked=title.get("achievements"),
                )
                if title["last_played"]:
                    self.run(
                        "UPDATE games SET last_played=MAX(COALESCE(last_played,0),?) WHERE platform=? AND game_id=?",
                        title["last_played"],
                        platform,
                        title["game_id"],
                    )
            return self.apply_totals(platform, {t["game_id"]: t["minutes"] for t in titles}, ts)

    def add_minutes(self, platform: str, game_id: str, minutes: int, ts: int, since: int) -> None:
        """Add play to a game's lifetime total; a game's first play starts its count at `since`."""
        key = (platform, game_id)
        with self.lock:
            row = self.one("SELECT minutes_total m FROM games WHERE platform=? AND game_id=?", *key)
            total = (row or {}).get("m") or 0
            if not self.one("SELECT 1 FROM samples WHERE platform=? AND game_id=?", *key):
                self.run("INSERT INTO samples(platform,game_id,ts,minutes_total) VALUES(?,?,?,?)", *key, since, total)
            self.record_total(*key, total + minutes, ts)

    def apply_running(
        self, platform: str, games: list[dict[str, Any]], ts: int, max_gap: int, device: str | None = "PC"
    ) -> int:
        """Count the time since the last look towards every game running now; returns whole minutes added.

        Seconds carry over between looks, and a gap longer than `max_gap` (Home Assistant was
        down, or the entity was unavailable) counts only `max_gap`.
        """
        with self.lock:
            seen = self.meta(f"{platform}_running", {})
            elapsed = min(max(ts - seen.get("at", ts), 0), max_gap)
            carry: dict[str, int] = seen.get("carry", {})
            added = 0
            for game in games:
                key = (platform, game["id"])
                self.upsert_game(*key, name=game["name"], devices=[device] if device else None, last_played=ts)
                seconds = carry.get(game["id"], 0) + elapsed
                whole, carry[game["id"]] = divmod(seconds, 60)
                if not whole:
                    continue
                self.add_minutes(*key, whole, ts, ts - seconds)
                added += whole
            running = {g["id"] for g in games}
            self.set_meta(f"{platform}_running", {"at": ts, "carry": {k: v for k, v in carry.items() if k in running}})
        return added

    def apply_usage(
        self, platform: str, games: list[dict[str, Any]], ts: int, device: str
    ) -> tuple[dict[str, Any] | None, int]:
        """Today's minutes per game, a count that starts again each day.

        Growth since the last report is added to the game's lifetime total and placed just before
        `ts`. Returns the game that grew most (being played) and when any game last grew.
        """
        day = self.day_of(ts)
        with self.lock:
            seen = self.meta(f"{platform}_usage", {})
            earlier = seen.get("minutes", {}) if seen.get("day") == day else {}
            since = seen["at"] if seen.get("day") == day else self.day_start(day)
            grew_at = seen.get("grew_at", 0)
            playing, most = None, 0
            for game in games:
                self.upsert_game(
                    platform,
                    game["id"],
                    name=game["name"],
                    cover_urls=[game["image"]] if game["image"] else None,
                    devices=[device],
                )
                gained = game["minutes"] - earlier.get(game["id"], 0)
                if gained <= 0:
                    continue
                # The first reading counts too: from the previous report (or midnight).
                self.add_minutes(platform, game["id"], gained, ts, since)
                self.upsert_game(platform, game["id"], last_played=ts)
                grew_at = ts
                if gained > most:
                    playing, most = game, gained
            minutes = {**earlier, **{g["id"]: max(g["minutes"], earlier.get(g["id"], 0)) for g in games}}
            self.set_meta(f"{platform}_usage", {"day": day, "at": ts, "minutes": minutes, "grew_at": grew_at})
        return playing, grew_at

    def import_daily_history(
        self, platform: str, games: list[dict[str, Any]], device: str, ts: int, source: str
    ) -> int:
        """Minutes per game per day from before tracking began; returns the minutes added.

        Only days before the platform's first reading are added, and never a day already recorded.
        Each game's lifetime total, and every reading of it, grows by what was added, so counting
        from later readings goes on unchanged.
        """
        with self.lock:
            first = self.one("SELECT MIN(ts) t FROM samples WHERE platform=?", platform) or {}
            before = self.day_of(first.get("t") or ts)
            added_total = 0
            for game in games:
                key = (platform, game["id"])
                known = {r["day"] for r in self.q("SELECT day FROM daily WHERE platform=? AND game_id=?", *key)}
                days = {d: m for d, m in game["days"].items() if d < before and d not in known and m > 0}
                if not days:
                    continue
                self.upsert_game(
                    *key,
                    name=game["name"],
                    cover_urls=[game["image"]] if game["image"] else None,
                    devices=[device],
                )
                self.run(  # midday of the last day played, unless play was seen since
                    "UPDATE games SET last_played=MAX(COALESCE(last_played,0),?) WHERE platform=? AND game_id=?",
                    self.day_start(max(days)) + 12 * 3600,
                    *key,
                )
                self.db.executemany(
                    "INSERT INTO daily(platform, game_id, day, minutes, source) VALUES(?,?,?,?,?)",
                    [(*key, d, m, source) for d, m in days.items()],
                )
                added = sum(days.values())
                self.run("UPDATE samples SET minutes_total=minutes_total+? WHERE platform=? AND game_id=?", added, *key)
                if not self.one("SELECT 1 FROM samples WHERE platform=? AND game_id=?", *key):
                    self.run("INSERT INTO samples(platform,game_id,ts,minutes_total) VALUES(?,?,?,?)", *key, ts, added)
                self.run(
                    "UPDATE games SET minutes_total=COALESCE(minutes_total,0)+? WHERE platform=? AND game_id=?",
                    added,
                    *key,
                )
                added_total += added
            return added_total

    def apply_playnite(self, games: list[dict[str, Any]], ts: int, stopped_id: str | None = None) -> int:
        """Playnite games among the PC games: names, launcher, last played and lifetime minutes.

        A game's first play time is its baseline; growth after it is placed just before `ts`.
        """
        with self.lock:
            for game in games:
                key = (PC, PLAYNITE_PREFIX + game["id"].lower())
                self.upsert_game(*key, name=game["name"], devices=[game["source"]] if game.get("source") else None)
                if game.get("last_played"):
                    self.run(
                        "UPDATE games SET last_played=MAX(COALESCE(last_played,0),?) WHERE platform=? AND game_id=?",
                        game["last_played"],
                        *key,
                    )
                if game.get("minutes") is not None:
                    self.record_total(*key, game["minutes"], ts)
            if stopped_id is not None:
                # The following PC poll closes the session and fires its event. Keep the
                # time between the last poll and the stop, even for a very short game.
                self.run(
                    "UPDATE sessions SET end=? WHERE platform=? AND game_id=? AND open=1 AND end<?",
                    ts,
                    PC,
                    stopped_id,
                    ts,
                )
        return len(games)

    def apply_retro_titles(self, titles: list[dict[str, Any]]) -> int:
        """RetroAchievements games: names, icons, consoles, achievements earned and possible, and last played."""
        with self.lock:
            for title in titles:
                self.upsert_game(
                    RETRO,
                    title["game_id"],
                    name=title["name"],
                    cover_urls=title["cover"] or None,
                    devices=title["devices"] or None,
                    ach_unlocked=title["achievements"],
                    ach_total=title["total"],
                )
                if title["last_played"]:
                    self.run(
                        "UPDATE games SET last_played=MAX(COALESCE(last_played,0),?) WHERE platform=? AND game_id=?",
                        title["last_played"],
                        RETRO,
                        title["game_id"],
                    )
        return len(titles)

    def game_name(self, platform: str, game_id: str) -> str | None:
        """A known game's name."""
        row = self.one("SELECT name FROM games WHERE platform=? AND game_id=?", platform, game_id)
        return row["name"] if row else None

    def psn_achievement_queue(self, limit: int, platform: str = PSN) -> list[dict[str, Any]]:
        """Games whose trophies or achievements are missing or older than their last play, most recent first."""
        return self.q(
            "SELECT game_id, CAST(COALESCE(last_played,0) AS TEXT) AS sig FROM games WHERE platform=? "
            "AND (ach_sig IS NULL OR ach_sig != CAST(COALESCE(last_played,0) AS TEXT)) "
            "ORDER BY last_played DESC LIMIT ?",
            platform,
            limit,
        )

    def xbox_minute_ids(self, since: int) -> list[str]:
        """Xbox titles played since `since`, most recent first."""
        return [
            r["game_id"]
            for r in self.q(
                "SELECT game_id FROM games WHERE platform=? AND COALESCE(last_played,0)>=? ORDER BY last_played DESC",
                XBOX,
                since,
            )
        ]

    def apply_totals(self, platform: str, totals: dict[str, int], ts: int) -> int:
        """Lifetime minutes for known games; returns how many were stored."""
        stored = 0
        with self.lock:
            for game_id, minutes in totals.items():
                if self.one("SELECT 1 FROM games WHERE platform=? AND game_id=?", platform, game_id):
                    if self.record_total(platform, game_id, minutes, ts) > 0:
                        self.upsert_game(platform, game_id, last_played=ts)
                    stored += 1
        return stored

    def xbox_achievement_queue(self, limit: int) -> list[dict[str, Any]]:
        """Xbox titles whose unlocked count or gamerscore changed since their last sync."""
        rows = self.q(
            "SELECT game_id, devices, ach_unlocked, score_unlocked FROM games WHERE platform=? "
            "AND (COALESCE(ach_total,0)>0 OR COALESCE(ach_unlocked,0)>0) "
            "AND (ach_sig IS NULL OR ach_sig != (COALESCE(ach_unlocked,0)||'/'||COALESCE(score_unlocked,0))) "
            "ORDER BY COALESCE(ach_unlocked,0)>0 DESC, ach_synced_at IS NOT NULL, minutes_total DESC, "
            "last_played DESC LIMIT ?",
            XBOX,
            limit,
        )
        for row in rows:
            devices = json.loads(row["devices"] or "[]")
            row["x360"] = bool(devices) and all(d.lower() == "xbox360" for d in devices)
            row["sig"] = f"{row['ach_unlocked'] or 0}/{row['score_unlocked'] or 0}"
        return rows

    def epic_named(self) -> set[str]:
        """Epic games that already have a catalog name."""
        return {r["game_id"] for r in self.q("SELECT game_id FROM games WHERE platform=? AND name IS NOT NULL", EPIC)}

    def _measured(self, key: tuple[str, str], until: int) -> dict[str, float]:
        """Seconds already accounted for, using raw intervals so corrections stay excluded."""
        days = {
            row["day"]: row["minutes"] * 60
            for row in self.q(
                "SELECT day, minutes FROM daily WHERE platform=? AND game_id=? AND day<?", *key, self.day_of(until)
            )
        }
        sessions: dict[str, float] = {}
        for s in self.q(
            "SELECT start,end FROM sessions WHERE platform=? AND game_id=? AND start<? AND end>start", *key, until
        ):
            cursor, end = s["start"], min(s["end"], until)
            while cursor < end:
                local = datetime.fromtimestamp(cursor, self.tz)
                day = local.date().isoformat()
                stop = min(end, self.day_start((local.date() + timedelta(days=1)).isoformat()))
                sessions[day] = sessions.get(day, 0) + stop - cursor
                days[day] = max(days.get(day, 0), sessions[day])
                cursor = stop
        return days

    def import_days(
        self,
        rows: list[list[Any]],
        player: str,
        platforms: set[str],
        expected: str | None = None,
        *,
        limit_steam: bool = False,
    ) -> dict[str, Any]:
        """Preview or atomically date existing lifetime time. Never add to a store total."""
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            result, pending = self._plan_days(rows, platforms, limit_steam)
            revision = sha256(
                json.dumps([player, sorted(rows), limit_steam, pending, result], sort_keys=True).encode()
            ).hexdigest()
            if expected is None:
                return {**result, "revision": revision}
            if expected != revision:
                return {"conflict": True}
            if pending:
                self.db.executemany(
                    "INSERT INTO daily(platform,game_id,day,minutes,source) VALUES(?,?,?,?, 'pc_history')", pending
                )
                self.rebuild_estimates()
            return result

    def _plan_days(
        self, rows: list[list[Any]], platforms: set[str], limit_steam: bool
    ) -> tuple[dict[str, Any], list[tuple[str, str, str, float]]]:
        pending: list[tuple[str, str, str, float]] = []
        sample = []
        candidates = []
        existing = unknown = over_budget = total = 0
        replay = self.meta("steam_replay") or {}
        for key, group in groupby(sorted(rows), key=lambda row: (row[0], row[1])):
            platform, game_id = key
            game = self.one("SELECT name, minutes_total, last_played FROM games WHERE platform=? AND game_id=?", *key)
            first = self.one(
                "SELECT ts,minutes_total FROM samples WHERE platform=? AND game_id=? ORDER BY ts LIMIT 1", *key
            )
            if platform not in platforms or not game or not first:
                unknown += len(list(group))
                continue
            start = self.day_of(first["ts"])
            before = self._measured(key, first["ts"])
            measured = self._measured(key, now() + 86400)
            remaining = min(
                first["minutes_total"] * 60 - sum(before.values()),
                (game["minutes_total"] or 0) * 60 - sum(measured.values()),
            )
            limits: dict[str, float] = {}
            if platform == STEAM:
                for year, data in replay.items():
                    limits[year] = (data.get("year") or {}).get(game_id, math.inf)
                    for month, pair in (data.get("months") or {}).get(game_id, {}).items():
                        limits[month] = pair[0]
                for day, value in measured.items():
                    for period in (day[:4], day[:7]):
                        limits[period] = limits.get(period, math.inf) - value
            entries = list(group)
            for _, _, day, seconds in entries:
                if day >= start or day in measured:
                    existing += 1
                    continue
                periods = (day[:4], day[:7])
                replay_limit = min(limits.get(p, math.inf) for p in periods)
                if seconds > min(remaining, replay_limit) + 1e-6:
                    # A lone Steam day can exceed a whole-minute lifetime reading by a few seconds.
                    # Offer a separate preview. Never silently round down or spread time across days.
                    if (
                        platform == STEAM
                        and len(entries) == 1
                        and not measured
                        and not accounting.excluded(platform, game_id, game["name"])
                        and game["last_played"]
                        and self.day_of(game["last_played"]) == day
                        and 60 <= remaining == first["minutes_total"] * 60 == game["minutes_total"] * 60
                        and 0 < seconds - remaining < 60
                        and seconds <= replay_limit
                    ):
                        candidates.append(
                            {
                                "id": game_id,
                                "name": game["name"] or game_id,
                                "day": day,
                                "logged": seconds,
                                "seconds": int(remaining),
                            }
                        )
                    else:
                        over_budget += 1
                        continue
                    if not limit_steam:
                        over_budget += 1
                        continue
                    seconds = int(remaining)
                for p in periods:
                    limits[p] = limits.get(p, math.inf) - seconds
                remaining -= seconds
                total += seconds
                measured[day] = seconds
                pending.append((platform, game_id, day, seconds / 60))
                sample.append({"platform": platform, "name": game["name"] or game_id, "day": day, "seconds": seconds})
        return {
            "added": len(pending),
            "seconds": total,
            "existing": existing,
            "unknown": unknown,
            "over_budget": over_budget,
            "steam_limits": candidates,
            "sample": sample[:10],
        }, pending

    # ---- estimates --------------------------------------------------------------------
    def rebuild_estimates(self) -> int:
        """Place pre-tracking lifetime minutes on days with evidence; return rows written."""
        with self.lock:
            rows, undated, replay_years = self._estimate_rows()
            self.db.execute("SAVEPOINT estimates")
            try:
                self.db.execute("DELETE FROM estimates")
                self.db.executemany("INSERT INTO estimates(platform,game_id,day,minutes,kind) VALUES(?,?,?,?,?)", rows)
                self.db.execute("RELEASE estimates")
            except sqlite3.Error:
                self.db.execute("ROLLBACK TO estimates")
                self.db.execute("RELEASE estimates")
                raise
            self.set_meta(
                "estimate_info",
                {
                    "undated": {k: round(v) for k, v in undated.items()},
                    "minutes": round(sum(r[3] for r in rows if r[4] == "evidence")),
                    "replay_minutes": round(sum(r[3] for r in rows if r[4] == "month")),
                    "replay_years": sorted(replay_years),
                    "built": now(),
                },
            )
            return len(rows)

    def _estimate_rows(self) -> tuple[list[tuple[Any, ...]], dict[str, float], set[str]]:
        snapshot = self.meta("steam_2w_snapshot") or {}
        replay = self.meta("steam_replay") or {}
        replay_months: dict[str, dict[str, list[int]]] = {}
        replay_year: dict[str, dict[str, int]] = {}
        for year, data in replay.items():
            for appid, months in (data.get("months") or {}).items():
                replay_months.setdefault(appid, {}).update(months)
            for appid, seconds in (data.get("year") or {}).items():
                replay_year.setdefault(appid, {})[year] = seconds
        unlocks: dict[tuple[str, str], dict[str, int]] = {}
        for row in self.q(
            "SELECT platform, game_id, unlocked_at FROM achievements WHERE unlocked=1 AND unlocked_at>?",
            MIN_VALID_TS,
        ):
            per = unlocks.setdefault((row["platform"], row["game_id"]), {})
            day = self.day_of(row["unlocked_at"])
            per[day] = per.get(day, 0) + 1
        rows: list[tuple[Any, ...]] = []
        undated: dict[str, float] = {}
        for game in self.q("SELECT platform, game_id, last_played FROM games WHERE minutes_total>0"):
            key = (game["platform"], game["game_id"])
            first = self.one(
                "SELECT ts, minutes_total FROM samples WHERE platform=? AND game_id=? ORDER BY ts LIMIT 1", *key
            )
            if not first or not first["minutes_total"]:
                continue
            game_rows, rest = self._estimate_game(
                game, first, unlocks.get(key, {}), snapshot, replay_months, replay_year, set(replay)
            )
            rows += game_rows
            if rest >= 1:
                undated[game["platform"]] = undated.get(game["platform"], 0) + rest
        return rows, undated, set(replay)

    def _estimate_game(
        self,
        game: dict[str, Any],
        first: dict[str, Any],
        unlock_days: dict[str, int],
        snapshot: dict[str, Any],
        replay_months: dict[str, dict[str, list[int]]],
        replay_year: dict[str, dict[str, int]],
        replay_years: set[str],
    ) -> tuple[list[tuple[Any, ...]], float]:
        key = (game["platform"], game["game_id"])
        t0 = first["ts"]
        t0_day = self.day_of(t0)
        measured = self._measured(key, t0)
        real_days = set(measured)
        left = first["minutes_total"] - sum(measured.values()) / 60
        if left < 1:
            return [], 0.0
        steam = game["platform"] == STEAM
        all_anchors = {d: n for d, n in unlock_days.items() if d < t0_day}
        last_played = game["last_played"]
        if last_played and last_played < t0:
            all_anchors.setdefault(self.day_of(last_played), 1)
        anchors = {d: n for d, n in all_anchors.items() if not (steam and d[:4] in replay_years)}
        months = replay_months.get(game["game_id"], {}) if steam else {}
        placed: list[tuple[Any, ...]] = []
        unplaced = 0.0  # Replay time known to belong to a month or year but too thin to place on days
        # Steam Replay: exact totals per month; only the days inside a month are estimated.
        for year_month, (seconds, sessions) in months.items():
            low, high = month_bounds(year_month)
            if high >= t0_day:
                continue  # tracking covers the month it started in
            tracked = sum(v for d, v in measured.items() if low <= d <= high) / 60
            want = min(left, seconds / 60 - tracked)
            if want < 1:
                continue
            part, _rest = distribute(
                want,
                {d: n for d, n in all_anchors.items() if low <= d <= high},
                real_days,
                window=(low, high),
                day_cap=REPLAY_DAY_CAP,
                max_days=sessions or None,  # play on about as many days as the month had sessions
            )
            kept = [(*key, d, m, "month") for d, m in part.items() if m >= 0.5]
            placed += kept
            left -= want
            unplaced += want - sum(r[3] for r in kept)
        # The rest of each Replay year: its total is exact, its months are not.
        month_days = {d for ym in months for d in iter_days(*month_bounds(ym))}
        for year, seconds in (replay_year.get(game["game_id"], {}) if steam else {}).items():
            low, high = f"{year}-01-01", min(f"{year}-12-31", self.day_of(t0 - 86400))
            outside = sum(v for d, v in measured.items() if low <= d <= high and d not in month_days)
            want = min(left, (seconds - outside - sum(v[0] for ym, v in months.items() if ym.startswith(year))) / 60)
            if want < 1 or low > high:
                continue
            in_year = {d: n for d, n in all_anchors.items() if low <= d <= high}
            excluded = real_days | month_days
            part, rest = distribute(want, in_year, excluded) if len(in_year) >= 2 else ({}, want)
            if rest >= 1:  # no usable evidence that year: spread across it
                more, rest = distribute(rest, in_year, excluded | set(part), window=(low, high))
                part.update(more)
            kept = [(*key, d, m, "evidence") for d, m in part.items() if m >= 0.5]
            placed += kept
            left -= want
            unplaced += want - sum(r[3] for r in kept)
        taken = {r[2] for r in placed}
        estimate: dict[str, float] = {}
        recent = (snapshot.get("games") or {}).get(game["game_id"]) if steam else None
        if recent and snapshot.get("ts"):
            high = self.day_of(min(last_played, t0)) if last_played and last_played < t0 else self.day_of(t0 - 86400)
            low = self.day_of(snapshot["ts"] - 13 * 86400)
            in_window = sum(v for d, v in measured.items() if low <= d <= t0_day) / 60
            want = min(left, max(0, recent - in_window))
            if low <= high and want >= 1:
                part, rest = distribute(want, anchors, real_days | taken, window=(low, high))
                estimate.update(part)
                left -= want - rest
        part, rest = distribute(left, anchors, real_days | set(estimate) | taken)
        for day, minutes in part.items():
            estimate[day] = estimate.get(day, 0) + minutes
        placed += [(*key, d, m, "evidence") for d, m in estimate.items() if m >= 0.5]
        return placed, rest + unplaced

    # ---- read models ------------------------------------------------------------------
    def daily(
        self, days: int, estimates: bool = True, at: float | None = None, *, raw: bool = False
    ) -> list[dict[str, Any]]:
        """Measured game time by local day, optionally including separate estimates."""
        today = datetime.fromtimestamp(at or now(), self.tz).date()
        return accounting.daily(
            self, (today - timedelta(days=days - 1)).isoformat(), today.isoformat(), estimates, raw=raw
        )

    def adjustments(self, days: int) -> list[dict[str, Any]]:
        """Excluded apps and simultaneous play, using the same local dates as daily()."""
        today = datetime.fromtimestamp(now(), self.tz).date()
        first = today - timedelta(days=days - 1)
        result: list[dict[str, Any]] = []
        accounting.daily(self, first.isoformat(), today.isoformat(), True, adjustments=result)
        return result

    @staticmethod
    def game_view(game: dict[str, Any]) -> dict[str, Any]:
        """A game as the panel sees it."""
        return {
            "platform": game["platform"],
            "id": game["game_id"],
            "name": game["name"],
            "minutes": game["minutes_total"] or 0,
            "last_played": game["last_played"],
            "ach_unlocked": game["ach_unlocked"],
            "ach_total": game["ach_total"],
            "score_unlocked": game["score_unlocked"],
            "score_total": game["score_total"],
            "devices": json.loads(game["devices"] or "[]"),
            "cover": json.loads(game["cover_urls"] or "[]"),
            "hero": json.loads(game["hero_urls"] or "[]"),
        }

    def games(self) -> list[dict[str, Any]]:
        """Every game, most recently played first, with the player's own status and any known genres."""
        notes = {
            (r["platform"], r["game_id"]): r
            for r in self.q("SELECT status, price, currency, platform, game_id FROM game_notes")
        }
        releases: dict[str, str] = {}
        genres = self.known_genres(releases)
        return [
            {
                **self.game_view(g),
                "excluded": accounting.excluded(g["platform"], g["game_id"], g["name"]),
                "status": notes.get((g["platform"], g["game_id"]), {}).get("status"),
                "price": notes.get((g["platform"], g["game_id"]), {}).get("price"),
                "currency": notes.get((g["platform"], g["game_id"]), {}).get("currency"),
                "first_seen": g["first_seen"],
                "release_date": releases.get(f"{g['platform']}:{g['game_id']}"),
                "genres": genres.get(f"{g['platform']}:{g['game_id']}", []),
            }
            for g in self.q("SELECT * FROM games ORDER BY COALESCE(last_played,0) DESC, minutes_total DESC")
        ]

    def known_genres(self, releases: dict[str, str] | None = None) -> dict[str, list[str]]:
        """Genres from the store details fetched so far, by "platform:game_id"."""
        out: dict[str, list[str]] = {}
        for row in self.q("SELECT key, value FROM cache WHERE key LIKE 'details:%'"):
            value = json.loads(row["value"])
            if not isinstance(value, dict):
                continue
            if releases is not None and isinstance(value.get("release_date"), str):
                releases[row["key"][len("details:") :]] = value["release_date"]
            names = value.get("genres")
            if isinstance(names, list):
                out[row["key"][len("details:") :]] = [n for n in names if isinstance(n, str)][:6]
        return out

    def genre_queue(self, platforms: tuple[str, ...], limit: int, tried_before: int) -> list[dict[str, Any]]:
        """Played games on these platforms without store details, most played first.

        A game looked up since `tried_before` waits, so one without a store page does not block the rest.
        """
        if not platforms:
            return []
        marks = ",".join("?" * len(platforms))
        return self.q(
            f"SELECT platform, game_id FROM games WHERE platform IN ({marks}) AND minutes_total>0 "  # noqa: S608
            "AND NOT EXISTS (SELECT 1 FROM cache WHERE key='details:'||games.platform||':'||games.game_id) "
            "AND NOT EXISTS (SELECT 1 FROM cache WHERE key='tried:'||games.platform||':'||games.game_id "
            "AND fetched_at>?) ORDER BY minutes_total DESC LIMIT ?",
            *platforms,
            tried_before,
            limit,
        )

    def year_mix(
        self, at: float | None = None, *, review: int | None = None, credits: Iterable[dict[str, Any]] = ()
    ) -> list[dict[str, Any]]:
        """Minutes per platform by genre and time of day for a recap or the last two years.

        A game's minutes are shared evenly between its genres; games without known genres count as
        unknown. Times of day come from sessions (tracked or imported), split at each clock hour.
        """
        local = datetime.fromtimestamp(at or now(), self.tz)
        years = (review,) if review is not None else (local.year, local.year - 1)
        first = date(years[-1], 1, 1)
        until = min(local.timestamp(), self.day_start(f"{years[0] + 1}-01-01"))
        genres = self.known_genres()
        out: dict[int, dict[str, Any]] = {y: {"year": y, "genres": {}, "unknown": {}, "tod": {}} for y in years}
        last = min(local.date(), date(years[0], 12, 31))
        for row in [*accounting.daily(self, first.isoformat(), last.isoformat(), False), *credits]:
            year = out[int((row.get("month") or row["day"])[:4])]
            names = genres.get(f"{row['platform']}:{row['id']}")
            if not names:
                unknown = year["unknown"]
                unknown[row["platform"]] = round(unknown.get(row["platform"], 0) + row["minutes"], 1)
                continue
            mine = year["genres"].setdefault(row["platform"], {})
            for name in names:
                mine[name] = round(mine.get(name, 0) + row["minutes"] / len(names), 1)
        for s in accounting.sessions(self, self.day_start(first.isoformat()), int(until)):
            if s["excluded"]:
                continue
            t, end = s["credited_start"], s["end"]
            while t < end:
                moment = datetime.fromtimestamp(t, self.tz)
                stop = min(end, int(moment.replace(minute=0, second=0).timestamp()) + 3600)
                tod = out[moment.year]["tod"].setdefault(s["platform"], {})
                part = time_of_day(moment.hour)
                tod[part] = round(tod.get(part, 0) + (stop - t) / 60, 1)
                t = stop
        return [out[y] for y in years]

    def search_achievements(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        """Achievements whose name or description contains the query (unlocked first, then the rarest)."""
        pattern = "%" + query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        return self.q(
            "SELECT a.platform, a.game_id, a.ach_id, a.name, a.description, a.icon_url, a.unlocked, a.unlocked_at, "
            "a.rarity, a.tier, g.name AS game FROM achievements a JOIN games g "
            "ON g.platform=a.platform AND g.game_id=a.game_id "
            "WHERE a.name LIKE ? ESCAPE '\\' OR a.description LIKE ? ESCAPE '\\' "
            "ORDER BY a.unlocked DESC, COALESCE(a.rarity, 101), a.name LIMIT ?",
            pattern,
            pattern,
            limit,
        )

    # ---- the player's own notes ----------------------------------------------------
    def notes(self, platform: str, game_id: str) -> dict[str, Any] | None:
        """Status, rating, notes and price paid for one game, or None."""
        return self.one(
            "SELECT status, rating, notes, price, updated, currency FROM game_notes WHERE platform=? AND game_id=?",
            platform,
            game_id,
        )

    def update_notes(self, platform: str, game_id: str, **changes: Any) -> dict[str, Any] | None:
        """Change some of one game's notes and keep the rest, as one step."""
        with self.lock:
            current = self.notes(platform, game_id) or {"status": None, "rating": None, "notes": "", "price": None}
            merged = {**current, **changes}
            return self.set_notes(
                platform,
                game_id,
                merged["status"],
                merged["rating"],
                merged["notes"] or "",
                merged["price"],
                merged.get("currency"),
            )

    def set_backlog_state(self, platform: str, game_id: str, done: bool | None, notes: str | None) -> None:
        """Check a game off (Beaten, or 100% kept) or put it back in the backlog; None leaves that part alone."""
        with self.lock:
            changes: dict[str, Any] = {}
            if done is not None:
                status = (self.notes(platform, game_id) or {}).get("status")
                changes["status"] = (status if status in ("beaten", "completed") else "beaten") if done else "backlog"
            if notes is not None:
                changes["notes"] = notes
            if changes:
                self.update_notes(platform, game_id, **changes)

    def backlog(self) -> list[dict[str, Any]]:
        """Games in the backlog (most recently added first), then those beaten or completed."""
        return self.q(
            "SELECT n.platform, n.game_id, g.name, n.status, n.notes FROM game_notes n JOIN games g "
            "ON g.platform=n.platform AND g.game_id=n.game_id WHERE n.status IN ('backlog','beaten','completed') "
            "ORDER BY n.status!='backlog', COALESCE(n.status_since, n.updated) DESC, g.name"
        )

    def find_games(self, name: str, limit: int = 20) -> list[dict[str, Any]]:
        """Library games named exactly so (ignoring case), or else those whose name contains it; most played first."""
        key = name.casefold()
        games = self.q(
            "SELECT platform, game_id, name FROM games WHERE name IS NOT NULL ORDER BY minutes_total DESC, name"
        )
        exact = [g for g in games if g["name"].casefold() == key]
        return exact or [g for g in games if key in g["name"].casefold()][:limit]

    def set_notes(
        self,
        platform: str,
        game_id: str,
        status: str | None,
        rating: int | None,
        notes: str,
        price: float | None,
        currency: str | None = None,
    ) -> dict[str, Any] | None:
        """Replace one game's notes; with nothing left in them, remove them."""
        if status is None and rating is None and not notes and price is None:
            self.run("DELETE FROM game_notes WHERE platform=? AND game_id=?", platform, game_id)
            return None
        ts = now()
        self.run(
            "INSERT INTO game_notes(platform, game_id, status, rating, notes, price, currency, updated, status_since) "
            "VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(platform, game_id) DO UPDATE SET status=excluded.status, "
            "rating=excluded.rating, notes=excluded.notes, price=excluded.price, "
            "currency=excluded.currency, updated=excluded.updated, "
            # A status kept keeps its date: the backlog lists games by when they were added to it.
            "status_since=CASE WHEN game_notes.status IS excluded.status THEN game_notes.status_since "
            "ELSE excluded.status_since END",
            platform,
            game_id,
            status,
            rating,
            notes,
            price,
            currency if price is not None else None,
            ts,
            ts,
        )
        return self.notes(platform, game_id)

    def live(self) -> list[dict[str, Any]]:
        """Open sessions seen in the last few minutes."""
        return self.q(
            "SELECT platform, game_id, name, start, end, device FROM sessions "
            "WHERE open=1 AND end>=? ORDER BY start DESC",
            now() - LIVE_WINDOW,
        )

    def records_summary(self) -> dict[str, Any] | None:
        """Records and milestones as last checked, with only the highest milestone in one game."""
        seen = self.meta("records")
        if not seen:
            return None
        milestones = dict(seen.get("milestones") or {})
        games = milestones.pop("game_hours", {}) or {}
        top = max(games.values(), key=lambda g: (g["level"], g["game"] or ""), default=None)
        return {"records": seen.get("records") or {}, "milestones": milestones, "top_game": top}

    def summary(self) -> dict[str, Any]:
        """Profiles, live sessions, last played game, totals and estimate notes."""
        last = self.one(
            "SELECT platform, game_id, name, last_played FROM games WHERE last_played IS NOT NULL "
            "ORDER BY last_played DESC LIMIT 1"
        )
        last_session = self.one(
            "SELECT platform, game_id, name, end AS last_played FROM play_sessions ORDER BY end DESC LIMIT 1"
        )
        if last_session and (not last or last_session["last_played"] > (last["last_played"] or 0)):
            last = last_session
        totals = (
            self.one(
                "SELECT SUM(minutes_total) m, COUNT(*) n, SUM(CASE WHEN minutes_total>0 THEN 1 ELSE 0 END) p FROM games"
            )
            or {}
        )
        tracking = self.one("SELECT MIN(ts) t FROM samples") or {}
        return {
            "now": now(),
            "tz": str(self.tz),
            "profiles": self.profiles(),
            "live": self.live(),
            "last": last,
            "idle": self.meta("steam_idle"),
            "screen_time": self.screen_time_status(),
            "tracking_since": tracking.get("t"),
            "pc_history": self.q(
                "SELECT platform,day,COUNT(*) AS games, ROUND(SUM(minutes)*60) AS seconds FROM daily "
                "WHERE source='pc_history' AND minutes>=0.5 GROUP BY platform,day ORDER BY day"
            ),
            "history_years": sorted(
                {
                    int(r["year"])
                    for r in self.q(
                        "SELECT DISTINCT SUBSTR(day,1,4) AS year FROM daily WHERE minutes>=0.5 "
                        "UNION SELECT DISTINCT SUBSTR(day,1,4) FROM estimates WHERE minutes>=0.5"
                    )
                    if r["year"].isdigit() and 2000 <= int(r["year"]) <= 2100
                }
                | {
                    datetime.fromtimestamp(r[k], self.tz).year
                    for r in self.q("SELECT start,end FROM play_sessions WHERE end>start")
                    for k in ("start", "end")
                }
                | {int(y) for y, d in self.meta("steam_replay", {}).items() if d.get("verified") and d["months"]},
                reverse=True,
            ),
            "estimates": self.meta("estimate_info"),
            "steam_streaks": self.meta("steam_streaks", []),
            "records": self.records_summary(),
            "rarest": self.q(
                "SELECT * FROM (SELECT a.platform, a.game_id, a.ach_id, a.name, a.unlocked_at, a.rarity, "
                "a.icon_url, g.name AS game, ROW_NUMBER() OVER (PARTITION BY a.platform ORDER BY a.rarity, "
                "a.unlocked_at DESC, a.game_id, a.ach_id) AS rank FROM achievements a "
                "JOIN games g USING(platform, game_id) "
                "WHERE a.unlocked=1 AND a.rarity IS NOT NULL) WHERE rank<=6 ORDER BY rarity, rank"
            ),
            "goals": self.current_goals(),
            "mix": self.year_mix(),
            "devices": self.devices(365),
            "totals": {
                "minutes": totals.get("m") or 0,
                "games": totals.get("n") or 0,
                "played": totals.get("p") or 0,
                "achievements": (self.one("SELECT COUNT(*) n FROM achievements WHERE unlocked=1") or {}).get("n", 0),
            },
        }

    def week_report(self, weeks_ago: int = 1, at: float | None = None) -> dict[str, Any]:
        """Play time, top games, busiest day and unlocks of one Monday-to-Sunday week (0: the week of `at`, now)."""
        at = at or now()
        today = datetime.fromtimestamp(at, self.tz).date()
        start = today - timedelta(days=today.weekday() + 7 * weeks_ago)
        end = start + timedelta(days=6)
        report = self.period_report(start, end, start - timedelta(days=7), at)
        return {"week_start": start.isoformat(), "week_end": end.isoformat(), **report}

    def month_report(self, months_ago: int = 1, at: float | None = None) -> dict[str, Any]:
        """The week report's figures for one calendar month (0: the month of `at`, now) and its first-played games."""
        at = at or now()
        today = datetime.fromtimestamp(at, self.tz).date()
        index = today.year * 12 + today.month - 1 - months_ago
        start = date(index // 12, index % 12 + 1, 1)
        end = date((index + 1) // 12, (index + 1) % 12 + 1, 1) - timedelta(days=1)
        before = date((index - 1) // 12, (index - 1) % 12 + 1, 1)
        report = self.period_report(start, end, before, at)
        rows = accounting.daily(self, start.isoformat(), end.isoformat(), False)
        new_games = accounting.first_games(self, start.isoformat(), end.isoformat(), rows)
        return {
            "month": start.strftime("%Y-%m"),
            "month_start": start.isoformat(),
            "month_end": end.isoformat(),
            **report,
            "new_games": new_games[:10],
            "new_games_count": len(new_games),
        }

    def _replay_credits(self) -> list[dict[str, Any]]:
        """Reconcile the whole archive before selecting a year. Never synthesize a date."""
        months: dict[str, dict[str, int]] = {}
        for year, data in self.meta("steam_replay", {}).items():
            if data.get("verified"):
                for app, entries in data["months"].items():
                    months.setdefault(app, {}).update({m: pair[0] for m, pair in entries.items() if m[:4] == year})
        credits = []
        for app, totals in months.items():
            game = self.one(
                "SELECT g.name,g.minutes_total,s.ts,s.minutes_total AS baseline FROM games g "
                "JOIN samples s USING(platform,game_id) WHERE g.platform=? AND g.game_id=? ORDER BY s.ts LIMIT 1",
                STEAM,
                app,
            )
            if not game or accounting.excluded(STEAM, app, game["name"]):
                continue
            # Raw session intervals reserve corrected and simultaneous seconds too.
            # A store delta and a log of the same play consume the budget only once.
            key = (STEAM, app)
            baseline = game["baseline"] * 60
            lifetime = game["minutes_total"] * 60
            measured = self._measured(key, now() + 86400)
            before = self._measured(key, game["ts"])
            left = min(baseline - sum(before.values()), lifetime - sum(measured.values()))
            initial = self.day_of(game["ts"])[:7]
            for month, seconds in sorted(totals.items()):
                # Later months are covered by polling. For the installation month
                # reserve all subsequent counter growth, including idle discounts.
                if month > initial:
                    continue
                tracked = sum(v for d, v in measured.items() if d[:7] == month)
                if month == initial:
                    cutoff = self.day_start(
                        (date.fromisoformat(month_bounds(month)[1]) + timedelta(days=1)).isoformat()
                    )
                    peak = self.q(
                        "SELECT MAX(minutes_total) m FROM samples WHERE platform=? AND game_id=? AND ts<?", *key, cutoff
                    )[0]
                    tracked = max(
                        tracked, peak["m"] * 60 - baseline + sum(v for d, v in before.items() if d[:7] == month)
                    )
                # Local midnight and UTC can straddle adjacent Replay buckets.
                # Reserve boundary-day excess only after its own month is covered.
                for adjacent in self._replay_edges(month):
                    outside = sum(v for d, v in measured.items() if d[:7] == adjacent[:7])
                    excess = max(0, outside - totals.get(adjacent[:7], 0))
                    tracked += min(excess, measured.get(adjacent, 0))
                added = min(seconds - tracked, left)
                if added >= 1:
                    credits.append(
                        {"platform": STEAM, "id": app, "name": game["name"], "month": month, "minutes": added / 60}
                    )
                    left -= added
        return credits

    def set_replay_exclusion(self, game_id: str, month: str, seconds: int, exclude: bool) -> bool:
        """Hold a disputed credit without changing the store or freeing budget in another year."""
        with self.lock:
            held = self.meta("replay_exclusions", {})
            key = f"{game_id}/{month}"
            if (key in held) == exclude or not any(
                r["id"] == game_id and r["month"] == month and round(r["minutes"] * 60) == seconds
                for r in self._replay_credits()
            ):
                return False
            if exclude:
                held[key] = True
            else:
                del held[key]
            self.set_meta("replay_exclusions", held)
            return True

    def _replay_edges(self, month: str) -> Iterable[str]:
        """Local dates outside this month which intersect its UTC interval."""
        low, high = month_bounds(month)
        for day, step in ((low, -1), (high, 1)):
            edge = date.fromisoformat(day) + timedelta(days=step)
            instant = datetime.fromisoformat(day).replace(tzinfo=UTC)
            if self.day_of(instant.timestamp() + (86399 if step > 0 else 0)) == edge.isoformat():
                yield edge.isoformat()

    def year_review(self, year: int, at: float | None = None) -> dict[str, Any]:
        """Measured dates and independently verified Steam month totals."""
        with self.lock:
            return self._year_review(year, at or now())

    def _year_review(self, year: int, at: float) -> dict[str, Any]:
        today = datetime.fromtimestamp(at, self.tz).date()
        start, end = date(year, 1, 1), min(date(year, 12, 31), today)
        first, last = start.isoformat(), end.isoformat()
        audit: dict[str, Any] = {}
        evidence = accounting.daily(self, first, last, True, audit=audit)
        rows = [r for r in evidence if not r.get("est")]
        archive = self._replay_credits()
        held = self.meta("replay_exclusions", {})
        available = [r for r in archive if first[:7] <= r["month"] <= last[:7]]
        audit["replay_months"] = [
            {
                "game_id": r["id"],
                "name": r["name"],
                "month": r["month"],
                "seconds": round(r["minutes"] * 60),
                "excluded": f"{r['id']}/{r['month']}" in held,
            }
            for r in sorted(available, key=lambda r: (r["month"], r["id"]))
        ]
        credits = [r for r in available if f"{r['id']}/{r['month']}" not in held]
        # A measured day, a boundary adjustment or a manual hold can consume
        # the whole month. Its daily distribution is still the same evidence.
        replay = self.meta("steam_replay", {}).get(str(year), {})
        known = replay.get("months", {}) if replay.get("verified") else {}
        estimates = [
            r
            for r in evidence
            if r.get("est") and not (r["platform"] == STEAM and r["day"][:7] in known.get(r["id"], {}))
        ]
        accounting.accuracy(self, first, last, audit, rows, estimates, credits)
        previous_end = date(year - 1, end.month, 28 if end.month == 2 and end.day == 29 else end.day)
        previous = accounting.daily(self, f"{year - 1}-01-01", previous_end.isoformat(), False)
        # A comparison ending mid-month cannot borrow the entire prior month.
        prior = [
            r
            for r in archive
            if r["month"][:4] == str(year - 1)
            and month_bounds(r["month"])[1] <= previous_end.isoformat()
            and f"{r['id']}/{r['month']}" not in held
        ]
        report = self._report(start, end, rows + credits, previous + prior, 5)
        months = [0.0] * 12
        days: dict[str, float] = {}
        for r in rows:
            months[int(r["day"][5:7]) - 1] += r["minutes"]
            days[r["day"]] = days.get(r["day"], 0) + r["minutes"]
        for r in credits:
            months[int(r["month"][5:]) - 1] += r["minutes"]
        prior_days: dict[str, float] = {}
        for r in previous:
            prior_days[r["day"]] = prior_days.get(r["day"], 0) + r["minutes"]
        streak = records.longest_streak({d for d, m in days.items() if m >= STREAK_MINUTES})
        mix = self.year_mix(at, review=year, credits=credits)[0]
        genres: dict[str, float] = {}
        tod: dict[str, float] = {}
        for by_genre in mix["genres"].values():
            for name, minutes in by_genre.items():
                genres[name] = genres.get(name, 0) + minutes
        for by_part in mix["tod"].values():
            for part, minutes in by_part.items():
                tod[part] = tod.get(part, 0) + minutes
        lo, hi = self.day_start(start.isoformat()), self.day_start((end + timedelta(days=1)).isoformat())
        rarest = self.one(
            "SELECT a.platform, a.game_id, a.name, a.rarity, g.name AS game FROM achievements a "
            "LEFT JOIN games g ON g.platform=a.platform AND g.game_id=a.game_id "
            "WHERE a.unlocked=1 AND a.unlocked_at>=? AND a.unlocked_at<? AND a.rarity IS NOT NULL "
            "AND NOT excluded_app(a.platform,a.game_id,g.name) ORDER BY a.rarity, a.unlocked_at LIMIT 1",
            lo,
            hi,
        )
        return {
            "year": year,
            "partial": end < date(year, 12, 31),
            **report,
            "estimated_minutes": round(audit["estimated_seconds"] / 60),
            "accuracy": audit,
            "months": [round(m) for m in months],
            # Keep the crossing date independent of rounded game and month totals.
            "story_seconds": {d: m * 60 for d, m in days.items()},
            "previous_story_seconds": {d: m * 60 for d, m in prior_days.items()},
            "longest_streak": {"days": streak[0], "ended": streak[1]} if streak else None,
            "genres": [
                {"name": n, "minutes": round(m)} for n, m in sorted(genres.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
            ],
            "time_of_day": max(tod, key=lambda k: tod[k]) if tod else None,
            "rarest": dict(rarest) if rarest else None,
            "new_games": len(accounting.first_games(self, first, last, rows)),
        }

    def period_report(self, start: date, end: date, before: date, at: float) -> dict[str, Any]:
        """Measured play during a week or month against its preceding period."""
        today = datetime.fromtimestamp(at, self.tz).date()
        rows = self.daily((today - before).days + 1, estimates=False, at=at)
        return self._report(
            start,
            end,
            [r for r in rows if start.isoformat() <= r["day"] <= end.isoformat()],
            [r for r in rows if r["day"] < start.isoformat()],
            3,
        )

    def _report(
        self, start: date, end: date, rows: list[dict[str, Any]], prior: list[dict[str, Any]], top: int
    ) -> dict[str, Any]:
        previous = sum(r["minutes"] for r in prior)
        platforms: dict[str, float] = {}
        games = accounting.ranked(rows)
        days: dict[str, float] = {}
        for r in rows:
            platforms[r["platform"]] = platforms.get(r["platform"], 0) + r["minutes"]
            if "day" in r:
                days[r["day"]] = days.get(r["day"], 0) + r["minutes"]
        lo, hi = self.day_start(start.isoformat()), self.day_start((end + timedelta(days=1)).isoformat())
        unlocks = self.one(
            "SELECT COUNT(*) n FROM achievements a LEFT JOIN games g USING(platform,game_id) "
            "WHERE a.unlocked=1 AND a.unlocked_at>=? AND a.unlocked_at<? "
            "AND NOT excluded_app(a.platform,a.game_id,g.name)",
            lo,
            hi,
        )
        longest = accounting.longest(self, lo, hi)
        busiest = max(days.items(), key=lambda kv: kv[1], default=None)
        monthly = sum(r["minutes"] for r in rows if "month" in r)
        total = max(int(bool(rows)), round(sum(days.values()) + monthly))
        previous_minutes = max(int(bool(prior)), round(previous))
        return {
            "minutes": total,
            "previous_minutes": previous_minutes,
            "change_minutes": total - previous_minutes,
            "days_played": len(days),
            "platforms": [
                {"platform": p, "minutes": round(m)} for p, m in sorted(platforms.items(), key=lambda kv: -kv[1])
            ],
            "top_games": [
                {"platform": g["platform"], "game_id": g["game_id"], "name": g["name"], "minutes": round(g["minutes"])}
                for g in games[:top]
            ],
            "busiest_day": {
                "day": busiest[0],
                "weekday": date.fromisoformat(busiest[0]).strftime("%A"),
                "minutes": round(busiest[1]),
            }
            if busiest
            else None,
            "achievements": (unlocks or {}).get("n", 0),
            "longest_session": {
                "platform": longest["platform"],
                "game_id": longest["game_id"],
                "name": longest["name"],
                "minutes": round((longest["end"] - longest["credited_start"]) / 60),
            }
            if longest
            else None,
        }

    def timeline(self) -> list[dict[str, Any]]:
        """Unlocks per platform per day."""
        counts: dict[tuple[str, str], int] = {}
        for row in self.q(
            "SELECT a.platform,a.unlocked_at FROM achievements a LEFT JOIN games g USING(platform,game_id) "
            "WHERE a.unlocked=1 AND a.unlocked_at>? "
            "AND NOT excluded_app(a.platform,a.game_id,g.name) ORDER BY a.unlocked_at",
            MIN_VALID_TS,
        ):
            key = (row["platform"], self.day_of(row["unlocked_at"]))
            counts[key] = counts.get(key, 0) + 1
        return [{"platform": p, "day": d, "count": c} for (p, d), c in sorted(counts.items(), key=lambda kv: kv[0][1])]

    def recent(
        self, limit: int, offset: int = 0, start: int = 0, end: int = 253402300799, platform: str = "", query: str = ""
    ) -> list[dict[str, Any]]:
        """Dated unlocks in a half-open interval, with stable ordering for simultaneous awards."""
        return self.q(
            "SELECT a.platform, a.game_id, a.ach_id, a.name, a.description, a.unlocked_at, a.rarity, a.score, "
            "a.tier, a.icon_url, g.name AS game FROM achievements a JOIN games g USING(platform, game_id) "
            "WHERE a.unlocked=1 AND a.unlocked_at>? AND a.unlocked_at>=? AND a.unlocked_at<? "
            "AND (?='' OR a.platform=?) AND instr(lower(coalesce(a.name,'')||' '||coalesce(g.name,'')),lower(?))>0 "
            "ORDER BY a.unlocked_at DESC, a.platform, a.game_id, a.ach_id LIMIT ? OFFSET ?",
            MIN_VALID_TS,
            start,
            end,
            platform,
            platform,
            query,
            limit,
            offset,
        )

    def sessions(self, days: int) -> list[dict[str, Any]]:
        """Closed and open sessions that ended within `days`."""
        # Corrections still require the captured bounds, including across the cutoff.
        return accounting.sessions(self, now() - days * 86400, 253402300799, retain_bounds=True)

    def correct_session(
        self, session_id: int, platform: str, game_id: str, start: int, end: int, revision: int, remove: int
    ) -> dict[str, Any] | None:
        """Shorten a closed session once, or restore the original with remove=0."""
        with self.lock:
            row = self.one(
                "SELECT original_end FROM play_sessions WHERE id=? AND platform=? AND game_id=? "
                "AND start=? AND end=? AND revision=? AND open=0 AND end>start",
                session_id,
                platform,
                game_id,
                start,
                end,
                revision,
            )
            if row is None or bool(row["original_end"]) == bool(remove) or not 0 <= remove * 60 < end - start:
                return None
            adjusted = end - remove * 60 if remove else None
            self.db.execute("BEGIN IMMEDIATE")
            try:
                self.run("INSERT OR REPLACE INTO session_edits VALUES(?,?,?)", session_id, adjusted, revision + 1)
                # Lower a corrected record without emitting a new record or milestone on undo.
                seen = self.meta("records", {})
                computed = records.compute(self)
                updated = records.merge(seen, computed)
                updated["records"] = computed["records"]
                self.set_meta("records", {**seen, **updated})
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise
            return {
                "revision": revision + 1,
                "end": adjusted or row["original_end"],
                "original_end": end if remove else None,
            }

    def session_preview(
        self, session_id: int, platform: str, game_id: str, start: int, end: int
    ) -> list[dict[str, Any]] | None:
        """Read daily evidence for a closed session without modifying history."""
        with self.lock:
            row = self.one(
                "SELECT id FROM play_sessions WHERE id=? AND platform=? AND game_id=? "
                "AND start=? AND end=? AND open=0 AND end>start",
                session_id,
                platform,
                game_id,
                start,
                end,
            )
            if row is None:
                return None
            # Use the ledger's midnight boundaries. The browser may be in another time zone.
            first, last = self.day_of(start), self.day_of(end - 1)
            # The shortest slider position retains between one and sixty seconds.
            shortest_end = start + 1 + (end - start - 1) % 60
            days = []
            for day in iter_days(first, last):
                lo = self.day_start(day)
                hi = self.day_start((date.fromisoformat(day) + timedelta(days=1)).isoformat())
                (evidence,) = self.q(
                    "SELECT COALESCE(SUM(MIN(end,?) - MAX(start,?)),0) AS other, "
                    "COALESCE((SELECT minutes FROM daily WHERE platform=? AND game_id=? AND day=?),0) AS minutes "
                    "FROM play_sessions WHERE platform=? AND game_id=? AND id!=? AND end>start AND start<? AND end>?",
                    hi,
                    lo,
                    platform,
                    game_id,
                    day,
                    platform,
                    game_id,
                    session_id,
                    hi,
                    lo,
                )
                # Keep independent daily records private when no choice can reveal their effect.
                retained = max(0, min(hi, shortest_end) - max(lo, start))
                if evidence["minutes"] * 60 <= evidence["other"] + retained:
                    evidence["minutes"] = 0
                days.append({"day": day, "start": max(lo, start), "end": min(hi, end), **evidence})
            return days

    def import_sessions(
        self,
        platform: str,
        sessions: list[tuple[str, int, int]],
        source: str,
        preview: bool = False,
        expected_preview: str | None = None,
        player: str = "",
    ) -> dict[str, Any]:
        """Add finished sessions from an outside record, then place estimates again.

        Only games in the library are added, and never over time already recorded for the platform, so
        importing the same file twice adds nothing the second time.
        """
        with self.lock:
            names = {
                g["game_id"]: g["name"] for g in self.q("SELECT game_id, name FROM games WHERE platform=?", platform)
            }
            # A half-open session overlaps when more intervals started before its end
            # than finished by its start. Count endpoints independently so nested or
            # overlapping history works too. Keep raw ends even for corrected sessions.
            known = self.q("SELECT start, end FROM sessions WHERE platform=? AND end>start", platform)
            starts = sorted(s["start"] for s in known)
            ends = sorted(s["end"] for s in known)
            pending: list[tuple[str, str, str, int, int, str]] = []
            overlapping = unknown = 0
            for game_id, start, end in sessions:
                if game_id not in names:
                    unknown += 1
                    continue
                if bisect_left(starts, end) > bisect_right(ends, start):
                    overlapping += 1
                    continue
                pending.append((platform, game_id, names[game_id], start, end, source))
                insort(starts, start)
                insort(ends, end)

            # Compare every eligible row, including those outside the ten-row sample.
            # Hold the store lock from the eligibility checks through the last write.
            revision = sha256(json.dumps([player, pending, overlapping, unknown]).encode()).hexdigest()
            if expected_preview is not None and revision != expected_preview:
                return {"conflict": True}
            result: dict[str, Any] = {
                "added": len(pending),
                "overlapping": overlapping,
                "not_in_library": unknown,
                "first": min((row[3] for row in pending), default=0),
            }
            if preview:
                result["revision"] = revision
                result["matched"] = list({row[1]: row[2] for row in pending}.values())[:10]
                result["sample"] = [
                    {"name": name, "start": start, "seconds": end - start} for _, _, name, start, end, _ in pending[:10]
                ]
                # Older panels display the original ten-row sample. Send the remainder
                # once, sharing repeated titles so browsing never resubmits a large log.
                if len(pending) > 10:
                    titles: dict[str, int] = {}
                    result["remaining"] = [
                        [titles.setdefault(name, len(titles)), start, end - start]
                        for _, _, name, start, end, _ in pending[10:]
                    ]
                    result["titles"] = list(titles)
                result["total_seconds"] = sum(end - start for _, _, _, start, end, _ in pending)
            elif pending:
                with self.db:
                    self.db.execute("BEGIN IMMEDIATE")
                    self.db.executemany(
                        "INSERT INTO sessions(platform, game_id, name, start, end, open, source) VALUES(?,?,?,?,?,0,?)",
                        pending,
                    )
                self.rebuild_estimates()
            return result

    def tracking_start(self) -> int | None:
        """When GameLedger first recorded anything."""
        return (self.one("SELECT MIN(ts) t FROM samples") or {}).get("t")

    def hourly_play(self, until: int) -> dict[str, dict[int, float]]:
        """Minutes played in each clock hour before `until`, per platform, from every finished session."""
        out: dict[str, dict[int, float]] = {}
        for s in accounting.sessions(self, 0, until):
            hours = out.setdefault(s["platform"], {})
            # Previously published overlapping and utility hours must also be cleared.
            credit = s["end"] if s["excluded"] else s["credited_start"]
            if credit > s["start"]:
                for removed in range(s["start"] // 3600 * 3600, credit, 3600):
                    hours.setdefault(removed, 0.0)
            # A full statistics refresh must overwrite even hours removed before tracking began.
            for removed in range(s["end"] // 3600 * 3600, min(s["original_end"] or 0, until), 3600):
                hours.setdefault(removed, 0.0)
            t, end = credit, s["end"]
            while t < end:
                hour = t - t % 3600
                stop = min(end, hour + 3600)
                hours[hour] = hours.get(hour, 0.0) + (stop - t) / 60
                t = stop
        return out

    def devices(self, days: int) -> list[dict[str, Any]]:
        """Hours of tracked sessions per device over `days`, most first; sessions without one are left out."""
        totals: dict[str, dict[str, Any]] = {}
        for s in self.sessions(days):
            if not s["device"] or s["excluded"] or s["credited_start"] == s["end"]:
                continue
            d = totals.setdefault(s["device"], {"device": s["device"], "sessions": 0, "hours": 0.0})
            d["sessions"] += 1
            d["hours"] += (s["end"] - s["credited_start"]) / 3600
        return [{**d, "hours": round(d["hours"], 1)} for d in sorted(totals.values(), key=lambda d: -d["hours"])[:12]]

    def sessions_between(self, start: float, end: float, limit: int = 5000) -> list[dict[str, Any]]:
        """Sessions that overlap [start, end), oldest first."""
        return self.q(
            "SELECT id, platform, game_id, name, start, end, device FROM play_sessions "
            "WHERE end>start AND start<? AND end>? ORDER BY start LIMIT ?",
            end,
            start,
            limit,
        )

    def bind_replay(self, steamid: str) -> None:
        """Isolate Replay on account changes before the panel or the scheduler reads it."""
        owner = sha256(steamid.encode()).hexdigest()
        previous = self.meta("replay_owner")
        if previous and previous != owner:
            self.save_steam_replay({})
            self.set_meta("replay_exclusions", {})
            self.set_meta("steam_2w_snapshot", None)
            self.rebuild_estimates()
        self.set_meta("replay_owner", owner)

    def save_steam_replay(self, years: dict[str, Any]) -> None:
        """Keep the frequently read summary small, without inventing sessions."""
        self.set_meta("steam_replay", years)
        self.set_meta("steam_streaks", [r["streak"] for _, r in sorted(years.items()) if r.get("streak")])

    def _steam_milestones(self, game_id: str) -> dict[str, Any]:
        """First-ever Steam play and best reported single-year streak for this copy."""
        years = self.meta("steam_replay", {}).values()
        first = min((r["first"][game_id] for r in years if game_id in r.get("first", {})), default=None)
        runs = [r["game_streaks"][game_id] for r in years if game_id in r.get("game_streaks", {})]
        best = max(runs, key=lambda r: (r["days"], r["start"]), default=None)
        return {"first": self.day_of(first) if first else None, "streak": best}

    def game_detail(self, platform: str, game_id: str) -> dict[str, Any] | None:
        """One game with its achievements, play history and latest sessions."""
        game = self.one("SELECT * FROM games WHERE platform=? AND game_id=?", platform, game_id)
        if not game:
            return None
        return {
            "game": self.game_view(game),
            "steam_replay": self._steam_milestones(game_id) if platform == STEAM else None,
            "achievements": self.q(
                "SELECT ach_id, name, description, unlocked, unlocked_at, rarity, score, tier, icon_url "
                "FROM achievements WHERE platform=? AND game_id=? ORDER BY unlocked DESC, unlocked_at DESC, rarity ASC",
                platform,
                game_id,
            ),
            "daily": [d for d in self.daily(9200) if d["platform"] == platform and d["id"] == game_id],
            "sessions": self.q(
                "SELECT id, open, start, end, NULLIF(source, 'live') AS source, device, original_end, revision "
                "FROM play_sessions "
                "WHERE platform=? AND game_id=? ORDER BY start DESC LIMIT 20",
                platform,
                game_id,
            ),
            # Over every tracked session, not just the latest twenty.
            "session_stats": {
                **self.q(
                    "SELECT COUNT(*) AS count, COALESCE(SUM(end-start), 0) AS seconds "
                    "FROM play_sessions WHERE platform=? AND game_id=? AND end>start",
                    platform,
                    game_id,
                )[0],
                "longest": self.one(
                    "SELECT start, end FROM play_sessions WHERE platform=? AND game_id=? AND end>start "
                    "ORDER BY end-start DESC LIMIT 1",
                    platform,
                    game_id,
                ),
            },
            "friends": self.game_friends(platform, game_id),
            "notes": self.notes(platform, game_id),
        }

    # ---- friends and cached store facts ---------------------------------------------
    def apply_friends(self, platform: str, friends: list[dict[str, Any]], ts: int) -> int:
        """Replace a platform's friends; unfriended players and their libraries are dropped."""
        with self.lock:
            keep = set()
            for f in friends:
                keep.add(f["friend_id"])
                self.db.execute(
                    "INSERT INTO friends(platform, friend_id, name, avatar_url, online, status, game_id, game_name, "
                    "last_seen, since, score, private, updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?) "
                    "ON CONFLICT(platform, friend_id) DO UPDATE SET name=excluded.name, "
                    "avatar_url=excluded.avatar_url, online=excluded.online, status=excluded.status, "
                    "game_id=excluded.game_id, game_name=excluded.game_name, "
                    "last_seen=COALESCE(excluded.last_seen, friends.last_seen), since=excluded.since, "
                    "score=COALESCE(excluded.score, friends.score), private=excluded.private, updated=excluded.updated",
                    (
                        platform,
                        f["friend_id"],
                        f["name"],
                        f["avatar_url"],
                        f["online"],
                        f["status"],
                        f["game_id"],
                        f["game_name"],
                        ts if f["online"] else f["last_seen"],
                        f["since"],
                        f["score"],
                        f["private"],
                        ts,
                    ),
                )
            for row in self.q("SELECT friend_id FROM friends WHERE platform=?", platform):
                if row["friend_id"] not in keep:
                    for table in ("friends", "friend_games"):
                        self.db.execute(
                            f"DELETE FROM {table} WHERE platform=? AND friend_id=?",  # noqa: S608
                            (platform, row["friend_id"]),
                        )
        return len(friends)

    def clear_friends(self) -> None:
        """Forget every friend (friend tracking was turned off)."""
        with self.lock:
            self.db.execute("DELETE FROM friends")
            self.db.execute("DELETE FROM friend_games")

    def friend_games_queue(self, platform: str, limit: int, max_age: int) -> list[str]:
        """Friends whose libraries are oldest (never synced first)."""
        return [
            r["friend_id"]
            for r in self.q(
                "SELECT friend_id FROM friends WHERE platform=? AND COALESCE(games_synced_at,0)<? "
                "ORDER BY COALESCE(games_synced_at,0), online DESC LIMIT ?",
                platform,
                now() - max_age,
                limit,
            )
        ]

    def put_friend_games(self, platform: str, friend_id: str, games: list[dict[str, Any]] | None, ts: int) -> None:
        """A friend's library; None when they hide it."""
        with self.lock:
            self.db.execute("DELETE FROM friend_games WHERE platform=? AND friend_id=?", (platform, friend_id))
            for g in games or []:
                self.db.execute(
                    "INSERT OR REPLACE INTO friend_games VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        platform,
                        friend_id,
                        g["game_id"],
                        g["name"],
                        next(iter(g.get("cover") or []), None),
                        g.get("minutes"),
                        g.get("last_played"),
                        g.get("ach_unlocked"),
                        g.get("ach_total"),
                        g.get("score_unlocked"),
                        g.get("score_total"),
                    ),
                )
            self.db.execute(
                "UPDATE friends SET games_synced_at=?, library_hidden=? WHERE platform=? AND friend_id=?",
                (ts, int(games is None), platform, friend_id),
            )

    @staticmethod
    def friend_view(row: dict[str, Any]) -> dict[str, Any]:
        """A friend as the panel sees it."""
        return {
            "platform": row["platform"],
            "id": row["friend_id"],
            "name": row["name"],
            "avatar": row["avatar_url"],
            "online": bool(row["online"]),
            "status": row["status"],
            "game_id": row["game_id"],
            "game_name": row["game_name"],
            "last_seen": row["last_seen"],
            "since": row["since"],
            "score": row["score"],
            "private": bool(row["private"] or row["library_hidden"]),
            "synced": row["games_synced_at"],
        }

    def friends(self) -> list[dict[str, Any]]:
        """Every friend with library size, play time, games in common and latest game."""
        stats = {
            (r["platform"], r["friend_id"]): r
            for r in self.q(
                "SELECT f.platform, f.friend_id, COUNT(*) owned, SUM(f.minutes) minutes, "
                "SUM(CASE WHEN g.game_id IS NULL THEN 0 ELSE 1 END) shared FROM friend_games f "
                "LEFT JOIN games g ON g.platform=f.platform AND g.game_id=f.game_id GROUP BY f.platform, f.friend_id"
            )
        }
        latest = {
            (r["platform"], r["friend_id"]): r["name"]
            for r in self.q(
                "SELECT platform, friend_id, name FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY platform, friend_id "
                "ORDER BY last_played DESC) rn FROM friend_games WHERE last_played IS NOT NULL) WHERE rn=1"
            )
        }
        out = []
        for row in self.q(
            "SELECT * FROM friends ORDER BY online DESC, game_name IS NULL, COALESCE(last_seen,0) DESC, "
            "name COLLATE NOCASE"
        ):
            key = (row["platform"], row["friend_id"])
            stat = stats.get(key) or {}
            out.append(
                {
                    **self.friend_view(row),
                    "owned": stat.get("owned", 0),
                    "minutes": stat.get("minutes"),
                    "shared": stat.get("shared", 0),
                    "latest": latest.get(key),
                }
            )
        return out

    @staticmethod
    def _cover(platform: str, game_id: str, cover: str | None) -> list[str]:
        if cover:
            return [cover]
        return steam_art(game_id)[0] if platform == STEAM else []

    def friend_detail(self, platform: str, friend_id: str) -> dict[str, Any] | None:
        """One friend compared with the owner: games in common and their favourites the owner lacks."""
        row = self.one("SELECT * FROM friends WHERE platform=? AND friend_id=?", platform, friend_id)
        if not row:
            return None
        side = ("minutes", "last_played", "ach_unlocked", "ach_total", "score_unlocked")
        shared = [
            {
                "id": r["game_id"],
                "name": r["my_name"] or r["name"],
                "cover": json.loads(r["cover_urls"] or "[]") or self._cover(platform, r["game_id"], r["cover_url"]),
                "me": {k: r["my_" + k] for k in side},
                "them": {k: r[k] for k in side},
            }
            for r in self.q(
                "SELECT f.*, g.name my_name, g.cover_urls, g.minutes_total my_minutes, g.last_played my_last_played, "
                "g.ach_unlocked my_ach_unlocked, COALESCE(g.ach_total, f.ach_total) my_ach_total, "
                "g.score_unlocked my_score_unlocked FROM friend_games f JOIN games g "
                "ON g.platform=f.platform AND g.game_id=f.game_id WHERE f.platform=? AND f.friend_id=? "
                "ORDER BY COALESCE(f.minutes,0)+COALESCE(g.minutes_total,0) DESC, "
                "MAX(COALESCE(f.last_played,0), COALESCE(g.last_played,0)) DESC LIMIT 200",
                platform,
                friend_id,
            )
        ]
        theirs = [
            {
                "id": r["game_id"],
                "name": r["name"],
                "cover": self._cover(platform, r["game_id"], r["cover_url"]),
                "them": {k: r[k] for k in side},
            }
            for r in self.q(
                "SELECT f.* FROM friend_games f LEFT JOIN games g ON g.platform=f.platform AND g.game_id=f.game_id "
                "WHERE f.platform=? AND f.friend_id=? AND g.game_id IS NULL "
                "AND (COALESCE(f.minutes,0)>0 OR f.last_played IS NOT NULL) "
                "ORDER BY COALESCE(f.minutes,0) DESC, COALESCE(f.last_played,0) DESC LIMIT 24",
                platform,
                friend_id,
            )
        ]
        totals = self.one(
            "SELECT COUNT(*) owned, SUM(minutes) minutes, SUM(score_unlocked) score FROM friend_games "
            "WHERE platform=? AND friend_id=?",
            platform,
            friend_id,
        )
        mine = self.one(
            "SELECT COUNT(*) owned, SUM(minutes_total) minutes FROM games WHERE platform=?",
            platform,
        )
        return {"friend": self.friend_view(row), "shared": shared, "theirs": theirs, "totals": totals, "mine": mine}

    def game_friends(self, platform: str, game_id: str) -> list[dict[str, Any]]:
        """Friends who own or are playing a game, most played first."""
        return [
            {
                "id": r["friend_id"],
                "name": r["name"],
                "avatar": r["avatar_url"],
                "online": bool(r["online"]),
                "playing": r["game_id"] == game_id,
                "minutes": r["minutes"],
                "last_played": r["last_played"],
                "ach_unlocked": r["ach_unlocked"],
                "ach_total": r["ach_total"],
                "score_unlocked": r["score_unlocked"],
            }
            for r in self.q(
                "SELECT fr.friend_id, fr.name, fr.avatar_url, fr.online, fr.game_id, f.minutes, f.last_played, "
                "f.ach_unlocked, f.ach_total, f.score_unlocked FROM friends fr LEFT JOIN friend_games f "
                "ON f.platform=fr.platform AND f.friend_id=fr.friend_id AND f.game_id=? "
                "WHERE fr.platform=? AND (f.game_id IS NOT NULL OR fr.game_id=?) "
                "ORDER BY fr.game_id=? DESC, COALESCE(f.minutes,0) DESC, COALESCE(f.last_played,0) DESC LIMIT 60",
                game_id,
                platform,
                game_id,
                game_id,
            )
        ]

    def cached(self, key: str, max_age: int) -> tuple[bool, Any]:
        """(fresh, value) of a cached lookup."""
        row = self.one("SELECT value, fetched_at FROM cache WHERE key=?", key)
        if not row:
            return False, None
        return row["fetched_at"] > now() - max_age, json.loads(row["value"])

    def cache(self, key: str, value: Any) -> None:
        """Remember a lookup."""
        self.run("INSERT OR REPLACE INTO cache VALUES(?,?,?)", key, json.dumps(value), now())

    def sensor_snapshot(self) -> dict[str, Any]:
        """Values the HA entities show."""
        today = datetime.fromtimestamp(now(), self.tz)
        today_key = today.strftime("%Y-%m-%d")
        week_key = (today - timedelta(days=today.weekday())).strftime("%Y-%m-%d")
        tracked = self.daily(8, estimates=False)
        live = {s["platform"]: s for s in self.live()}
        covers = {
            (g["platform"], g["game_id"]): json.loads(g["cover_urls"] or "[]")
            for g in self.q("SELECT platform, game_id, cover_urls FROM games WHERE cover_urls IS NOT NULL")
        }
        profiles = {p["platform"]: p for p in self.q("SELECT * FROM profile")}
        out: dict[str, Any] = {"platforms": {}}
        for platform in (STEAM, XBOX, PSN, EPIC, NINTENDO, GOG, RETRO, PC):
            session = live.get(platform)
            stats = (
                self.one(
                    "SELECT COALESCE(SUM(minutes_total),0) m, COALESCE(SUM(ach_unlocked),0) a "
                    "FROM games WHERE platform=?",
                    platform,
                )
                or {}
            )
            out["platforms"][platform] = {
                "playing": session["name"] if session else None,
                "game_id": session["game_id"] if session else None,
                "since": session["start"] if session else None,
                "device": session["device"] if session else None,
                "cover": (covers.get((platform, session["game_id"])) or [None])[0] if session else None,
                "today": round(
                    sum(r["minutes"] for r in tracked if r["platform"] == platform and r["day"] == today_key)
                ),
                "week": round(sum(r["minutes"] for r in tracked if r["platform"] == platform and r["day"] >= week_key)),
                "lifetime": stats.get("m", 0),
                "achievements": stats.get("a", 0),
                "account": (profiles.get(platform) or {}).get("name"),
                "score": (profiles.get(platform) or {}).get("score"),
            }
        current = next(iter(sorted(live.values(), key=lambda s: s["end"], reverse=True)), None)
        out["playing"] = current["name"] if current else None
        out["playing_platform"] = current["platform"] if current else None
        out["since"] = current["start"] if current else None
        out["device"] = current["device"] if current else None
        out["cover"] = out["platforms"][current["platform"]]["cover"] if current else None
        out["today"] = sum(p["today"] for p in out["platforms"].values())
        out["week"] = sum(p["week"] for p in out["platforms"].values())
        # Family limits still include app use, even when a title is omitted from game statistics.
        out["screen_time"] = self.screen_time_status(at=today)
        out["goals"] = self.goal_status(out["week"], today)
        out["backlog"] = self.backlog()
        out["streak"] = self.play_streak(tracked, today)
        out["achievements_week"] = (
            self.one(
                "SELECT COUNT(*) n FROM achievements a LEFT JOIN games g USING(platform,game_id) "
                "WHERE a.unlocked=1 AND a.unlocked_at>=? AND NOT excluded_app(a.platform,a.game_id,g.name)",
                self.day_start(week_key),
            )
            or {}
        ).get("n", 0)
        out["top_week"] = self.top_game(r for r in tracked if r["day"] >= week_key)
        return out

    @staticmethod
    def top_game(rows: Iterable[dict[str, Any]]) -> dict[str, Any] | None:
        """The game with the most tracked minutes in the rows (the first by name on a tie)."""
        best = min(
            accounting.ranked(list(rows)), key=lambda g: (-g["minutes"], g["name"] or g["game_id"]), default=None
        )
        if best is None:
            return None
        return {
            "name": best["name"] or best["game_id"],
            "platform": best["platform"],
            "game_id": best["game_id"],
            "minutes": round(best["minutes"]),
        }

    def play_streak(self, recent: list[dict[str, Any]], today: datetime, span: int = 8) -> int:
        """Days in a row with at least 5 tracked minutes, up to today (or yesterday, while today has less).

        `recent` is the tracked rows of the last `span` days; a streak that reaches back that far is counted
        again over a longer span.
        """
        per_day: dict[str, float] = {}
        for r in recent:
            per_day[r["day"]] = per_day.get(r["day"], 0) + r["minutes"]
        played = {day for day, minutes in per_day.items() if minutes >= STREAK_MINUTES}
        day = today if today.strftime("%Y-%m-%d") in played else today - timedelta(days=1)
        streak = 0
        while day.strftime("%Y-%m-%d") in played:
            streak += 1
            day -= timedelta(days=1)
        first = today - timedelta(days=span - 1)
        if day.date() < first.date() and span < STREAK_MAX_DAYS:
            longer = min(span * 8, STREAK_MAX_DAYS)
            return self.play_streak(self.daily(longer, estimates=False, at=today.timestamp()), today, longer)
        return streak

    # ---- screen time ----------------------------------------------------------------
    def screen_time(self) -> dict[str, Any]:
        """Daily limit in minutes (0 for none) and the curfew window."""
        return {**SCREEN_TIME_DEFAULTS, **(self.meta("screen_time", {}) or {})}

    def screen_time_status(self, today_minutes: int | None = None, at: datetime | None = None) -> dict[str, Any]:
        """Settings plus today's play, the time left and whether the limit or curfew applies now."""
        at = at or datetime.fromtimestamp(now(), self.tz)
        if today_minutes is None:
            day = at.strftime("%Y-%m-%d")
            today_minutes = round(
                sum(
                    r["minutes"] for r in self.daily(1, estimates=False, at=at.timestamp(), raw=True) if r["day"] == day
                )
            )
        settings = self.screen_time()
        free = self.free_today if self.free_today is not None else at.weekday() >= 5
        base = settings["weekend_limit"] if free and settings["weekend_limit"] is not None else settings["limit"]
        bonus = self.bonus_today(at)
        limit = base + bonus if base else 0  # bonus time adds to a limit; with none there is nothing to add to
        request = self.time_request(at)
        return {
            **settings,
            # The id stays out: whoever sees the status must not be able to answer the request.
            "request": {k: request[k] for k in ("minutes", "at", "status")} if request else None,
            "free_day": free,
            "bonus": bonus,
            "today_limit": limit,
            "today": today_minutes,
            "remaining": max(limit - today_minutes, 0) if limit else None,
            "over_limit": bool(limit) and today_minutes >= limit,
            "curfew_active": settings["curfew"] and in_window(at, settings["curfew_start"], settings["curfew_end"]),
        }

    def time_request(self, at: datetime | None = None) -> dict[str, Any] | None:
        """Today's latest request for more time, if any."""
        at = at or datetime.fromtimestamp(now(), self.tz)
        request = self.meta("time_request")
        return request if request and request.get("day") == at.strftime("%Y-%m-%d") else None

    def request_time(self, minutes: int) -> dict[str, Any]:
        """Ask for more time today; an unanswered request less than REQUEST_WAIT old is kept instead."""
        at = datetime.fromtimestamp(now(), self.tz)
        with self.lock:
            current = self.time_request(at)
            if current and current["status"] == "pending" and now() - current["at"] < REQUEST_WAIT:
                return {**current, "new": False}
            request = {
                "id": secrets.token_hex(8),
                "minutes": minutes,
                "at": now(),
                "day": at.strftime("%Y-%m-%d"),
                "status": "pending",
            }
            self.set_meta("time_request", request)
        return {**request, "new": True}

    def answer_time(self, request_id: str, approve: bool, minutes: int | None = None) -> dict[str, Any] | None:
        """Approve (adding bonus time) or decline today's pending request; None if the id is not it."""
        with self.lock:
            current = self.time_request()
            if not current or current["status"] != "pending":
                return None
            if not secrets.compare_digest(str(current["id"]), str(request_id)):
                return None
            current = {**current, "status": "approved" if approve else "declined"}
            if approve:
                current["minutes"] = minutes or current["minutes"]
                self.add_bonus(current["minutes"])
            self.set_meta("time_request", current)
        return current

    def earn_chores(self, done: list[str], minutes: int) -> int:
        """Bonus time for chores completed since the last look; the first look only remembers what is done.

        A chore counts once: unticking and ticking it again earns nothing more.
        """
        with self.lock:
            seen = self.meta("chores")
            known = set(seen["seen"]) if seen else set()
            new = [uid for uid in done if uid not in known]
            # Remember what is done now, then what was seen before, so the list cannot grow forever.
            keep = list(dict.fromkeys([*done, *(seen["seen"] if seen else [])]))[:CHORES_KEPT]
            self.set_meta("chores", {"seen": keep})
            if seen is None or not new:
                return 0
            before = self.bonus_today(datetime.fromtimestamp(now(), self.tz))
            return self.add_bonus(minutes * len(new)) - before

    def bonus_today(self, at: datetime) -> int:
        """Bonus minutes given for the day of `at`."""
        bonus = self.meta("bonus", {}) or {}
        return int(bonus.get("minutes", 0)) if bonus.get("day") == at.strftime("%Y-%m-%d") else 0

    def add_bonus(self, minutes: int) -> int:
        """Give extra play time today (up to BONUS_MAX in all); returns today's bonus."""
        at = datetime.fromtimestamp(now(), self.tz)
        with self.lock:
            total = min(self.bonus_today(at) + minutes, BONUS_MAX)
            self.set_meta("bonus", {"day": at.strftime("%Y-%m-%d"), "minutes": total})
        return total

    # ---- goals ------------------------------------------------------------------------
    def goals(self) -> dict[str, int]:
        """Targets: hours of play per week and games finished per year (0 for none)."""
        return {**GOAL_DEFAULTS, **(self.meta("goals", {}) or {})}

    def set_goal(self, key: str, target: int) -> dict[str, int]:
        """Change one target; returns them all."""
        with self.lock:
            goals = {**self.goals(), key: int(target)}
            self.set_meta("goals", goals)
        return goals

    def current_goals(self) -> dict[str, Any]:
        """Goal status now, from this week's tracked play."""
        at = datetime.fromtimestamp(now(), self.tz)
        week_key = (at - timedelta(days=at.weekday())).strftime("%Y-%m-%d")
        week = sum(r["minutes"] for r in self.daily(8, estimates=False) if r["day"] >= week_key)
        return self.goal_status(week, at)

    def goal_status(self, week_minutes: float, at: datetime) -> dict[str, Any]:
        """Each goal's target, progress so far and period (ISO week or year); progress is None without a target."""
        year_start = self.day_start(f"{at.year}-01-01")
        finished = self.one(
            "SELECT COUNT(*) n FROM game_notes WHERE status IN ('beaten','completed') AND status_since>=?",
            year_start,
        )
        targets = self.goals()
        iso = at.isocalendar()
        current = {"weekly_hours": round(week_minutes / 60, 1), "yearly_finished": int((finished or {}).get("n") or 0)}
        periods = {"weekly_hours": f"{iso[0]}-W{iso[1]:02d}", "yearly_finished": str(at.year)}
        return {
            key: {
                "target": targets[key],
                "current": current[key],
                "progress": min(100, round(current[key] / targets[key] * 100)) if targets[key] else None,
                "period": periods[key],
            }
            for key in GOAL_DEFAULTS
        }

    def set_screen_time(self, **changes: Any) -> dict[str, Any]:
        """Change some screen-time settings; returns them all."""
        with self.lock:
            settings = {**self.screen_time(), **changes}
            self.set_meta("screen_time", settings)
        return settings


GOAL_DEFAULTS: dict[str, int] = {"weekly_hours": 0, "yearly_finished": 0}  # 0: no goal

SCREEN_TIME_DEFAULTS: dict[str, Any] = {
    "limit": 0,
    "weekend_limit": None,
    "curfew": False,
    "curfew_start": "21:00",
    "curfew_end": "07:00",
}


def time_of_day(hour: int) -> str:
    """Morning 5-12, afternoon 12-17, evening 17-22, night 22-5."""
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    return "evening" if 17 <= hour < 22 else "night"


def in_window(at: datetime, start: str, end: str) -> bool:
    """Whether a local time falls in a daily window; a window past midnight wraps, an empty one never matches."""
    now_hm = at.strftime("%H:%M")
    if start == end:
        return False
    if start < end:
        return start <= now_hm < end
    return now_hm >= start or now_hm < end
