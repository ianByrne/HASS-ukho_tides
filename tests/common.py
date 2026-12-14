"""Test data and helpers for the UKHO Tides tests."""

from pytest_homeassistant_custom_component.common import MockConfigEntry
from ukhotides import Station, TidalEvent

from homeassistant.core import HomeAssistant

from custom_components.ukho_tides.const import (
    CONF_STATION_ID,
    CONF_STATION_NAME,
    CONF_STATION_OFFSET_HIGH,
    CONF_STATION_OFFSET_LOW,
)

# Every test that touches tide timings runs at this instant (via `freezer`).
NOW = "2026-06-01T12:00:00+00:00"

API_KEY = "test-api-key"

STATIONS = [
    Station(id="0001", name="Whitby"),
    Station(id="0002", name="Scarborough"),
]

# Tidal events around NOW, as the API returns them (UTC, no offset suffix).
# The 18:45 one carries milliseconds, which the coordinator must strip.
TIDAL_EVENTS = [
    TidalEvent(event_type="HighWater", date_time="2026-06-01T00:05:00", height=5.14),
    TidalEvent(event_type="LowWater", date_time="2026-06-01T06:15:00", height=0.92),
    TidalEvent(event_type="HighWater", date_time="2026-06-01T12:30:00", height=5.31),
    TidalEvent(event_type="LowWater", date_time="2026-06-01T18:45:00.123", height=1.08),
    TidalEvent(event_type="HighWater", date_time="2026-06-02T01:00:00", height=5.22),
]


def station_config(
    station: Station,
    name: str | None = None,
    offset_high: int = 0,
    offset_low: int = 0,
) -> dict:
    """A station as the config flow stores it."""
    return {
        CONF_STATION_ID: station.id,
        CONF_STATION_NAME: name or station.name,
        CONF_STATION_OFFSET_HIGH: offset_high,
        CONF_STATION_OFFSET_LOW: offset_low,
    }


async def setup_integration(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Add the entry to hass and set it up, waiting for the sensors to settle."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
