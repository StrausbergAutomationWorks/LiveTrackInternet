"""The sensors: the outage count (SAW SSOT 5.6), the three cable publishers (SSOT section 2; contract D12, D19) and
the terrestrial links publisher (SSOT 7.4; D12) and the points of presence (D19), the last two only while the setup
option is on.

Each is one per entry, so each KEEPS a unique_id and a device (06_MAP_CONTRACT.md D1). The entity ids are set before
the entities are added, which Home Assistant takes as the suggested id at FIRST registration only (Home Assistant
2026.11.2 entity_platform.py, read on the box 2026-11-24); after that the registry owns the id.

! PERMANENT from first install: the unique_ids below, and so the entity ids.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import cables, itu, ofds
from .const import ATTRIBUTION, DOMAIN, LINKS_FETCHER, VERSION
from .coordinator import OutageCoordinator
from .terrestrial import LinksFetcher


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    data = hass.data[DOMAIN]
    coordinator: OutageCoordinator | None = data[entry.entry_id]
    cd: cables.CableData = data["cables"]
    entities: list[SensorEntity] = [AllCables(cd, data["shapes_url"], entry), LandingPoints(cd, entry)]
    if coordinator is not None:
        entities += [OutageCount(coordinator, entry), CablesInTrouble(coordinator, cd, entry)]
    fetcher: LinksFetcher | None = data.get(LINKS_FETCHER)
    if fetcher is not None:
        entities.append(TerrestrialLinks(fetcher, entry))
        # The same option: untick Terrestrial links and the points of presence go too.
        if (pops := data.get("ofds_pops")) is not None:
            entities.append(PointsOfPresence(pops, entry))
    async_add_entities(entities)


def _radar_device(entry: ConfigEntry) -> DeviceInfo:
    return DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name="Cloudflare Radar", manufacturer="Cloudflare",
                      model="Radar outage records", sw_version=VERSION, entry_type=DeviceEntryType.SERVICE,
                      configuration_url="https://radar.cloudflare.com")


def _cables_device(entry: ConfigEntry) -> DeviceInfo:
    return DeviceInfo(identifiers={(DOMAIN, f"{entry.entry_id}_cables")}, name="Submarine cables",
                      manufacturer="Tristan Hotham, from TeleGeography data", model="The internet's seabed (2026)",
                      sw_version=VERSION, entry_type=DeviceEntryType.SERVICE,
                      configuration_url="https://doi.org/10.5281/zenodo.23856607")


def _itu_device(entry: ConfigEntry) -> DeviceInfo:
    # ! The identifier keeps "_itu" for ever (entities hang on it); only the display name follows the sources, which
    # since 0.4.0 are ITU's links and the OFDS routes and points of presence (renamed 2026-12-01).
    return DeviceInfo(identifiers={(DOMAIN, f"{entry.entry_id}_itu")}, name="Terrestrial networks",
                      manufacturer="ITU Broadband Maps and OFDS public data",
                      model="Terrestrial links and points of presence", sw_version=VERSION,
                      entry_type=DeviceEntryType.SERVICE, configuration_url="https://bbmaps.itu.int")


class OutageCount(CoordinatorEntity[OutageCoordinator], SensorEntity):
    """Open outages drawn as markers (SSOT 5.6)."""

    _attr_has_entity_name = True
    _attr_translation_key = "outages"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_attribution = ATTRIBUTION
    _attr_icon = "mdi:web-off"
    _unrecorded_attributes = frozenset({"not_on_map", "last_success"})

    def __init__(self, coordinator: OutageCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_outages"
        # SSOT 5.6 names this sensor.live_track_internet_outages; without this line Home Assistant built
        # sensor.cloudflare_radar_internet_outages from the device name (measured on the box 2026-11-24).
        self.entity_id = f"sensor.{DOMAIN}_outages"
        self._attr_device_info = _radar_device(entry)

    @property
    def available(self) -> bool:
        return super().available and not (self.coordinator.data or {}).get("expired", True)

    @property
    def native_value(self) -> int | None:
        data = self.coordinator.data or {}
        return len(data.get("markers") or [])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        out: dict[str, Any] = {"open_records": data.get("open_records", 0),
                               "not_on_map": data.get("not_on_map") or []}
        if data.get("last_success"):
            out["last_success"] = data["last_success"]
        return out


class _CableSensor(SensorEntity):
    """A static cable publisher: its attributes change only with a release."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_attribution = cables.ATTRIBUTION
    _KEY = ""

    def __init__(self, entry: ConfigEntry) -> None:
        self._attr_unique_id = f"{DOMAIN}_{self._KEY}"
        self._attr_translation_key = self._KEY
        self.entity_id = f"sensor.{DOMAIN}_{self._KEY}"
        self._attr_device_info = _cables_device(entry)


class AllCables(_CableSensor):
    """Every cable as a line from the shipped shape file (D12), off until ticked."""

    _KEY = "all_cables"
    _attr_icon = "mdi:transit-connection-variant"
    # D12: zones and styles unrecorded (A7); the rest is static and adds nothing to the history.
    _unrecorded_attributes = frozenset({"shapes_url", "zones", "styles", "shape_order", "layer_default"})

    def __init__(self, cd: cables.CableData, shapes_url: str, entry: ConfigEntry) -> None:
        super().__init__(entry)
        self._attr_native_value = len(cd.catalog)
        self._attrs = cables.all_cables_attrs(cd, shapes_url)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._attrs


class LandingPoints(_CableSensor):
    """Every landing point as a dot from the shipped point file (D19), off until ticked."""

    _KEY = "landing_points"
    _attr_icon = "mdi:map-marker-radius-outline"
    _unrecorded_attributes = frozenset({"points_url", "point_styles", "point_order", "layer_default"})

    def __init__(self, cd: cables.CableData, entry: ConfigEntry) -> None:
        super().__init__(entry)
        self._attr_native_value = cd.point_count
        self._attrs = cables.landing_points_attrs(cd)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._attrs


class CablesInTrouble(CoordinatorEntity[OutageCoordinator], SensorEntity):
    """Cables named in an open outage record's description (SSOT section 2): bold red lines, clickable, on."""

    _attr_has_entity_name = True
    _attr_translation_key = "cables_in_trouble"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_attribution = cables.ATTRIBUTION
    _attr_icon = "mdi:transit-connection-variant"
    _unrecorded_attributes = frozenset({"zones", "polygons", "styles", "shape_order"})

    def __init__(self, coordinator: OutageCoordinator, cd: cables.CableData, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._cd = cd
        self._attr_unique_id = f"{DOMAIN}_cables_in_trouble"
        self.entity_id = f"sensor.{DOMAIN}_cables_in_trouble"
        self._attr_device_info = _cables_device(entry)

    @property
    def available(self) -> bool:
        # The same 2-hour rule as the outages: an old "in trouble" is a wrong map, and an unavailable publisher
        # has its lines cleared by the card (D12 rule 9).
        return super().available and not (self.coordinator.data or {}).get("expired", True)

    def _polygons(self) -> list[dict[str, Any]]:
        return cables.trouble_polygons((self.coordinator.data or {}).get("markers") or [], self._cd)

    @property
    def native_value(self) -> int | None:
        return len(self._polygons())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return cables.trouble_attrs(self._polygons())


class TerrestrialLinks(SensorEntity):
    """ITU's terrestrial links, from the file this install builds weekly, and the OFDS fibre routes shipped with the
    integration, as lines from one merged file (SSOT 7.4; D12; ofds.py), off until ticked. The OFDS routes are
    clickable (one key per span, its text in the file); ITU's are not. Available once either is there (the OFDS
    routes at start); ITU's last good file stays, however old."""

    _attr_has_entity_name = True
    _attr_translation_key = "terrestrial_links"
    _attr_should_poll = False
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:vector-polyline"
    # D12: zones and styles unrecorded (A7); the rest changes at most weekly and adds nothing to the history.
    _unrecorded_attributes = frozenset({"shapes_url", "zones", "styles", "shape_order", "layer_default",
                                        "last_success", "links_total"})

    def __init__(self, fetcher: LinksFetcher, entry: ConfigEntry) -> None:
        self._fetcher = fetcher
        self._attr_unique_id = f"{DOMAIN}_terrestrial_links"
        self.entity_id = f"sensor.{DOMAIN}_terrestrial_links"
        self._attr_device_info = _itu_device(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._fetcher.add_listener(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        return self._fetcher.links is not None

    @property
    def attribution(self) -> str:
        links = self._fetcher.links
        return ofds.attribution(ofds.has_itu(links), ofds.has_ofds(links)) if links else itu.ATTRIBUTION

    @property
    def native_value(self) -> int | None:
        return self._fetcher.links.links_drawn if self._fetcher.links else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        links = self._fetcher.links
        return itu.publisher_attrs(links, ofds.ALL_STYLES) if links else {}


class PointsOfPresence(SensorEntity):
    """The OFDS points of presence as dots from the shipped point file (D19; ofds.py), off until ticked, clickable.
    Static: the attributes change only with a release."""

    _attr_has_entity_name = True
    _attr_translation_key = "points_of_presence"
    _attr_should_poll = False
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_attribution = ofds.POPS_ATTRIBUTION
    _attr_icon = "mdi:map-marker-radius-outline"
    _unrecorded_attributes = frozenset({"points_url", "point_styles", "point_order", "layer_default"})

    def __init__(self, pops: ofds.Pops, entry: ConfigEntry) -> None:
        self._attr_unique_id = f"{DOMAIN}_points_of_presence"
        self.entity_id = f"sensor.{DOMAIN}_points_of_presence"
        self._attr_device_info = _itu_device(entry)
        self._attr_native_value = pops.count
        self._attrs = pops.attrs(cables.POINTS_PATH)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._attrs
