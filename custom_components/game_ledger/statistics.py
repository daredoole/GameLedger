"""Long-term statistics: hours played in each hour, per platform, back to the first tracked session.

The play time sensors only have statistics from the day GameLedger was installed. These external
statistics cover the whole ledger (imports included), for the statistics graph card and history.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import StatisticData, StatisticMeanType, StatisticMetaData
from homeassistant.components.recorder.statistics import async_add_external_statistics, get_last_statistics
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SOURCE_NAMES
from .store import now

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

    from .store import Store

_LOGGER = logging.getLogger(__name__)
HOUR = 3600
STATISTICS_MINUTE = 7  # a few minutes past each hour, once the hour is complete
REWRITE = 7 * 24 * HOUR  # sessions that close late change recent hours: write the last week again each time


def statistic_id(entry_id: str, platform: str) -> str:
    """game_ledger:<entry>_<platform>_play_time."""
    return f"{DOMAIN}:{entry_id.lower()}_{platform}_play_time"


async def async_update_statistics(hass: HomeAssistant, entry: ConfigEntry, store: Store, full: bool = False) -> None:
    """Add the hours that are complete since the last update (the first time, all of them).

    full writes every hour again, for history that changed further back than a week (an import):
    every played hour, and every hour since tracking began, when earlier updates wrote zero hours.
    """
    if "recorder" not in hass.config.components:
        return
    until = int(now()) - int(now()) % HOUR
    played = await hass.async_add_executor_job(store.hourly_play, until)
    tracking = await hass.async_add_executor_job(store.tracking_start)
    recorder = get_instance(hass)
    for platform, hours in played.items():
        sid = statistic_id(entry.entry_id, platform)
        last = await recorder.async_add_executor_job(get_last_statistics, hass, 1, sid, False, {"sum"})
        since = int(last[sid][0]["start"]) - REWRITE if last.get(sid) else None
        if full and since is not None:
            since = min(since, (tracking or since) - REWRITE)
        total = 0.0
        rows: list[StatisticData] = []
        # Every hour of the rewritten week, played or not (a shortened session leaves no stale hour);
        # before it, only the hours played.
        span = sorted(hours) if since is None else sorted({*hours, *range(since - since % HOUR, until, HOUR)})
        for hour in span:
            value = hours.get(hour, 0.0) / 60
            total += value
            if since is None or hour >= since or (full and hour in hours):
                start = dt_util.utc_from_timestamp(hour)
                rows.append(StatisticData(start=start, state=round(value, 4), sum=round(total, 4)))
        metadata = StatisticMetaData(
            has_sum=True,
            mean_type=StatisticMeanType.NONE,
            name=f"{entry.title} {SOURCE_NAMES.get(platform, platform)} play time",
            source=DOMAIN,
            statistic_id=sid,
            unit_class=None,
            unit_of_measurement=UnitOfTime.HOURS,
        )
        async_add_external_statistics(hass, metadata, rows)
        _LOGGER.debug("GameLedger statistics: %s hours for %s", len(rows), sid)
