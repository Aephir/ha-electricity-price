"""Coordinator responsible for periodically fetching Eloverblik tariffs.

Tariffs change rarely (at most a few times a year), so they are fetched on a
long interval and cached, independently of how often the Nordpool price
sensor updates.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

from pyeloverblik import Eloverblik

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

_LOGGER = logging.getLogger(__name__)

TARIFF_UPDATE_INTERVAL = timedelta(hours=6)
ELOVERBLIK_TIMEOUT = 30


class TariffCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetches and caches Eloverblik tariffs."""

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        token: str,
        metering_point: str,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name="Eloverblik tariffs",
            update_interval=TARIFF_UPDATE_INTERVAL,
        )
        self._client = Eloverblik(token)
        self._metering_point = metering_point

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch tariffs from Eloverblik."""
        try:
            async with asyncio.timeout(ELOVERBLIK_TIMEOUT):
                tariffs = await self.hass.async_add_executor_job(
                    self._client.get_tariffs, self._metering_point
                )
            return tariffs.charges
        except TimeoutError as err:
            raise UpdateFailed("Timed out fetching Eloverblik tariffs") from err
        except Exception as err:
            if _is_auth_error(err):
                # Expired or revoked token: Home Assistant shows a
                # "Re-authenticate" prompt that runs the reauth flow.
                raise ConfigEntryAuthFailed(
                    "Eloverblik rejected the token (it may have expired)"
                ) from err
            raise UpdateFailed(f"Error fetching Eloverblik tariffs: {err}") from err


def _is_auth_error(err: Exception) -> bool:
    """Return True if the error is an HTTP 401/403 from Eloverblik."""
    response = getattr(err, "response", None)
    status = getattr(response, "status_code", None)
    if status in (401, 403):
        return True
    text = str(err)
    return "401" in text and "Unauthorized" in text
