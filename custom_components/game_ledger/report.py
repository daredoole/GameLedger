"""Weekly and monthly reports: a summary of a week's or a month's play, sent on schedule and on request."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import CONF_DB, DOMAIN, MONTHLY_REPORT, SOURCE_NAMES, WEEKLY_REPORT
from .entity import platform_device
from .logbook import duration

if TYPE_CHECKING:
    from . import GameLedgerConfigEntry


def player_name(entry: GameLedgerConfigEntry) -> str | None:
    """A household player's name; None for the first player, who is "you"."""
    return entry.title if CONF_DB in entry.data else None


def compose(report: dict[str, Any], player: str | None, weeks_ago: int) -> tuple[str, str]:
    """A notification title and message for a report."""
    title = f"{player}'s gaming week" if player else "Your gaming week"
    period = (
        "this week so far"
        if weeks_ago == 0
        else "last week"
        if weeks_ago == 1
        else f"the week of {report['week_start']}"
    )
    if not report["minutes"]:
        return title, f"No games played {period}."
    first = f"{duration(report['minutes'])} of play {period}"
    change = report["change_minutes"]
    if report["previous_minutes"] and weeks_ago:
        if change == 0:
            first += ", the same as the week before"
        else:
            first += f", {duration(abs(change))} {'more' if change > 0 else 'less'} than the week before"
    lines = [first + "."]
    lines += details(report)
    return title, " ".join(lines)


def details(report: dict[str, Any]) -> list[str]:
    """The most played game, the busiest day and unlocks, as sentences."""
    lines = []
    top = report["top_games"][0]
    lines.append(f"Most played: {top['name'] or 'an unknown game'} ({duration(top['minutes'])}).")
    if report["days_played"] > 1:
        busiest = report["busiest_day"]
        lines.append(f"Busiest day: {busiest['weekday']} ({duration(busiest['minutes'])}).")
    if count := report["achievements"]:
        lines.append(f"{count} achievement{'s' if count != 1 else ''} unlocked.")
    return lines


def compose_month(report: dict[str, Any], player: str | None, months_ago: int) -> tuple[str, str]:
    """A notification title and message for a monthly report; the year is named from a year back."""
    title = f"{player}'s gaming month" if player else "Your gaming month"
    name = date.fromisoformat(report["month_start"]).strftime("%B %Y" if months_ago >= 12 else "%B")
    period = "this month so far" if months_ago == 0 else f"in {name}"
    if not report["minutes"]:
        return title, f"No games played {period}."
    first = f"{duration(report['minutes'])} of play {period}"
    change = report["change_minutes"]
    if report["previous_minutes"] and months_ago:
        if change == 0:
            first += ", the same as the month before"
        else:
            first += f", {duration(abs(change))} {'more' if change > 0 else 'less'} than the month before"
    lines = [first + ".", *details(report)]
    if count := report["new_games_count"]:
        lines.append(f"{count} new game{'s' if count != 1 else ''} started.")
    return title, " ".join(lines)


async def async_build(
    hass: HomeAssistant, entry: GameLedgerConfigEntry, weeks_ago: int = 1, at: datetime | None = None
) -> dict[str, Any]:
    """The report of one player's week (counted back from `at`, now), with its title, message and platform names."""
    when = (at or dt_util.now()).timestamp()
    report = await hass.async_add_executor_job(entry.runtime_data.store.week_report, weeks_ago, when)
    for platform in report["platforms"]:
        platform["name"] = SOURCE_NAMES[platform["platform"]]
    player = player_name(entry)
    title, message = compose(report, player, weeks_ago)
    return {"entry_id": entry.entry_id, "player": player, "title": title, "message": message, **report}


async def async_build_month(
    hass: HomeAssistant, entry: GameLedgerConfigEntry, months_ago: int = 1, at: datetime | None = None
) -> dict[str, Any]:
    """The report of one player's month (counted back from `at`, now), with its title, message and platform names."""
    moment = at or dt_util.now()
    report = await hass.async_add_executor_job(entry.runtime_data.store.month_report, months_ago, moment.timestamp())
    for platform in report["platforms"]:
        platform["name"] = SOURCE_NAMES[platform["platform"]]
    player = player_name(entry)
    title, message = compose_month(report, player, months_ago)
    return {"entry_id": entry.entry_id, "player": player, "title": title, "message": message, **report}


async def async_send_monthly(hass: HomeAssistant, entry: GameLedgerConfigEntry, now: datetime) -> None:
    """On the first of each month: fire game_ledger_monthly_report on the overall device."""
    if now.day != 1:
        return
    report = await async_build_month(hass, entry, at=now)
    device = platform_device(hass, entry.entry_id, None)
    if device:
        report["device_id"] = device.id
    hass.bus.async_fire(f"{DOMAIN}_{MONTHLY_REPORT}", report)


async def async_send_weekly(hass: HomeAssistant, entry: GameLedgerConfigEntry, now: datetime) -> None:
    """Every Monday: fire game_ledger_weekly_report on the overall device for automations and the logbook."""
    if now.weekday() != 0:
        return
    report = await async_build(hass, entry, at=now)
    device = platform_device(hass, entry.entry_id, None)
    if device:
        report["device_id"] = device.id
    hass.bus.async_fire(f"{DOMAIN}_{WEEKLY_REPORT}", report)
