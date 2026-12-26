"""Setup dialog."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.device_registry import format_mac
import voluptuous as vol

from .const import DOMAIN
from .mowap import (
    DIRECT_HOST,
    DIRECT_PORT,
    MowerClient,
    MowerConnectionError,
    MowerTimeoutError,
)

SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST, default=DIRECT_HOST): cv.string,
        vol.Required(CONF_PORT, default=DIRECT_PORT): cv.port,
    }
)


class MowerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Asks for the mower's address and checks that it answers."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a mower."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._async_abort_entries_match(user_input)
            if not (errors := await self._check(user_input)):
                self._abort_if_unique_id_configured(updates=user_input)
                return self.async_create_entry(title="Yard Force X50i", data=user_input)
        return self._form("user", user_input, errors)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address of a mower."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None and not (errors := await self._check(user_input)):
            if entry.unique_id and self.unique_id:
                self._abort_if_unique_id_mismatch(reason="another_mower")
            return self.async_update_reload_and_abort(
                entry, unique_id=self.unique_id or entry.unique_id, data=user_input
            )
        return self._form("reconfigure", user_input or dict(entry.data), errors)

    def _form(
        self, step_id: str, values: dict[str, Any] | None, errors: dict[str, str]
    ) -> ConfigFlowResult:
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(SCHEMA, values),
            errors=errors,
        )

    async def _check(self, user_input: dict[str, Any]) -> dict[str, str]:
        """Read from the mower. Sets the unique ID if the mower reports its MAC."""
        client = MowerClient(user_input[CONF_HOST], user_input[CONF_PORT])
        try:
            async with client:
                await client.update()
        except MowerConnectionError:
            return {"base": "cannot_connect"}
        except MowerTimeoutError:
            return {"base": "no_reply"}
        if client.mac:
            await self.async_set_unique_id(format_mac(client.mac.hex()))
        return {}
