"""Button platform for Meowgate integration."""

from __future__ import annotations

import logging

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .hub import MeowgateHub

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Meowgate button platform."""
    # Den in __init__.py gespeicherten Hub abrufen
    hub: MeowgateHub = hass.data[DOMAIN][entry.entry_id]

    entities: list[ButtonEntity] = []

    # Generiere alle 4 Buttons für jede konfigurierte Katze
    for cat_name in hub._cats_config:
        entities.extend(
            [
                MeowgateSetInsideButton(hub, cat_name),
                MeowgateSetOutsideButton(hub, cat_name),
                MeowgateLearnInButton(hub, cat_name),
                MeowgateLearnOutButton(hub, cat_name),
                MeowgateResetDataButton(hub, cat_name),
            ]
        )

    async_add_entities(entities)


class MeowgateCatButtonEntity(ButtonEntity):
    """Base class for Meowgate Cat buttons."""

    _attr_has_entity_name = True

    def __init__(self, hub: MeowgateHub, cat_name: str) -> None:
        """Initialize the base button entity."""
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


class MeowgateSetInsideButton(MeowgateCatButtonEntity):
    """Button to manually set the cat's state to inside."""

    def __init__(self, hub: MeowgateHub, cat_name: str) -> None:
        """Initialize."""
        super().__init__(hub, cat_name)
        self._attr_unique_id = f"{hub.config_entry.entry_id}_{cat_name}_set_inside"
        self._attr_name = "Set Inside"
        self._attr_icon = "mdi:home-import-outline"

    async def async_press(self) -> None:
        """Handle the button press."""
        _LOGGER.debug("Manually setting %s to inside", self._cat_name)
        await self._hub.set_cat_state(self._cat_name, "inside")


class MeowgateSetOutsideButton(MeowgateCatButtonEntity):
    """Button to manually set the cat's state to outside."""

    def __init__(self, hub: MeowgateHub, cat_name: str) -> None:
        """Initialize."""
        super().__init__(hub, cat_name)
        self._attr_unique_id = f"{hub.config_entry.entry_id}_{cat_name}_set_outside"
        self._attr_name = "Set Outside"
        self._attr_icon = "mdi:home-export-outline"

    async def async_press(self) -> None:
        """Handle the button press."""
        _LOGGER.debug("Manually setting %s to outside", self._cat_name)
        await self._hub.set_cat_state(self._cat_name, "outside")


class MeowgateLearnInButton(MeowgateCatButtonEntity):
    """Button to tag the last unknown passage as 'in' for this cat."""

    def __init__(self, hub: MeowgateHub, cat_name: str) -> None:
        """Initialize."""
        super().__init__(hub, cat_name)
        self._attr_unique_id = f"{hub.config_entry.entry_id}_{cat_name}_learn_in"
        self._attr_name = "Just came in (Learn)"
        self._attr_icon = "mdi:school-outline"

    async def async_press(self) -> None:
        """Handle the button press."""
        _LOGGER.debug("Learn IN trigger for %s", self._cat_name)
        await self._hub.assign_pass(self._cat_name, "in")


class MeowgateLearnOutButton(MeowgateCatButtonEntity):
    """Button to tag the last unknown passage as 'out' for this cat."""

    def __init__(self, hub: MeowgateHub, cat_name: str) -> None:
        """Initialize."""
        super().__init__(hub, cat_name)
        self._attr_unique_id = f"{hub.config_entry.entry_id}_{cat_name}_learn_out"
        self._attr_name = "Just went out (Learn)"
        self._attr_icon = "mdi:school-outline"

    async def async_press(self) -> None:
        """Handle the button press."""
        _LOGGER.debug("Learn OUT trigger for %s", self._cat_name)
        await self._hub.assign_pass(self._cat_name, "out")


class MeowgateResetDataButton(MeowgateCatButtonEntity):
    """Button to reset historical data for this cat."""

    def __init__(self, hub: MeowgateHub, cat_name: str) -> None:
        """Initialize."""
        super().__init__(hub, cat_name)
        self._attr_unique_id = f"{hub.config_entry.entry_id}_{cat_name}_reset_data"
        self._attr_name = "Reset Data"
        self._attr_icon = "mdi:delete-restore"

    async def async_press(self) -> None:
        """Handle the button press."""
        _LOGGER.debug("Reset data trigger for %s", self._cat_name)
        await self._hub.reset_cat_data(self._cat_name)
