"""Tests for the UKHO Tides config and options flows."""

from unittest.mock import MagicMock

from aiohttp import ClientError
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from ukhotides import ApiError, ApiLevel, InvalidApiKeyError

from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

from custom_components.ukho_tides.const import (
    CONF_API_LEVEL,
    CONF_STATIONS,
    DEFAULT_NAME,
    DOMAIN,
)

from .common import API_KEY, STATIONS, setup_integration, station_config

USER_INPUT = {CONF_API_LEVEL: "Foundation", CONF_API_KEY: API_KEY}


async def test_user_flow_with_stations(
    hass: HomeAssistant, mock_ukhotides_cls: MagicMock
) -> None:
    """The full happy path: credentials, pick stations, then name and offset them."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "station"
    mock_ukhotides_cls.assert_called_once()
    assert mock_ukhotides_cls.call_args.args[1:] == (API_KEY, ApiLevel.Foundation)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_STATIONS: ["0001", "0002"]}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "station_settings"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "station_name_0001": "Whitby",
            "station_offset_high_0001": 0,
            "station_offset_low_0001": 0,
            "station_name_0002": "Scarborough Harbour",
            "station_offset_high_0002": 15,
            "station_offset_low_0002": -20,
        },
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == DEFAULT_NAME
    assert result["data"] == {
        CONF_API_LEVEL: "Foundation",
        CONF_API_KEY: API_KEY,
        CONF_STATIONS: [
            station_config(STATIONS[0]),
            station_config(
                STATIONS[1], "Scarborough Harbour", offset_high=15, offset_low=-20
            ),
        ],
    }


async def test_user_flow_without_stations(
    hass: HomeAssistant, mock_ukhotides: MagicMock
) -> None:
    """Choosing no stations skips the settings step and creates an empty entry."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_STATIONS: []}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_STATIONS] == []


@pytest.mark.parametrize(
    ("side_effect", "errors"),
    [
        (ApiError(500), {"base": "cannot_connect"}),
        (ClientError(), {"base": "cannot_connect"}),
        (TimeoutError(), {"base": "cannot_connect"}),
        (InvalidApiKeyError(401), {CONF_API_KEY: "invalid_api_key"}),
        (ValueError("boom"), {"base": "unknown"}),
    ],
    ids=["api_error", "client_error", "timeout", "invalid_api_key", "unexpected"],
)
async def test_user_flow_errors_then_recovers(
    hass: HomeAssistant,
    mock_ukhotides: MagicMock,
    side_effect: Exception,
    errors: dict[str, str],
) -> None:
    """An API failure re-shows the form with an error; retrying then works."""
    mock_ukhotides.async_get_stations.side_effect = side_effect

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == errors

    mock_ukhotides.async_get_stations.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "station"


async def test_options_flow_add_station(
    hass: HomeAssistant, mock_ukhotides: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Adding a station keeps the existing one's settings and creates its sensor."""
    await setup_integration(hass, config_entry)

    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    # The multi-select is pre-filled with the stations already tracked.
    schema_defaults = {
        str(key): key.default() for key in result["data_schema"].schema
    }
    assert schema_defaults == {CONF_STATIONS: ["0001"]}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_STATIONS: ["0001", "0002"]}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "station_settings"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "station_name_0001": "Whitby",
            "station_offset_high_0001": 0,
            "station_offset_low_0001": 0,
            "station_name_0002": "Scarborough Harbour",
            "station_offset_high_0002": 10,
            "station_offset_low_0002": 5,
        },
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options == {
        CONF_STATIONS: [
            station_config(STATIONS[0]),
            station_config(
                STATIONS[1], "Scarborough Harbour", offset_high=10, offset_low=5
            ),
        ]
    }
    # Saving options reloads the entry, which creates the new sensor.
    assert hass.states.get("sensor.whitby_tide") is not None
    assert hass.states.get("sensor.scarborough_harbour_tide") is not None


async def test_options_flow_remove_all_stations(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_ukhotides: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    """Unticking every station removes its entity from the registry."""
    await setup_integration(hass, config_entry)
    assert entity_registry.async_get("sensor.whitby_tide") is not None

    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_STATIONS: []}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options == {CONF_STATIONS: []}
    assert entity_registry.async_get("sensor.whitby_tide") is None
    assert hass.states.get("sensor.whitby_tide") is None


async def test_options_flow_cannot_connect(
    hass: HomeAssistant, mock_ukhotides: MagicMock, config_entry: MockConfigEntry
) -> None:
    """If the station list can't be fetched, the form shows an error."""
    await setup_integration(hass, config_entry)
    mock_ukhotides.async_get_stations.side_effect = ClientError()

    result = await hass.config_entries.options.async_init(config_entry.entry_id)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    assert result["errors"] == {"base": "cannot_connect"}
