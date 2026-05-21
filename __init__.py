"""The meowgate integration."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import CONF_CATS, DOMAIN
from .hub import MeowgateHub

_LOGGER = logging.getLogger(__name__)

# Liste der unterstützten Plattformen (werden später implementiert)
PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BUTTON]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up meowgate from a config entry."""
    hass.data.setdefault(DOMAIN, {})

    # 1. Hub initialisieren
    hub = MeowgateHub(hass, entry)

    # 2. Tracking des Türsensors starten und gespeicherte Daten laden
    await hub.async_start()

    # 3. Hub in hass.data speichern, damit die Sensor/Button-Plattformen darauf zugreifen können
    hass.data[DOMAIN][entry.entry_id] = hub

    # Clean up old devices for cats that were removed
    device_registry = dr.async_get(hass)
    devices = dr.async_entries_for_config_entry(device_registry, entry.entry_id)
    configured_cats = entry.data.get(CONF_CATS, [])
    
    for device in devices:
        for identifier in device.identifiers:
            if identifier[0] == DOMAIN:
                cat_id = identifier[1]
                prefix = f"{entry.entry_id}_"
                if cat_id.startswith(prefix):
                    cat_name = cat_id[len(prefix):]
                    if cat_name not in configured_cats:
                        _LOGGER.info("Removing device for deleted cat: %s", cat_name)
                        device_registry.async_remove_device(device.id)

    # 4. Home Assistant anweisen, die Plattformen (Sensor, Button) zu laden
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Register services
    async def set_location_service(call):
        cat_name = call.data.get("cat_name")
        location = call.data.get("location")
        if cat_name and location:
            for entry_id, h in hass.data[DOMAIN].items():
                if isinstance(h, MeowgateHub):
                    await h.set_cat_state(cat_name, location)

    async def learn_event_service(call):
        event_id = call.data.get("event_id")
        cat_name = call.data.get("cat_name")
        direction = call.data.get("direction")
        if event_id and cat_name and direction:
            for entry_id, h in hass.data[DOMAIN].items():
                if isinstance(h, MeowgateHub):
                    await h.assign_unassigned_event(event_id, cat_name, direction)

    hass.services.async_register(DOMAIN, "set_location", set_location_service)
    hass.services.async_register(DOMAIN, "learn_event", learn_event_service)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    # 1. Plattformen (Sensor, Button) sauber entladen
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        # 2. Hub stoppen (Türsensor-Listener abmelden)
        hub: MeowgateHub = hass.data[DOMAIN].pop(entry.entry_id)
        await hub.async_stop()

    return unload_ok
