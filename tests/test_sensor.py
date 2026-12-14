"""Tests for the UKHO Tides sensor."""

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from ukhotides import ApiError

from homeassistant.const import (
    ATTR_ATTRIBUTION,
    ATTR_ICON,
    CONF_API_KEY,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.ukho_tides.const import (
    ATTR_ICON_FALLING,
    ATTR_ICON_RISING,
    ATTRIBUTION,
    CONF_API_LEVEL,
    CONF_STATIONS,
    DOMAIN,
)

from .common import API_KEY, NOW, STATIONS, setup_integration, station_config

ENTITY_ID = "sensor.whitby_tide"


@pytest.fixture(autouse=True)
def frozen_time(freezer: FrozenDateTimeFactory) -> FrozenDateTimeFactory:
    """Pin the clock so tide timings are deterministic."""
    freezer.move_to(NOW)
    return freezer


async def advance(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, delta: timedelta
) -> None:
    """Move the clock forward and let the coordinator's scheduled refresh run."""
    freezer.tick(delta)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


def utc(hour: int, minute: int, day: int = 1) -> datetime:
    return datetime(2026, 6, day, hour, minute, tzinfo=timezone.utc)


async def test_state_and_attributes(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_ukhotides: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    """At 12:00, with high water due at 12:30, the tide is rising."""
    await setup_integration(hass, config_entry)

    state = hass.states.get(ENTITY_ID)
    assert state.state == "Rising"
    assert state.name == "Whitby Tide"
    assert state.attributes[ATTR_ICON] == ATTR_ICON_RISING
    assert state.attributes[ATTR_ATTRIBUTION] == ATTRIBUTION

    assert state.attributes["next_high_tide_in"] == "0h 30m"
    assert state.attributes["next_high_tide_at"] == utc(12, 30)
    assert state.attributes["next_high_tide_height"] == "5.3m"
    assert state.attributes["next_low_tide_in"] == "6h 45m"
    assert state.attributes["next_low_tide_at"] == utc(18, 45)
    assert state.attributes["next_low_tide_height"] == "1.1m"

    # Sorted, heights rounded, and milliseconds stripped from the API timestamp.
    assert state.attributes["predictions"] == [
        ["2026-06-01 00:05:00", 5.1],
        ["2026-06-01 06:15:00", 0.9],
        ["2026-06-01 12:30:00", 5.3],
        ["2026-06-01 18:45:00", 1.1],
        ["2026-06-02 01:00:00", 5.2],
    ]

    entry = entity_registry.async_get(ENTITY_ID)
    assert entry.unique_id == "0001"
    mock_ukhotides.async_get_tidal_events.assert_called_once_with("0001")


async def test_turns_falling_after_high_tide(
    hass: HomeAssistant,
    frozen_time: FrozenDateTimeFactory,
    mock_ukhotides: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    """Once high water passes, the state flips without refetching from the API."""
    await setup_integration(hass, config_entry)
    assert hass.states.get(ENTITY_ID).state == "Rising"

    await advance(hass, frozen_time, timedelta(minutes=45))

    state = hass.states.get(ENTITY_ID)
    assert state.state == "Falling"
    assert state.attributes[ATTR_ICON] == ATTR_ICON_FALLING
    assert state.attributes["next_high_tide_at"] == utc(1, 0, day=2)
    assert state.attributes["next_high_tide_in"] == "12h 15m"
    assert state.attributes["next_low_tide_in"] == "6h 0m"
    mock_ukhotides.async_get_tidal_events.assert_called_once()


async def test_redownloads_after_an_hour(
    hass: HomeAssistant,
    frozen_time: FrozenDateTimeFactory,
    mock_ukhotides: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    """Predictions are cached for an hour, then fetched again."""
    await setup_integration(hass, config_entry)

    for _ in range(59):
        await advance(hass, frozen_time, timedelta(minutes=1))
    assert mock_ukhotides.async_get_tidal_events.call_count == 1

    await advance(hass, frozen_time, timedelta(minutes=2))
    assert mock_ukhotides.async_get_tidal_events.call_count == 2


async def test_offsets_are_applied(
    hass: HomeAssistant, mock_ukhotides: MagicMock
) -> None:
    """High and low tide offsets shift their respective events, in minutes."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_API_KEY: API_KEY,
            CONF_API_LEVEL: "Discovery",
            CONF_STATIONS: [
                station_config(STATIONS[0], offset_high=15, offset_low=-30)
            ],
        },
    )
    await setup_integration(hass, entry)

    state = hass.states.get(ENTITY_ID)
    assert state.attributes["next_high_tide_at"] == utc(12, 45)
    assert state.attributes["next_high_tide_in"] == "0h 45m"
    assert state.attributes["next_low_tide_at"] == utc(18, 15)


async def test_no_upcoming_events(
    hass: HomeAssistant, mock_ukhotides: MagicMock, config_entry: MockConfigEntry
) -> None:
    """With nothing in the future to report, the state is unknown."""
    mock_ukhotides.async_get_tidal_events.return_value = []
    await setup_integration(hass, config_entry)

    state = hass.states.get(ENTITY_ID)
    assert state.state == STATE_UNKNOWN
    assert "next_high_tide_at" not in state.attributes


async def test_unavailable_on_api_error_then_recovers(
    hass: HomeAssistant,
    frozen_time: FrozenDateTimeFactory,
    mock_ukhotides: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    """An API failure makes the sensor unavailable until a later fetch succeeds."""
    tidal_events = mock_ukhotides.async_get_tidal_events.return_value
    mock_ukhotides.async_get_tidal_events.side_effect = ApiError(500)
    await setup_integration(hass, config_entry)

    assert hass.states.get(ENTITY_ID).state == STATE_UNAVAILABLE

    mock_ukhotides.async_get_tidal_events.side_effect = None
    mock_ukhotides.async_get_tidal_events.return_value = tidal_events
    await advance(hass, frozen_time, timedelta(minutes=1))

    assert hass.states.get(ENTITY_ID).state == "Rising"
