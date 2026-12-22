"""Network clients for Steam, OpenXBL, Epic Games and PlayStation. No storage; secrets never in messages."""

from __future__ import annotations

import asyncio
import base64
from collections import deque
from collections.abc import Awaitable, Callable
import json
import re
import time
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceNotFound
from homeassistant.helpers import config_entry_oauth2_flow

from .const import CONF_XBOX_DEVICE_CLIENT, DOMAIN, GOG_CLIENT_ID, GOG_REDIRECT, MICROSOFT_OAUTH, NINTENDO_DOMAIN
from .parsers import (
    parse_epic_catalog_item,
    parse_epic_details,
    parse_epic_library,
    parse_epic_playtime,
    parse_gog_stats,
    parse_gog_user,
    parse_iso,
    parse_nintendo_usage,
    parse_psn_details,
    parse_psn_friends,
    parse_psn_presence,
    parse_psn_profile,
    parse_psn_title_map,
    parse_psn_titles,
    parse_psn_trophies,
    parse_psn_trophy_level,
    parse_psn_unlocks,
    parse_retro_achievements,
    parse_retro_profile,
    parse_retro_progress,
    parse_retro_recent,
    parse_steam_achievements,
    parse_steam_assets,
    parse_steam_background,
    parse_steam_details,
    parse_steam_friend_ids,
    parse_steam_friends,
    parse_steam_news,
    parse_steam_owned,
    parse_steam_replay,
    parse_steam_shop_backgrounds,
    parse_steam_unlocks,
    parse_wallhaven,
    parse_xbox_account,
    parse_xbox_achievements,
    parse_xbox_details,
    parse_xbox_friends,
    parse_xbox_minutes,
    parse_xbox_presence,
    parse_xbox_titles,
    parse_xbox_unlocks,
    unwrap_xbl,
)

TIMEOUT = aiohttp.ClientTimeout(total=30)
NETWORK_ERRORS = (aiohttp.ClientError, TimeoutError, ValueError)


class ApiError(Exception):
    """A source failed; try again on the next run."""


class ReplayMismatch(ApiError):
    """Steam returned a Replay for an unexpected account or calendar year."""


class AuthError(ApiError):
    """Credentials were rejected; the user must re-authenticate."""


class NeedsAction(ApiError):
    """The source works but the owner must change a setting (shown as a repair issue)."""

    def __init__(self, issue: str) -> None:
        """Remember which repair issue to raise."""
        super().__init__(issue)
        self.issue = issue


# ---- Steam ----------------------------------------------------------------------


class SteamClient:
    """Steam Web API."""

    API = "https://api.steampowered.com"
    STORE = "https://store.steampowered.com/api/appdetails"

    def __init__(self, session: aiohttp.ClientSession, key: str, steam_id: str) -> None:
        """Key and SteamID64, vanity name or profile URL."""
        self.session, self.key, self.raw_id = session, key, steam_id
        self.steamid: str | None = None

    async def get(self, path: str, ok_status: tuple[int, ...] = (200,), **params: Any) -> Any:
        """GET a Web API method; map privacy and key failures to typed errors."""
        params.update(key=self.key, format="json")
        method = path.split("/")[1]
        try:
            async with self.session.get(self.API + path, params=params, timeout=TIMEOUT) as resp:
                status, text = resp.status, await resp.text()
        except NETWORK_ERRORS as err:  # never surface the URL: it carries the key
            raise ApiError(f"Steam {method}: {type(err).__name__}") from None
        body = None
        if status in ok_status or status == 403:
            try:
                body = json.loads(text, strict=False)  # some fields carry raw control characters
            except ValueError:
                body = None
        error = str(((body or {}).get("playerstats") or {}).get("error", "")).lower()
        if status == 403 and "not public" in error:
            raise NeedsAction("steam_private")
        if status in (401, 403) and status not in ok_status:
            raise AuthError(f"Steam rejected the API key (HTTP {status})")
        if status not in ok_status:
            raise ApiError(f"Steam {method} HTTP {status}")
        return body

    async def resolve(self) -> str:
        """SteamID64 from an ID, vanity name or profile URL."""
        if self.steamid:
            return self.steamid
        raw = self.raw_id.strip().rstrip("/")
        if match := re.search(r"(\d{17})", raw):
            self.steamid = match.group(1)
            return self.steamid
        vanity = raw.split("/id/")[-1].split("/")[0]
        data = await self.get("/ISteamUser/ResolveVanityURL/v1/", vanityurl=vanity)
        steamid = ((data or {}).get("response") or {}).get("steamid")
        if not steamid:
            raise ApiError("Steam profile not found")
        self.steamid = str(steamid)
        return self.steamid

    async def player(self) -> dict[str, Any]:
        """Player summary: name, avatar, persona state and the running game."""
        data = await self.get("/ISteamUser/GetPlayerSummaries/v2/", steamids=await self.resolve())
        players = ((data or {}).get("response") or {}).get("players") or []
        if not players:
            raise ApiError("Steam profile not returned")
        return dict(players[0])

    async def owned(self) -> list[dict[str, Any]]:
        """Owned games with lifetime minutes."""
        data = await self.get(
            "/IPlayerService/GetOwnedGames/v1/",
            steamid=await self.resolve(),
            include_appinfo=1,
            include_played_free_games=1,
        )
        games = parse_steam_owned(data)
        if not games and not ((data or {}).get("response") or {}).get("game_count"):
            raise NeedsAction("steam_library_private")
        return games

    async def assets(self, appids: list[str]) -> dict[str, dict[str, str]]:
        """Current (content-hashed) store art, 50 apps per call."""
        out: dict[str, dict[str, str]] = {}
        for i in range(0, len(appids), 50):
            request = {
                "ids": [{"appid": int(a)} for a in appids[i : i + 50]],
                "context": {"language": "english", "country_code": "US"},
                "data_request": {"include_assets": True},
            }
            out.update(
                parse_steam_assets(await self.get("/IStoreBrowseService/GetItems/v1/", input_json=json.dumps(request)))
            )
        return out

    async def replay(self, year: int) -> dict[str, Any] | None:
        """Steam Replay for a year: exact playtime per game per month."""
        steamid = await self.resolve()
        data = await self.get("/ISaleFeatureService/GetUserYearInReview/v1/", steamid=steamid, year=year)
        stats = ((data or {}).get("response") or {}).get("stats")
        if stats and (
            str(stats.get("account_id")) != str(int(steamid) - 76561197960265728) or str(stats.get("year")) != str(year)
        ):
            raise ReplayMismatch("Steam Replay account or year did not match")
        return parse_steam_replay(data, year, int(time.time()))

    async def friends(self) -> list[dict[str, Any]]:
        """Friends with status and the game each is in; NeedsAction when the list is private."""
        data = await self.get(
            "/ISteamUser/GetFriendList/v1/", ok_status=(200, 401), steamid=await self.resolve(), relationship="friend"
        )
        if not data or "friendslist" not in data:
            raise NeedsAction("steam_friends_private")
        since = parse_steam_friend_ids(data)
        ids = list(since)
        out: list[dict[str, Any]] = []
        for i in range(0, len(ids), 100):
            summary = await self.get("/ISteamUser/GetPlayerSummaries/v2/", steamids=",".join(ids[i : i + 100]))
            out += parse_steam_friends(summary, since)
        return out

    async def owned_by(self, steamid: str) -> list[dict[str, Any]] | None:
        """Another player's games with lifetime minutes; None when their library is private."""
        data = await self.get(
            "/IPlayerService/GetOwnedGames/v1/",
            ok_status=(200, 401, 403),
            steamid=steamid,
            include_appinfo=1,
            include_played_free_games=1,
        )
        if not ((data or {}).get("response") or {}).get("game_count"):
            return None
        return parse_steam_owned(data)

    async def unlocks(self, steamid: str, appid: str) -> dict[str, int] | None:
        """Another player's unlocks for a game; None when hidden."""
        try:
            data = await self.get(
                "/ISteamUserStats/GetPlayerAchievements/v1/",
                ok_status=(200, 400, 401, 403),
                appid=appid,
                steamid=steamid,
            )
        except NeedsAction:  # their profile is private: that is not the owner's setting to fix
            return None
        return parse_steam_unlocks(data)

    async def details(self, appid: str) -> dict[str, Any] | None:
        """Store page facts: release date, studios, genres, screenshots, Metacritic (no key needed)."""
        params = {"appids": appid, "l": "english", "cc": "US"}
        try:
            async with self.session.get(self.STORE, params=params, timeout=TIMEOUT) as resp:
                status = resp.status
                data = await resp.json(content_type=None) if status == 200 else None
        except NETWORK_ERRORS as err:
            raise ApiError(f"Steam store: {type(err).__name__}") from None
        if status != 200:
            raise ApiError(f"Steam store HTTP {status}")
        return parse_steam_details(data, appid)

    async def profile_background(self) -> dict[str, Any] | None:
        """The background equipped on the Steam profile, or None."""
        data = await self.get("/IPlayerService/GetProfileItemsEquipped/v1/", steamid=await self.resolve())
        return parse_steam_background(data)

    async def shop_backgrounds(self, appids: list[str]) -> list[dict[str, Any]]:
        """Points Shop profile backgrounds for these games (up to 100)."""
        if not appids:
            return []
        params: dict[str, Any] = {f"appids[{i}]": appid for i, appid in enumerate(appids)}
        params["community_item_classes[0]"] = 3  # profile backgrounds
        data = await self.get("/ILoyaltyRewardsService/QueryRewardItems/v1/", count=100, **params)
        return parse_steam_shop_backgrounds(data)

    async def news(self, appid: str) -> list[dict[str, Any]]:
        """Official announcements and patch notes, newest first."""
        data = await self.get(
            "/ISteamNews/GetNewsForApp/v2/",
            appid=appid,
            count=20,
            maxlength=600,
            feeds="steam_community_announcements",
        )
        return parse_steam_news(data)

    async def achievements(self, appid: str) -> list[dict[str, Any]]:
        """A game's achievements with icons and rarity; [] when it has none."""
        player = await self.get(
            "/ISteamUserStats/GetPlayerAchievements/v1/",
            ok_status=(200, 400),
            appid=appid,
            steamid=await self.resolve(),
            l="english",
        )
        stats = (player or {}).get("playerstats") or {}
        if not stats.get("success") or not stats.get("achievements"):
            return []
        schema = rarity = None
        try:  # icons and rarity are optional extras
            schema = await self.get("/ISteamUserStats/GetSchemaForGame/v2/", ok_status=(200, 400, 403), appid=appid)
            rarity = await self.get(
                "/ISteamUserStats/GetGlobalAchievementPercentagesForApp/v2/", ok_status=(200, 400, 403), gameid=appid
            )
        except ApiError:
            pass
        return parse_steam_achievements(player, schema, rarity)


# ---- Xbox (OpenXBL) ---------------------------------------------------------------


class WallhavenClient:
    """Wallhaven's free wallpaper search, safe-for-work only, without a key."""

    SEARCH = "https://wallhaven.cc/api/v1/search"
    LIMIT = 30  # requests a minute, below Wallhaven's 45 for everyone behind this address

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Shared Home Assistant HTTP session."""
        self.session = session
        self.calls: list[float] = []

    async def search(self, query: str, page: int = 1) -> dict[str, Any]:
        """Wide wallpapers matching the words, best match first."""
        now_ts = time.monotonic()
        self.calls = [t for t in self.calls if now_ts - t < 60]
        if len(self.calls) >= self.LIMIT:
            raise ApiError("Wallhaven: too many searches, try again in a minute")
        self.calls.append(now_ts)
        params = {
            "q": query,
            "page": str(page),
            "purity": "100",  # safe for work, always
            "categories": "111",
            "sorting": "relevance",
            "atleast": "1920x1080",
            "ratios": "landscape",
        }
        try:
            async with self.session.get(self.SEARCH, params=params, timeout=TIMEOUT) as resp:
                status = resp.status
                data = await resp.json(content_type=None) if status == 200 else None
        except NETWORK_ERRORS as err:
            raise ApiError(f"Wallhaven: {type(err).__name__}") from None
        if status != 200:
            raise ApiError(f"Wallhaven HTTP {status}")
        return parse_wallhaven(data)


class XboxClient:
    """OpenXBL (xbl.io), with a self-imposed hourly call budget under its 150/hour limit."""

    BASES = ("https://xbl.io/api/v2", "https://api.xbl.io/v2")

    def __init__(self, session: aiohttp.ClientSession, key: str, base: str | None = None, budget: int = 110) -> None:
        """API key; base is remembered once one answers."""
        self.session, self.key, self.base, self.budget = session, key, base, budget
        self.calls: deque[float] = deque()
        self.paused_until = 0.0

    def budget_left(self) -> int:
        """Calls still allowed this hour."""
        cutoff = time.time() - 3600
        while self.calls and self.calls[0] < cutoff:
            self.calls.popleft()
        return self.budget - len(self.calls)

    async def call(self, path: str, method: str = "GET", body: Any = None, base: str | None = None) -> Any:
        """Call OpenXBL; honours rate-limit headers and pauses before the limit."""
        if time.time() < self.paused_until or self.budget_left() <= 0:
            raise ApiError("OpenXBL hourly limit reached; waiting")
        self.calls.append(time.time())
        headers = {"X-Authorization": self.key, "Accept": "application/json", "Accept-Language": "en-US"}
        endpoint = next(part for part in reversed(path.split("/")) if part and not part.isdigit())
        try:
            async with self.session.request(
                method, (base or self.base or self.BASES[0]) + path, headers=headers, json=body, timeout=TIMEOUT
            ) as resp:
                status = resp.status
                remaining = resp.headers.get("X-RateLimit-Remaining", "")
                data = await resp.json(content_type=None) if status == 200 else None
        except NETWORK_ERRORS as err:
            raise ApiError(f"OpenXBL {endpoint}: {type(err).__name__}") from None
        if remaining.isdigit() and int(remaining) < 5:
            self.paused_until = time.time() + 900
        if status == 429:
            self.paused_until = time.time() + 1800
            raise ApiError("OpenXBL rate limit (HTTP 429)")
        if status in (401, 403):
            raise AuthError(f"OpenXBL rejected the API key (HTTP {status})")
        if status != 200:
            raise ApiError(f"OpenXBL {endpoint} HTTP {status}")
        return unwrap_xbl(data)

    async def account(self) -> dict[str, Any]:
        """Signed-in account; finds the working API base on first use."""
        for base in (self.base,) if self.base else self.BASES:
            try:
                account = parse_xbox_account(await self.call("/account", base=base))
            except AuthError:
                raise
            except ApiError:
                continue
            if account:
                self.base = base
                return account
        raise ApiError("OpenXBL account not returned")

    async def titles(self) -> list[dict[str, Any]]:
        """Title history."""
        return parse_xbox_titles(await self.call("/player/titleHistory"))

    async def minutes(self, xuid: str, title_ids: list[str]) -> dict[str, int]:
        """Lifetime MinutesPlayed for up to 50 titles."""
        body = {
            "arrangebyfield": "xuid",
            "xuids": [xuid],
            "stats": [{"name": "MinutesPlayed", "titleId": tid} for tid in title_ids],
        }
        return parse_xbox_minutes(await self.call("/player/stats", "POST", body))

    async def presence(self, xuid: str) -> tuple[str | None, str | None, str | None]:
        """Foreground title, if any, and the device it runs on."""
        return parse_xbox_presence(await self.call(f"/{xuid}/presence"))

    async def achievements(self, xuid: str, title_id: str, x360: bool) -> list[dict[str, Any]]:
        """A title's achievements (Xbox 360 titles use a different endpoint)."""
        path = f"/achievements/x360/{xuid}/title/{title_id}" if x360 else f"/achievements/player/{xuid}/{title_id}"
        return parse_xbox_achievements(await self.call(path), title_id)

    async def friends(self) -> list[dict[str, Any]]:
        """Friends with presence and gamerscore."""
        return parse_xbox_friends(await self.call("/friends"))

    async def titles_of(self, xuid: str) -> list[dict[str, Any]]:
        """Another player's title history with achievement progress."""
        return parse_xbox_titles(await self.call(f"/player/titleHistory/{xuid}"))

    async def unlocks(self, xuid: str, title_id: str, x360: bool) -> dict[str, int]:
        """Another player's unlocks for a title."""
        path = f"/achievements/x360/{xuid}/title/{title_id}" if x360 else f"/achievements/player/{xuid}/{title_id}"
        return parse_xbox_unlocks(await self.call(path), title_id)

    async def details(self, title_id: str) -> dict[str, Any] | None:
        """Microsoft Store facts for a title."""
        return parse_xbox_details(await self.call(f"/marketplace/title/{title_id}"))

    friend_batch = 3  # friends' title histories per hour, inside OpenXBL's budget


class XboxDeviceLogin:
    """One short-lived Microsoft device grant. Only the user code goes to the UI."""

    def __init__(self, session: aiohttp.ClientSession, client_id: str) -> None:
        self.session = session
        self.client_id = client_id

    async def _request(self, endpoint: str, **fields: str) -> tuple[int, dict[str, Any]]:
        try:
            async with self.session.post(
                f"{MICROSOFT_OAUTH}/{endpoint}",
                data={"client_id": self.client_id, **fields},
                allow_redirects=False,
                timeout=TIMEOUT,
            ) as response:
                result = await response.json(content_type=None)
        except NETWORK_ERRORS:
            raise ApiError("Microsoft sign-in unavailable") from None
        if not isinstance(result, dict):
            raise ApiError("Invalid Microsoft response")
        return response.status, result

    async def start(self) -> tuple[str, str]:
        """Return the user code and the matching Microsoft verification page."""
        started = time.monotonic()
        status, data = await self._request("devicecode", scope="XboxLive.signin offline_access")
        code, private = data.get("user_code"), data.get("device_code")
        # Microsoft personal accounts may use /link rather than /devicelogin.
        url = data.get("verification_uri")
        lifetime, interval = data.get("expires_in"), data.get("interval", 5)
        if not (
            status == 200
            and isinstance(url, str)
            and re.fullmatch(r"https://(?:www\.)?microsoft\.com/(?:link|devicelogin)/?", url)
            and isinstance(code, str)
            and re.fullmatch(r"[A-Za-z0-9-]{4,32}", code)
            and isinstance(private, str)
            and private
            and type(lifetime) is int
            and 0 < lifetime <= 3600
            and type(interval) is int
            and interval > 0
        ):
            raise ApiError("Microsoft device sign-in unavailable")
        self._device_code = private
        self._deadline = started + lifetime
        self._interval = interval
        return code, url

    async def wait(self) -> dict[str, Any]:
        """Respect Microsoft's poll interval and discard the device code on completion."""
        try:
            while self._deadline - time.monotonic() > self._interval:
                await asyncio.sleep(self._interval)
                if time.monotonic() >= self._deadline:
                    break
                status, data = await self._request(
                    "token", device_code=self._device_code, grant_type="urn:ietf:params:oauth:grant-type:device_code"
                )
                if status == 200:
                    access, refresh, seconds = (
                        data.get("access_token"),
                        data.get("refresh_token"),
                        data.get("expires_in"),
                    )
                    if not (
                        isinstance(access, str)
                        and access
                        and isinstance(refresh, str)
                        and refresh
                        and type(seconds) is int
                        and seconds > 0
                    ):
                        raise ApiError("Missing Microsoft grant")
                    return {
                        "access_token": access,
                        "refresh_token": refresh,
                        "expires_in": seconds,
                        "expires_at": time.time() + seconds,
                    }
                error = data.get("error")
                if status == 400 and error == "authorization_pending":
                    continue
                if status == 429 or error == "slow_down":
                    self._interval += 5
                    continue
                if error in ("authorization_declined", "access_denied"):
                    raise AuthError("Microsoft authorization declined")
                if error == "expired_token":
                    break
                raise ApiError("Microsoft device sign-in failed")
            raise TimeoutError
        finally:
            self._device_code = ""


async def microsoft_token(hass: HomeAssistant, entry: ConfigEntry) -> str:
    """Refresh only the current GameLedger player's Microsoft credentials."""
    if entry.domain != DOMAIN:
        raise AuthError("Sign in to Microsoft again for Xbox")
    try:
        implementation: config_entry_oauth2_flow.AbstractOAuth2Implementation
        if client_id := entry.data.get(CONF_XBOX_DEVICE_CLIENT):
            implementation = config_entry_oauth2_flow.LocalOAuth2Implementation(
                hass, DOMAIN, client_id, "", f"{MICROSOFT_OAUTH}/authorize", f"{MICROSOFT_OAUTH}/token"
            )
        else:
            implementation = await config_entry_oauth2_flow.async_get_config_entry_implementation(hass, entry)
        oauth = config_entry_oauth2_flow.OAuth2Session(hass, entry, implementation)
        await oauth.async_ensure_token_valid()
    except aiohttp.ClientResponseError as err:
        if 400 <= err.status < 500:
            raise AuthError("Sign in to Microsoft again for Xbox") from None
        raise ApiError(f"Microsoft sign-in HTTP {err.status}") from None
    except (HomeAssistantError, *NETWORK_ERRORS) as err:
        raise ApiError(f"Microsoft sign-in: {type(err).__name__}") from None
    return str(oauth.token["access_token"])


class XboxLiveClient(XboxClient):
    """Exchange GameLedger's Microsoft access token for an Xbox Live session."""

    USER_AUTH = "https://user.auth.xboxlive.com/user/authenticate"
    XSTS = "https://xsts.auth.xboxlive.com/xsts/authorize"
    CATALOG = "https://displaycatalog.mp.microsoft.com/v7.0/products"
    friend_batch = 10

    def __init__(self, session: aiohttp.ClientSession, get_token: Callable[[], Awaitable[str]]) -> None:
        super().__init__(session, "", budget=1200)
        self._microsoft_token = get_token
        self.xsts: tuple[str, str, float] | None = None  # (authorization header, xuid, valid until)
        self.xuid: str | None = None

    async def _post_auth(self, url: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            async with self.session.post(
                url, json=body, headers={"x-xbl-contract-version": "1", "Accept": "application/json"}, timeout=TIMEOUT
            ) as resp:
                status, data = resp.status, await resp.json(content_type=None) if resp.status == 200 else None
        except NETWORK_ERRORS as err:
            raise ApiError(f"Xbox Live sign-in: {type(err).__name__}") from None
        if status in (400, 401, 403):
            raise AuthError("Sign in to Microsoft again for Xbox")
        if status != 200 or not isinstance(data, dict) or not isinstance(data.get("Token"), str):
            raise ApiError(f"Xbox Live sign-in HTTP {status}")
        return data

    async def authorization(self) -> str:
        """An Xbox Live authorization header, renewed before it expires."""
        if self.xsts and time.time() < self.xsts[2] - 300:
            return self.xsts[0]
        access = await self._microsoft_token()
        user = await self._post_auth(
            self.USER_AUTH,
            {
                "RelyingParty": "http://auth.xboxlive.com",
                "TokenType": "JWT",
                "Properties": {"AuthMethod": "RPS", "SiteName": "user.auth.xboxlive.com", "RpsTicket": f"d={access}"},
            },
        )
        xsts = await self._post_auth(
            self.XSTS,
            {
                "RelyingParty": "http://xboxlive.com",
                "TokenType": "JWT",
                "Properties": {"UserTokens": [user["Token"]], "SandboxId": "RETAIL"},
            },
        )
        claims: dict[str, Any] = next(iter((xsts.get("DisplayClaims") or {}).get("xui") or []), {})
        uhs, xuid = str(claims.get("uhs") or ""), str(claims.get("xid") or "")
        if not uhs or not xuid.isdigit():
            raise ApiError("Xbox Live did not return the account")
        until = parse_iso(xsts.get("NotAfter")) or int(time.time()) + 3600
        self.xsts, self.xuid = (f"XBL3.0 x={uhs};{xsts['Token']}", xuid, until), xuid
        return self.xsts[0]

    def _route(self, path: str) -> tuple[str, str, dict[str, str] | None]:
        """OpenXBL path -> (Xbox Live URL, contract version, query)."""
        parts = [p for p in path.split("/") if p]
        me = f"xuid({self.xuid})"
        decorations = "decoration/achievement,image,scid,productId"
        if parts == ["account"]:
            return (
                "https://profile.xboxlive.com/users/me/profile/settings",
                "2",
                {"settings": "Gamertag,ModernGamertag,GameDisplayPicRaw,Gamerscore"},
            )
        if parts[:2] == ["player", "titleHistory"]:
            who = f"xuid({parts[2]})" if len(parts) > 2 else me
            return (
                f"https://titlehub.xboxlive.com/users/{who}/titles/titlehistory/{decorations}",
                "2",
                {"maxItems": "1000"},
            )
        if parts == ["player", "stats"]:
            return "https://userstats.xboxlive.com/batch", "2", None
        if parts[1:] == ["presence"]:
            return f"https://userpresence.xboxlive.com/users/xuid({parts[0]})", "3", {"level": "all"}
        if parts[0] == "achievements":
            x360 = parts[1] == "x360"
            xuid, title_id = (parts[2], parts[4]) if x360 else (parts[2], parts[3])
            return (
                f"https://achievements.xboxlive.com/users/xuid({xuid})/achievements",
                "1" if x360 else "2",
                {"titleId": title_id, "maxItems": "1000"},
            )
        if parts == ["friends"]:
            return (
                "https://peoplehub.xboxlive.com/users/me/people/social/decoration/detail,preferredColor,presenceDetail",
                "3",
                None,
            )
        if parts[:2] == ["marketplace", "title"]:
            return (
                f"https://titlehub.xboxlive.com/users/{me}/titles/titleid({parts[2]})/decoration/productId",
                "2",
                None,
            )
        raise ApiError(f"Xbox Live has no route for {parts[0]}")

    async def call(self, path: str, method: str = "GET", body: Any = None, base: str | None = None) -> Any:
        """Call the Xbox Live service behind an OpenXBL path."""
        if self.budget_left() <= 0:
            raise ApiError("Xbox Live hourly budget reached; waiting")
        auth = await self.authorization()
        url, contract, query = self._route(path)
        self.calls.append(time.time())
        headers = {
            "Authorization": auth,
            "x-xbl-contract-version": contract,
            "Accept": "application/json",
            "Accept-Language": "en-US",
        }
        endpoint = url.split("//", 1)[1].split(".", 1)[0]
        try:
            async with self.session.request(
                method, url, params=query, headers=headers, json=body, timeout=TIMEOUT
            ) as resp:
                status = resp.status
                data = await resp.json(content_type=None) if status == 200 else None
        except NETWORK_ERRORS as err:
            raise ApiError(f"Xbox Live {endpoint}: {type(err).__name__}") from None
        if status == 401:
            self.xsts = None  # renewed on the next call
            raise ApiError("Xbox Live sign-in expired; renewing")
        if status == 429:
            raise ApiError("Xbox Live rate limit (HTTP 429)")
        if status != 200:
            raise ApiError(f"Xbox Live {endpoint} HTTP {status}")
        return data

    async def account(self) -> dict[str, Any]:
        """Signed-in account."""
        account = parse_xbox_account(await self.call("/account"))
        if not account:
            raise ApiError("Xbox Live account not returned")
        return account

    async def details(self, title_id: str) -> dict[str, Any] | None:
        """Microsoft Store facts for a title, by the product id Xbox Live knows it by."""
        titles = (await self.call(f"/marketplace/title/{title_id}") or {}).get("titles") or []
        product = next((t.get("productId") for t in titles if isinstance(t, dict) and t.get("productId")), None)
        if not isinstance(product, str) or not re.fullmatch(r"[A-Za-z0-9]{12}", product):
            return None
        try:
            async with self.session.get(
                self.CATALOG,
                params={"bigIds": product, "market": "US", "languages": "en-US"},
                headers={"Accept": "application/json"},
                timeout=TIMEOUT,
            ) as resp:
                data = await resp.json(content_type=None) if resp.status == 200 else None
        except NETWORK_ERRORS as err:
            raise ApiError(f"Microsoft Store: {type(err).__name__}") from None
        return parse_xbox_details(data)


# ---- Epic Games -------------------------------------------------------------------


class EpicClient:
    """Epic Games launcher API (undocumented; as Legendary and Playnite use it).

    Sign-in exchanges a one-time authorization code for a refresh token; every refresh
    rotates it, so the caller persists each new token through `on_token`.
    """

    OAUTH = "https://account-public-service-prod03.ol.epicgames.com/account/api/oauth/token"
    LIBRARY = "https://library-service.live.use1a.on.epicgames.com/library/api/public"
    CATALOG = "https://catalog-public-service-prod06.ol.epicgames.com/catalog/api/shared/namespace"
    # The Epic Games Launcher's public client, embedded in the launcher itself.
    CLIENT = ("34a02cf8f4414e29b15921876da36f9a", "daafbccc737745039dffe53d94fc76cf")

    def __init__(
        self,
        session: aiohttp.ClientSession,
        token: dict[str, Any] | None,
        on_token: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    ) -> None:
        """Stored token (refresh_token, refresh_until, account_id, display_name)."""
        self.session, self.token, self.on_token = session, token or {}, on_token
        self.access: str | None = None
        self.access_until = 0.0

    @property
    def account_id(self) -> str | None:
        """Epic account id."""
        return self.token.get("account_id")

    @property
    def display_name(self) -> str | None:
        """Epic display name."""
        return self.token.get("display_name")

    async def _grant(self, **form: str) -> dict[str, Any]:
        basic = base64.b64encode(":".join(self.CLIENT).encode()).decode()
        try:
            async with self.session.post(
                self.OAUTH,
                data={**form, "token_type": "eg1"},
                headers={"Authorization": f"Basic {basic}"},
                timeout=TIMEOUT,
            ) as resp:
                status, data = resp.status, await resp.json(content_type=None)
        except NETWORK_ERRORS as err:
            raise ApiError(f"Epic sign-in: {type(err).__name__}") from None
        if status >= 500:
            raise ApiError(f"Epic sign-in HTTP {status}")
        if status >= 400 or not isinstance(data, dict) or "errorCode" in data or "access_token" not in data:
            raise AuthError("Epic sign-in was refused")
        self.access = data["access_token"]
        self.access_until = time.time() + int(data.get("expires_in") or 3600)
        self.token = {
            "refresh_token": data["refresh_token"],
            "refresh_until": int(time.time()) + int(data.get("refresh_expires") or 0),
            "account_id": data.get("account_id"),
            "display_name": data.get("displayName"),
        }
        if self.on_token:
            await self.on_token(self.token)
        return self.token

    async def sign_in(self, code: str) -> dict[str, Any]:
        """Exchange a one-time authorization code (or the JSON page holding it)."""
        code = code.strip()
        if code.startswith("{"):
            try:
                code = str(json.loads(code).get("authorizationCode") or "")
            except ValueError:
                code = ""
        if not re.fullmatch(r"[0-9a-fA-F]{32}", code):
            raise AuthError("That is not an Epic authorization code")
        return await self._grant(grant_type="authorization_code", code=code)

    async def ensure(self) -> None:
        """A valid access token, refreshing (and rotating) the refresh token when needed."""
        if self.access and time.time() < self.access_until - 120:
            return
        if not self.token.get("refresh_token") or self.token.get("refresh_until", 0) <= time.time():
            raise AuthError("Epic sign-in expired")
        await self._grant(grant_type="refresh_token", refresh_token=self.token["refresh_token"])

    async def _get(self, url: str, params: dict[str, str]) -> tuple[int, Any]:
        await self.ensure()
        try:
            async with self.session.get(
                url, params=params or None, headers={"Authorization": f"bearer {self.access}"}, timeout=TIMEOUT
            ) as resp:
                return resp.status, await resp.json(content_type=None) if resp.status == 200 else None
        except NETWORK_ERRORS as err:
            raise ApiError(f"Epic API: {type(err).__name__}") from None

    async def get(self, url: str, **params: str) -> Any:
        """Authorised GET; one retry with a fresh token on 401."""
        status, data = await self._get(url, params)
        if status == 401:
            self.access = None
            status, data = await self._get(url, params)
        if status == 401:
            raise AuthError("Epic rejected the sign-in")
        if status != 200:
            raise ApiError(f"Epic API HTTP {status}")
        return data

    async def library(self) -> dict[str, tuple[str, str]]:
        """Owned apps: {appName: (namespace, catalogItemId)}."""
        records: list[Any] = []
        cursor = None
        for _ in range(50):
            params = {"includeMetadata": "true", **({"cursor": cursor} if cursor else {})}
            page = await self.get(f"{self.LIBRARY}/items", **params) or {}
            records += page.get("records") or []
            cursor = (page.get("responseMetadata") or {}).get("nextCursor")
            if not cursor:
                break
        return parse_epic_library(records)

    async def playtime(self) -> dict[str, int]:
        """Lifetime seconds per app."""
        return parse_epic_playtime(await self.get(f"{self.LIBRARY}/playtime/account/{self.account_id}/all"))

    async def catalog(self, namespace: str, catalog_id: str) -> tuple[str | None, list[str], list[str], bool] | None:
        """Title, art and whether it is a base game; None when the catalog has no entry."""
        item = await self.catalog_item(namespace, catalog_id)
        return parse_epic_catalog_item(item) if item else None

    async def details(self, namespace: str, catalog_id: str) -> dict[str, Any] | None:
        """Catalog facts: description, release date, studios, screenshots."""
        item = await self.catalog_item(namespace, catalog_id)
        return parse_epic_details(item) if item else None

    async def catalog_item(self, namespace: str, catalog_id: str) -> dict[str, Any] | None:
        """The raw catalog entry."""
        items = await self.get(
            f"{self.CATALOG}/{namespace}/bulk/items",
            id=catalog_id,  # one id per call: the endpoint ignores comma lists
            includeDLCDetails="true",
            includeMainGameDetails="true",
            country="US",
            locale="en-US",
        )
        item = (items or {}).get(catalog_id)
        return item if isinstance(item, dict) else None


# ---- PC games ----------------------------------------------------------------------------
RUNNING_STATES = {"on", "running", "playing", "open", "true", "home"}


def pc_game_name(state: Any) -> str:
    """A game's name from its entity: the friendly name without process wording."""
    name = str(state.attributes.get("friendly_name") or state.object_id.replace("_", " "))
    name = re.sub(r"(?i)\.exe\b|\b(process|running|is running)\b|^system monitor\b", " ", name)
    return re.sub(r"\s+", " ", name).strip(" -:") or state.entity_id


class PcClient:
    """Games on a PC, seen through entities that are on while each game runs.

    System Monitor's process sensors, HASS.Agent or IoTLink process sensors, or any
    binary sensor, switch or helper work; a numeric sensor counts as running above zero.
    """

    def __init__(self, hass: HomeAssistant, entity_ids: list[str]) -> None:
        """One entity per game."""
        self.hass, self.entity_ids = hass, entity_ids

    def running(self) -> list[dict[str, str]]:
        """Games running now, in the order they were set up."""
        games = []
        for entity_id in self.entity_ids:
            state = self.hass.states.get(entity_id)
            if state is None:
                continue
            value = state.state.casefold()
            try:
                on = value in RUNNING_STATES or float(value) > 0
            except ValueError:
                on = False
            if on:
                games.append({"id": entity_id, "name": pc_game_name(state)})
        return games


# ---- GOG ------------------------------------------------------------------------------
class GogClient:
    """GOG (the GOG Galaxy client's sign-in, as Heroic and lgogdownloader use it).

    Sign-in exchanges the one-time code from GOG's login page for a refresh token,
    rotated on every refresh and persisted through `on_token`. Per-game play time,
    last session and unlocked achievements come from the account's profile stats.
    """

    OAUTH = "https://auth.gog.com/token"
    USER = "https://embed.gog.com/userData.json"
    STATS = "https://www.gog.com/u/{username}/games/stats"
    # GOG Galaxy's public client secret, shipped in the Galaxy client and every open-source GOG tool.
    SECRET = "9d85c43b1482497dbbce61f6e4aa173a433796eeae2ca8c5f6129f2dc4de46d9"  # noqa: S105  # gitleaks:allow

    def __init__(
        self,
        session: aiohttp.ClientSession,
        token: dict[str, Any] | None,
        on_token: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    ) -> None:
        """Stored token (refresh_token, user_id, username)."""
        self.session, self.token, self.on_token = session, token or {}, on_token
        self.access: str | None = None
        self.access_until = 0.0

    @property
    def username(self) -> str | None:
        """GOG username."""
        return self.token.get("username")

    async def _grant(self, **params: str) -> dict[str, Any]:
        query = {"client_id": GOG_CLIENT_ID, "client_secret": self.SECRET, **params}
        try:
            async with self.session.get(self.OAUTH, params=query, timeout=TIMEOUT) as resp:
                status, data = resp.status, await resp.json(content_type=None)
        except NETWORK_ERRORS as err:
            raise ApiError(f"GOG sign-in: {type(err).__name__}") from None
        if status >= 500:
            raise ApiError(f"GOG sign-in HTTP {status}")
        if status >= 400 or not isinstance(data, dict) or not data.get("access_token") or not data.get("refresh_token"):
            raise AuthError("GOG sign-in was refused")
        self.access = data["access_token"]
        self.access_until = time.time() + int(data.get("expires_in") or 3600)
        self.token = {**self.token, "refresh_token": data["refresh_token"], "user_id": str(data.get("user_id") or "")}
        if not self.token.get("username"):
            user = parse_gog_user(await self.get(self.USER))
            if not user:
                raise ApiError("GOG did not return the account")
            self.token.update(user_id=user["user_id"], username=user["username"], avatar=user["avatar"])
        if self.on_token:
            await self.on_token(self.token)
        return self.token

    async def sign_in(self, code: str) -> dict[str, Any]:
        """Exchange the one-time code, or the whole address of the page GOG shows after signing in."""
        code = code.strip()
        if "code=" in code:
            code = code.split("code=", 1)[1].split("&", 1)[0]
        if not re.fullmatch(r"[A-Za-z0-9_-]{20,512}", code):
            raise AuthError("That is not a GOG sign-in code")
        return await self._grant(grant_type="authorization_code", code=code, redirect_uri=GOG_REDIRECT)

    async def ensure(self) -> None:
        """A valid access token, refreshing (and rotating) the refresh token when needed."""
        if self.access and time.time() < self.access_until - 120:
            return
        if not self.token.get("refresh_token"):
            raise AuthError("GOG sign-in expired")
        await self._grant(grant_type="refresh_token", refresh_token=self.token["refresh_token"])

    async def _get(self, url: str, params: dict[str, str]) -> tuple[int, Any]:
        await self.ensure()
        try:
            async with self.session.get(
                url, params=params or None, headers={"Authorization": f"Bearer {self.access}"}, timeout=TIMEOUT
            ) as resp:
                return resp.status, await resp.json(content_type=None) if resp.status == 200 else None
        except NETWORK_ERRORS as err:
            raise ApiError(f"GOG API: {type(err).__name__}") from None

    async def get(self, url: str, **params: str) -> Any:
        """Authorised GET; one retry with a fresh token on 401."""
        status, data = await self._get(url, params)
        if status == 401:
            self.access = None
            status, data = await self._get(url, params)
        if status == 401:
            raise AuthError("GOG rejected the sign-in")
        if status == 403:
            raise NeedsAction("gog_private")
        if status != 200:
            raise ApiError(f"GOG API HTTP {status}")
        return data

    async def games(self) -> list[dict[str, Any]]:
        """Every game on the profile, with lifetime minutes, last session and unlocked achievements."""
        await self.ensure()
        url = self.STATS.format(username=self.token["username"])
        titles: list[dict[str, Any]] = []
        page, pages = 1, 1
        while page <= min(pages, 40):
            batch, pages = parse_gog_stats(
                await self.get(url, sort="recent_playtime", order="desc", page=str(page)), self.token["user_id"]
            )
            titles += batch
            page += 1
        return titles


# ---- RetroAchievements -----------------------------------------------------------------
class RetroClient:
    """RetroAchievements' Web API: profile and rich presence, games with progress, and achievements.

    Authenticated with the player's username and Web API key (sent as the `y` parameter, so URLs are never logged).
    Requests use the account's ULID once known, since usernames can change.
    """

    API = "https://retroachievements.org/API/API_{name}.php"

    def __init__(self, session: aiohttp.ClientSession, username: str, key: str, ulid: str | None = None) -> None:
        """Username and Web API key from the RetroAchievements control panel."""
        self.session, self.username, self.key, self.ulid = session, username, key, ulid

    async def get(self, name: str, **params: str) -> Any:
        """One API call; AuthError for a rejected key or an unknown user."""
        query = {"y": self.key, "u": self.ulid or self.username, **params}
        try:
            async with self.session.get(self.API.format(name=name), params=query, timeout=TIMEOUT) as resp:
                status, data = resp.status, await resp.json(content_type=None) if resp.status == 200 else None
        except NETWORK_ERRORS as err:
            raise ApiError(f"RetroAchievements: {type(err).__name__}") from None
        if status in (401, 403):
            raise AuthError("RetroAchievements rejected the Web API key")
        if status in (404, 422):
            raise AuthError("RetroAchievements does not know that user")
        if status != 200:
            raise ApiError(f"RetroAchievements HTTP {status}")
        return data

    async def profile(self) -> dict[str, Any]:
        """Name, ULID, avatar, points and rich presence; remembers the ULID for later calls."""
        profile = parse_retro_profile(await self.get("GetUserProfile"))
        if profile is None:
            raise AuthError("RetroAchievements does not know that user")
        self.ulid = profile["ulid"] or self.ulid
        return profile

    async def games(self, pages: int = 10) -> list[dict[str, Any]]:
        """Every game the player has unlocked achievements in, with progress (500 a page)."""
        titles: list[dict[str, Any]] = []
        total = 1
        while len(titles) < total and len(titles) < pages * 500:
            batch, total = parse_retro_progress(
                await self.get("GetUserCompletionProgress", c="500", o=str(len(titles)))
            )
            if not batch:
                break
            titles += batch
        return titles

    async def recent(self) -> list[dict[str, Any]]:
        """The 50 most recently played games, with when each was last played."""
        return parse_retro_recent(await self.get("GetUserRecentlyPlayedGames", c="50"))

    async def achievements(self, game_id: str) -> list[dict[str, Any]]:
        """One game's achievements, unlocked or not."""
        return parse_retro_achievements(await self.get("GetGameInfoAndUserProgress", g=game_id))


# ---- Nintendo Switch -------------------------------------------------------------------
class NintendoClient:
    """Today's play per game for one Switch player, read through Home Assistant's Nintendo integration.

    GameLedger holds no Nintendo credentials: the Nintendo Switch parental controls integration
    signs in and polls Nintendo, and its device usage report action answers for every player.
    """

    def __init__(self, hass: HomeAssistant, device_id: str, player: str) -> None:
        """A Switch (its Home Assistant device) and the player's nickname on it."""
        self.hass, self.device_id, self.player = hass, device_id, player

    async def report(self) -> dict[str, Any]:
        """Every player's apps today, as the Nintendo integration reports them."""
        try:
            response = await self.hass.services.async_call(
                NINTENDO_DOMAIN,
                "device_usage_report",
                {"device_id": self.device_id},
                blocking=True,
                return_response=True,
            )
        except ServiceNotFound as err:
            if self.hass.config_entries.async_entries(NINTENDO_DOMAIN):
                raise ApiError("The Nintendo integration is not loaded yet") from err  # still starting: retry soon
            raise NeedsAction("nintendo_missing") from err
        except HomeAssistantError as err:
            raise ApiError(f"Nintendo usage report failed: {err}") from err
        if not isinstance(response, dict):
            raise ApiError("Nintendo usage report returned nothing")
        return response

    async def usage(self) -> list[dict[str, Any]] | None:
        """This player's games today; None when the player is no longer on the Switch."""
        for nickname, apps in (await self.report()).items():
            if str(nickname).casefold() == self.player.casefold():
                return parse_nintendo_usage(apps)
        return None


# ---- PlayStation ---------------------------------------------------------------------
class PsnClient:
    """PlayStation Network (the PlayStation App's API, as Home Assistant's own integration uses it).

    Sign-in exchanges the NPSSO cookie value for a refresh token (about two months);
    each refresh returns a new one, persisted through `on_token`. Sony allows 300
    requests per 15 minutes; the client keeps well inside that.
    """

    AUTH = "https://ca.account.sony.com/api/authz/v3/oauth"
    API = "https://m.np.playstation.com/api"
    # The PlayStation App's public client, embedded in the app itself.
    CLIENT = ("09515159-7237-4370-9b40-3806e67c0891", "ucPjka5tntB2KqsP")
    REDIRECT = "com.scee.psxandroid.scecompcall://redirect"
    SCOPE = "psn:mobile.v2.core psn:clientapp"
    WINDOW = 900

    def __init__(
        self,
        session: aiohttp.ClientSession,
        token: dict[str, Any] | None,
        on_token: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
        budget: int = 240,
    ) -> None:
        """`token` is the stored refresh token; `budget` the calls allowed per 15 minutes."""
        self.session = session
        self.token: dict[str, Any] = dict(token or {})
        self.on_token = on_token
        self.access: str | None = None
        self.access_until = 0.0
        self.budget = budget
        self.calls: deque[float] = deque()

    @property
    def account_id(self) -> str | None:
        """PlayStation account id."""
        return self.token.get("account_id")

    def budget_left(self) -> int:
        """Calls still allowed in the current 15 minutes."""
        cutoff = time.time() - self.WINDOW
        while self.calls and self.calls[0] < cutoff:
            self.calls.popleft()
        return self.budget - len(self.calls)

    async def _grant(self, **form: str) -> None:
        basic = base64.b64encode(":".join(self.CLIENT).encode()).decode()
        try:
            async with self.session.post(
                f"{self.AUTH}/token",
                data={**form, "token_format": "jwt"},
                headers={"Authorization": f"Basic {basic}"},
                timeout=TIMEOUT,
            ) as resp:
                status, data = resp.status, await resp.json(content_type=None)
        except NETWORK_ERRORS as err:
            raise ApiError(f"PlayStation sign-in: {type(err).__name__}") from None
        if status >= 500:
            raise ApiError(f"PlayStation sign-in HTTP {status}")
        if status >= 400 or not isinstance(data, dict) or "access_token" not in data or "refresh_token" not in data:
            raise AuthError("PlayStation sign-in was refused")
        self.access = data["access_token"]
        self.access_until = time.time() + int(data.get("expires_in") or 3600)
        self.token = {
            **self.token,
            "refresh_token": data["refresh_token"],
            "refresh_until": int(time.time()) + int(data.get("refresh_token_expires_in") or 0),
        }

    async def _save(self) -> None:
        if self.on_token:
            await self.on_token(self.token)

    async def sign_in(self, npsso: str) -> dict[str, Any]:
        """Exchange an NPSSO value (or the JSON page holding it) for a refresh token and the account's ids."""
        npsso = npsso.strip()
        if npsso.startswith("{"):
            try:
                npsso = str(json.loads(npsso).get("npsso") or "")
            except ValueError:
                npsso = ""
        if not re.fullmatch(r"[A-Za-z0-9]{64}", npsso):
            raise AuthError("That is not an NPSSO value")
        params = {
            "access_type": "offline",
            "client_id": self.CLIENT[0],
            "redirect_uri": self.REDIRECT,
            "response_type": "code",
            "scope": self.SCOPE,
        }
        try:
            async with self.session.get(
                f"{self.AUTH}/authorize",
                params=params,
                headers={"Cookie": f"npsso={npsso}"},
                allow_redirects=False,
                timeout=TIMEOUT,
            ) as resp:
                status, location = resp.status, resp.headers.get("Location", "")
        except NETWORK_ERRORS as err:
            raise ApiError(f"PlayStation sign-in: {type(err).__name__}") from None
        if status >= 500:
            raise ApiError(f"PlayStation sign-in HTTP {status}")
        code = re.search(r"[?&]code=([A-Za-z0-9._-]{1,128})(?:&|$)", location)
        if not code:
            raise AuthError("PlayStation did not accept that NPSSO value")
        await self._grant(grant_type="authorization_code", code=code.group(1), redirect_uri=self.REDIRECT)
        account = await self.get("https://dms.api.playstation.com/api/v1/devices/accounts/me")
        account_id = str((account or {}).get("accountId") or "")
        if not re.fullmatch(r"\d{1,20}", account_id):
            raise ApiError("PlayStation returned no account id")
        self.token["account_id"] = account_id
        await self._save()
        return self.token

    async def ensure(self) -> None:
        """A valid access token, refreshing (and saving the rotated refresh token) when needed."""
        if self.access and time.time() < self.access_until - 120:
            return
        if not self.token.get("refresh_token") or self.token.get("refresh_until", 0) <= time.time():
            raise AuthError("PlayStation sign-in expired")
        await self._grant(grant_type="refresh_token", refresh_token=self.token["refresh_token"], scope=self.SCOPE)
        await self._save()

    async def _get(self, url: str, params: dict[str, str]) -> tuple[int, Any]:
        await self.ensure()
        if self.budget_left() <= 0:
            raise ApiError("PlayStation request budget used up; trying again shortly")
        self.calls.append(time.time())
        try:
            async with self.session.get(
                url, params=params or None, headers={"Authorization": f"Bearer {self.access}"}, timeout=TIMEOUT
            ) as resp:
                return resp.status, await resp.json(content_type=None) if resp.status == 200 else None
        except NETWORK_ERRORS as err:
            raise ApiError(f"PlayStation API: {type(err).__name__}") from None

    async def get(self, url: str, ok_status: tuple[int, ...] = (200,), **params: str) -> Any:
        """Authorised GET; one retry with a fresh token on 401. Statuses in ok_status other than 200 give None."""
        status, data = await self._get(url, params)
        if status == 401:
            self.access = None
            status, data = await self._get(url, params)
        if status == 401:
            raise AuthError("PlayStation rejected the sign-in")
        if status == 429:
            raise ApiError("PlayStation rate limit reached")
        if status not in ok_status:
            raise ApiError(f"PlayStation API HTTP {status}")
        return data

    async def profile(self) -> dict[str, Any]:
        """Online ID, avatar and trophy level."""
        info = parse_psn_profile(await self.get(f"{self.API}/userProfile/v1/internal/users/{self.account_id}/profiles"))
        summary = await self.get(f"{self.API}/trophy/v1/users/me/trophySummary")
        return {**info, "level": parse_psn_trophy_level(summary)}

    async def titles(self, account_id: str = "me") -> list[dict[str, Any]] | None:
        """Every PS4 and PS5 game played, with lifetime play time; None when the player hides it."""
        out: list[dict[str, Any]] = []
        for offset in range(0, 5000, 200):
            page = await self.get(
                f"{self.API}/gamelist/v2/users/{account_id}/titles",
                ok_status=(200, 403, 404),
                categories="ps4_game,ps5_native_game,pspc_game",
                limit="200",
                offset=str(offset),
            )
            if page is None:
                return None
            out += parse_psn_titles(page)
            if page.get("nextOffset") is None:
                break
        return out

    async def presence(self) -> tuple[str | None, str | None, bool, str | None]:
        """(title id, title name, online, device)."""
        return parse_psn_presence(
            await self.get(f"{self.API}/userProfile/v1/internal/users/{self.account_id}/basicPresences", type="primary")
        )

    async def trophy_sets(self, title_ids: list[str]) -> dict[str, tuple[str, str]]:
        """Title id to its trophy set, five titles per request."""
        out: dict[str, tuple[str, str]] = {}
        for i in range(0, len(title_ids), 5):
            batch = ",".join(f"{t}_00" for t in title_ids[i : i + 5])
            out.update(
                parse_psn_title_map(
                    await self.get(f"{self.API}/trophy/v1/users/me/titles/trophyTitles", npTitleIds=batch)
                )
            )
        return out

    async def trophies(self, set_id: str, service: str) -> list[dict[str, Any]]:
        """A trophy set with the owner's progress."""
        path = f"npCommunicationIds/{set_id}/trophyGroups/all/trophies"
        definitions = await self.get(f"{self.API}/trophy/v1/{path}", npServiceName=service)
        earned = await self.get(f"{self.API}/trophy/v1/users/me/{path}", npServiceName=service)
        return parse_psn_trophies(definitions, earned)

    async def friends(self) -> list[dict[str, Any]]:
        """Friends with status and the game each is in; 100 profiles per request."""
        listing = await self.get(f"{self.API}/userProfile/v1/internal/users/me/friends", limit="1000")
        ids = [str(i) for i in (listing or {}).get("friends") or [] if re.fullmatch(r"\d{1,20}", str(i))]
        out: list[dict[str, Any]] = []
        for i in range(0, len(ids), 100):
            batch = ids[i : i + 100]
            joined = ",".join(batch)
            profiles = await self.get(f"{self.API}/userProfile/v1/internal/users/profiles", accountIds=joined)
            presences = await self.get(
                f"{self.API}/userProfile/v1/internal/users/basicPresences", type="primary", accountIds=joined
            )
            out += parse_psn_friends(batch, profiles, presences)
        return out

    async def unlocks(self, account_id: str, set_id: str, service: str) -> dict[str, int] | None:
        """A friend's trophies in one set; None when hidden."""
        data = await self.get(
            f"{self.API}/trophy/v1/users/{account_id}/npCommunicationIds/{set_id}/trophyGroups/all/trophies",
            ok_status=(200, 403, 404),
            npServiceName=service,
        )
        return parse_psn_unlocks(data) if data is not None else None

    async def details(self, title_id: str) -> dict[str, Any] | None:
        """Catalog facts for a title."""
        data = await self.get(
            f"{self.API}/catalog/v2/titles/{title_id}_00/concepts",
            ok_status=(200, 404),
            country="US",
            language="en-US",
        )
        return parse_psn_details(data) if data is not None else None
