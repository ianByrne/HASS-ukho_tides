"""Shared fixtures for the UKHO Tides tests."""

from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.const import CONF_API_KEY

from custom_components.ukho_tides.const import (
    CONF_API_LEVEL,
    CONF_STATIONS,
    DEFAULT_NAME,
    DOMAIN,
)

from .common import API_KEY, STATIONS, TIDAL_EVENTS, station_config


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Let Home Assistant load integrations from custom_components/."""
    return


@pytest.fixture
def mock_ukhotides_cls() -> Generator[MagicMock]:
    """Replace the UkhoTides client wherever the integration constructs it.

    No test reaches the real API. Set behaviour on `.return_value`, which is
    the client instance; assert on the class mock to check constructor args.
    """
    client = MagicMock()
    client.async_get_stations = AsyncMock(return_value=STATIONS)
    client.async_get_station = AsyncMock(
        side_effect=lambda station_id: next(
            s for s in STATIONS if s.id == station_id
        )
    )
    client.async_get_tidal_events = AsyncMock(return_value=TIDAL_EVENTS)

    with (
        patch(
            "custom_components.ukho_tides.config_flow.UkhoTides",
            return_value=client,
        ) as cls,
        patch("custom_components.ukho_tides.sensor.UkhoTides", new=cls),
    ):
        yield cls


@pytest.fixture
def mock_ukhotides(mock_ukhotides_cls: MagicMock) -> MagicMock:
    """The mocked UkhoTides client instance."""
    return mock_ukhotides_cls.return_value


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """A config entry tracking Whitby, as the config flow would create it."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=DEFAULT_NAME,
        data={
            CONF_API_KEY: API_KEY,
            CONF_API_LEVEL: "Discovery",
            CONF_STATIONS: [station_config(STATIONS[0])],
        },
    )
