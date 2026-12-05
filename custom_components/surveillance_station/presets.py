"""Camera presets of the timeline card: named sets of cameras.

Kept per entry (camera ids are a NAS's own) and not per user or browser, so
everyone who watches sees the same presets on every device.
"""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

STORE_VERSION = 1
MAX_PRESETS = 30
MAX_NAME_LENGTH = 40
MAX_CAMERAS = 64


def store_key(entry_id: str) -> str:
    return f"{DOMAIN}.presets.{entry_id}"


def _store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    return Store(hass, STORE_VERSION, store_key(entry_id))


async def async_load(hass: HomeAssistant, entry_id: str) -> list[dict[str, Any]]:
    """The entry's presets, in the order they were saved in."""
    data = await _store(hass, entry_id).async_load()
    return list((data or {}).get("presets", []))


async def async_save(hass: HomeAssistant, entry_id: str, presets: list[dict[str, Any]]) -> None:
    await _store(hass, entry_id).async_save({"presets": presets})
