"""Pure parsers for Steam, Xbox (OpenXBL) and Epic Games payloads."""

from __future__ import annotations

from collections.abc import Iterator
import contextlib
from datetime import UTC, datetime
import html
import re
from typing import Any
from urllib.parse import parse_qs, urlsplit

from .const import MIN_VALID_TS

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


def clean_text(value: Any, limit: int = 600) -> str:
    """Store or news markup (HTML, BBCode, bare links) to plain text of at most `limit` characters."""
    if not isinstance(value, str):
        return ""
    text = re.sub(r"<br\s*/?>|</p>|\[/?(?:p|list|olist|\*|h\d)\]", " ", value, flags=re.IGNORECASE)
    text = re.sub(r"\[img\].*?\[/img\]|\{STEAM_CLAN_IMAGE\}\S*", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]*>|\[[^\]]*\]", " ", text)
    text = re.sub(r"https?://\S+", " ", html.unescape(text))
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"
    return text


def safe_url(value: Any) -> str | None:
    """An http(s) URL upgraded to https; None for anything else (javascript:, data:, relative)."""
    if not isinstance(value, str) or not value.strip():
        return None
    url = value.strip()
    if url.startswith("//"):
        url = "https:" + url
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    return "https://" + url.split("://", 1)[1]


def nintendo_id(name: str) -> str:
    """A Switch game's id, made from its name: the usage report has nothing else."""
    return re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")[:64]


def parse_nintendo_history(summaries: Any, player: str) -> list[dict[str, Any]]:
    """One player's minutes per game per day from Nintendo's daily summaries (about the last 31 days).

    Each summary is {date, players: [{profile: {nickname}, playedGames: [{meta: {title, imageUri},
    playingTime}]}]}; playing time is in minutes.
    """
    games: dict[str, dict[str, Any]] = {}
    for summary in summaries if isinstance(summaries, list) else []:
        if not isinstance(summary, dict):
            continue
        day = summary.get("date")
        if not isinstance(day, str) or not re.fullmatch(r"\d{4}-\d\d-\d\d", day):
            continue
        for entry in summary.get("players") or []:
            profile = entry.get("profile") if isinstance(entry, dict) else None
            nickname = profile.get("nickname") if isinstance(profile, dict) else None
            if not isinstance(nickname, str) or nickname.casefold() != player.casefold():
                continue
            for played in entry.get("playedGames") or []:
                meta = played.get("meta") if isinstance(played, dict) else None
                if not isinstance(meta, dict):
                    continue
                title = meta.get("title")
                minutes = played.get("playingTime")
                if not isinstance(title, str) or isinstance(minutes, bool) or not isinstance(minutes, int | float):
                    continue
                name = clean_text(title, 120)
                game_id = nintendo_id(name)
                if not game_id or minutes <= 0:
                    continue
                game = games.setdefault(
                    game_id, {"id": game_id, "name": name, "image": safe_url(meta.get("imageUri")), "days": {}}
                )
                game["days"][day] = game["days"].get(day, 0) + min(int(minutes), 1440)
    return list(games.values())


def parse_nintendo_usage(apps: Any) -> list[dict[str, Any]]:
    """Today's minutes per game from a Nintendo usage report; ids are made from the name, which is all it has."""
    games: dict[str, dict[str, Any]] = {}
    for app in apps if isinstance(apps, list) else []:
        if not isinstance(app, dict) or not isinstance(app.get("name"), str):
            continue
        name = clean_text(app["name"], 120)
        game_id = nintendo_id(name)
        minutes = app.get("playing_time")
        if not game_id or isinstance(minutes, bool) or not isinstance(minutes, int | float):
            continue
        game = games.setdefault(
            game_id, {"id": game_id, "name": name, "minutes": 0, "image": safe_url(app.get("image"))}
        )
        game["minutes"] = max(game["minutes"], min(max(int(minutes), 0), 1440))
    return list(games.values())


def _gog_image(value: Any, formatter: str) -> str | None:
    """GOG serves images by hash without an extension; the suffix picks the size and format."""
    if not isinstance(value, str) or not value:
        return None
    return safe_url(value if re.search(r"\.(jpg|png|webp)$", value) else value + formatter)


def parse_gog_user(data: Any) -> dict[str, Any] | None:
    """The signed-in GOG account: id, username and avatar."""
    if not isinstance(data, dict) or not isinstance(data.get("username"), str) or not data.get("userId"):
        return None
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", data["username"]):
        return None
    avatar = data.get("avatar")
    return {
        "user_id": str(data["userId"]),
        "username": data["username"],
        "avatar": _gog_image(avatar, ".jpg"),
    }


def parse_gog_stats(data: Any, user_id: str) -> tuple[list[dict[str, Any]], int]:
    """One page of a GOG profile's games: lifetime minutes, last session and achievements; plus the page count."""
    if not isinstance(data, dict):
        return [], 0
    items = (data.get("_embedded") or {}).get("items") if isinstance(data.get("_embedded"), dict) else None
    titles = []
    for item in items if isinstance(items, list) else []:
        game = item.get("game") if isinstance(item, dict) else None
        if not isinstance(game, dict) or not re.fullmatch(r"\d{1,20}", str(game.get("id"))):
            continue
        stats = item.get("stats") if isinstance(item.get("stats"), dict) else {}
        mine: Any = stats.get(user_id) or next(iter(stats.values()), {}) if stats else {}
        mine = mine if isinstance(mine, dict) else {}
        cover = _gog_image(game.get("image"), "_glx_vertical_cover.jpg")
        minutes, achievements = mine.get("playtime"), mine.get("achievements")
        titles.append(
            {
                "game_id": str(game["id"]),
                "name": clean_text(game.get("title"), 120) or None,
                "cover": [cover] if cover else [],
                "hero": [],
                "devices": ["PC"],
                "last_played": parse_iso(mine.get("lastSession")),
                "minutes": max(int(minutes), 0) if isinstance(minutes, int) and not isinstance(minutes, bool) else 0,
                "achievements": achievements
                if isinstance(achievements, int) and not isinstance(achievements, bool)
                else None,
            }
        )
    pages = data.get("pages")
    return titles, pages if isinstance(pages, int) and not isinstance(pages, bool) else 1


def iso_day(value: Any) -> str | None:
    """ISO timestamp to YYYY-MM-DD; None for empty and placeholder dates."""
    ts = parse_iso(value)
    return datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%d") if ts and ts > 0 else None


def _names(values: Any) -> list[str]:
    return [str(v).strip() for v in values or [] if isinstance(v, str) and v.strip()][:4]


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


def parse_steam_details(data: Any, appid: str) -> dict[str, Any] | None:
    """Store appdetails to the panel's game details; None when the store has no page."""
    entry = (data or {}).get(str(appid)) or {}
    info = entry.get("data") if entry.get("success") else None
    if not isinstance(info, dict):
        return None
    movies = info.get("movies")
    trailers = []
    if isinstance(movies, list):
        for movie in movies:
            if isinstance(movie, dict) and isinstance(movie.get("mp4"), dict):
                url = movie["mp4"].get("max") or movie["mp4"].get("480")
                if isinstance(url, str) and re.fullmatch(
                    r"https://[a-z0-9.-]+\.steamstatic\.com/[A-Za-z0-9_./-]+\.mp4(?:\?[0-9]+)?", url
                ):
                    trailers.append(url)
    dlc = info.get("dlc")
    release = info.get("release_date") or {}
    meta = info.get("metacritic") or {}
    shots = [
        {"thumb": safe_url(s.get("path_thumbnail")), "full": safe_url(s.get("path_full"))}
        for s in info.get("screenshots") or []
    ]
    return {
        "trailers": trailers[:3],
        "dlc": [x for x in dlc if type(x) is int and 0 < x < 2**32][:50] if isinstance(dlc, list) else [],
        "description": clean_text(info.get("short_description") or info.get("about_the_game")),
        "release_date": None if release.get("coming_soon") else release.get("date") or None,
        "coming_soon": bool(release.get("coming_soon")),
        "developers": _names(info.get("developers")),
        "publishers": _names(info.get("publishers")),
        "genres": _names([g.get("description") for g in info.get("genres") or []]),
        "screenshots": [s for s in shots if s["thumb"] and s["full"]][:12],
        "website": safe_url(info.get("website")),
        "store_url": f"https://store.steampowered.com/app/{int(appid)}/",
        "score": meta.get("score") if isinstance(meta.get("score"), int) else None,
        "score_url": safe_url(meta.get("url")),
        "background": safe_url(info.get("background_raw") or info.get("background")),
    }


def parse_steam_news(data: Any, limit: int = 10) -> list[dict[str, Any]]:
    """GetNewsForApp to [{id, title, date, url, excerpt, patch}], newest first, without repeats."""
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, Any]] = set()
    for item in ((data or {}).get("appnews") or {}).get("newsitems") or []:
        title = clean_text(item.get("title"), 160)
        key = (title, item.get("date"))
        if not title or key in seen:
            continue
        seen.add(key)
        tags = item.get("tags") or []
        out.append(
            {
                "id": str(item.get("gid") or len(out)),
                "title": title,
                "date": int(item.get("date") or 0) or None,
                "url": safe_url(item.get("url")),
                "excerpt": clean_text(item.get("contents"), 280),
                "patch": "patchnotes" in tags or bool(re.search(r"\b(patch|update|hotfix)\b", title, re.I)),
            }
        )
    out.sort(key=lambda n: n["date"] or 0, reverse=True)
    return out[:limit]


def parse_steam_friend_ids(data: Any) -> dict[str, int | None]:
    """GetFriendList to {steamid: friends since}."""
    return {
        str(f["steamid"]): int(f.get("friend_since") or 0) or None
        for f in ((data or {}).get("friendslist") or {}).get("friends") or []
        if f.get("steamid") and f.get("relationship", "friend") == "friend"
    }


STEAM_STATES = {
    0: "Offline",
    1: "Online",
    2: "Busy",
    3: "Away",
    4: "Snooze",
    5: "Looking to trade",
    6: "Looking to play",
}


def parse_steam_friends(data: Any, since: dict[str, int | None]) -> list[dict[str, Any]]:
    """GetPlayerSummaries for friends to the common friend shape (no real names)."""
    out = []
    for player in ((data or {}).get("response") or {}).get("players") or []:
        steamid = str(player.get("steamid") or "")
        if steamid not in since:
            continue
        state = int(player.get("personastate") or 0)
        game = player.get("gameextrainfo")
        out.append(
            {
                "friend_id": steamid,
                "name": player.get("personaname") or "Steam friend",
                "avatar_url": safe_url(player.get("avatarfull") or player.get("avatarmedium")),
                "online": int(state > 0 or bool(game)),
                "status": f"Playing {game}" if game else STEAM_STATES.get(state, "Online"),
                "game_id": str(player.get("gameid") or "") or None,
                "game_name": game,
                "last_seen": int(player.get("lastlogoff") or 0) or None,
                "since": since[steamid],
                "score": None,
                "private": int(player.get("communityvisibilitystate", 3) != 3),
            }
        )
    return out


def parse_steam_unlocks(data: Any) -> dict[str, int] | None:
    """A player's achievements to {apiname: unlocked_at (0 when locked)}; None when hidden."""
    stats = (data or {}).get("playerstats") or {}
    if not stats.get("success"):
        return None
    return {
        str(a["apiname"]): int(a.get("unlocktime") or 0) if a.get("achieved") else 0
        for a in stats.get("achievements") or []
        if a.get("apiname")
    }


def _replay_streak(raw: Any, year: int, now: int) -> dict[str, Any] | None:
    """Steam reports UTC calendar days, not local session timestamps."""
    if not isinstance(raw, dict):
        return None
    start, days = raw.get("rtime_start"), raw.get("longest_consecutive_days")
    if type(start) is not int or type(days) is not int or not 1 <= days <= 366:
        return None
    end = start + (days - 1) * 86400
    if start < datetime(year, 1, 1, tzinfo=UTC).timestamp() or end > now:
        return None
    if end >= datetime(year + 1, 1, 1, tzinfo=UTC).timestamp():
        return None
    return {"start": datetime.fromtimestamp(start, UTC).date().isoformat(), "days": days}


def parse_steam_replay(data: Any, replay_year: int, now: int) -> dict[str, Any] | None:
    """Monthly play time, annual shares and optional milestones from Steam Replay.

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
        stamp = month.get("rtime_month")
        if (
            type(stamp) is not int
            or not datetime(replay_year, 1, 1, tzinfo=UTC).timestamp()
            <= stamp
            < datetime(replay_year + 1, 1, 1, tzinfo=UTC).timestamp()
        ):
            continue
        key = datetime.fromtimestamp(stamp, UTC).strftime("%Y-%m")
        for app in month.get("appid") or []:
            app_stats = app.get("stats") or {}
            seconds = app_stats.get("total_playtime_seconds")
            if app.get("appid") and type(seconds) is int and 0 < seconds <= 31 * 86400:
                out.setdefault(str(app["appid"]), {})[key] = [
                    seconds,
                    int(app_stats.get("total_sessions") or 0),
                ]
    # games[].rtime_first_played can be the first play *within* the year.
    # Only the lifetime field is evidence of the first time on Steam.
    cutoff = min(now, int(datetime(replay_year + 1, 1, 1, tzinfo=UTC).timestamp()) - 1)
    first = {}
    for item in stats.get("game_summary") or []:
        stamp = item.get("rtime_first_played_lifetime")
        if item.get("appid") and type(stamp) is int and MIN_VALID_TS <= stamp <= cutoff:
            first[str(item["appid"])] = stamp
    streaks = {}
    games = stats.get("games")
    if isinstance(games, list):
        for game in games:
            if isinstance(game, dict) and game.get("appid"):
                streak = _replay_streak(game.get("playtime_streak"), replay_year, now)
                if streak:
                    streaks[str(game["appid"])] = streak
    return {
        "months": out,
        "year": year,
        "first": first,
        "game_streaks": streaks,
        "streak": _replay_streak(stats.get("playtime_streak"), replay_year, now),
    }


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


def parse_xbox_friends(data: Any) -> list[dict[str, Any]]:
    """OpenXBL friends to the common friend shape (gamertag only, never the real name)."""
    out = []
    for person in (data or {}).get("people") or []:
        xuid = str(person.get("xuid") or "")
        if not xuid.isdigit():
            continue
        status = person.get("presenceText") or person.get("presenceState") or "Offline"
        online = (person.get("presenceState") or "").lower() == "online"
        out.append(
            {
                "friend_id": xuid,
                "name": person.get("gamertag") or person.get("displayName") or "Xbox friend",
                "avatar_url": safe_url(fix_xbox_img(person.get("displayPicRaw"), 208)),
                "online": int(online),
                "status": status if online else "Offline",
                "game_id": None,
                "game_name": status[8:] if online and status.startswith("Playing ") else None,
                "last_seen": parse_iso(person.get("lastSeenDateTimeUtc")),
                "since": parse_iso(person.get("addedDateTimeUtc")),
                "score": int(person["gamerScore"]) if str(person.get("gamerScore") or "").isdigit() else None,
                "private": 0,
            }
        )
    return out


def parse_xbox_details(data: Any) -> dict[str, Any] | None:
    """Microsoft Store catalog product to the panel's game details."""
    product = next(iter((data or {}).get("Products") or []), None)
    if not isinstance(product, dict):
        return None
    local: dict[str, Any] = next(iter(product.get("LocalizedProperties") or []), {}) or {}
    market: dict[str, Any] = next(iter(product.get("MarketProperties") or []), {}) or {}
    props = product.get("Properties") or {}
    images: dict[str, list[str]] = {}
    for image in local.get("Images") or []:
        url = safe_url(image.get("Uri"))
        if url:
            images.setdefault(str(image.get("ImagePurpose") or "").lower(), []).append(url)
    shots = [{"thumb": fix_xbox_img(u, 480), "full": fix_xbox_img(u, 1920)} for u in images.get("screenshot", [])]
    genres = props.get("Categories") or ([props["Category"]] if props.get("Category") else [])
    product_id = str(product.get("ProductId") or "")
    return {
        "description": clean_text(local.get("ShortDescription") or local.get("ProductDescription")),
        "release_date": iso_day(market.get("OriginalReleaseDate")),
        "coming_soon": False,
        "developers": _names([local.get("DeveloperName")]),
        "publishers": _names([local.get("PublisherName")]),
        "genres": _names(genres),
        "screenshots": shots[:12],
        "website": safe_url(local.get("PublisherWebsiteUri")),
        "store_url": f"https://www.xbox.com/games/store/x/{product_id}" if product_id.isalnum() else None,
        "score": None,
        "score_url": None,
        "background": fix_xbox_img(
            next(iter(images.get("superheroart") or images.get("titledheroart") or []), None), 1920
        ),
    }


def parse_xbox_unlocks(data: Any, title_id: str) -> dict[str, int]:
    """A player's achievements for a title to {id: unlocked_at (0 when locked)}."""
    return {a["id"]: (a["unlocked_at"] or 1) if a["unlocked"] else 0 for a in parse_xbox_achievements(data, title_id)}


# Xbox presence device types; others (unknown or new) are left unnamed.
XBOX_DEVICES = {
    "scarlett": "Xbox Series X|S",
    "xboxone": "Xbox One",
    "xbox360": "Xbox 360",
    "windowsonecore": "PC",
    "win32": "PC",
    "android": "Phone or tablet",
    "ios": "Phone or tablet",
    "web": "Browser",
}


def parse_xbox_presence(data: Any) -> tuple[str | None, str | None, str | None]:
    """(title_id, name, device) of the game in the foreground, or (None, None, None)."""
    for item in walk(data):
        titles = item.get("titles")
        for title in titles if isinstance(titles, list) else []:
            place = (title.get("placement") or "").lower()
            title_id = title.get("id") or title.get("titleId")
            name = title.get("name") or ""
            if title_id and place in ("full", "fill") and name.lower() not in XBOX_SHELL_TITLES:
                return str(title_id), name, XBOX_DEVICES.get(str(item.get("type") or "").lower())
    return None, None, None


# Steam persona state flags (EPersonaStateFlag) that say how the client is running.
STEAM_FLAG_VR = 2048
STEAM_FLAG_TENFOOT = 1024  # Big Picture, which is also the Steam Deck's interface
STEAM_FLAG_REMOTE_PLAY_TOGETHER = 8


def steam_device(flags: Any) -> str | None:
    """A device name from Steam's persona state flags, when they say something."""
    if not isinstance(flags, int) or isinstance(flags, bool):
        return None
    if flags & STEAM_FLAG_VR:
        return "VR"
    if flags & STEAM_FLAG_TENFOOT:
        return "Steam Deck or Big Picture"
    if flags & STEAM_FLAG_REMOTE_PLAY_TOGETHER:
        return "Remote Play Together"
    return None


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


def parse_epic_details(item: dict[str, Any]) -> dict[str, Any]:
    """Catalog item to the panel's game details."""
    attrs = {k: (v or {}).get("value") for k, v in (item.get("customAttributes") or {}).items() if isinstance(v, dict)}
    images = [i for i in item.get("keyImages") or [] if isinstance(i, dict)]
    shots = [safe_url(i.get("url")) for i in images if (i.get("type") or "").lower() == "screenshot"]
    wide = next((safe_url(i.get("url")) for i in images if i.get("type") in ("DieselGameBox", "OfferImageWide")), None)
    release: dict[str, Any] = next(iter(item.get("releaseInfo") or []), {}) or {}
    slug = attrs.get("com.epicgames.app.productSlug") or ""
    return {
        "description": clean_text(item.get("description")),
        "release_date": iso_day(release.get("dateAdded") or item.get("creationDate")),
        "coming_soon": False,
        "developers": _names([attrs.get("developerName") or item.get("developer")]),
        "publishers": _names([attrs.get("publisherName")]),
        "genres": [],
        "screenshots": [{"thumb": u, "full": u} for u in shots if u][:12],
        "website": None,
        "store_url": f"https://store.epicgames.com/p/{slug}" if re.fullmatch(r"[a-z0-9-]+", slug) else None,
        "score": None,
        "score_url": None,
        "background": wide,
    }


def parse_epic_playtime(data: Any) -> dict[str, int]:
    """Playtime list to {appName: lifetime seconds}."""
    return {
        item["artifactId"]: int(item.get("totalTime") or 0)
        for item in data or []
        if isinstance(item, dict) and item.get("artifactId")
    }


# ---- PlayStation ------------------------------------------------------------------
PSN_DEVICES = {"ps5_native_game": "PS5", "ps4_game": "PS4", "pspc_game": "PC"}
PSN_PLATFORMS = {"ps5": "PS5", "ps4": "PS4"}  # presence formats and platforms
PSN_TROPHY_POINTS = {"bronze": 15, "silver": 30, "gold": 90, "platinum": 300}
_PSN_DURATION = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?)?$")


def psn_minutes(value: Any) -> int:
    """An ISO-8601 duration such as PT228H56M33S to whole minutes; 0 when absent or malformed."""
    match = _PSN_DURATION.match(value) if isinstance(value, str) else None
    if not match:
        return 0
    days, hours, minutes, seconds = (float(part or 0) for part in match.groups())
    return int((days * 86400 + hours * 3600 + minutes * 60 + seconds) // 60)


def psn_title_id(value: Any) -> str | None:
    """A title id without its _00 suffix, so presence and the game list agree (PPSA01234_00 -> PPSA01234)."""
    if not isinstance(value, str) or not re.fullmatch(r"[A-Z]{4}\d{5}(_\d\d)?", value):
        return None
    return value[:9]


def _psn_images(images: Any) -> dict[str, str]:
    out: dict[str, str] = {}
    for image in images or []:
        if isinstance(image, dict) and (url := safe_url(image.get("url"))):
            out.setdefault(str(image.get("type") or "").upper(), url)
    return out


def parse_psn_titles(data: Any) -> list[dict[str, Any]]:
    """The game list to games with lifetime minutes, art, device and play dates."""
    out = []
    for title in (data or {}).get("titles") or []:
        game_id = psn_title_id(title.get("titleId"))
        if not game_id:
            continue
        concept = title.get("concept") or {}
        images = _psn_images((concept.get("media") or {}).get("images") or (title.get("media") or {}).get("images"))
        icon = safe_url(title.get("imageUrl"))
        cover = [u for u in (images.get("MASTER"), images.get("GAMEHUB_COVER_ART"), icon) if u]
        hero = [u for u in (images.get("GAMEHUB_COVER_ART"), images.get("FOUR_BY_THREE_BANNER"), icon) if u]
        out.append(
            {
                "game_id": game_id,
                "name": title.get("localizedName") or title.get("name") or f"Title {game_id}",
                "cover": cover,
                "hero": hero,
                "minutes": psn_minutes(title.get("playDuration")),
                "last_played": parse_iso(title.get("lastPlayedDateTime")),
                "first_played": parse_iso(title.get("firstPlayedDateTime")),
                "devices": [PSN_DEVICES.get(str(title.get("category")), "PlayStation")],
            }
        )
    return out


def parse_psn_profile(data: Any) -> dict[str, Any]:
    """Online ID and the largest avatar."""
    data = (data or {}).get("profile") or data or {}
    avatars = sorted(
        (a for a in data.get("avatars") or data.get("avatarUrls") or [] if isinstance(a, dict)),
        key=lambda a: {"s": 0, "m": 1, "l": 2, "xl": 3}.get(str(a.get("size")).lower(), 1),
    )
    avatar = next((safe_url(a.get("url") or a.get("avatarUrl")) for a in reversed(avatars)), None)
    return {"name": data.get("onlineId"), "avatar": avatar}


def parse_psn_presence(data: Any) -> tuple[str | None, str | None, bool, str | None]:
    """(title id, title name, online, console) from a basic presence."""
    presence = (data or {}).get("basicPresence") or data or {}
    primary = presence.get("primaryPlatformInfo") or {}
    online = str(primary.get("onlineStatus")).lower() == "online"
    game = next(iter(presence.get("gameTitleInfoList") or []), None) or {}
    title_id = psn_title_id(game.get("npTitleId"))
    console = PSN_PLATFORMS.get(str(game.get("format") or primary.get("platform") or "").lower())
    return (title_id, game.get("titleName"), online, console) if title_id and online else (None, None, online, None)


def parse_psn_trophy_level(data: Any) -> int | None:
    """Trophy level from the trophy summary."""
    level = (data or {}).get("trophyLevel")
    return int(level) if isinstance(level, int | str) and str(level).isdigit() else None


def parse_psn_title_map(data: Any) -> dict[str, tuple[str, str]]:
    """Title id to (trophy set id, service) for the titles that have trophies."""
    out = {}
    for title in (data or {}).get("titles") or []:
        game_id = psn_title_id(title.get("npTitleId"))
        sets = title.get("trophyTitles") or []
        if game_id and sets and re.fullmatch(r"NPWR\d{5}_\d\d", str(sets[0].get("npCommunicationId"))):
            out[game_id] = (
                sets[0]["npCommunicationId"],
                "trophy2" if sets[0].get("npServiceName") == "trophy2" else "trophy",
            )
    return out


def parse_psn_trophies(definitions: Any, earned: Any) -> list[dict[str, Any]]:
    """A trophy set and the owner's progress to achievement items; the score is the tier's trophy points."""
    mine = {t.get("trophyId"): t for t in (earned or {}).get("trophies") or []}
    out = []
    for trophy in (definitions or {}).get("trophies") or []:
        trophy_id = trophy.get("trophyId")
        if trophy_id is None:
            continue
        progress = mine.get(trophy_id) or {}
        tier = str(trophy.get("trophyType") or "").lower()
        rate = progress.get("trophyEarnedRate") or trophy.get("trophyEarnedRate")
        out.append(
            {
                "id": str(trophy_id),
                "name": clean_text(trophy.get("trophyName"), 120) or f"Trophy {trophy_id}",
                "description": clean_text(trophy.get("trophyDetail"), 300),
                "icon": safe_url(trophy.get("trophyIconUrl")),
                "unlocked": bool(progress.get("earned")),
                "unlocked_at": parse_iso(progress.get("earnedDateTime")) if progress.get("earned") else None,
                "rarity": float(rate) if isinstance(rate, int | float | str) and _is_number(rate) else None,
                "score": PSN_TROPHY_POINTS.get(tier),
                "tier": tier if tier in PSN_TROPHY_POINTS else None,
            }
        )
    return out


def _is_number(value: Any) -> bool:
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return True


def parse_psn_unlocks(data: Any) -> dict[str, int] | None:
    """A friend's trophies for one set: id to unlock time (1 when the time is unknown), 0 when locked."""
    trophies = (data or {}).get("trophies")
    if not isinstance(trophies, list):
        return None
    return {
        str(t["trophyId"]): (parse_iso(t.get("earnedDateTime")) or 1) if t.get("earned") else 0
        for t in trophies
        if t.get("trophyId") is not None
    }


def parse_psn_friends(account_ids: list[str], profiles: Any, presences: Any) -> list[dict[str, Any]]:
    """Friend ids, their profiles and presences to the common friend shape. Online IDs only, never real names."""
    by_id = {str(p.get("accountId")): p for p in (presences or {}).get("basicPresences") or []}
    out = []
    for account_id, profile in zip(account_ids, (profiles or {}).get("profiles") or [], strict=False):
        if not re.fullmatch(r"\d{1,20}", str(account_id)) or not isinstance(profile, dict):
            continue
        presence = by_id.get(str(account_id)) or {}
        game_id, game_name, online, _device = parse_psn_presence(presence)
        info = parse_psn_profile(profile)
        status = f"Playing {game_name}" if game_name else ("Online" if online else "Offline")
        out.append(
            {
                "friend_id": str(account_id),
                "name": info["name"] or "PlayStation friend",
                "avatar_url": info["avatar"],
                "online": int(online),
                "status": status,
                "game_id": game_id,
                "game_name": game_name,
                "last_seen": parse_iso((presence.get("primaryPlatformInfo") or {}).get("lastOnlineDate")),
                "since": None,
                "score": None,
                "private": 0,
            }
        )
    return out


def parse_psn_details(data: Any) -> dict[str, Any] | None:
    """A title's concept to the panel's game details; None when the catalog has none."""
    concept = next(iter(data), None) if isinstance(data, list) else data
    if not isinstance(concept, dict) or not concept.get("name"):
        return None
    images = _psn_images((concept.get("media") or {}).get("images"))
    shots = [
        {"thumb": url, "full": url}
        for image in (concept.get("media") or {}).get("images") or []
        if str(image.get("type")).upper() == "SCREENSHOT" and (url := safe_url(image.get("url")))
    ][:12]
    descriptions = {str(d.get("type")).upper(): d.get("value") for d in concept.get("descriptions") or []}
    release = (concept.get("releaseDate") or {}).get("value") or (concept.get("releaseDate") or {}).get("date")
    genres = [str(g).replace("_", " ").title() for g in concept.get("genres") or [] if isinstance(g, str)][:4]
    concept_id = concept.get("id")
    return {
        "description": clean_text(descriptions.get("SHORT") or descriptions.get("LONG")),
        "release_date": iso_day(release),
        "coming_soon": False,
        "developers": [],
        "publishers": _names([concept.get("publisherName")]),
        "genres": genres,
        "screenshots": shots,
        "website": None,
        "store_url": f"https://store.playstation.com/concept/{concept_id}" if str(concept_id).isdigit() else None,
        "score": None,
        "score_url": None,
        "background": images.get("GAMEHUB_COVER_ART") or images.get("BACKGROUND_LAYER_ART"),
    }


# ---- backgrounds ------------------------------------------------------------------------
STEAM_ITEMS = "https://shared.akamai.steamstatic.com/community_assets/images/items/"
_ITEM_FILE = re.compile(r"^[0-9a-f]{40}\.(?:jpg|png|webm|mp4)$")
_WALL_FULL = re.compile(r"^https://w\.wallhaven\.cc/full/[a-z0-9]{2}/wallhaven-[a-z0-9]{1,12}\.(?:jpg|png)$")
_WALL_THUMB = re.compile(r"^https://th\.wallhaven\.cc/(?:lg|small|orig)/[a-z0-9]{2}/[a-z0-9]{1,12}\.(?:jpg|png)$")


def _steam_item(appid: Any, file: Any) -> str | None:
    """A Steam community item file on Steam's CDN; None for anything that is not one."""
    if not str(appid).isdigit() or not isinstance(file, str) or not _ITEM_FILE.match(file):
        return None
    return f"{STEAM_ITEMS}{int(appid)}/{file}"


def _background(title: Any, appid: Any, image: Any, webm: Any, mp4: Any) -> dict[str, Any] | None:
    picture = _steam_item(appid, image)
    if not picture:
        return None
    return {
        "title": str(title or "Profile background")[:120],
        "appid": int(appid),
        "image": picture,
        "webm": _steam_item(appid, webm),
        "mp4": _steam_item(appid, mp4),
    }


def parse_steam_background(data: Any) -> dict[str, Any] | None:
    """The profile background a Steam user has equipped; animated ones bring their video."""
    bg = ((data or {}).get("response") or {}).get("profile_background") or {}
    parts = str(bg.get("image_large") or "").split("/")  # items/<appid>/<file>
    if len(parts) != 3 or parts[0] != "items":
        return None

    def file(key: str) -> str:
        return str(bg.get(key) or "").rsplit("/", 1)[-1]

    return _background(
        bg.get("item_title") or bg.get("name"), parts[1], parts[2], file("movie_webm"), file("movie_mp4")
    )


def parse_steam_shop_backgrounds(data: Any) -> list[dict[str, Any]]:
    """Points Shop profile backgrounds for the given games."""
    out = []
    for item in ((data or {}).get("response") or {}).get("definitions") or []:
        info = item.get("community_item_data") or {}
        if item.get("community_item_class") != 3:  # 3: profile background
            continue
        found = _background(
            info.get("item_title") or info.get("item_name"),
            item.get("appid"),
            info.get("item_image_large"),
            info.get("item_movie_webm"),
            info.get("item_movie_mp4"),
        )
        if found:
            out.append(found)
    return out


def parse_wallhaven(data: Any) -> dict[str, Any]:
    """Wallhaven search results: only images on Wallhaven's own hosts."""
    items = []
    for wall in (data or {}).get("data") or []:
        full, thumb = wall.get("path"), (wall.get("thumbs") or {}).get("large")
        wall_id = str(wall.get("id") or "")
        if not (isinstance(full, str) and _WALL_FULL.match(full)):
            continue
        if not (isinstance(thumb, str) and _WALL_THUMB.match(thumb)) or not re.fullmatch(r"[a-z0-9]{1,12}", wall_id):
            continue
        items.append(
            {
                "id": wall_id,
                "image": full,
                "thumb": thumb,
                "resolution": str(wall.get("resolution") or "")[:20],
                "page": f"https://wallhaven.cc/w/{wall_id}",
            }
        )
    meta = (data or {}).get("meta") or {}
    last = meta.get("last_page")
    return {"items": items, "pages": last if isinstance(last, int) and last > 0 else 1}


# ---- RetroAchievements -------------------------------------------------------------------
RETRO_SITE = "https://retroachievements.org"
RETRO_MEDIA = "https://media.retroachievements.org"


def _retro_media(path: Any) -> str | None:
    """A site-relative image path (/Images/012345.png, /UserPic/name.png) on RetroAchievements' media host."""
    if not isinstance(path, str) or not re.fullmatch(r"/(?:Images|UserPic|Badge)/[\w.-]{1,80}\.png", path):
        return None
    return RETRO_MEDIA + path


def _retro_id(value: Any) -> str | None:
    text = str(value) if isinstance(value, int | str) and not isinstance(value, bool) else ""
    return text if re.fullmatch(r"\d{1,10}", text) else None


def _count(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return max(value, 0)
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def parse_retro_profile(data: Any) -> dict[str, Any] | None:
    """A RetroAchievements user profile: name, stable id, avatar, points and rich presence."""
    if not isinstance(data, dict) or not isinstance(data.get("User"), str) or not data["User"].strip():
        return None
    ulid = data.get("ULID")
    message = clean_text(data.get("RichPresenceMsg"), 200) or None
    return {
        "name": clean_text(data["User"], 40),
        "ulid": ulid if isinstance(ulid, str) and re.fullmatch(r"[0-9A-HJKMNP-TV-Z]{26}", ulid) else None,
        "avatar": _retro_media(data.get("UserPic")),
        "points": _count(data.get("TotalPoints")),
        "presence": message,
        "presence_at": parse_iso(data.get("RichPresenceMsgDate")),
        "game_id": _retro_id(data.get("LastGameID")),
    }


def _retro_title(item: dict[str, Any], game_id: str) -> dict[str, Any]:
    icon = _retro_media(item.get("ImageIcon"))
    console = clean_text(item.get("ConsoleName"), 40)
    return {
        "game_id": game_id,
        "name": clean_text(item.get("Title"), 120) or None,
        "cover": [icon] if icon else [],
        "hero": [],
        "devices": [console] if console else [],
    }


def parse_retro_progress(data: Any) -> tuple[list[dict[str, Any]], int]:
    """One page of a player's games with achievements earned and possible; plus the total game count."""
    if not isinstance(data, dict) or not isinstance(data.get("Results"), list):
        return [], 0
    titles = []
    for item in data["Results"]:
        game_id = _retro_id(item.get("GameID")) if isinstance(item, dict) else None
        if game_id is None:
            continue
        titles.append(
            {
                **_retro_title(item, game_id),
                "achievements": _count(item.get("NumAwarded")),
                "total": _count(item.get("MaxPossible")),
                "last_played": parse_iso(item.get("MostRecentAwardedDate")),
            }
        )
    total = _count(data.get("Total"))
    return titles, total if total is not None else len(titles)


def parse_retro_recent(data: Any) -> list[dict[str, Any]]:
    """Recently played games, most recent first, with when each was last played."""
    titles = []
    for item in data if isinstance(data, list) else []:
        game_id = _retro_id(item.get("GameID")) if isinstance(item, dict) else None
        if game_id is None:
            continue
        titles.append(
            {
                **_retro_title(item, game_id),
                "achievements": _count(item.get("NumAchieved")),
                "total": _count(item.get("NumPossibleAchievements")),
                "last_played": parse_iso(item.get("LastPlayed")),
            }
        )
    return titles


def parse_retro_achievements(data: Any) -> list[dict[str, Any]]:
    """A game's achievements for the player: unlocked (hardcore or softcore), points and rarity among its players."""
    if not isinstance(data, dict) or not isinstance(data.get("Achievements"), dict):
        return []
    players = _count(data.get("NumDistinctPlayers")) or 0
    items = []
    for raw in data["Achievements"].values():
        ach_id = _retro_id(raw.get("ID")) if isinstance(raw, dict) else None
        if ach_id is None:
            continue
        earned = parse_iso(raw.get("DateEarnedHardcore")) or parse_iso(raw.get("DateEarned"))
        awarded = _count(raw.get("NumAwarded"))
        badge = raw.get("BadgeName")
        items.append(
            {
                "id": ach_id,
                "name": clean_text(raw.get("Title"), 120) or None,
                "description": clean_text(raw.get("Description"), 300) or None,
                "icon": _retro_media(f"/Badge/{badge}.png") if isinstance(badge, str) else None,
                "unlocked": earned is not None,
                "unlocked_at": earned,
                "rarity": round(min(awarded / players, 1) * 100, 1) if players and awarded is not None else None,
                "score": _count(raw.get("Points")),
                "order": _count(raw.get("DisplayOrder")) or 0,
            }
        )
    items.sort(key=lambda i: (i.pop("order"), int(str(i["id"]))))
    return items
