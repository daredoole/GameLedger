"""GameLedger backlog: games marked Backlog to play, and those beaten or completed as done."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .access import may_change_notes
from .const import DOMAIN, SOURCES
from .entity import GameLedgerEntity

if TYPE_CHECKING:
    from . import GameLedgerConfigEntry
    from .coordinator import GameLedgerCoordinator

PARALLEL_UPDATES = 0  # writes go to the local store
DONE = ("beaten", "completed")


async def async_setup_entry(
    hass: HomeAssistant, entry: GameLedgerConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the backlog list."""
    async_add_entities([BacklogList(entry.runtime_data.coordinator)])


def _invalid(key: str, **placeholders: str) -> ServiceValidationError:
    return ServiceValidationError(translation_domain=DOMAIN, translation_key=key, translation_placeholders=placeholders)


class BacklogList(GameLedgerEntity, TodoListEntity):
    """The backlog as a to-do list: adding a game puts it in the backlog, checking it off marks it beaten."""

    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM
        | TodoListEntityFeature.UPDATE_TODO_ITEM
        | TodoListEntityFeature.DELETE_TODO_ITEM
        | TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM
    )

    def __init__(self, coordinator: GameLedgerCoordinator) -> None:
        """On the GameLedger device."""
        super().__init__(coordinator, "backlog")

    @property
    def _rows(self) -> dict[str, dict[str, Any]]:
        return {f"{r['platform']}:{r['game_id']}": r for r in self.values.get("backlog") or []}

    @property
    def todo_items(self) -> list[TodoItem]:
        """Backlog games first, then the finished ones."""
        return [
            TodoItem(
                uid=uid,
                summary=row["name"] or row["game_id"],
                status=TodoItemStatus.COMPLETED if row["status"] in DONE else TodoItemStatus.NEEDS_ACTION,
                description=row["notes"] or None,
            )
            for uid, row in self._rows.items()
        ]

    async def _allowed(self) -> None:
        """The same rule as the Games page: a linked player's games are theirs (or an admin's) to change."""
        user_id = self._context.user_id if self._context else None
        if not await may_change_notes(self.hass, self.coordinator.ledger.entry, user_id):
            raise _invalid("not_allowed")

    async def _save(self, platform: str, game_id: str, **changes: Any) -> None:
        ledger = self.coordinator.ledger
        await ledger.db(ledger.store.update_notes, platform, game_id, **changes)
        await self.coordinator.async_refresh()

    async def async_create_todo_item(self, item: TodoItem) -> None:
        """Put a game from the library in the backlog, found by its name."""
        await self._allowed()
        name = (item.summary or "").strip()
        ledger = self.coordinator.ledger
        found = await ledger.db(ledger.store.find_games, name)
        exact = [g for g in found if (g["name"] or "").casefold() == name.casefold()]
        matches = exact or found
        if not name or not matches:
            raise _invalid("game_not_found", name=name)
        if len({(g["name"] or "").casefold() for g in matches}) > 1:
            raise _invalid("game_ambiguous", name=name, games=", ".join(sorted({g["name"] for g in matches})))
        game = matches[0]  # the most played, when it is on several platforms
        changes: dict[str, Any] = {"status": "backlog"}
        if item.description:
            changes["notes"] = item.description.strip()
        await self._save(game["platform"], game["game_id"], **changes)

    def _known(self, uid: str | None) -> dict[str, Any]:
        row = self._rows.get(uid or "")
        if row is None or row["platform"] not in SOURCES:
            raise _invalid("item_not_found", uid=str(uid))
        return row

    async def async_update_todo_item(self, item: TodoItem) -> None:
        """Checked off: beaten (completed stays so). Unchecked: back in the backlog. The description is the notes."""
        await self._allowed()
        row = self._known(item.uid)
        if item.summary is not None and item.summary != (row["name"] or row["game_id"]):
            raise _invalid("rename_not_supported")
        # Home Assistant fills in what was not asked for from this list, which may be a little behind the
        # Games page: only what differs from the list is a change, applied to what is stored now.
        done = item.status == TodoItemStatus.COMPLETED
        notes = (item.description or "").strip()
        ledger = self.coordinator.ledger
        await ledger.db(
            ledger.store.set_backlog_state,
            row["platform"],
            row["game_id"],
            done if done != (row["status"] in DONE) else None,
            notes if notes != (row["notes"] or "") else None,
        )
        await self.coordinator.async_refresh()

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        """Take games off the list (their rating, notes and price stay)."""
        await self._allowed()
        rows = [self._known(uid) for uid in uids]
        ledger = self.coordinator.ledger
        for row in rows:
            await ledger.db(ledger.store.update_notes, row["platform"], row["game_id"], status=None)
        await self.coordinator.async_refresh()
