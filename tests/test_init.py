"""Tests for setting up and unloading the UKHO Tides integration."""

from unittest.mock import MagicMock

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from custom_components.ukho_tides.const import DOMAIN

from .common import setup_integration


async def test_setup_and_unload(
    hass: HomeAssistant, mock_ukhotides: MagicMock, config_entry: MockConfigEntry
) -> None:
    """The entry loads, creates its sensor, and unloads cleanly."""
    await setup_integration(hass, config_entry)

    assert config_entry.state is ConfigEntryState.LOADED
    assert config_entry.entry_id in hass.data[DOMAIN]
    assert hass.states.get("sensor.whitby_tide") is not None

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.NOT_LOADED
    assert config_entry.entry_id not in hass.data[DOMAIN]
