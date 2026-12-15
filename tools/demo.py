"""Write tools/preview/demo.json: synthetic play history for previewing the panel.

Every name and number is made up. Run from the repository root:
    python tools/demo.py && python -m http.server 8000
then open http://localhost:8000/tools/preview/

``python tools/demo.py tests/ui/fixtures/demo.json 1796868586`` refreshes the
browser-test fixture at its fixed time; the tests freeze the page clock at its
``generated_at`` time.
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

from custom_components.game_ledger import records  # noqa: E402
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


def picture(color: str, label: str) -> str:
    """A flat 16:9 placeholder picture as a data URL."""
    svg = (
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 160 90'>"
        f"<rect width='160' height='90' fill='{color}'/>"
        f"<text x='80' y='50' fill='white' font-size='14' text-anchor='middle'>{label}</text></svg>"
    )
    return "data:image/svg+xml," + svg.replace("#", "%23").replace(" ", "%20")


# (platform, id, name, avatar colour, online, status, game id, game name, days since last seen, score)
FRIENDS = [
    (
        "steam",
        "76500000000000001",
        "Nova",
        "#f28b30",
        1,
        "Playing Starfall Tactics",
        "900001",
        "Starfall Tactics",
        0,
        None,
    ),
    ("steam", "76500000000000002", "Pixel", "#9887ef", 1, "Online", None, None, 0, None),
    ("steam", "76500000000000003", "Rook", "#53c556", 0, "Offline", None, None, 3, None),
    ("steam", "76500000000000004", "Moth", "#6f7380", 0, "Offline", None, None, 40, None),
    (
        "xbox",
        "2533000000000001",
        "QuietStorm",
        "#0aac23",
        1,
        "Playing Velocity Circuit",
        None,
        "Velocity Circuit",
        0,
        31870,
    ),
    ("xbox", "2533000000000002", "Lumen", "#338ced", 0, "Offline", None, None, 1, 8120),
]
# friend id -> their games (game id, name, minutes, days since played, unlocked, total, gamerscore)
FRIEND_GAMES = {
    "76500000000000001": [
        ("900001", "Starfall Tactics", 8200, 0, None, None, None),
        ("900002", "Neon Drift", 310, 12, None, None, None),
        ("900010", "Moonlit Forge", 4100, 2, None, None, None),
        ("900011", "Paper Comets", 0, None, None, None, None),
    ],
    "76500000000000002": [
        ("900003", "Hollow Lantern", 2400, 5, None, None, None),
        ("900004", "Tiny Harbor", 90, 60, None, None, None),
        ("900012", "Glass Orchard", 1500, 9, None, None, None),
    ],
    "76500000000000003": [("900001", "Starfall Tactics", 640, 3, None, None, None)],
    "2533000000000001": [
        ("1A2B3C4D", "Velocity Circuit", None, 0, 41, 50, 410),
        ("2B3C4D5E", "Ember Keep", None, 30, 12, 41, 120),
        ("9Z9Z9Z9Z", "Sky Rally", None, 4, 20, 30, 200),
    ],
    "2533000000000002": [("3C4D5E6F", "Orbit Golf", None, 1, 15, 15, 150)],
}
DETAILS = {
    "steam/900001": {
        "description": "Command a fleet across a collapsing star cluster in turn-based battles. Made up.",
        "release_date": "Mar 4, 2024",
        "coming_soon": False,
        "developers": ["Lantern Works"],
        "publishers": ["Northlight Games"],
        "genres": ["Strategy", "Indie"],
        "screenshots": [
            {"thumb": picture(c, f"Shot {i + 1}"), "full": picture(c, f"Shot {i + 1}")}
            for i, c in enumerate(("#1757ac", "#53358c", "#0e3d7e", "#7a2d4c"))
        ],
        "website": "https://example.com/starfall",
        "store_url": "https://store.steampowered.com/app/900001/",
        "score": 86,
        "score_url": "https://example.com/reviews/starfall",
        "background": None,
    },
    "xbox/1A2B3C4D": {
        "description": "Arcade racing on tracks that rebuild themselves every lap.",
        "release_date": "2023-10-12",
        "coming_soon": False,
        "developers": ["Apex Forge"],
        "publishers": ["Apex Forge"],
        "genres": ["Racing"],
        "screenshots": [],
        "website": None,
        "store_url": "https://www.xbox.com/games/store/x/9ABCDEF12345",
        "score": None,
        "score_url": None,
        "background": None,
    },
    "epic/Lighthouse": {
        "description": "",
        "release_date": None,
        "coming_soon": True,
        "developers": [],
        "publishers": [],
        "genres": [],
        "screenshots": [],
        "website": None,
        "store_url": None,
        "score": None,
        "score_url": None,
        "background": None,
    },
}
NEWS = {
    "steam/900001": [
        {
            "id": f"n{i}",
            "title": title,
            "date": None,
            "url": f"https://example.com/news/{i}",
            "excerpt": text,
            "patch": patch,
        }
        for i, (title, text, patch) in enumerate(
            [
                ("Patch 1.4.2", "Fixes fleet pathing and a save bug on the third chapter.", True),
                ("Winter event begins", "Two new sectors and a holiday paint set.", False),
                ("Patch 1.4.1", "Balance changes for carriers.", True),
                ("Roadmap for next year", "What is coming after the winter event.", False),
            ]
        )
    ]
}


def add_social(store: Store, now: int) -> None:
    """Made-up friends with libraries."""
    for platform in ("steam", "xbox"):
        rows = [
            {
                "friend_id": fid,
                "name": name,
                "avatar_url": avatar(color),
                "online": online,
                "status": status,
                "game_id": game_id,
                "game_name": game_name,
                "last_seen": now - days * DAY,
                "since": now - 900 * DAY,
                "score": score,
                "private": int(name == "Moth"),
            }
            for plat, fid, name, color, online, status, game_id, game_name, days, score in FRIENDS
            if plat == platform
        ]
        store.apply_friends(platform, rows, now)
        for row in rows:
            games = FRIEND_GAMES.get(row["friend_id"])
            store.put_friend_games(
                platform,
                row["friend_id"],
                None
                if games is None
                else [
                    {
                        "game_id": gid,
                        "name": gname,
                        "minutes": minutes,
                        "last_played": None if ago is None else now - ago * DAY,
                        "ach_unlocked": unl,
                        "ach_total": tot,
                        "score_unlocked": gs,
                    }
                    for gid, gname, minutes, ago, unl, tot, gs in games
                ],
                now,
            )


def dated(news: list[dict] | None) -> list[dict] | None:
    """News a week apart, newest first; the oldest item has no date."""
    if news is None:
        return None
    now = int(time.time())
    return [{**n, "date": now - (i * 7 + 1) * DAY if i < len(news) - 1 else None} for i, n in enumerate(news)]


def unlocks(store: Store, platform: str, game_id: str, every: int) -> dict[str, int]:
    """A friend's unlocks: every n-th of the game's achievements, a day apart."""
    ids = [
        r["ach_id"]
        for r in store.q("SELECT ach_id FROM achievements WHERE platform=? AND game_id=?", platform, game_id)
    ]
    base = int(time.time()) - 200 * DAY
    return {aid: (base + i * DAY if i % every == 0 else 0) for i, aid in enumerate(ids)}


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
    add_playstation(store, start, now)
    store.set_screen_time(limit=480, curfew=True, curfew_start="22:00", curfew_end="07:00")
    store.presence("steam", "900001", "Starfall Tactics", now - 2400, 99999)
    store.presence("steam", "900001", "Starfall Tactics", now - 30, 99999)
    store.rebuild_estimates()
    add_social(store, now)
    return store


# (id, name, lifetime minutes, days since played, device, trophies per tier: bronze, silver, gold, platinum)
PSN_GAMES = [
    ("PPSA10001", "Tidebreaker", 3900, 1, "PS5", (30, 10, 4, 1)),
    ("CUSA20002", "Lantern Drift", 1250, 9, "PS4", (18, 6, 2, 1)),
    ("PPSA10003", "Copper Skies", 240, 30, "PS5", (12, 4, 1, 0)),
]
PSN_FRIEND = ("7700000000000000001", "Comet", "#7b61ff")


def add_playstation(store: Store, start: int, now: int) -> None:
    """PlayStation games with lifetime play time, tiered trophies and one friend; its own random stream."""
    rng = random.Random(11)
    store.set_profile("psn", "PlayerOne", avatar("#7b61ff"), 214)
    titles = []
    for game_id, name, minutes, days_ago, device, tiers in PSN_GAMES:
        played = now - days_ago * DAY
        titles.append(
            {
                "game_id": game_id,
                "name": name,
                "cover": [],
                "hero": [],
                "minutes": minutes - 300,
                "last_played": played - 7 * DAY,
                "first_played": start,
                "devices": [device],
            }
        )
        items = []
        for tier, count in zip(("bronze", "silver", "gold", "platinum"), tiers, strict=True):
            for i in range(count):
                unlocked = tier != "platinum" and rng.random() < 0.6
                items.append(
                    {
                        "id": f"{tier}{i}",
                        "name": f"{name} {tier} {i + 1}",
                        "description": "Made-up trophy for the preview.",
                        "unlocked": unlocked,
                        "unlocked_at": played - rng.randint(0, 200) * DAY if unlocked else None,
                        "rarity": round(rng.uniform(0.5, 70), 1),
                        "score": {"bronze": 15, "silver": 30, "gold": 90, "platinum": 300}[tier],
                        "tier": tier,
                    }
                )
        store.apply_psn_titles(titles[-1:], start)
        store.apply_psn_titles([{**titles[-1], "minutes": minutes, "last_played": played}], played)
        store.put_achievements("psn", game_id, items)
    friend_id, name, color = PSN_FRIEND
    store.apply_friends(
        "psn",
        [
            {
                "friend_id": friend_id,
                "name": name,
                "avatar_url": avatar(color),
                "online": 1,
                "status": "Playing Tidebreaker",
                "game_id": "PPSA10001",
                "game_name": "Tidebreaker",
                "last_seen": None,
                "since": None,
                "score": None,
                "private": 0,
            }
        ],
        now,
    )
    store.put_friend_games(
        "psn",
        friend_id,
        [
            {"game_id": "PPSA10001", "name": "Tidebreaker", "minutes": 6100, "last_played": now},
            {"game_id": "CUSA20002", "name": "Lantern Drift", "minutes": 300, "last_played": now - 40 * DAY},
            {"game_id": "PPSA10099", "name": "Harbor Lights", "minutes": 880, "last_played": now - 3 * DAY},
        ],
        now,
    )


def main() -> None:
    out = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else OUT
    if len(sys.argv) > 2:  # reproduce a fixture: pin the clock it was generated at
        fixed = float(sys.argv[2])
        time.time = lambda: fixed  # type: ignore[assignment]
    with tempfile.TemporaryDirectory() as tmp:
        store = build(Path(tmp) / "demo.db")
        for key, details in DETAILS.items():  # as if their details had been opened: genres for the mix
            store.cache("details:" + key.replace("/", ":", 1), details)
        store.set_meta("records", records.merge({}, records.compute(store)))
        store.set_goal("weekly_hours", 12)
        store.set_goal("yearly_finished", 6)
        for game in store.games()[1:3]:  # two finished this year
            store.set_notes(game["platform"], game["id"], "beaten", 5, "", None)
        current_year = datetime.now(store.tz).year
        store.save_steam_replay(
            {
                str(year): {
                    "streak": {"start": f"{year}-05-28", "days": days},
                    "first": {"900001": 1647432000},
                    "game_streaks": {"900001": {"start": f"{year}-05-28", "days": days - 2}},
                }
                for year, days in [(2023, 7), (2024, 19), (2025, 12)]
            }
        )
        summary = store.summary()
        ok = {"ok": True, "last_ok": int(time.time()) - 120, "error": None, "action": None}
        summary["configured"] = {"steam": True, "xbox": True, "psn": True, "epic": True}
        summary["status"] = {"steam_presence": ok, "xbox_presence": ok, "psn_presence": ok, "epic": ok}
        for key, details in DETAILS.items():  # as if their details had been opened
            store.cache("details:" + key.replace("/", ":", 1), details)
        games = store.games()
        data = {
            "summary": summary,
            "games": games,
            "daily": {str(days): store.daily(days) for days in (371, 9200)},
            "adjustments": store.adjustments(9200),
            "timeline": store.timeline(),
            "recent": store.recent(60),
            "history": store.recent(-1),
            "sessions": {str(days): store.sessions(days) for days in (371, 9200)},
            "session_preview": {
                str(s["id"]): store.session_preview(s["id"], s["platform"], s["game_id"], s["start"], s["end"])
                for s in store.sessions(9200)
                if not s["open"]
            },
            "game": {f"{g['platform']}/{g['id']}": store.game_detail(g["platform"], g["id"]) for g in games},
            "friends": store.friends(),
            "friend": {
                f"{f['platform']}/{f['id']}": store.friend_detail(f["platform"], f["id"]) for f in store.friends()
            },
            "details": {
                key: {"details": DETAILS.get(key), "news": dated(NEWS.get(key))} for key in sorted({*DETAILS, *NEWS})
            },
            "unlocks": {
                "steam/900001/76500000000000001": {"unlocks": unlocks(store, "steam", "900001", 2)},
                "steam/900001/76500000000000003": {"unlocks": None},
                "xbox/1A2B3C4D/2533000000000001": {"unlocks": unlocks(store, "xbox", "1A2B3C4D", 3)},
                f"psn/PPSA10001/{PSN_FRIEND[0]}": {"unlocks": unlocks(store, "psn", "PPSA10001", 2)},
            },
            "wrapped": {str(year): store.year_review(year) for year in (current_year - 1, current_year)},
            "generated_at": int(time.time()),
        }
        store.close()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, sort_keys=True))
    print(f"wrote {out.name} ({out.stat().st_size // 1024} KiB)")


if __name__ == "__main__":
    main()
