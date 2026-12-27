"""Platform to locally control Tuya-based switch devices."""

import logging
from .config_flow import col_to_select

import voluptuous as vol
from homeassistant.components.switch import (
    DOMAIN,
    SwitchEntity,
    DEVICE_CLASSES_SCHEMA,
    SwitchDeviceClass,
)
from homeassistant.const import (
    CONF_DEVICE_CLASS,
    CONF_DEVICES,
    CONF_ENTITIES,
    CONF_HOST,
    CONF_ID,
    CONF_PLATFORM,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_state_change_event

from .entity import LocalTuyaEntity, get_dps_for_platform
from .const import (
    ATTR_CURRENT,
    ATTR_CURRENT_CONSUMPTION,
    ATTR_STATE,
    ATTR_VOLTAGE,
    CONF_CURRENT,
    CONF_CURRENT_CONSUMPTION,
    CONF_DEFAULT_VALUE,
    CONF_IR_OFF_COMMAND,
    CONF_IR_ON_COMMAND,
    CONF_IR_REMOTE_DEVICE,
    CONF_IR_REMOTE_ENTITY,
    CONF_IR_SWITCH,
    CONF_NODE_ID,
    CONF_PASSIVE_ENTITY,
    CONF_RESTORE_ON_RECONNECT,
    CONF_VOLTAGE,
    DOMAIN as LOCAL_TUYA_DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


def flow_schema(dps):
    """Return schema used in config flow."""
    return {
        vol.Optional(CONF_CURRENT): col_to_select(dps, is_dps=True),
        vol.Optional(CONF_CURRENT_CONSUMPTION): col_to_select(dps, is_dps=True),
        vol.Optional(CONF_VOLTAGE): col_to_select(dps, is_dps=True),
        vol.Required(CONF_RESTORE_ON_RECONNECT): bool,
        vol.Required(CONF_PASSIVE_ENTITY): bool,
        vol.Optional(CONF_DEFAULT_VALUE): str,
        vol.Optional(CONF_DEVICE_CLASS): col_to_select(
            [sc.value for sc in SwitchDeviceClass]
        ),
    }


class LocalTuyaSwitch(LocalTuyaEntity, SwitchEntity):
    """Representation of a Tuya switch."""

    _attr_device_class = SwitchDeviceClass.SWITCH

    def __init__(
        self,
        device,
        config_entry,
        switchid,
        **kwargs,
    ):
        """Initialize the Tuya switch."""
        super().__init__(device, config_entry, switchid, _LOGGER, **kwargs)
        self._state = None

    @property
    def is_on(self):
        """Check if Tuya switch is on."""
        return self._state

    @property
    def extra_state_attributes(self):
        """Return device state attributes."""
        attrs = {}
        if self.has_config(CONF_CURRENT):
            attrs[ATTR_CURRENT] = self.dp_value(self._config[CONF_CURRENT])
        if self.has_config(CONF_CURRENT_CONSUMPTION):
            val_cc = self.dp_value(self._config[CONF_CURRENT_CONSUMPTION])
            attrs[ATTR_CURRENT_CONSUMPTION] = None if val_cc is None else val_cc / 10
        if self.has_config(CONF_VOLTAGE):
            val_vol = self.dp_value(self._config[CONF_VOLTAGE])
            attrs[ATTR_VOLTAGE] = None if val_vol is None else val_vol / 10

        # Store the state
        if self._state is not None:
            attrs[ATTR_STATE] = self._state
        elif self._last_state is not None:
            attrs[ATTR_STATE] = self._last_state
        return attrs

    async def async_turn_on(self, **kwargs):
        """Turn Tuya switch on."""
        await self._device.set_dp(True, self._dp_id)

    async def async_turn_off(self, **kwargs):
        """Turn Tuya switch off."""
        await self._device.set_dp(False, self._dp_id)

    # Default value is the "OFF" state
    def entity_default_value(self):
        """Return False as the default value for this entity type."""
        return False


class LocalTuyaIRSwitch(LocalTuyaEntity, SwitchEntity):
    """Switch entity driven by two stored IR remote commands."""

    _attr_device_class = SwitchDeviceClass.SWITCH

    def __init__(
        self,
        device,
        config_entry,
        switchid,
        **kwargs,
    ):
        """Initialize the IR switch entity."""
        super().__init__(device, config_entry, switchid, _LOGGER, **kwargs)
        self._remote_entity = self._config[CONF_IR_REMOTE_ENTITY]
        self._remote_device = self._config[CONF_IR_REMOTE_DEVICE]
        self._on_command = self._config[CONF_IR_ON_COMMAND]
        self._off_command = self._config[CONF_IR_OFF_COMMAND]
        self._ir_is_on = None

    @property
    def assumed_state(self) -> bool:
        """IR has no feedback, the state is assumed from the last command."""
        return True

    @property
    def is_on(self):
        """Return the assumed power state."""
        return self._ir_is_on

    @property
    def available(self) -> bool:
        """Return whether the linked remote entity is available."""
        remote = self.hass.states.get(self._remote_entity)
        return remote is not None and remote.state not in (
            STATE_UNAVAILABLE,
            STATE_UNKNOWN,
        )

    @property
    def extra_state_attributes(self):
        """Return mapping metadata for diagnostics."""
        return {
            "ir_remote_entity": self._remote_entity,
            "ir_remote_device": self._remote_device,
        }

    async def async_added_to_hass(self):
        """Track changes to the linked remote entity."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_track_state_change_event(
                self.hass, [self._remote_entity], self._handle_remote_state_change
            )
        )

    @callback
    def _handle_remote_state_change(self, event) -> None:
        """Refresh availability when the linked remote state changes."""
        self.async_write_ha_state()

    def status_restored(self, stored_state):
        """Restore the assumed power state from the last state."""
        if stored_state.state == STATE_ON:
            self._ir_is_on = True
        elif stored_state.state == STATE_OFF:
            self._ir_is_on = False

    def status_updated(self):
        """Ignore DP updates; IR switch state is assumed."""

    def connection_made(self):
        """Ignore connection events; IR switch state is assumed."""

    async def restore_state_when_connected(self):
        """No DP state to restore for an IR mapped switch."""
        return

    async def _async_send_command(self, command: str) -> None:
        remote_state = self.hass.states.get(self._remote_entity)
        if remote_state is None or remote_state.state in (
            STATE_UNAVAILABLE,
            STATE_UNKNOWN,
        ):
            raise HomeAssistantError(
                f"IR remote entity {self._remote_entity} is not available"
            )
        if remote_state.state != STATE_ON:
            await self.hass.services.async_call(
                "remote",
                "turn_on",
                {"entity_id": self._remote_entity},
                blocking=True,
            )
        await self.hass.services.async_call(
            "remote",
            "send_command",
            {
                "entity_id": self._remote_entity,
                "device": self._remote_device,
                "command": [command],
            },
            blocking=True,
        )

    async def async_turn_on(self, **kwargs):
        """Send the configured ON command."""
        await self._async_send_command(self._on_command)
        self._ir_is_on = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs):
        """Send the configured OFF command."""
        await self._async_send_command(self._off_command)
        self._ir_is_on = False
        self.async_write_ha_state()


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Set up LocalTuya switch entities, including mapped IR switches."""
    entities = []
    hass_entry_data = hass.data[LOCAL_TUYA_DOMAIN][config_entry.entry_id]

    for dev_id in config_entry.data[CONF_DEVICES]:
        dev_entry = config_entry.data[CONF_DEVICES][dev_id]
        host = dev_entry.get(CONF_HOST)
        node_id = dev_entry.get(CONF_NODE_ID)
        device_key = f"{host}_{node_id}" if node_id else host
        if device_key not in hass_entry_data.devices:
            continue

        entities_to_setup = [
            entity
            for entity in dev_entry[CONF_ENTITIES]
            if entity[CONF_PLATFORM] == DOMAIN
        ]
        if not entities_to_setup:
            continue

        device = hass_entry_data.devices[device_key]
        dps_config_fields = list(get_dps_for_platform(flow_schema))
        device_entities = []
        for entity_config in entities_to_setup:
            if entity_config.get(CONF_IR_SWITCH):
                device_entities.append(
                    LocalTuyaIRSwitch(
                        device,
                        dev_entry,
                        entity_config[CONF_ID],
                        add_entites_callback=async_add_entities,
                    )
                )
                continue
            for dp_conf in dps_config_fields:
                if dp_conf in entity_config:
                    device.dps_to_request[entity_config[dp_conf]] = None
            device_entities.append(
                LocalTuyaSwitch(
                    device,
                    dev_entry,
                    entity_config[CONF_ID],
                    add_entites_callback=async_add_entities,
                )
            )
        entities.extend(device_entities)
        device.add_entities(device_entities)

    if entities:
        async_add_entities(entities)
