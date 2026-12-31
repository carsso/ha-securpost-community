"""Mailbox events, as automations see them."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event

from .fake_api import event

if TYPE_CHECKING:
    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import Event, EventStateChangedData, HomeAssistant

    from .conftest import MockConfigEntry
    from .fake_api import FakeSecurpost

ENTITY = "event.front_door_mailbox_event"


async def _fired(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    securpost: FakeSecurpost,
    polls: list[list[int] | None],
) -> list[list[str]]:
    """Run one poll per item, None failing it, and return the ids each one fired.

    Counts what an automation with `not_from: unavailable` would run on.
    """
    fired: list[list[str]] = []

    @callback
    def record(change: Event[EventStateChangedData]) -> None:
        old, new = change.data["old_state"], change.data["new_state"]
        if old is None or "unavailable" in (old.state, new.state):
            return
        if new.attributes.get("id") != old.attributes.get("id"):
            fired[-1].append(new.attributes["id"])

    async_track_state_change_event(hass, ENTITY, record)
    for number, history in enumerate(polls):
        securpost.broken = {"/user-devices": 500} if history is None else {}
        if history is not None:
            securpost.history = [event(n) for n in history]
        fired.append([])
        if number == 0:
            await hass.config_entries.async_setup(entry.entry_id)
        else:
            await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
    return fired


@pytest.mark.parametrize(
    ("polls", "expected"),
    [
        pytest.param([[2, 1], [2, 1]], [[], []], id="nothing from before the start"),
        pytest.param([[1], [3, 2, 1]], [[], ["ev-2", "ev-3"]], id="oldest first"),
        # The client must sort, not trust the server.
        pytest.param([[1], [2, 3, 1]], [[], ["ev-2", "ev-3"]], id="unsorted history"),
        pytest.param(
            [[1], [3, 2, 1], None, [3, 2, 1]],
            [[], ["ev-2", "ev-3"], [], []],
            id="no replay after a failed poll",
        ),
        pytest.param(
            [[1], None, [2, 1]], [[], [], ["ev-2"]], id="event during an outage"
        ),
        pytest.param([[2, 1], [1], [1]], [[], [], []], id="latest entry deleted"),
        pytest.param(
            [[2, 1], [4, 3, 1]], [[], ["ev-3", "ev-4"]], id="after a deleted entry"
        ),
        pytest.param([[], [1]], [[], ["ev-1"]], id="first event of a mailbox"),
        pytest.param(
            [[0], list(range(15, -1, -1))],
            [[], [f"ev-{n}" for n in range(6, 16)]],
            id="backlog capped at ten",
        ),
    ],
)
async def test_fired_events(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    securpost: FakeSecurpost,
    polls: list[list[int] | None],
    expected: list[list[str]],
) -> None:
    assert await _fired(hass, entry, securpost, polls) == expected


async def test_event_attributes(
    hass: HomeAssistant, loaded: MockConfigEntry, securpost: FakeSecurpost
) -> None:
    securpost.history.insert(0, event(10, deviceContent="PARCEL"))
    await loaded.runtime_data.async_refresh()
    await hass.async_block_till_done()
    attributes = hass.states.get(ENTITY).attributes
    assert {
        "event_type": "mailbox_closed",
        "id": "ev-10",
        "created_at": "2026-09-08T10:00:00+00:00",
        "device_state": "MAILBOX_CLOSED",
        "trigger": "DETECTION",
        "device_content": "PARCEL",
    }.items() <= attributes.items()


async def test_values_added_to_the_api_read_as_unknown(
    hass: HomeAssistant, loaded: MockConfigEntry, securpost: FakeSecurpost
) -> None:
    new = event(10, trigger="NEW", deviceState="NEW", deviceContent="NEW")
    securpost.history.insert(0, new)
    await loaded.runtime_data.async_refresh()
    await hass.async_block_till_done()
    attributes = hass.states.get(ENTITY).attributes
    assert attributes["event_type"] == "unknown"
    for name in ("trigger", "device_state", "device_content"):
        assert attributes[name] == "UNKNOWN"
    assert hass.states.get("sensor.front_door_mailbox_content").state == "unknown"
    assert hass.states.get("sensor.front_door_packages_awaiting").state == "2"


async def test_outage_keeps_the_last_event(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    securpost: FakeSecurpost,
    freezer: FrozenDateTimeFactory,
) -> None:
    securpost.history.insert(0, event(10))
    await loaded.runtime_data.async_refresh()
    before = hass.states.get(ENTITY)

    for broken in ({"/user-devices": 500}, {}):
        freezer.tick(60)
        securpost.broken = broken
        await loaded.runtime_data.async_refresh()
    after = hass.states.get(ENTITY)
    assert (after.state, after.attributes) == (before.state, before.attributes)


async def test_unreadable_history_still_fires_the_newest(
    hass: HomeAssistant, loaded: MockConfigEntry, securpost: FakeSecurpost
) -> None:
    securpost.broken["/history"] = 500
    securpost.history = [event(11), event(10), *securpost.history]
    await loaded.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY).attributes["id"] == "ev-11"


async def test_event_newer_than_the_snapshot_waits(loaded: MockConfigEntry) -> None:
    coordinator = loaded.runtime_data
    _, middle, oldest = await coordinator.client.list_history("dev-1")
    missed = await coordinator._events_since("dev-1", middle, oldest.created_at)  # noqa: SLF001
    assert missed == [middle]
