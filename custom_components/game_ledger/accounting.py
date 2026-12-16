"""Read-only reconciliation of dated store totals and simultaneous game sessions."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
import re
from typing import TYPE_CHECKING, Any

from .const import STEAM

if TYPE_CHECKING:
    from .store import Store

type Row = dict[str, Any]
type Day = tuple[str, str, str]

# Exact names and the offline collector's Steam utility IDs. A device called
# Moonlight is fine: only a title that is itself the streaming app is excluded.
STEAM_TOOLS = {"223850", "250820", "431960", "992490", "993090", "1182480", "2828500", "3018410"}
STREAMS = {"moonlight uwp", "moonlight game streaming", "steam link", "xbox remote play"}
APPS = STREAMS | {
    "wallpaper engine",
    "3dmark",
    "steamvr",
    "lossless scaling",
    "obs studio",
    "youtube",
    "youtube tv",
    "netflix",
    "spotify",
    "prime video",
    "disney+",
    "plex",
    "epic games launcher",
    "rockstar games launcher",
    "ea app",
    "ubisoft connect",
    "gog galaxy",
    "minecraft launcher",
    "the jackbox megapicker",
    "steam big picture",
}


def excluded(platform: str, game_id: str, name: str | None) -> bool:
    """Identify known software without substring matches on game titles."""
    return (platform == STEAM and game_id in STEAM_TOOLS) or (name or "").strip().casefold() in APPS


def title_key(platform: str, game_id: str, name: str | None) -> str:
    """Match store copies conservatively, keeping unnamed games and sequels distinct."""
    title = re.sub(r"[™®©]", "", name or "").casefold()
    title = re.sub(r"\s+", " ", title).strip()
    title = re.sub(r"^gta (?=[ivx]+\b|[0-9]+\b)", "grand theft auto ", title)
    title = re.sub(r"\s*[:\u2013\u2014-]?\s+(?:the )?complete edition$", "", title)
    return "title:" + title if title else f"id:{platform}/{game_id}"


def ranked(rows: list[Row]) -> list[Row]:
    """Group only for display. The most played copy supplies artwork and the deep link."""
    copies: dict[tuple[str, str], Row] = {}
    for r in rows:
        g = copies.setdefault(
            (r["platform"], r["id"]), {"platform": r["platform"], "game_id": r["id"], "name": r["name"], "minutes": 0.0}
        )
        g["minutes"] += r["minutes"]
    groups: dict[str, Row] = {}
    for g in sorted(copies.values(), key=lambda x: (-x["minutes"], x["platform"], x["game_id"])):
        key = title_key(g["platform"], g["game_id"], g["name"])
        group = groups.setdefault(key, {**g, "minutes": 0.0, "copies": []})
        group["minutes"] += g["minutes"]
        group["copies"].append(g)
    return sorted(groups.values(), key=lambda x: -x["minutes"])


def sessions(store: Store, lo: int, hi: int, *, retain_bounds: bool = False) -> list[Row]:
    """Clip to a half-open interval. Earlier starts win ties for simultaneous activity."""
    rows = store.q(
        "SELECT s.*, COALESCE(g.name,s.name) AS title FROM play_sessions s "
        "LEFT JOIN games g ON s.platform=g.platform AND s.game_id=g.game_id "
        "WHERE s.end>s.start AND s.end>? AND s.start<? ORDER BY s.start, s.platform, s.game_id, s.id",
        lo,
        hi,
    )
    busy = lo
    for r in rows:
        if not retain_bounds:
            r["start"], r["end"] = max(lo, r["start"]), min(hi, r["end"])
        r["excluded"] = excluded(r["platform"], r["game_id"], r["title"])
        r["credited_start"] = min(r["end"], max(r["start"], busy))
        if not r["excluded"]:
            busy = max(busy, r["end"])
    return rows


def daily(
    store: Store,
    first: str,
    last: str,
    estimates: bool,
    *,
    raw: bool = False,
    audit: Row | None = None,
    adjustments: list[Row] | None = None,
) -> list[Row]:
    """Reconcile each game-day before subtracting overlap so store deltas cannot add it back."""
    games = {(r["platform"], r["game_id"]): r["name"] for r in store.q("SELECT platform,game_id,name FROM games")}
    values: dict[Day, float] = {}
    imported: set[Day] = set()
    pc: dict[Day, int] = {}
    for r in store.q("SELECT * FROM daily WHERE day BETWEEN ? AND ?", first, last):
        key = (r["platform"], r["game_id"], r["day"])
        values[key] = r["minutes"] * 60
        if r["source"] is not None:
            imported.add(key)
        if r["source"] == "pc_history":
            pc[key] = round(values[key])
    spans: Counter[Day] = Counter()
    overlap: Counter[Day] = Counter()
    lo = store.day_start(first)
    hi = store.day_start((datetime.fromisoformat(last).date() + timedelta(days=1)).isoformat())
    stream_end = game_end = lo
    streaming = 0
    for s in sessions(store, lo, hi):
        # Intersect the two unions, reporting shared streaming time only once.
        if not s["excluded"]:
            streaming += max(0, min(s["end"], stream_end) - max(s["start"], game_end))
            game_end = max(game_end, s["end"])
        elif (s["title"] or "").strip().casefold() in STREAMS:
            streaming += max(0, min(s["end"], game_end) - max(s["start"], stream_end))
            stream_end = max(stream_end, s["end"])
        game = (s["platform"], s["game_id"])
        games[game] = s["title"]
        cursor = s["start"]
        while cursor < s["end"]:
            local = datetime.fromtimestamp(cursor, store.tz)
            midnight = (local.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).timestamp()
            stop = min(s["end"], int(midnight))
            key = (*game, local.date().isoformat())
            spans[key] += stop - cursor
            overlap[key] += max(0, min(stop, s["credited_start"]) - cursor)
            if s["source"] not in (None, "live"):
                imported.add(key)
            cursor = stop
    for key, span in spans.items():
        values[key] = max(values.get(key, 0), span)
    out: list[Row] = []
    # Keep only nonzero adjustments, attributed to the platform that lost the
    # seconds. Filter later so overlapping sessions on other stores still count.
    changes: Counter[tuple[str, str, str]] = Counter()
    removed: Counter[str] = Counter()
    duplicates: Counter[str] = Counter()
    for key, seconds in values.items():
        p, g, d = key
        name = games.get((p, g))
        if not raw and excluded(p, g, name):
            if adjustments is not None:
                changes[p, d, "excluded"] += round(seconds)
            removed[name or g] += round(seconds)
            continue
        if not raw and overlap[key]:
            if adjustments is not None:
                changes[p, d, "overlap"] += overlap[key]
            duplicates[d] += overlap[key]
            seconds -= overlap[key]
        if seconds >= 30:
            out.append(
                {
                    "platform": p,
                    "id": g,
                    "name": name,
                    "day": d,
                    "minutes": seconds / 60,
                    **({"pc_seconds": min(pc[key], round(seconds))} if key in pc else {}),
                    **({"src": "imported"} if key in imported else {}),
                }
            )
    if estimates:
        for r in store.q("SELECT * FROM estimates WHERE day BETWEEN ? AND ?", first, last):
            p, g, d = r["platform"], r["game_id"], r["day"]
            name = games.get((p, g))
            if excluded(p, g, name):
                if adjustments is not None:
                    changes[p, d, "excluded_estimate"] += round(r["minutes"] * 60)
                removed[name or g] += round(r["minutes"] * 60)
            elif (p, g, d) not in values:
                out.append(
                    {
                        "platform": p,
                        "id": g,
                        "name": name,
                        "day": d,
                        "minutes": r["minutes"],
                        "est": True,
                        "kind": r["kind"],
                    }
                )
    if adjustments is not None:
        adjustments.extend(
            {"platform": p, "day": d, "kind": kind, "seconds": seconds} for (p, d, kind), seconds in changes.items()
        )
    if audit is not None:
        audit.update(
            excluded=[{"name": k, "seconds": v} for k, v in removed.most_common()],
            stream_overlap_seconds=streaming,
            overlap_seconds=sum(duplicates.values()),
            overlap_days=dict(sorted(duplicates.items())),
        )
    return sorted(out, key=lambda x: x["day"])


def longest(store: Store, lo: int, hi: int) -> Row | None:
    """Longest credited portion of a completed game session inside this period."""
    return max(
        (s for s in sessions(store, lo, hi) if not s["open"] and not s["excluded"] and s["end"] > s["credited_start"]),
        key=lambda s: s["end"] - s["credited_start"],
        default=None,
    )


def first_games(store: Store, start: str, end: str, rows: list[Row]) -> list[Row]:
    """First recorded play of a title across dated totals and timed sessions."""
    earlier: set[str] = set()
    for r in store.q(
        "SELECT d.platform,d.game_id,g.name FROM daily d LEFT JOIN games g USING(platform,game_id) "
        "WHERE d.minutes>=0.5 AND d.day<? GROUP BY d.platform,d.game_id "
        "UNION SELECT s.platform,s.game_id,COALESCE(g.name,s.name) FROM play_sessions s "
        "LEFT JOIN games g USING(platform,game_id) WHERE s.start<? AND s.end-s.start>=30",
        start,
        store.day_start(start),
    ):
        earlier.add(title_key(r["platform"], r["game_id"], r["name"]))
    result = []
    for r in rows:
        key = title_key(r["platform"], r["id"], r["name"])
        if start <= r["day"] <= end and key not in earlier:
            earlier.add(key)
            result.append({"platform": r["platform"], "game_id": r["id"], "name": r["name"]})
    return result


def accuracy(
    store: Store, first: str, last: str, audit: Row, rows: list[Row], estimates: list[Row], credits: list[Row]
) -> None:
    """Explain the annual total without assigning undated store minutes to a year."""
    played = {(r["platform"], r["id"]) for r in rows + credits}
    missing = []
    lo = store.day_start(first)
    hi = store.day_start((datetime.fromisoformat(last).date() + timedelta(days=1)).isoformat())
    for g in store.q(
        "SELECT platform,game_id,name,last_played FROM games WHERE last_played>=? AND last_played<? "
        "AND minutes_total>0 ORDER BY last_played DESC,name,platform,game_id",
        lo,
        hi,
    ):
        if (g["platform"], g["game_id"]) not in played and not excluded(g["platform"], g["game_id"], g["name"]):
            g["last_day"] = store.day_of(g.pop("last_played"))
            missing.append(g)
    by_day: dict[str, float] = {}
    for r in rows:
        by_day[r["day"]] = by_day.get(r["day"], 0) + r["minutes"]
    info = store.meta("estimate_info") or {}
    audit.update(
        long_days={k: round(v * 60) for k, v in by_day.items() if v >= 20 * 60},
        measured_seconds=round(sum(r["minutes"] for r in rows) * 60),
        pc_seconds=sum(r.get("pc_seconds", 0) for r in rows),
        estimated_seconds=round(sum(r["minutes"] for r in estimates) * 60),
        undated_minutes=sum(info["undated"].values()) if "undated" in info else None,
        missing=missing,
        games=ranked(rows + credits),
        verified_seconds=round(sum(r["minutes"] for r in credits) * 60),
        verified_games=ranked(credits),
        estimates=ranked(estimates),
    )
