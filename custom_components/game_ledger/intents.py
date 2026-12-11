"""Assist intents: how long you played, and what you or a friend is playing.

Registered intents reach LLM conversation agents as tools on their own; the built-in agent
needs the sentences in custom_sentences/en/game_ledger.yaml from the repository.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, intent
import voluptuous as vol

from .const import CONF_PERSON, DOMAIN, SOURCE_NAMES, SOURCES

if TYPE_CHECKING:
    from . import GameLedgerData

INTENT_PLAY_TIME = "GameLedgerPlayTime"
INTENT_NOW_PLAYING = "GameLedgerNowPlaying"
PERIODS = {"today": "today", "week": "this week", "lifetime": "in total"}
NONE_YET = {"today": "today", "week": "this week", "lifetime": "yet"}
PLATFORM_WORDS = {
    "steam": "steam",
    "xbox": "xbox",
    "playstation": "psn",
    "psn": "psn",
    "epic": "epic",
    "switch": "nintendo",
    "nintendo": "nintendo",
    "nintendoswitch": "nintendo",  # spaces are removed before the lookup
    "gog": "gog",
    "retroachievements": "retro",
    "retro": "retro",
    "pc": "pc",
    "computer": "pc",
}


def spoken(minutes: float | None) -> str:
    """2 hours and 5 minutes, 1 hour, 45 minutes, no time."""
    minutes = round(minutes or 0)
    if minutes <= 0:
        return "no time"
    hours, rest = divmod(minutes, 60)
    parts = []
    if hours:
        parts.append(f"{hours} hour{'s' if hours != 1 else ''}")
    if rest:
        parts.append(f"{rest} minute{'s' if rest != 1 else ''}")
    return " and ".join(parts)


@dataclass(frozen=True)
class Who:
    """The player an answer is about, with the grammar for them."""

    data: GameLedgerData
    name: str = "You"
    has: str = "have"
    is_: str = "are"
    hasnt: str = "haven't"


def _person_of(hass: HomeAssistant, entry: Any) -> Any:
    return hass.states.get(entry.options.get(CONF_PERSON) or "")


def _player(hass: HomeAssistant, name: str | None = None, user_id: str | None = None) -> Who | None:
    """A player by name (theirs or their person's), or the asker's own, or the first; None for an unknown name."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise intent.IntentHandleError("GameLedger is not set up")
    if name:
        for entry in entries:
            person = _person_of(hass, entry)
            names = {entry.title.casefold(), (person.name if person else "").casefold()} - {""}
            if name.casefold() in names:
                own = user_id is not None and person is not None and person.attributes.get("user_id") == user_id
                if own:
                    return Who(entry.runtime_data)
                return Who(entry.runtime_data, entry.title, "has", "is", "hasn't")
        return None
    for entry in entries:
        person = _person_of(hass, entry)
        if user_id and person and person.attributes.get("user_id") == user_id:
            return Who(entry.runtime_data)
    return Who(entries[0].runtime_data)


def _platform(value: Any) -> str | None:
    if value in (None, ""):
        return None
    platform = PLATFORM_WORDS.get(str(value).strip().lower().replace(" ", ""))
    if platform is None:
        raise intent.IntentHandleError(f"GameLedger does not track {value}")
    return platform


class PlayTimeIntent(intent.IntentHandler):
    """Play time today, this week or in total, overall or on one platform."""

    intent_type = INTENT_PLAY_TIME
    description = (
        "Reports how long the user has played video games today, this week or in total, "
        "optionally on one platform (Steam, Xbox, PlayStation or Epic), and the time left under the daily limit. "
        "Give a player's name to ask about someone else in the household."
    )
    slot_schema = {  # noqa: RUF012 - the base class declares it this way
        vol.Optional("period"): vol.In(list(PERIODS)),
        vol.Optional("platform"): cv.string,
        vol.Optional("player"): cv.string,
    }
    platforms = None

    async def async_handle(self, intent_obj: intent.Intent) -> intent.IntentResponse:
        """Answer from the latest snapshot."""
        slots = self.async_validate_slots(intent_obj.slots)
        period = slots.get("period", {}).get("value", "today")
        platform = _platform(slots.get("platform", {}).get("value"))
        asked = str(slots.get("player", {}).get("value") or "").strip()
        who = _player(intent_obj.hass, asked, intent_obj.context.user_id)
        response = intent_obj.create_response()
        if who is None:
            response.async_set_speech(f"I don't know a player called {asked}.")
            return response
        snapshot = who.data.coordinator.data or {}
        platforms = snapshot.get("platforms") or {}
        if platform:
            total = (platforms.get(platform) or {}).get(period, 0)
            if round(total or 0) > 0:
                speech = f"{who.name} played {spoken(total)} on {SOURCE_NAMES[platform]} {PERIODS[period]}."
            else:
                speech = f"{who.name} {who.hasnt} played on {SOURCE_NAMES[platform]} {NONE_YET[period]}."
        else:
            per = [(p, (platforms.get(p) or {}).get(period, 0)) for p in SOURCES]
            per = [(p, m) for p, m in per if m and round(m) > 0]
            if not per:
                speech = f"{who.name} {who.hasnt} played {NONE_YET[period]}."
            else:
                speech = f"{who.name} played {spoken(sum(m for _, m in per))} {PERIODS[period]}"
                if len(per) > 1:
                    speech += ": " + ", ".join(f"{spoken(m)} on {SOURCE_NAMES[p]}" for p, m in per)
                speech += "."
        screen_time = snapshot.get("screen_time") or {}
        if period == "today" and not platform and screen_time.get("limit"):
            speech += (
                f" {who.name} {who.has} reached today's limit."
                if screen_time.get("over_limit")
                else f" {who.name} {who.has} {spoken(screen_time.get('remaining'))} left today."
            )
        response.async_set_speech(speech)
        return response


class NowPlayingIntent(intent.IntentHandler):
    """What the user, or a friend by name, is playing."""

    intent_type = INTENT_NOW_PLAYING
    description = (
        "Tells what game the user is playing right now. Given a name, tells what that household player is "
        "playing, or whether that friend from Steam, Xbox or PlayStation is online and what they are playing."
    )
    slot_schema = {vol.Optional("name"): cv.string}  # noqa: RUF012
    platforms = None

    async def async_handle(self, intent_obj: intent.Intent) -> intent.IntentResponse:
        """Answer from the snapshot, or from the friends list."""
        slots = self.async_validate_slots(intent_obj.slots)
        name = str(slots.get("name", {}).get("value") or "").strip()
        who = _player(intent_obj.hass, name, intent_obj.context.user_id)
        if who is not None:
            snapshot = who.data.coordinator.data or {}
            if snapshot.get("playing"):
                platform = SOURCE_NAMES.get(str(snapshot.get("playing_platform")), "")
                speech = f"{who.name} {who.is_} playing {snapshot['playing']} on {platform}."
            else:
                speech = f"{who.name} {who.is_} not playing anything right now."
        else:
            data = _player(intent_obj.hass, None, intent_obj.context.user_id).data  # type: ignore[union-attr]
            friends = await intent_obj.hass.async_add_executor_job(data.store.friends)
            matches = [f for f in friends if (f.get("name") or "").casefold() == name.casefold()]
            if not matches:
                speech = f"I don't know a friend called {name}."
            else:
                friend = matches[0]  # the list puts online and in-game friends first
                where = SOURCE_NAMES[friend["platform"]]
                if friend.get("game_name"):
                    speech = f"{friend['name']} is playing {friend['game_name']} on {where}."
                elif friend.get("online"):
                    speech = f"{friend['name']} is online on {where}, not in a game."
                else:
                    speech = f"{friend['name']} is offline on {where}."
        response = intent_obj.create_response()
        response.async_set_speech(speech)
        return response


def async_setup_intents(hass: HomeAssistant) -> None:
    """Register both intents."""
    intent.async_register(hass, PlayTimeIntent())
    intent.async_register(hass, NowPlayingIntent())


def async_remove_intents(hass: HomeAssistant) -> None:
    """Remove both intents."""
    intent.async_remove(hass, INTENT_PLAY_TIME)
    intent.async_remove(hass, INTENT_NOW_PLAYING)
