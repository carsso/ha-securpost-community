"""Setting up, polling and removing the integration in Home Assistant."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

import httpx
import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.helpers import device_registry as dr

from custom_components.securpost_app import async_remove_config_entry_device
from custom_components.securpost_app.const import DOMAIN

from .fake_api import FREE_DEVICE

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .conftest import MockConfigEntry
    from .fake_api import FakeSecurpost


async def _set_up(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def _asks_to_sign_in(hass: HomeAssistant) -> bool:
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    return [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_stored_session_is_reused(
    loaded: MockConfigEntry, securpost: FakeSecurpost
) -> None:
    assert loaded.state is ConfigEntryState.LOADED
    assert securpost.calls("/sign-in/email") == 0


async def test_unload_closes_the_connections(
    hass: HomeAssistant, loaded: MockConfigEntry, securpost: FakeSecurpost
) -> None:
    assert await hass.config_entries.async_unload(loaded.entry_id)
    assert loaded.state is ConfigEntryState.NOT_LOADED
    assert [client.is_closed for client in securpost.clients] == [True]


async def test_expired_session_signs_in_again(
    hass: HomeAssistant, entry: MockConfigEntry, securpost: FakeSecurpost
) -> None:
    securpost.sessions.clear()
    await _set_up(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data["session_token"] == "tok-abc"


async def test_missing_session_signs_in(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    data = {"email": entry.data["email"], "password": entry.data["password"]}
    hass.config_entries.async_update_entry(entry, data=data)
    await _set_up(hass, entry)
    assert entry.state is ConfigEntryState.LOADED


@pytest.mark.parametrize("reason", ["password", "two_factor", "no_password"])
async def test_expired_session_asks_the_user(
    hass: HomeAssistant, entry: MockConfigEntry, securpost: FakeSecurpost, reason: str
) -> None:
    securpost.sessions.clear()
    if reason == "password":
        securpost.password = "changed"
    elif reason == "two_factor":
        securpost.two_factor = "totp"
    else:
        data = {**entry.data, "password": ""}
        hass.config_entries.async_update_entry(entry, data=data)
    await _set_up(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert _asks_to_sign_in(hass)
    assert securpost.clients[0].is_closed


@pytest.mark.parametrize("path", ["/get-session", "/user-devices"])
async def test_unreachable_api_is_retried(
    hass: HomeAssistant, entry: MockConfigEntry, securpost: FakeSecurpost, path: str
) -> None:
    securpost.broken[path] = httpx.ConnectError("down")
    await _set_up(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert securpost.clients[0].is_closed


async def test_session_rejected_while_running(
    hass: HomeAssistant, loaded: MockConfigEntry, securpost: FakeSecurpost
) -> None:
    securpost.sessions.clear()
    await loaded.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert _asks_to_sign_in(hass)


async def test_rotated_session_is_stored(
    loaded: MockConfigEntry, securpost: FakeSecurpost
) -> None:
    securpost.rotate_to = "tok-rotated"
    await loaded.runtime_data.async_refresh()
    assert loaded.data["session_token"] == "tok-rotated"


async def test_rate_limit_slows_polling_down(
    loaded: MockConfigEntry, securpost: FakeSecurpost
) -> None:
    coordinator = loaded.runtime_data
    normal = coordinator.update_interval
    securpost.broken["/user-devices"] = 429
    intervals = []
    for _ in range(3):
        await coordinator.async_refresh()
        intervals.append(coordinator.update_interval)
    assert intervals == [normal * 4, timedelta(minutes=15), timedelta(minutes=15)]

    securpost.broken.clear()
    await coordinator.async_refresh()
    assert coordinator.update_interval == normal


async def test_mailbox_paired_later_is_added(
    hass: HomeAssistant, loaded: MockConfigEntry, securpost: FakeSecurpost
) -> None:
    assert hass.states.get("sensor.free_plan_battery") is None
    securpost.other_devices.append(FREE_DEVICE)
    await loaded.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.free_plan_battery").state == "55"


async def test_only_an_unpaired_mailbox_can_be_deleted(
    hass: HomeAssistant, loaded: MockConfigEntry, securpost: FakeSecurpost
) -> None:
    registry = dr.async_get(hass)
    [device] = dr.async_entries_for_config_entry(registry, loaded.entry_id)
    assert not await async_remove_config_entry_device(hass, loaded, device)

    securpost.paired = False
    await loaded.runtime_data.async_refresh()
    assert await async_remove_config_entry_device(hass, loaded, device)
