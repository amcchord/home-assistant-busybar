"""Scene and app selectors for BUSY Bar."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import SCENES
from .coordinator import BusyBarConfigEntry, BusyBarCoordinator
from .entity import BusyBarEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BusyBarConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the status scene selector."""
    async_add_entities(
        [BusyBarSceneSelect(entry.runtime_data), BusyBarAppSelect(entry.runtime_data)]
    )


class BusyBarSceneSelect(BusyBarEntity, SelectEntity):
    """Apply delightful status scenes."""

    _attr_translation_key = "scene"
    _attr_icon = "mdi:palette"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(SCENES)

    def __init__(self, coordinator: BusyBarCoordinator) -> None:
        super().__init__(coordinator, "scene")

    @property
    def current_option(self) -> str:
        """Return the most recently selected scene."""
        return self.coordinator.active_scene

    async def async_select_option(self, option: str) -> None:
        """Apply a scene."""
        await self.coordinator.async_show_scene(option)
        self.async_write_ha_state()


class BusyBarAppSelect(BusyBarEntity, SelectEntity):
    """Launch one of the apps installed on the device."""

    _attr_translation_key = "app"
    _attr_icon = "mdi:apps"
    # The device does not report which app is running.
    _attr_current_option = None

    def __init__(self, coordinator: BusyBarCoordinator) -> None:
        super().__init__(coordinator, "app")

    def _apps_by_option(self) -> dict[str, str]:
        apps = self.coordinator.data.apps
        names = [name for _, name in apps]
        return {
            (f"{name} ({app_id})" if names.count(name) > 1 else name): app_id
            for app_id, name in apps
        }

    @property
    def options(self) -> list[str]:
        """Return the names of the installed apps."""
        return sorted(self._apps_by_option(), key=str.casefold)

    @property
    def extra_state_attributes(self) -> dict[str, dict[str, str]]:
        """Expose app identifiers for use with the launch action."""
        return {"app_ids": self._apps_by_option()}

    async def async_select_option(self, option: str) -> None:
        """Launch the chosen app."""
        await self.coordinator.async_launch_app(self._apps_by_option()[option])
