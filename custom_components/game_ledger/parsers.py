"""Pure parsers for Steam, Xbox (OpenXBL) and Epic Games payloads."""

from __future__ import annotations

from collections.abc import Iterator
import contextlib
from datetime import UTC, datetime
import re
from typing import Any
from urllib.parse import parse_qs, urlsplit

STEAM_ASSET_BASE = "https://shared.steamstatic.com/store_item_assets/"
XBOX_SHELL_TITLES = {"home", "online", "xbox app", "xbox"}


def parse_iso(value: Any) -> int | None:
    """ISO-8601 to epoch seconds; None for empty values and Xbox's 0001-01-01 placeholder."""
    if not value or not isinstance(value, str) or value.startswith("0001"):
        return None
    text = re.sub(r"(\.\d{6})\d+", r"\1", value.strip().replace("Z", "+00:00"))
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return int(parsed.timestamp())


def walk(obj: Any) -> Iterator[dict[str, Any]]:
    """Yield every dict nested anywhere in obj."""
    if isinstance(obj, dict):
        yield obj
        for value in obj.values():
            yield from walk(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from walk(value)


# ---- Steam ----------------------------------------------------------------------


def parse_steam_owned(data: Any) -> list[dict[str, Any]]:
    """GetOwnedGames to [{game_id, name, minutes, recent, last_played}]."""
    out = []
    for game in ((data or {}).get("response") or {}).get("games") or []:
        appid = str(game.get("appid"))
        out.append(
            {
                "game_id": appid,
                "name": game.get("name") or f"App {appid}",
                "minutes": int(game.get("playtime_forever") or 0),
                "recent": int(game.get("playtime_2weeks") or 0),
                "last_played": int(game.get("rtime_last_played") or 0) or None,
            }
        )
    return out


def parse_steam_replay(data: Any) -> dict[str, Any] | None:
    """Steam Replay to {"months": {appid: {"YYYY-MM": [seconds, sessions]}}, "year": {appid: seconds}}.

    None when the year has no Replay (yet) or it is not shared.
    Monthly lists carry each month's top games only; every game's share of the
    year is in game_summary as a percentage of the year's total.
    """
    stats = (((data or {}).get("response") or {}).get("stats") or {}).get("playtime_stats") or {}
    months = stats.get("months")
    if not months:
        return None
    total = int((stats.get("total_stats") or {}).get("total_playtime_seconds") or 0)
    year = {
        str(item["appid"]): round(total * int(item["total_playtime_percentagex100"]) / 10000)
        for item in stats.get("game_summary") or []
        if item.get("appid") and item.get("total_playtime_percentagex100")
    }
    out: dict[str, dict[str, list[int]]] = {}
    for month in months:
        if not month.get("rtime_month"):
            continue
        key = datetime.fromtimestamp(int(month["rtime_month"]), UTC).strftime("%Y-%m")
        for app in month.get("appid") or []:
            app_stats = app.get("stats") or {}
            seconds = int(app_stats.get("total_playtime_seconds") or 0)
            if app.get("appid") and seconds > 0:
                out.setdefault(str(app["appid"]), {})[key] = [
                    seconds,
                    int(app_stats.get("total_sessions") or 0),
                ]
    return {"months": out, "year": year}


def parse_steam_assets(data: Any) -> dict[str, dict[str, str]]:
    """IStoreBrowseService/GetItems to {appid: {asset_name: absolute_url}}."""
    out = {}
    for item in ((data or {}).get("response") or {}).get("store_items") or []:
        assets = item.get("assets") or {}
        fmt = assets.get("asset_url_format")
        appid = item.get("appid") or item.get("id")
        if not fmt or not appid or "${FILENAME}" not in fmt:
            continue
        out[str(appid)] = {
            name: STEAM_ASSET_BASE + fmt.replace("${FILENAME}", value)
            for name, value in assets.items()
            if name != "asset_url_format" and isinstance(value, str) and value
        }
    return out


def steam_art(appid: str, assets: dict[str, str] | None = None) -> tuple[list[str], list[str]]:
    """Cover and hero candidates: content-hashed store art first, then the fixed paths."""
    found = assets or {}
    base = f"https://shared.steamstatic.com/store_item_assets/steam/apps/{appid}"
    cover = [
        found.get("library_capsule_2x"),
        found.get("library_capsule"),
        f"{base}/library_600x900_2x.jpg",
        f"{base}/library_600x900.jpg",
        found.get("header"),
        f"{base}/header.jpg",
    ]
    hero = [
        found.get("library_hero_2x"),
        found.get("library_hero"),
        f"{base}/library_hero.jpg",
        found.get("header"),
        f"{base}/header.jpg",
    ]
    return [u for u in cover if u], [u for u in hero if u]


def parse_steam_achievements(player: Any, schema: Any = None, rarity: Any = None) -> list[dict[str, Any]]:
    """Player achievements merged with schema (names, icons) and global rarity."""
    stats = (player or {}).get("playerstats") or {}
    info = {
        item.get("name"): item
        for item in (((schema or {}).get("game") or {}).get("availableGameStats") or {}).get("achievements") or []
    }
    percent: dict[str, float] = {}
    for item in ((rarity or {}).get("achievementpercentages") or {}).get("achievements") or []:
        with contextlib.suppress(TypeError, ValueError):
            percent[item.get("name")] = float(item.get("percent"))
    out = []
    for item in stats.get("achievements") or []:
        api_name = item.get("apiname")
        meta = info.get(api_name, {})
        done = bool(item.get("achieved"))
        out.append(
            {
                "id": api_name,
                "name": item.get("name") or meta.get("displayName") or api_name,
                "description": item.get("description") or meta.get("description"),
                "icon": meta.get("icon") if done else (meta.get("icongray") or meta.get("icon")),
                "unlocked": done,
                "unlocked_at": (int(item.get("unlocktime") or 0) or None) if done else None,
                "rarity": percent.get(api_name),
            }
        )
    return out


# ---- Xbox (OpenXBL) -------------------------------------------------------------

XBOX_IMAGE_HOST = "store-images.s-microsoft.com"


def fix_xbox_img(url: str | None, width: int = 600) -> str | None:
    """Force https and request a sized rendition from the Microsoft store CDN."""
    if not url:
        return url
    if url.startswith("http://"):
        url = "https://" + url[7:]
    parts = urlsplit(url)
    if parts.hostname == XBOX_IMAGE_HOST and "w" not in parse_qs(parts.query):
        url += ("&" if parts.query else "?") + f"w={width}"
    return url


def unwrap_xbl(data: Any) -> Any:
    """OpenXBL v2 wraps Xbox Live payloads as {"content": {...}}."""
    keys = {"titles", "profileUsers", "achievements", "statlistscollection", "people"}
    while isinstance(data, dict) and isinstance(data.get("content"), dict | list) and not keys & data.keys():
        data = data["content"]
    return data


def parse_xbox_account(data: Any) -> dict[str, Any] | None:
    """Account payload to {xuid, name, avatar, score}."""
    users = (data or {}).get("profileUsers") or []
    if not users:
        return None
    user = users[0]
    settings = {item.get("id"): item.get("value") for item in user.get("settings") or []}
    score = settings.get("Gamerscore")
    return {
        "xuid": str(user.get("id")),
        "name": settings.get("Gamertag") or settings.get("ModernGamertag"),
        "avatar": fix_xbox_img(settings.get("GameDisplayPicRaw"), 256),
        "score": int(score) if score and str(score).isdigit() else None,
    }


def parse_xbox_titles(data: Any) -> list[dict[str, Any]]:
    """Title history to games with art, devices, last played and achievement totals."""
    titles = (data or {}).get("titles")
    if titles is None:
        titles = next((d["titles"] for d in walk(data) if isinstance(d.get("titles"), list)), [])
    out = []
    for title in titles or []:
        title_id = title.get("titleId") or title.get("titleid")
        if not title_id or str(title.get("type") or "Game").lower() not in ("game", ""):
            continue
        ach = title.get("achievement") or {}
        images = {
            (img.get("type") or "").lower(): img.get("url") for img in title.get("images") or [] if img.get("url")
        }
        cover = [images.get("poster"), images.get("boxart"), title.get("displayImage")]
        hero = [
            images.get("superheroart"),
            images.get("titledheroart"),
            images.get("brandedkeyart"),
            images.get("screenshot"),
            title.get("displayImage"),
        ]
        out.append(
            {
                "game_id": str(title_id),
                "name": title.get("name") or f"Title {title_id}",
                "devices": title.get("devices") or [],
                "last_played": parse_iso((title.get("titleHistory") or {}).get("lastTimePlayed")),
                "ach_unlocked": ach.get("currentAchievements"),
                # Modern titles report 0 here; the per-title achievement sync fills the real total.
                "ach_total": ach.get("totalAchievements") or None,
                "score_unlocked": ach.get("currentGamerscore"),
                "score_total": ach.get("totalGamerscore"),
                "cover": [fix_xbox_img(u) for u in cover if u],
                "hero": [fix_xbox_img(u, 1920) for u in hero if u],
            }
        )
    return out


def parse_xbox_minutes(data: Any) -> dict[str, int]:
    """Stats payload to {title_id: lifetime MinutesPlayed}."""
    out = {}
    for item in walk(data):
        if (item.get("name") or item.get("statname")) != "MinutesPlayed":
            continue
        title_id = item.get("titleid") or item.get("titleId")
        value = item.get("value")
        if title_id is None or value in (None, ""):
            continue
        with contextlib.suppress(TypeError, ValueError):
            out[str(title_id)] = int(float(value))
    return out


def parse_xbox_achievements(data: Any, title_id: str) -> list[dict[str, Any]]:
    """Xbox One/Series and Xbox 360 achievement payloads to a common shape."""
    out = []
    for item in (data or {}).get("achievements") or []:
        if item.get("id") is None:
            continue
        progression = item.get("progression") or {}
        done = item.get("progressState") == "Achieved" or bool(item.get("unlocked") or item.get("unlockedOnline"))
        icon = next(
            (
                media.get("url")
                for media in item.get("mediaAssets") or []
                if (media.get("type") or "").lower() == "icon"
            ),
            None,
        )
        if not icon and item.get("imageId"):
            with contextlib.suppress(TypeError, ValueError):
                icon = f"https://image-ssl.xboxlive.com/global/t.{int(title_id):x}/ach/0/{int(item['imageId']):x}"
        score = item.get("gamerscore")
        for reward in item.get("rewards") or []:
            if (reward.get("type") or "").lower() == "gamerscore":
                with contextlib.suppress(TypeError, ValueError):
                    score = int(reward.get("value"))
        rarity = (item.get("rarity") or {}).get("currentPercentage")
        out.append(
            {
                "id": str(item["id"]),
                "name": item.get("name"),
                "description": item.get("description")
                if done
                else (item.get("lockedDescription") or item.get("description")),
                "icon": fix_xbox_img(icon, 128),
                "unlocked": done,
                "unlocked_at": parse_iso(progression.get("timeUnlocked") or item.get("timeUnlocked")) if done else None,
                "rarity": float(rarity) if isinstance(rarity, int | float) else None,
                "score": int(score) if str(score).isdigit() else None,
            }
        )
    return out


def parse_xbox_presence(data: Any) -> tuple[str | None, str | None]:
    """(title_id, name) of the game in the foreground, or (None, None)."""
    for item in walk(data):
        for title in item.get("titles") if isinstance(item.get("titles"), list) else []:
            place = (title.get("placement") or "").lower()
            title_id = title.get("id") or title.get("titleId")
            name = title.get("name") or ""
            if title_id and place in ("full", "fill") and name.lower() not in XBOX_SHELL_TITLES:
                return str(title_id), name
    return None, None


# ---- Epic Games -----------------------------------------------------------------


def parse_epic_library(records: Any) -> dict[str, tuple[str, str]]:
    """Library records to {appName: (namespace, catalogItemId)}, without Unreal Engine assets."""
    out = {}
    for record in records or []:
        app, namespace, catalog = (
            record.get("appName"),
            record.get("namespace"),
            record.get("catalogItemId"),
        )
        if app and namespace and catalog and namespace != "ue" and record.get("sandboxType") != "PRIVATE":
            out[app] = (namespace, catalog)
    return out


def parse_epic_catalog_item(item: dict[str, Any]) -> tuple[str | None, list[str], list[str], bool]:
    """Catalog item to (title, cover urls, hero urls, is_base_game)."""
    images: dict[str, str] = {}
    for image in item.get("keyImages") or []:
        if image.get("url") and image.get("type"):
            images.setdefault(image["type"], image["url"])
    categories = {c.get("path") for c in item.get("categories") or []}
    base = not item.get("mainGameItem") and ("games" in categories or "applications" in categories or not categories)
    cover = [images[t] for t in ("DieselGameBoxTall", "OfferImageTall", "Thumbnail") if t in images]
    hero = [images[t] for t in ("DieselGameBox", "OfferImageWide", "DieselGameBoxLogo") if t in images]
    return item.get("title"), cover, hero, base


def parse_epic_playtime(data: Any) -> dict[str, int]:
    """Playtime list to {appName: lifetime seconds}."""
    return {
        item["artifactId"]: int(item.get("totalTime") or 0)
        for item in data or []
        if isinstance(item, dict) and item.get("artifactId")
    }
