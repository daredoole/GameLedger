"""Payload parsers."""

from __future__ import annotations

from custom_components.game_ledger import parsers as p


def test_parse_iso():
    assert p.parse_iso("2024-01-02T03:04:05Z") == 1704164645
    assert p.parse_iso("2024-01-02T03:04:05.1234567Z") == 1704164645  # 7-digit fractions
    assert p.parse_iso("2024-01-02T03:04:05") == 1704164645  # naive means UTC
    assert p.parse_iso("0001-01-01T00:00:00Z") is None
    assert p.parse_iso("") is None
    assert p.parse_iso(5) is None
    assert p.parse_iso("not a date") is None


def test_walk_finds_nested_dicts():
    found = list(p.walk({"a": [{"b": 1}, {"c": {"d": 2}}], "e": 3}))
    assert {"b": 1} in found and {"d": 2} in found and len(found) == 4


def test_steam_owned():
    data = {
        "response": {
            "games": [
                {"appid": 10, "name": "CS", "playtime_forever": 61, "playtime_2weeks": 5, "rtime_last_played": 99},
                {"appid": 20},
            ]
        }
    }
    assert p.parse_steam_owned(data) == [
        {"game_id": "10", "name": "CS", "minutes": 61, "recent": 5, "last_played": 99},
        {"game_id": "20", "name": "App 20", "minutes": 0, "recent": 0, "last_played": None},
    ]
    assert p.parse_steam_owned(None) == []


def test_steam_replay():
    assert p.parse_steam_replay({"response": {"stats": {"playtime_stats": {}}}}, 2024, 1735689600) is None
    data = {
        "response": {
            "stats": {
                "playtime_stats": {
                    "total_stats": {"total_playtime_seconds": 10000},
                    "game_summary": [
                        {"appid": 10, "total_playtime_percentagex100": 5000},
                        {"appid": 0, "total_playtime_percentagex100": 100},
                        {"appid": 20},
                    ],
                    "months": [
                        {"rtime_month": 0},
                        {"rtime_month": 1735689600, "appid": [{"appid": 10, "stats": {"total_playtime_seconds": 90}}]},
                        {
                            "rtime_month": 1704067200,  # 2024-01
                            "appid": [
                                {"appid": 10, "stats": {"total_playtime_seconds": 3600, "total_sessions": 2}},
                                {"appid": 30, "stats": {"total_playtime_seconds": 0}},
                                {"appid": 40},
                                {"appid": 10, "stats": {"total_playtime_seconds": True}},
                                {"appid": 10, "stats": {"total_playtime_seconds": -120}},
                                {"appid": 10, "stats": {"total_playtime_seconds": 32 * 86400}},
                            ],
                        },
                    ],
                }
            }
        }
    }
    assert p.parse_steam_replay(data, 2024, 1735689600) == {
        "months": {"10": {"2024-01": [3600, 2]}},
        "year": {"10": 5000},
        "first": {},
        "streak": None,
        "game_streaks": {},
    }


def test_steam_replay_milestones():
    day = 1704067200  # Jan 1 2024 UTC
    run = {"rtime_start": day, "longest_consecutive_days": 5}
    stats = {
        "months": [{"rtime_month": day}],
        "game_summary": [
            {"appid": 10, "rtime_first_played_lifetime": day - 1},
            {"appid": 11, "rtime_first_played_lifetime": 0},
            {"appid": 12, "rtime_first_played_lifetime": "bad"},
            {"appid": 13, "rtime_first_played_lifetime": 1735689600},
            {"appid": 0, "rtime_first_played_lifetime": day},
        ],
        "games": [
            {"appid": 10, "rtime_first_played": day, "playtime_streak": run},
            {"appid": 20, "rtime_first_played": day, "playtime_streak": None},
            {"appid": 30, "playtime_streak": {**run, "rtime_start": day - 86400}},
            {"appid": 40, "playtime_streak": {**run, "rtime_start": day + 365 * 86400}},
            {"appid": 50, "playtime_streak": {**run, "longest_consecutive_days": True}},
            {},
            None,
        ],
        "playtime_streak": {**run, "longest_consecutive_days": 366},
    }
    payload = {"response": {"stats": {"playtime_stats": stats}}}
    result = p.parse_steam_replay(payload, 2024, 1738368000)
    assert result["first"] == {"10": day - 1}
    assert result["streak"] == {"start": "2024-01-01", "days": 366}
    assert result["game_streaks"] == {"10": {"start": "2024-01-01", "days": 5}}
    assert p.parse_steam_replay(payload, 2024, day)["streak"] is None
    for invalid in [0, 367, "1", None]:
        stats["playtime_streak"] = {**run, "longest_consecutive_days": invalid}
        assert p.parse_steam_replay(payload, 2024, 1735689600)["streak"] is None


def test_steam_assets():
    data = {
        "response": {
            "store_items": [
                {
                    "appid": 10,
                    "assets": {
                        "asset_url_format": "steam/apps/10/${FILENAME}?t=1",
                        "header": "header.jpg",
                        "empty": "",
                        "number": 4,
                    },
                },
                {"id": 20, "assets": {"asset_url_format": "no placeholder"}},
                {"appid": 30},
            ]
        }
    }
    assert p.parse_steam_assets(data) == {"10": {"header": p.STEAM_ASSET_BASE + "steam/apps/10/header.jpg?t=1"}}


def test_steam_art():
    cover, hero = p.steam_art("10", {"library_capsule": "https://c", "header": "https://h"})
    assert cover[0] == "https://c" and "https://h" in cover and cover[-1].endswith("/header.jpg")
    assert hero[0].endswith("/library_hero.jpg") and "https://h" in hero
    cover, hero = p.steam_art("10")
    assert len(cover) == 3 and len(hero) == 2


def test_steam_achievements():
    player = {
        "playerstats": {
            "achievements": [
                {"apiname": "A", "achieved": 1, "unlocktime": 100},
                {"apiname": "B", "achieved": 0, "name": "Bee", "description": "b"},
            ]
        }
    }
    schema = {
        "game": {
            "availableGameStats": {
                "achievements": [
                    {"name": "A", "displayName": "Ay", "icon": "i", "icongray": "g"},
                    {"name": "B", "icon": "bi", "icongray": "bg"},
                ]
            }
        }
    }
    rarity = {"achievementpercentages": {"achievements": [{"name": "A", "percent": "12.5"}, {"name": "B"}]}}
    assert p.parse_steam_achievements(player, schema, rarity) == [
        {
            "id": "A",
            "name": "Ay",
            "description": None,
            "icon": "i",
            "unlocked": True,
            "unlocked_at": 100,
            "rarity": 12.5,
        },
        {
            "id": "B",
            "name": "Bee",
            "description": "b",
            "icon": "bg",
            "unlocked": False,
            "unlocked_at": None,
            "rarity": None,
        },
    ]
    assert p.parse_steam_achievements(None) == []


def test_fix_xbox_img():
    assert p.fix_xbox_img(None) is None
    assert p.fix_xbox_img("http://store-images.s-microsoft.com/a") == "https://store-images.s-microsoft.com/a?w=600"
    assert p.fix_xbox_img("https://store-images.s-microsoft.com/a?x=1", 99) == (
        "https://store-images.s-microsoft.com/a?x=1&w=99"
    )
    assert p.fix_xbox_img("https://other/a") == "https://other/a"
    # Only the Microsoft store CDN itself, not a URL that merely mentions it.
    for url in (
        "https://evil.example/store-images.s-microsoft.com/a",
        "https://store-images.s-microsoft.com.evil.example/a",
        "https://evil.example/a?next=store-images.s-microsoft.com",
    ):
        assert p.fix_xbox_img(url) == url
    sized = "https://store-images.s-microsoft.com/a?w=300"
    assert p.fix_xbox_img(sized) == sized
    assert p.fix_xbox_img("https://store-images.s-microsoft.com/a?raw=1") == (
        "https://store-images.s-microsoft.com/a?raw=1&w=600"
    )


def test_unwrap_xbl():
    assert p.unwrap_xbl({"content": {"content": {"titles": []}}}) == {"titles": []}
    assert p.unwrap_xbl({"titles": [], "content": {}}) == {"titles": [], "content": {}}
    assert p.unwrap_xbl([1]) == [1]


def test_xbox_account():
    assert p.parse_xbox_account({}) is None
    data = {
        "profileUsers": [
            {
                "id": 2535,
                "settings": [
                    {"id": "Gamertag", "value": "Gamer"},
                    {"id": "GameDisplayPicRaw", "value": "http://img/pic"},
                    {"id": "Gamerscore", "value": "1200"},
                ],
            }
        ]
    }
    assert p.parse_xbox_account(data) == {"xuid": "2535", "name": "Gamer", "avatar": "https://img/pic", "score": 1200}
    data["profileUsers"][0]["settings"] = [{"id": "ModernGamertag", "value": "Mod"}, {"id": "Gamerscore", "value": "x"}]
    assert p.parse_xbox_account(data)["name"] == "Mod"
    assert p.parse_xbox_account(data)["score"] is None


def test_xbox_titles():
    title = {
        "titleId": "1",
        "name": "Forza",
        "devices": ["XboxSeries"],
        "titleHistory": {"lastTimePlayed": "2024-01-02T03:04:05Z"},
        "achievement": {
            "currentAchievements": 3,
            "totalAchievements": 0,
            "currentGamerscore": 30,
            "totalGamerscore": 100,
        },
        "images": [{"type": "Poster", "url": "http://p"}, {"type": "SuperHeroArt", "url": "http://h"}, {"type": "x"}],
        "displayImage": "http://d",
    }
    others = [{"titleid": "2", "type": "App"}, {"name": "no id"}, {"titleid": "3", "type": ""}]
    out = p.parse_xbox_titles({"titles": [title, *others]})
    assert [t["game_id"] for t in out] == ["1", "3"]
    assert out[0]["ach_total"] is None and out[0]["cover"] == ["https://p", "https://d"]
    assert out[0]["hero"] == ["https://h", "https://d"] and out[0]["last_played"] == 1704164645
    assert out[1]["name"] == "Title 3"
    assert [t["game_id"] for t in p.parse_xbox_titles({"wrapped": {"titles": [title]}})] == ["1"]
    assert p.parse_xbox_titles(None) == []


def test_xbox_minutes():
    data = {
        "statlistscollection": [
            {
                "stats": [
                    {"name": "MinutesPlayed", "titleid": "1", "value": "61.0"},
                    {"statname": "MinutesPlayed", "titleId": "2", "value": 5},
                    {"name": "MinutesPlayed", "titleid": "3", "value": ""},
                    {"name": "MinutesPlayed", "value": 1},
                    {"name": "MinutesPlayed", "titleid": "4", "value": "bad"},
                    {"name": "Other", "titleid": "5", "value": 1},
                ]
            }
        ]
    }
    assert p.parse_xbox_minutes(data) == {"1": 61, "2": 5}


def test_xbox_achievements():
    data = {
        "achievements": [
            {
                "id": 1,
                "name": "Modern",
                "progressState": "Achieved",
                "progression": {"timeUnlocked": "2024-01-02T03:04:05Z"},
                "mediaAssets": [{"type": "Icon", "url": "http://icon"}],
                "rewards": [
                    {"type": "Gamerscore", "value": "10"},
                    {"type": "Gamerscore", "value": "x"},
                    {"type": "Art"},
                ],
                "rarity": {"currentPercentage": 4.5},
                "description": "done",
            },
            {
                "id": 2,
                "name": "Classic",
                "unlocked": True,
                "timeUnlocked": "2010-01-01T00:00:00Z",
                "imageId": 255,
                "gamerscore": 5,
            },
            {"id": 3, "name": "Locked", "lockedDescription": "secret", "description": "d", "imageId": "bad"},
            {"name": "no id"},
        ]
    }
    out = p.parse_xbox_achievements(data, "16")
    assert out[0] == {
        "id": "1",
        "name": "Modern",
        "description": "done",
        "icon": "https://icon",
        "unlocked": True,
        "unlocked_at": 1704164645,
        "rarity": 4.5,
        "score": 10,
    }
    assert out[1]["icon"] == "https://image-ssl.xboxlive.com/global/t.10/ach/0/ff" and out[1]["score"] == 5
    assert out[2]["description"] == "secret" and out[2]["icon"] is None and out[2]["unlocked_at"] is None
    assert out[2]["score"] is None and out[2]["rarity"] is None
    assert len(out) == 3
    assert p.parse_xbox_achievements(None, "1") == []


def test_xbox_presence():
    data = {
        "people": [
            {
                "devices": [
                    {
                        "type": "Scarlett",
                        "titles": [
                            {"id": "1", "name": "Home", "placement": "Full"},
                            {"id": "2", "name": "Snapped", "placement": "Snapped"},
                            {"titleId": "3", "name": "Halo", "placement": "Fill"},
                        ],
                    }
                ]
            }
        ]
    }
    assert p.parse_xbox_presence(data) == ("3", "Halo", "Xbox Series X|S")
    assert p.parse_xbox_presence({"titles": "nope"}) == (None, None, None)
    for kind, device in (("Android", "Phone or tablet"), ("WindowsOneCore", "PC"), ("Toaster", None), (None, None)):
        one = {"devices": [{"type": kind, "titles": [{"id": "3", "name": "Halo", "placement": "Full"}]}]}
        assert p.parse_xbox_presence(one) == ("3", "Halo", device)


def test_steam_device():
    assert p.steam_device(2048 | 1024) == "VR"
    assert p.steam_device(1024 | 4096 | 8192) == "Steam Deck or Big Picture"
    assert p.steam_device(8) == "Remote Play Together"
    for flags in (0, 1, 2, None, "1024", True):
        assert p.steam_device(flags) is None


def test_epic_library():
    records = [
        {"appName": "Sugar", "namespace": "ns", "catalogItemId": "c"},
        {"appName": "Engine", "namespace": "ue", "catalogItemId": "c"},
        {"appName": "Private", "namespace": "ns", "catalogItemId": "c", "sandboxType": "PRIVATE"},
        {"appName": "Partial"},
    ]
    assert p.parse_epic_library(records) == {"Sugar": ("ns", "c")}
    assert p.parse_epic_library(None) == {}


def test_epic_catalog_item():
    item = {
        "title": "Rocket League",
        "keyImages": [
            {"type": "DieselGameBoxTall", "url": "tall"},
            {"type": "DieselGameBoxTall", "url": "second"},
            {"type": "DieselGameBox", "url": "wide"},
            {"type": "Thumbnail"},
        ],
        "categories": [{"path": "games"}],
    }
    assert p.parse_epic_catalog_item(item) == ("Rocket League", ["tall"], ["wide"], True)
    assert p.parse_epic_catalog_item({"title": "App"})[3] is True
    assert p.parse_epic_catalog_item({"categories": [{"path": "addons"}]})[3] is False
    assert p.parse_epic_catalog_item({"mainGameItem": {"id": "x"}, "categories": [{"path": "games"}]})[3] is False


def test_epic_playtime():
    data = [{"artifactId": "Sugar", "totalTime": 120}, {"artifactId": "Zero"}, {"totalTime": 5}, "junk"]
    assert p.parse_epic_playtime(data) == {"Sugar": 120, "Zero": 0}
    assert p.parse_epic_playtime(None) == {}
