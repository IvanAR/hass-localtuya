"""Tests for mapped IR remote climate/switch entities."""

from unittest.mock import AsyncMock, Mock

from . import *

from custom_components.localtuya.climate import (
    ClimateEntityFeature,
    LocalTuyaIRClimate,
    HVACMode,
)
from custom_components.localtuya.config_flow import validate_ir_climate_config

REMOTE_ENTITY = "remote.controle_universal_inteligente"
REMOTE_DEVICE = "xion_sala"

ENTITY_CONFIG = {
    "friendly_name": "Xion Sala IR",
    "entity_category": "None",
    "platform": "climate",
    "icon": "",
    "id": "9001",
    "is_ir_climate": True,
    "ir_remote_entity": REMOTE_ENTITY,
    "ir_remote_device": REMOTE_DEVICE,
    "ir_off_command": "off",
    "ir_fan_modes": "auto,low,medium,high",
    "ir_commands": {
        "cool": {
            "auto": "power",
            "low": "fan",
            "medium": "fan2",
            "high": "fan3",
        },
        "heat": {
            "auto": "heat_auto2",
            "low": "heat1",
            "medium": "heat2",
            "high": "heat3b",
        },
    },
    "ir_temp_up_command": "temp_up",
    "ir_temp_down_command": "temp_down",
    "min_temperature": 16,
    "max_temperature": 30,
    "temperature_step": 1,
    "ir_initial_temp": 24,
}

CONFIG = {
    DEVICE_NAME: {
        **DEVICE_CONFIG,
        "entities": [ENTITY_CONFIG],
    }
}


async def test_ir_climate_temperature_mapping():
    """Temperature up/down commands expose an assumed target temperature."""
    device = await init(CONFIG, "climate", LocalTuyaIRClimate)
    entity: LocalTuyaIRClimate = get_entites(device)[0]
    entity.hass.states.async_set(REMOTE_ENTITY, "on")
    entity.async_write_ha_state = Mock()
    entity.hass.services.async_call = AsyncMock()

    assert ClimateEntityFeature.TARGET_TEMPERATURE in entity.supported_features
    assert entity.min_temp == 16
    assert entity.max_temp == 30
    assert entity.target_temperature_step == 1
    assert entity.target_temperature == 24

    await entity.async_set_temperature(temperature=26)
    assert entity.target_temperature == 26
    send_call = entity.hass.services.async_call.await_args_list[-1]
    assert send_call.args[0] == "remote"
    assert send_call.args[1] == "send_command"
    assert send_call.args[2]["device"] == REMOTE_DEVICE
    assert send_call.args[2]["command"] == ["temp_up", "temp_up"]

    await entity.async_set_temperature(temperature=25)
    assert entity.target_temperature == 25
    send_call = entity.hass.services.async_call.await_args_list[-1]
    assert send_call.args[1] == "send_command"
    assert send_call.args[2]["command"] == ["temp_down"]

    await entity.async_set_temperature(temperature=40)
    assert entity.target_temperature == 30


async def test_ir_climate_without_temperature_mapping():
    """Existing IR climates without up/down commands keep working."""
    no_temp = {
        **ENTITY_CONFIG,
        "ir_temp_up_command": "",
        "ir_temp_down_command": "",
    }
    device = await init(
        {DEVICE_NAME: {**DEVICE_CONFIG, "entities": [no_temp]}},
        "climate",
        LocalTuyaIRClimate,
    )
    entity: LocalTuyaIRClimate = get_entites(device)[0]
    entity.hass.states.async_set(REMOTE_ENTITY, "on")

    assert ClimateEntityFeature.TARGET_TEMPERATURE not in entity.supported_features
    assert entity.target_temperature is None
    assert entity.hvac_modes == [HVACMode.OFF, HVACMode.COOL, HVACMode.HEAT]


def test_validate_ir_climate_temperature_mapping():
    """Temperature mapping fields are validated and normalized."""
    base = {
        "friendly_name": "Xion Sala IR",
        "ir_remote_entity": REMOTE_ENTITY,
        "ir_remote_device": REMOTE_DEVICE,
        "ir_off_command": "off",
        "ir_fan_modes": "auto,low",
        "ir_commands": {
            "cool": {"auto": "power", "low": "fan"},
            "heat": {"auto": "heat_auto2", "low": "heat1"},
        },
        "ir_temp_up_command": "temp_up",
        "ir_temp_down_command": "temp_down",
        "min_temperature": 16,
        "max_temperature": 30,
        "temperature_step": 1,
        "ir_initial_temp": 18,
    }
    cleaned, errors = validate_ir_climate_config(base)
    assert errors == {}
    assert cleaned["ir_temp_up_command"] == "temp_up"
    assert cleaned["ir_temp_down_command"] == "temp_down"
    assert cleaned["min_temperature"] == 16
    assert cleaned["max_temperature"] == 30
    assert cleaned["temperature_step"] == 1
    assert cleaned["ir_initial_temp"] == 18

    _, errors = validate_ir_climate_config(
        {**base, "ir_temp_down_command": ""}
    )
    assert errors.get("base") == "invalid_ir_config"

    _, errors = validate_ir_climate_config(
        {**base, "ir_initial_temp": 40}
    )
    assert errors.get("base") == "invalid_ir_config"
