"""Write tools/preview/demo.json: synthetic play history for previewing the panel.

Every name and number is made up. Run from the repository root:
    python tools/demo.py && python -m http.server 8000
then open http://localhost:8000/tools/preview/

``python tools/demo.py tests/ui/fixtures/demo.json`` refreshes the browser-test
fixture; the tests freeze the page clock at its ``generated_at`` time.
"""

from __future__ import annotations

from datetime import UTC, datetime
import json
from pathlib import Path
import random
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.game_ledger.store import Store  # noqa: E402

OUT = ROOT / "tools" / "preview" / "demo.json"
DAY = 86400

# (platform, id, name, lifetime minutes before tracking, sessions per week, minutes per session, achievements)
GAMES = [
    ("steam", "900001", "Starfall Tactics", 5400, 3.0, 95, 48),
    ("steam", "900002", "Neon Drift", 2600, 2.0, 40, 30),
    ("steam", "900003", "Hollow Lantern", 1900, 1.2, 70, 36),
    ("steam", "900004", "Tiny Harbor", 650, 0.6, 45, 22),
    ("xbox", "1A2B3C4D", "Velocity Circuit", 7200, 2.4, 80, 50),
    ("xbox", "2B3C4D5E", "Ember Keep", 3100, 1.1, 110, 41),
    ("xbox", "3C4D5E6F", "Orbit Golf", 420, 0.5, 30, 15),
    ("epic", "Lighthouse", "Signal Bay", 4300, 2.2, 60, 0),
    ("epic", "Quarry", "Rock Rally", 900, 0.7, 35, 0),
]


def avatar(color: str) -> str:
    """A plain circle avatar as a data URL."""
    svg = (
        f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 8 8'><circle cx='4' cy='4' r='4' fill='{color}'/></svg>"
    )
    return "data:image/svg+xml," + svg.replace("#", "%23")


def build(path: Path) -> Store:
    rng = random.Random(7)
    store = Store(path, datetime.now().astimezone().tzinfo or UTC)
    now = int(time.time())
    start = now - 75 * DAY
    store.set_profile("steam", "Player One", avatar("#338ced"))
    store.set_profile("xbox", "PlayerOne", avatar("#0aac23"), 23450)
    store.set_profile("epic", "PlayerOne", avatar("#e24d8b"))
    for platform, game_id, name, before, per_week, length, ach_total in GAMES:
        store.upsert_game(platform, game_id, name=name, devices=["PC"] if platform != "xbox" else ["XboxSeries"])
        total = before
        store.record_total(platform, game_id, total, start)
        unlocks = []
        day = start
        while day < now - DAY:
            day += DAY
            if rng.random() < per_week / 7:
                evening = day - day % DAY + rng.randint(17, 22) * 3600
                minutes = max(10, int(rng.gauss(length, length / 3)))
                if platform in ("steam", "xbox") and day > now - 21 * DAY:
                    store.presence(platform, game_id, name, evening, 99999)
                    store.presence(platform, game_id, name, evening + minutes * 60, 99999)
                    store.end_session(platform, evening + minutes * 60)
                total += minutes
                store.record_total(platform, game_id, total, evening + minutes * 60)
                if ach_total and rng.random() < 0.5:
                    unlocks.append(evening + minutes * 30)
        store.upsert_game(platform, game_id, last_played=day)
        if ach_total:
            history = [start - rng.randint(30, 900) * DAY for _ in range(ach_total // 3)]
            items = [
                {
                    "id": f"a{i}",
                    "name": f"{name} feat {i + 1}",
                    "description": "Made-up achievement for the preview.",
                    "unlocked": i < len(history) + len(unlocks),
                    "unlocked_at": (history + unlocks)[i] if i < len(history) + len(unlocks) else None,
                    "rarity": round(rng.uniform(1, 80), 1),
                    "score": 10 if platform == "xbox" else None,
                }
                for i in range(ach_total)
            ]
            store.put_achievements(platform, game_id, items)
    store.presence("steam", "900001", "Starfall Tactics", now - 2400, 99999)
    store.presence("steam", "900001", "Starfall Tactics", now - 30, 99999)
    store.rebuild_estimates()
    return store


def main() -> None:
    out = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else OUT
    with tempfile.TemporaryDirectory() as tmp:
        store = build(Path(tmp) / "demo.db")
        summary = store.summary()
        ok = {"ok": True, "last_ok": int(time.time()) - 120, "error": None, "action": None}
        summary["configured"] = {"steam": True, "xbox": True, "epic": True}
        summary["status"] = {"steam_presence": ok, "xbox_presence": ok, "epic": ok}
        games = store.games()
        data = {
            "summary": summary,
            "games": games,
            "daily": {str(days): store.daily(days) for days in (371, 9200)},
            "timeline": store.timeline(),
            "recent": store.recent(60),
            "sessions": {str(days): store.sessions(days) for days in (371, 9200)},
            "game": {f"{g['platform']}/{g['id']}": store.game_detail(g["platform"], g["id"]) for g in games},
            "generated_at": int(time.time()),
        }
        store.close()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, sort_keys=True))
    print(f"wrote {out.relative_to(ROOT)} ({out.stat().st_size // 1024} KiB)")


if __name__ == "__main__":
    main()
