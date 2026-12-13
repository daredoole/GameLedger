"""Personal records (bests that can be beaten) and milestones (thresholds that are crossed once)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from .const import MILESTONE_REACHED, MIN_VALID_TS, RECORD_BROKEN, SOURCE_NAMES

if TYPE_CHECKING:
    from .store import Store

STREAK_MINUTES = 5  # a day counts towards a streak with this much tracked play

# Thresholds per milestone, in its unit (hours, achievements or games).
MILESTONES: dict[str, tuple[int, ...]] = {
    "total_hours": (10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10000),
    "game_hours": (10, 25, 50, 100, 250, 500, 1000),
    "achievements": (10, 50, 100, 250, 500, 1000, 2500, 5000, 10000),
    "completed_games": (1, 5, 10, 25, 50, 100, 250),
}


def level(value: float, thresholds: tuple[int, ...]) -> int:
    """The highest threshold reached, 0 for none."""
    return max((t for t in thresholds if value >= t), default=0)


def compute(store: Store) -> dict[str, Any]:
    """Every record and milestone level from tracked play (never estimates) and lifetime totals."""
    with store.lock:
        rows = store.daily(9200, estimates=False)
        per_day: dict[str, float] = {}
        for r in rows:
            per_day[r["day"]] = per_day.get(r["day"], 0) + r["minutes"]
        records: dict[str, dict[str, Any]] = {}
        longest = store.one(
            "SELECT platform, game_id, name, start, end FROM play_sessions WHERE open=0 AND end>start "
            "ORDER BY end-start DESC, start LIMIT 1"
        )
        if longest:
            records["longest_session"] = {
                "value": round((longest["end"] - longest["start"]) / 60),
                "unit": "min",
                "platform": longest["platform"],
                "game_id": longest["game_id"],
                "game": longest["name"],
                "day": store.day_of(longest["start"]),
            }
        if per_day:
            day = max(sorted(per_day), key=lambda d: per_day[d])
            records["best_day"] = {"value": round(per_day[day]), "unit": "min", "day": day}
        streak = longest_streak({d for d, m in per_day.items() if m >= STREAK_MINUTES})
        if streak:
            records["longest_streak"] = {"value": streak[0], "unit": "days", "day": streak[1]}
        unlock_days: dict[str, int] = {}
        for row in store.q("SELECT unlocked_at FROM achievements WHERE unlocked=1 AND unlocked_at>?", MIN_VALID_TS):
            day = store.day_of(row["unlocked_at"])
            unlock_days[day] = unlock_days.get(day, 0) + 1
        if unlock_days:
            day = max(sorted(unlock_days), key=lambda d: unlock_days[d])
            records["best_unlock_day"] = {"value": unlock_days[day], "unit": "achievements", "day": day}
        totals = store.one(
            "SELECT COALESCE(SUM(minutes_total),0) minutes, COALESCE(SUM(ach_unlocked),0) unlocked, "
            "COALESCE(SUM(ach_total>0 AND ach_unlocked>=ach_total),0) completed FROM games"
        ) or {"minutes": 0, "unlocked": 0, "completed": 0}
        games = {
            f"{g['platform']}/{g['game_id']}": {
                "level": level(g["minutes_total"] / 60, MILESTONES["game_hours"]),
                "platform": g["platform"],
                "game_id": g["game_id"],
                "game": g["name"],
            }
            for g in store.q("SELECT platform, game_id, name, minutes_total FROM games WHERE minutes_total>=600")
        }
    return {
        "records": records,
        "milestones": {
            "total_hours": level(totals["minutes"] / 60, MILESTONES["total_hours"]),
            "achievements": level(totals["unlocked"], MILESTONES["achievements"]),
            "completed_games": level(totals["completed"], MILESTONES["completed_games"]),
            "game_hours": games,
        },
    }


def longest_streak(days: set[str]) -> tuple[int, str] | None:
    """The longest run of consecutive days and the day it ended (the latest on a tie)."""
    best: tuple[int, str] | None = None
    run, last = 0, None
    for ordinal in sorted(datetime.strptime(d, "%Y-%m-%d").toordinal() for d in days):
        run = run + 1 if last == ordinal - 1 else 1
        last = ordinal
        if best is None or run >= best[0]:
            best = (run, datetime.fromordinal(ordinal).strftime("%Y-%m-%d"))
    return best


def _game(platform: str) -> dict[str, str]:
    return {"platform": platform, "platform_name": SOURCE_NAMES[platform]}


def merge(seen: dict[str, Any], found: dict[str, Any]) -> dict[str, Any]:
    """`found`, never below what was seen: a source failing for a while must not lower a record or a level."""
    old_records = seen.get("records", {})
    kept = {
        key: record if record["value"] >= old_records.get(key, {}).get("value", 0) else old_records[key]
        for key, record in found["records"].items()
    }
    old = seen.get("milestones", {})
    milestones = {
        key: max(found["milestones"][key], old.get(key, 0))
        for key in ("total_hours", "achievements", "completed_games")
    }
    old_games = old.get("game_hours", {})
    milestones["game_hours"] = {
        ref: game | {"level": max(game["level"], (old_games.get(ref) or {}).get("level", 0))}
        for ref, game in found["milestones"]["game_hours"].items()
    }
    return {"records": {**old_records, **kept}, "milestones": {**old, **milestones}}


def changes(seen: dict[str, Any], found: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Events for records beaten and milestones reached since `seen`: (event, data)."""
    out: list[tuple[str, dict[str, Any]]] = []
    for key, record in found["records"].items():
        before = seen.get("records", {}).get(key)
        if before is None or record["value"] <= before["value"]:
            continue  # a new kind of record is a first value, not a broken one
        data = {"record": key, **record, "previous": before["value"]}
        if "platform" in record:
            data |= _game(record["platform"])
        out.append((RECORD_BROKEN, data))
    old = seen.get("milestones", {})
    for key in ("total_hours", "achievements", "completed_games"):
        value = found["milestones"][key]
        if value > old.get(key, 0):
            out.append((MILESTONE_REACHED, {"milestone": key, "value": value}))
    old_games = old.get("game_hours", {})
    for ref, game in found["milestones"]["game_hours"].items():
        if game["level"] > (old_games.get(ref) or {}).get("level", 0):
            data = {"milestone": "game_hours", "value": game["level"], "game_id": game["game_id"], "game": game["game"]}
            out.append((MILESTONE_REACHED, data | _game(game["platform"])))
    return out
