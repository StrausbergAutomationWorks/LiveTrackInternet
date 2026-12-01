"""Terrestrial fibre routes and points of presence from the Open Fibre Data Standard's public data (OFDS), beside ITU's
links (SAW SSOT section 7). NO Home Assistant here, so the tests run without it.

* Shipped, not fetched: tools/build_ofds.py converts Open-Telecoms-Data/OFDS-public-data at release into
  ofds/ofds_spans.json.gz (one D12 key per span, each with its click text) and ofds/ofds_pops.json.gz (a D19 point
  file), with CREDIT.md beside them. Re-published with the permission of Steve Song (Internet Society), 2026-11-27,
  who asked that ofds.info be credited as the source.
* One layer, one file: the Terrestrial links sensor publishes ONE shapes_url (D12), so the file it serves is ITU's
  weekly file and these shapes merged (`combine`), the OFDS keys' `info` with them. ITU's cache in .storage stays
  ITU's alone; the merged file lives in memory and is rebuilt at start and after each good ITU fetch. Before the first
  ITU fetch the layer is OFDS alone.
* The points of presence: their own publisher (D19), Points of presence, off until ticked; served signed in under
  /api/ (views.py), the file read once.
* The credit: one line (D4d) naming each source drawn, ITU's notice first when its links are in the file.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from typing import Any

from . import itu

OFDS_DIR = "ofds"
SHAPES_FILE = "ofds_spans.json.gz"
POPS_FILE = "ofds_pops.json.gz"
POPS_LAYER = "ofds_pops"            # the {layer} in views.PointsView's path

KEY_OPERATIONAL = "ofds_op"         # events: each span key's style (short, about 3,000 of them in `zones`)
KEY_UNKNOWN = "ofds_unk"
# The same plum and grey as ITU's fibre (section 7.4, set M): it is fibre in operation, or fibre with no status.
STYLES: dict[str, dict[str, Any]] = {
    KEY_OPERATIONAL: {"color": itu.STYLES["fibre_operational"]["color"], "priority": 9},
    KEY_UNKNOWN: {"color": itu.GREY, "priority": 11},
}
ALL_STYLES: dict[str, dict[str, Any]] = {**itu.STYLES, **STYLES}
TITLE_MAX, TEXT_MAX = 200, 4000     # D12's info limits

CREDIT_OFDS = "OFDS public data, ofds.info, approximate routes from operators' public maps"
CREDIT_ITU = ("ITU Broadband Maps (BBmaps), bbmaps.itu.int, © ITU, schematic links from node to node")
PLACED = "placed on the map by Live Track Internet"

# D19: the points of presence. Plum and grey as the routes; a white ring as the landing points; beneath them.
POINT_STYLES: dict[str, dict[str, Any]] = {
    "pop": {"color": itu.STYLES["fibre_operational"]["color"], "label": "Fibre point of presence",
            "radius": 3, "outline": "#FFFFFF"},
    "pop_unk": {"color": itu.GREY, "label": "Fibre point of presence (status not given)",
                "radius": 3, "outline": "#FFFFFF"},
}
POINT_ORDER = -1                    # beneath the cable landing points (0)
POPS_ATTRIBUTION = ("Points of presence: OFDS public data, ofds.info, approximate places from operators' public "
                    "maps, placed on the map by Live Track Internet")


def attribution(has_itu: bool, has_ofds: bool) -> str:
    """D4d: one line, no full stop, so the box shows all of it. ITU's alone is unchanged from 0.3.0."""
    parts = ([CREDIT_ITU] if has_itu else []) + ([CREDIT_OFDS] if has_ofds else [])
    if not parts:
        return itu.ATTRIBUTION
    return "Terrestrial links: " + "; ".join(parts) + ", " + PLACED


def _info_ok(v: Any) -> dict[str, str] | None:
    """D12's info rule: plain text, either part absent but not both, cut to the limits."""
    if not isinstance(v, dict):
        return None
    out = {}
    if isinstance(v.get("title"), str) and v["title"]:
        out["title"] = v["title"][:TITLE_MAX]
    if isinstance(v.get("text"), str) and v["text"]:
        out["text"] = v["text"][:TEXT_MAX]
    return out or None


class Shapes:
    """The shipped OFDS routes, read once: one line per key, its event (style) and its click text."""

    def __init__(self, shapes: dict[str, Any], events: dict[str, str], info: dict[str, dict], meta: dict) -> None:
        self.shapes = shapes
        self.events = events
        self.info = info
        self.meta = meta

    @classmethod
    def from_gz(cls, gz: bytes) -> "Shapes":
        try:
            doc = json.loads(gzip.decompress(gz))
        except (OSError, EOFError, ValueError) as err:
            raise ValueError("not an OFDS shapes file") from err
        if not isinstance(doc, dict) or not isinstance(doc.get("shapes"), dict):
            raise ValueError("not an OFDS shapes file")
        ev_in = doc.get("events") if isinstance(doc.get("events"), dict) else {}
        info_in = doc.get("info") if isinstance(doc.get("info"), dict) else {}
        shapes, events, info = {}, {}, {}
        for k, v in doc["shapes"].items():
            ev = ev_in.get(k)
            if (k in itu.STYLES or ev not in STYLES or not isinstance(v, dict)
                    or v.get("type") not in ("LineString", "MultiLineString")
                    or not isinstance(v.get("coordinates"), list) or not v["coordinates"]):
                continue
            shapes[k], events[k] = v, ev
            if (i := _info_ok(info_in.get(k))) is not None:
                info[k] = i
        if not shapes:
            raise ValueError("no OFDS keys")
        meta = doc.get("meta") if isinstance(doc.get("meta"), dict) else {}
        return cls(shapes, events, info, meta)

    @property
    def drawn(self) -> int:
        return sum(len(v["coordinates"]) if v["type"] == "MultiLineString" else 1 for v in self.shapes.values())


def combine(itu_links: itu.Links | None, ofds_shapes: Shapes | None) -> itu.Links | None:
    """The file the layer serves: ITU's shapes and OFDS's in one D12 file, the OFDS keys' `info` beside them. ITU's
    meta keys stay at the top (`fetched_at`, `number_matched`), so the sensor's `links_total` and `last_success` are
    still ITU's; `links_drawn` counts both. None when there is neither."""
    if itu_links is None and ofds_shapes is None:
        return None
    if ofds_shapes is None:
        return itu_links
    shapes: dict[str, Any] = {}
    meta: dict[str, Any] = {}
    itu_drawn = 0
    if itu_links is not None:
        doc = json.loads(gzip.decompress(itu_links.gz))
        shapes.update(doc["shapes"])
        meta.update(itu_links.meta)
        itu_drawn = itu_links.links_drawn
    shapes.update(ofds_shapes.shapes)
    meta["ofds"] = dict(ofds_shapes.meta)
    meta["links_drawn"] = itu_drawn + ofds_shapes.drawn
    meta["credit"] = attribution(itu_links is not None, True)
    doc = {"meta": meta, "shapes": {k: shapes[k] for k in sorted(shapes)},
           "info": {k: ofds_shapes.info[k] for k in sorted(ofds_shapes.info)}}
    body = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return itu.Links.from_gz(gzip.compress(body, 9, mtime=0), styles=ALL_STYLES, events=ofds_shapes.events)


def has_itu(links: itu.Links | None) -> bool:
    return links is not None and any(k in itu.STYLES for k in links.keys)


def has_ofds(links: itu.Links | None) -> bool:
    return links is not None and any(ev in STYLES for ev in links.zones.values())


class Pops:
    """The shipped points of presence (D19), read once; served from memory at their digest."""

    def __init__(self, gz: bytes) -> None:
        try:
            doc = json.loads(gzip.decompress(gz))
        except (OSError, EOFError, ValueError) as err:
            raise ValueError("not an OFDS points file") from err
        if (not isinstance(doc, dict) or not isinstance(doc.get("points"), list)
                or not isinstance(doc.get("columns"), list) or not doc["points"]):
            raise ValueError("not an OFDS points file")
        self.gz = gz
        self.digest = hashlib.sha256(gz).hexdigest()[:12]
        self.count = len(doc["points"])
        self.meta = doc.get("meta") if isinstance(doc.get("meta"), dict) else {}

    def url(self, points_path: str) -> str:
        return f"{points_path}/{POPS_LAYER}/{self.digest}"

    def attrs(self, points_path: str) -> dict[str, Any]:
        return {"points_url": self.url(points_path), "point_styles": POINT_STYLES, "point_order": POINT_ORDER,
                "layer_default": itu.LAYER_DEFAULT_OFF}
