"""Config flow for Meowgate integration."""

import os
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from .const import (
    CONF_CATS,
    CONF_CATS_COUNT,
    CONF_DOOR_SENSOR,
    CONF_EXTERNAL_DOORS,
    CONF_MIN_DURATION,
    DOMAIN,
)


def _get_cat_images_sync(hass: HomeAssistant) -> list[dict[str, str]]:
    """Get list of cat images from config/www/meowgate/cats."""
    options = [
        {"value": "cat_01.png", "label": "British Shorthair"},
        {"value": "cat_02.png", "label": "Maine Coon"},
        {"value": "cat_03.png", "label": "Ragdoll"}
    ]
    try:
        path = hass.config.path("www", "meowgate", "cats")
        if os.path.exists(path):
            for file in os.listdir(path):
                if file.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp')):
                    if not any(opt["value"] == file for opt in options):
                        options.append({"value": file, "label": file})
    except Exception:
        pass
    return options

async def _async_get_cat_images(hass: HomeAssistant) -> list[dict[str, str]]:
    return await hass.async_add_executor_job(_get_cat_images_sync, hass)


class MeowgateConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Meowgate."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._data: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> OptionsFlow:
        """Create the options flow."""
        return MeowgateOptionsFlowHandler(config_entry)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step (Global Settings)."""
        errors: dict[str, str] = {}

        if user_input is not None:
            self._data = user_input
            return await self.async_step_cats()

        schema = vol.Schema(
            {
                vol.Required(CONF_DOOR_SENSOR): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="binary_sensor")
                ),
                vol.Required(CONF_CATS_COUNT, default=1): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=6)
                ),
                vol.Required(CONF_EXTERNAL_DOORS, default=False): bool,
                vol.Required(CONF_MIN_DURATION, default=500): int,
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_cats(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the step to name the cats (dynamically generated)."""
        errors: dict[str, str] = {}
        cats_count = self._data[CONF_CATS_COUNT]

        if user_input is not None:
            self._data[CONF_CATS] = [
                user_input[f"cat_{i}_name"] for i in range(cats_count)
            ]
            self._data["cat_images"] = [
                user_input.get(f"cat_{i}_image", "cat_01.png") for i in range(cats_count)
            ]

            return self.async_create_entry(title="Meowgate", data=self._data)

        cat_images = await _async_get_cat_images(self.hass)
        schema_dict = {}
        for i in range(cats_count):
            schema_dict[vol.Required(f"cat_{i}_name")] = str
            schema_dict[vol.Required(f"cat_{i}_image", default="cat_01.png")] = selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=cat_images,
                    custom_value=True,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            )

        return self.async_show_form(
            step_id="cats", data_schema=vol.Schema(schema_dict), errors=errors
        )


class MeowgateOptionsFlowHandler(OptionsFlow):
    """Handle options flow for Meowgate."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Initialize options flow."""
        self._meowgate_config_entry = config_entry
        self._data: dict[str, Any] = dict(config_entry.data)

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        return self.async_show_menu(
            step_id="init",
            menu_options=["general", "cats", "assign_events", "debug"]
        )

    async def async_step_general(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage general options."""
        errors: dict[str, str] = {}

        if user_input is not None:
            self._data.update(user_input)
            self.hass.config_entries.async_update_entry(
                self._meowgate_config_entry, data=self._data
            )
            await self.hass.config_entries.async_reload(self._meowgate_config_entry.entry_id)
            return self.async_create_entry(title="", data={})

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_DOOR_SENSOR, default=self._data.get(CONF_DOOR_SENSOR)
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="binary_sensor")
                ),
                vol.Required(
                    CONF_CATS_COUNT, default=self._data.get(CONF_CATS_COUNT, 1)
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=6)),
                vol.Required(
                    CONF_EXTERNAL_DOORS, default=self._data.get(CONF_EXTERNAL_DOORS, False)
                ): bool,
                vol.Required(
                    CONF_MIN_DURATION, default=self._data.get(CONF_MIN_DURATION, 500)
                ): int,
            }
        )

        return self.async_show_form(
            step_id="general",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_cats(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage cat names in options."""
        errors: dict[str, str] = {}
        old_cats = self._data.get(CONF_CATS, [])
        old_images = self._data.get("cat_images", [])
        cats_count = self._data[CONF_CATS_COUNT]

        if user_input is not None:
            self._data[CONF_CATS] = [
                user_input[f"cat_{i}_name"] for i in range(cats_count)
            ]
            self._data["cat_images"] = [
                user_input.get(f"cat_{i}_image", "cat_01.png") for i in range(cats_count)
            ]

            # Write the updated data to the main config entry data
            self.hass.config_entries.async_update_entry(
                self._meowgate_config_entry, data=self._data
            )
            await self.hass.config_entries.async_reload(self._meowgate_config_entry.entry_id)
            return self.async_create_entry(title="", data={})

        cat_images = await _async_get_cat_images(self.hass)
        schema_dict = {}
        for i in range(cats_count):
            default_name = old_cats[i] if i < len(old_cats) else f"Cat {i+1}"
            default_image = old_images[i] if i < len(old_images) else "cat_01.png"
            schema_dict[vol.Required(f"cat_{i}_name", default=default_name)] = str
            schema_dict[vol.Required(f"cat_{i}_image", default=default_image)] = selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=cat_images,
                    custom_value=True,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            )

        return self.async_show_form(
            step_id="cats", data_schema=vol.Schema(schema_dict), errors=errors
        )

    async def async_step_assign_events(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Assign unassigned events."""
        hub = self.hass.data[DOMAIN].get(self._meowgate_config_entry.entry_id)
        if not hub:
            return self.async_abort(reason="unknown")
            
        unassigned = hub.get_unassigned_events()
        if not unassigned:
            return await self.async_step_no_unassigned()

        if user_input is not None:
            event_id = user_input.get("event")
            cat_name = user_input.get("cat")
            direction = user_input.get("direction")
            if event_id and cat_name and direction:
                await hub.assign_unassigned_event(event_id, cat_name, direction)
                return await self.async_step_assign_events()
            else:
                return await self.async_step_init()

        event_options = []
        for e in unassigned:
            dt = e.get('timestamp', '')[:19].replace('T', ' ')
            dur = int(e.get('duration_ms', 0) / 1000)
            event_options.append({
                "value": e["id"],
                "label": f"{dt} - {dur}s"
            })

        cat_options = [{"value": c, "label": c} for c in self._data.get(CONF_CATS, [])]
        
        schema = vol.Schema({
            vol.Optional("event"): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=event_options, 
                    mode=selector.SelectSelectorMode.DROPDOWN
                )
            ),
            vol.Optional("cat"): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=cat_options, 
                    mode=selector.SelectSelectorMode.DROPDOWN
                )
            ),
            vol.Optional("direction", default="in"): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        {"value": "in", "label": "In"},
                        {"value": "out", "label": "Out"}
                    ], 
                    mode=selector.SelectSelectorMode.DROPDOWN
                )
            )
        })

        return self.async_show_form(
            step_id="assign_events", data_schema=schema, errors={}
        )

    async def async_step_no_unassigned(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show message that there are no unassigned events."""
        if user_input is not None:
            return await self.async_step_init()

        return self.async_show_form(
            step_id="no_unassigned", data_schema=vol.Schema({}), errors={}
        )

    async def async_step_debug(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage debug mode."""
        if user_input is not None:
            self._data["debug_mode"] = user_input.get("debug_mode", False)
            self.hass.config_entries.async_update_entry(
                self._meowgate_config_entry, data=self._data
            )
            await self.hass.config_entries.async_reload(self._meowgate_config_entry.entry_id)
            return self.async_create_entry(title="", data={})

        schema = vol.Schema({
            vol.Optional(
                "debug_mode", default=self._data.get("debug_mode", False)
            ): bool
        })

        return self.async_show_form(
            step_id="debug", data_schema=schema, errors={}
        )
