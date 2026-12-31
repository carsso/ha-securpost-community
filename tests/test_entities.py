"""What the entities show for each state of a mailbox."""

from __future__ import annotations

from http import HTTPStatus
from typing import TYPE_CHECKING, Any

from homeassistant.helpers import entity_registry as er

from .fake_api import FREE_DEVICE, PHOTO, event

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .conftest import MockConfigEntry
    from .fake_api import FakeSecurpost

IMAGE = "image.front_door_mailbox_content_photo"

# The README documents these ids, and users' automations depend on them.
STATES = {
    "sensor.front_door_mailbox_content": "letter",
    "sensor.front_door_packages_awaiting": "2",
    "event.front_door_mailbox_event": "unknown",
    IMAGE: "2026-09-08T09:00:00+00:00",
    "sensor.front_door_battery": "87",
    "binary_sensor.front_door_battery_low": "off",
    "binary_sensor.front_door_connection": "on",
    "binary_sensor.front_door_securpost_premium": "on",
    "binary_sensor.front_door_email_notifications": "on",
    "binary_sensor.front_door_push_notifications": "on",
    "sensor.front_door_reminder_interval": "3",
}


async def _refresh(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    await loaded.runtime_data.async_refresh()
    await hass.async_block_till_done()


def _all_states(hass: HomeAssistant) -> dict[str, str]:
    return {state.entity_id: state.state for state in hass.states.async_all()}


def _states(hass: HomeAssistant, *entity_ids: str) -> list[str]:
    return [hass.states.get(entity_id).state for entity_id in entity_ids]


async def test_states(hass: HomeAssistant, loaded: MockConfigEntry) -> None:  # noqa: ARG001
    assert _all_states(hass) == STATES


async def test_unique_ids(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """Changing one would orphan the entity on every existing install."""
    entries = er.async_entries_for_config_entry(er.async_get(hass), loaded.entry_id)
    assert {entry.unique_id for entry in entries} == {
        "dev-1_battery",
        "dev-1_battery_low",
        "dev-1_connectivity",
        "dev-1_email_notifications",
        "dev-1_mailbox_content",
        "dev-1_mailbox_event",
        "dev-1_mailbox_photo",
        "dev-1_package_count",
        "dev-1_premium",
        "dev-1_push_notifications",
        "dev-1_reminder_interval",
    }


async def test_attributes(hass: HomeAssistant, loaded: MockConfigEntry) -> None:  # noqa: ARG001
    content = hass.states.get("sensor.front_door_mailbox_content").attributes
    assert content["trigger"] == "DETECTION"
    assert content["device_state"] == "MAILBOX_CLOSED"
    mail = hass.states.get("binary_sensor.front_door_email_notifications").attributes
    assert mail["recipients"] == ["me@example.com", "flat@example.com"]


async def test_free_mailbox(
    hass: HomeAssistant, entry: MockConfigEntry, securpost: FakeSecurpost
) -> None:
    securpost.other_devices.append(FREE_DEVICE)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert _states(
        hass,
        "sensor.free_plan_mailbox_content",
        "sensor.free_plan_battery",
        "sensor.free_plan_reminder_interval",
        "binary_sensor.free_plan_securpost_premium",
        "binary_sensor.free_plan_email_notifications",
        "binary_sensor.free_plan_push_notifications",
    ) == ["unknown", "55", "unknown", "off", "off", "off"]
    photo = hass.states.get("image.free_plan_mailbox_content_photo")
    assert "resolution" not in photo.attributes


async def test_disconnected_mailbox_without_events(
    hass: HomeAssistant, loaded: MockConfigEntry, securpost: FakeSecurpost
) -> None:
    securpost.device["disconnected"] = True
    securpost.history = []
    await _refresh(hass, loaded)
    assert _states(
        hass,
        "binary_sensor.front_door_connection",
        "binary_sensor.front_door_battery_low",
        "sensor.front_door_battery",
        "sensor.front_door_mailbox_content",
        IMAGE,
    ) == ["off", "unknown", "unknown", "unknown", "unknown"]


async def test_unpaired_mailbox_is_unavailable(
    hass: HomeAssistant, loaded: MockConfigEntry, securpost: FakeSecurpost
) -> None:
    securpost.paired = False
    await _refresh(hass, loaded)
    assert set(_all_states(hass).values()) == {"unavailable"}

    securpost.paired = True
    await _refresh(hass, loaded)
    assert _all_states(hass) == STATES


async def _photo(hass_client: Any) -> bytes | None:
    """Fetch the photo the way the dashboard does."""
    client = await hass_client()
    response = await client.get(f"/api/image_proxy/{IMAGE}")
    return await response.read() if response.status == HTTPStatus.OK else None


async def test_photo_is_fetched_once_per_event(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    securpost: FakeSecurpost,
    hass_client: Any,
) -> None:
    assert hass.states.get(IMAGE).attributes["resolution"] == "HIGH"
    assert securpost.calls(".jpg") == 0
    assert await _photo(hass_client) == PHOTO
    assert await _photo(hass_client) == PHOTO
    assert securpost.calls("/ev-9.jpg") == 1

    securpost.history.insert(0, event(10))
    await _refresh(hass, loaded)
    assert await _photo(hass_client) == PHOTO
    assert securpost.calls("/ev-10.jpg") == 1


async def test_late_photo_shows_up_for_the_same_event(
    loaded: MockConfigEntry,  # noqa: ARG001
    securpost: FakeSecurpost,
    hass_client: Any,
) -> None:
    securpost.missing_photos.add("/media/photos/ev-9.jpg")
    assert await _photo(hass_client) is None
    securpost.missing_photos.clear()
    assert await _photo(hass_client) == PHOTO
    assert await _photo(hass_client) == PHOTO
    assert securpost.calls("/ev-9.jpg") == 2


async def test_photo_refused_or_absent(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    securpost: FakeSecurpost,
    hass_client: Any,
) -> None:
    for status in (402, 500):
        securpost.broken[".jpg"] = status
        assert await _photo(hass_client) is None
    securpost.broken.clear()

    no_photo = {"state": "UNAVAILABLE", "url": None}
    securpost.history.insert(0, event(10, image=no_photo))
    await _refresh(hass, loaded)
    assert await _photo(hass_client) is None
    assert "resolution" not in hass.states.get(IMAGE).attributes
