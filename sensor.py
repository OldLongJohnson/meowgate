"""Sensor platform for Meowgate integration."""

from __future__ import annotations

import logging
import statistics
from datetime import datetime

from homeassistant.components.sensor import (
    SensorEntity,
    SensorStateClass,
    SensorDeviceClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .hub import MeowgateHub

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Meowgate sensor platform."""
    hub: MeowgateHub = hass.data[DOMAIN][entry.entry_id]

    entities: list[SensorEntity] = []

    # Global event log
    entities.append(MeowgateEventLogSensor(hub))
    entities.append(MeowgateUnassignedSensor(hub))

    for cat_name in hub._cats_config:
        entities.append(MeowgateCatStateSensor(hub, cat_name))
        entities.append(MeowgateCatPassesSensor(hub, cat_name))
        entities.append(MeowgateCatTimeSensor(hub, cat_name, "inside_session_avg", "Avg Inside Time", "mdi:timer"))
        entities.append(MeowgateCatTimeSensor(hub, cat_name, "outside_session_avg", "Avg Outside Time", "mdi:timer"))
        entities.append(MeowgateCatTimeSensor(hub, cat_name, "inside_today", "Inside Today", "mdi:clock-in", SensorStateClass.TOTAL_INCREASING))
        entities.append(MeowgateCatTimeSensor(hub, cat_name, "outside_today", "Outside Today", "mdi:clock-out", SensorStateClass.TOTAL_INCREASING))
        entities.append(MeowgateCatDoorTimeSensor(hub, cat_name, "in", "Avg Door Time (In)"))
        entities.append(MeowgateCatDoorTimeSensor(hub, cat_name, "out", "Avg Door Time (Out)"))
        entities.append(MeowgateCatDoorTimeSensor(hub, cat_name, "combined", "Avg Door Time (Combined)"))

    async_add_entities(entities)


class MeowgateCatEntity(SensorEntity):
    """Base class for Meowgate Cat entities."""

    _attr_has_entity_name = True

    def __init__(self, hub: MeowgateHub, cat_name: str) -> None:
        """Initialize the base entity."""
        self._hub = hub
        self._cat_name = cat_name

    @property
    def device_info(self) -> DeviceInfo:
        """Return device information to link entities to the cat."""
        return DeviceInfo(
            identifiers={
                (DOMAIN, f"{self._hub.config_entry.entry_id}_{self._cat_name}")
            },
            name=self._cat_name,
            manufacturer="Meowgate",
            model="Cat Profile",
        )

    @property
    def entity_picture(self) -> str | None:
        """Return the entity picture."""
        try:
            cat_index = self._hub._cats_config.index(self._cat_name)
            image_name = self._hub.config_entry.data.get("cat_images", [])[cat_index]
            if not image_name.startswith("/") and not image_name.startswith("http"):
                return f"/local/meowgate/cats/{image_name}"
            return image_name
        except (ValueError, IndexError):
            return "/local/meowgate/cats/cat_01.png"


class MeowgateCatStateSensor(MeowgateCatEntity):
    """Sensor representing the current location of the cat."""
    
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["inside", "outside", "unknown"]

    def __init__(self, hub: MeowgateHub, cat_name: str) -> None:
        """Initialize the state sensor."""
        super().__init__(hub, cat_name)
        self._attr_unique_id = f"{hub.config_entry.entry_id}_{cat_name}_location"
        self._attr_name = "Location"
        self._attr_native_value = "unknown"
        self._attr_icon = "mdi:cat"

    async def async_added_to_hass(self) -> None:
        """Run when this Entity has been added to HA."""
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                self._hub.update_signal,
                self._handle_hub_update,
            )
        )

    @callback
    def _handle_hub_update(self) -> None:
        """Update the entity state."""
        cat_data = self._hub.get_cat_data(self._cat_name)
        if "state" in cat_data:
            self._attr_native_value = cat_data["state"]
        self.async_write_ha_state()


class MeowgateCatPassesSensor(MeowgateCatEntity):
    """Sensor representing the daily passes of the cat."""

    def __init__(self, hub: MeowgateHub, cat_name: str) -> None:
        """Initialize the passes counter sensor."""
        super().__init__(hub, cat_name)
        self._attr_unique_id = f"{hub.config_entry.entry_id}_{cat_name}_passes_today"
        self._attr_name = "Passes Today"
        self._attr_native_value = 0
        self._attr_state_class = SensorStateClass.TOTAL_INCREASING
        self._attr_icon = "mdi:counter"

    async def async_added_to_hass(self) -> None:
        """Run when this Entity has been added to HA."""
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                self._hub.update_signal,
                self._handle_hub_update,
            )
        )

    @callback
    def _handle_hub_update(self) -> None:
        """Update the entity state."""
        cat_data = self._hub.get_cat_data(self._cat_name)
        if "passes_today" in cat_data:
            self._attr_native_value = cat_data["passes_today"]
        self.async_write_ha_state()


class MeowgateCatTimeSensor(MeowgateCatEntity):
    """Sensor representing time statistics for the cat."""

    def __init__(self, hub: MeowgateHub, cat_name: str, sensor_type: str, name: str, icon: str, state_class = None) -> None:
        """Initialize the time sensor."""
        super().__init__(hub, cat_name)
        self._sensor_type = sensor_type
        self._attr_unique_id = f"{hub.config_entry.entry_id}_{cat_name}_{sensor_type}"
        self._attr_name = name
        self._attr_native_unit_of_measurement = "h"
        self._attr_icon = icon
        if state_class:
            self._attr_state_class = state_class

    async def async_added_to_hass(self) -> None:
        """Run when this Entity has been added to HA."""
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                self._hub.update_signal,
                self._handle_hub_update,
            )
        )

    @callback
    def _handle_hub_update(self) -> None:
        """Update the entity state."""
        cat_data = self._hub.get_cat_data(self._cat_name)
        val = 0
        if self._sensor_type == "inside_session_avg":
            sessions = cat_data.get("inside_sessions", [])
            val = statistics.mean(sessions) if sessions else 0
        elif self._sensor_type == "outside_session_avg":
            sessions = cat_data.get("outside_sessions", [])
            val = statistics.mean(sessions) if sessions else 0
        elif self._sensor_type == "inside_today":
            val = cat_data.get("total_inside_time_today", 0)
        elif self._sensor_type == "outside_today":
            val = cat_data.get("total_outside_time_today", 0)
            
        self._attr_native_value = round(val / 3600, 2)
        self.async_write_ha_state()


class MeowgateCatDoorTimeSensor(MeowgateCatEntity):
    """Sensor representing average door time statistics for the cat."""

    def __init__(self, hub: MeowgateHub, cat_name: str, direction: str, name: str) -> None:
        """Initialize the door time sensor."""
        super().__init__(hub, cat_name)
        self._direction = direction
        self._attr_unique_id = f"{hub.config_entry.entry_id}_{cat_name}_door_time_{direction}"
        self._attr_name = name
        self._attr_native_unit_of_measurement = "s"
        self._attr_icon = "mdi:door"

    async def async_added_to_hass(self) -> None:
        """Run when this Entity has been added to HA."""
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                self._hub.update_signal,
                self._handle_hub_update,
            )
        )

    @callback
    def _handle_hub_update(self) -> None:
        """Update the entity state."""
        cat_data = self._hub.get_cat_data(self._cat_name)
        val = 0
        in_d = cat_data.get("in_durations", [])
        out_d = cat_data.get("out_durations", [])
        
        if self._direction == "in" and in_d:
            val = statistics.mean(in_d)
        elif self._direction == "out" and out_d:
            val = statistics.mean(out_d)
        elif self._direction == "combined":
            comb = in_d + out_d
            if comb:
                val = statistics.mean(comb)
                
        self._attr_native_value = round(val / 1000, 2)
        self.async_write_ha_state()


class MeowgateEventLogSensor(SensorEntity):
    """Global event log for the Meowgate integration."""

    _attr_has_entity_name = True

    def __init__(self, hub: MeowgateHub) -> None:
        """Initialize the global event log sensor."""
        self._hub = hub
        self._attr_unique_id = f"{hub.config_entry.entry_id}_event_log"
        self._attr_name = "Global Event Log"
        self._attr_icon = "mdi:format-list-bulleted"

    @property
    def device_info(self) -> DeviceInfo:
        """Return device information to link to the hub."""
        return DeviceInfo(
            identifiers={(DOMAIN, self._hub.config_entry.entry_id)},
            name="Meowgate Hub",
            manufacturer="Meowgate",
            model="Hub",
        )

    async def async_added_to_hass(self) -> None:
        """Run when this Entity has been added to HA."""
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                self._hub.update_signal,
                self._handle_hub_update,
            )
        )

    @callback
    def _handle_hub_update(self) -> None:
        """Update the entity state."""
        events = self._hub.get_events()
        if events:
            last = events[-1]
            cat = last.get("cat_name") or "Unknown"
            direction = last.get("direction") or "unknown"
            if last.get("auto_detected") is False:
                self._attr_native_value = "Unassigned Event"
            else:
                self._attr_native_value = f"{cat} {direction}"
            self._attr_extra_state_attributes = {"history": events}
        else:
            self._attr_native_value = "No events"
            self._attr_extra_state_attributes = {"history": []}
        self.async_write_ha_state()


class MeowgateUnassignedSensor(SensorEntity):
    """Sensor tracking the count of unassigned measurements."""

    _attr_has_entity_name = True

    def __init__(self, hub: MeowgateHub) -> None:
        """Initialize the sensor."""
        self._hub = hub
        self._attr_unique_id = f"{hub.config_entry.entry_id}_unassigned_count"
        self._attr_name = "Nicht zugewiesene Messungen"
        self._attr_icon = "mdi:help-circle"
        self._attr_native_value = 0

    @property
    def device_info(self) -> DeviceInfo:
        """Return device information to link to the hub."""
        return DeviceInfo(
            identifiers={(DOMAIN, self._hub.config_entry.entry_id)},
            name="Meowgate Hub",
            manufacturer="Meowgate",
            model="Hub",
        )

    async def async_added_to_hass(self) -> None:
        """Run when this Entity has been added to HA."""
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                self._hub.update_signal,
                self._handle_hub_update,
            )
        )

    @callback
    def _handle_hub_update(self) -> None:
        """Update the entity state."""
        unassigned = self._hub.get_unassigned_events()
        self._attr_native_value = len(unassigned)
        self.async_write_ha_state()
