"""Terrestrial fibre routes from the Open Fibre Data Standard's public data (OFDS), the Terrestrial links layer's
second source beside ITU's links (SAW SSOT section 7). NO Home Assistant here, so the tests run without it.

* Shipped, not fetched: tools/build_ofds.py converts Open-Telecoms-Data/OFDS-public-data at release into
  ofds/ofds_spans.json.gz (two D12 keys, one per style), with CREDIT.md beside it. Re-published with the permission of
  Steve Song (Internet Society), 2026-11-27, who asked that ofds.info be credited as the source.
* One layer, one file: the Terrestrial links sensor publishes ONE shapes_url (D12), so the file it serves is ITU's
  weekly file and these shapes merged (`combine`). ITU's cache in .storage stays ITU's alone; the merged file lives in
  memory and is rebuilt at start and after each good ITU fetch. Before the first ITU fetch the layer is OFDS alone.
* The credit: one line (D4d) naming each source drawn, ITU's notice first when its links are in the file.
"""

from __future__ import annotations

import gzip
import json
from typing import Any

from . import itu

OFDS_DIR = "ofds"
SHAPES_FILE = "ofds_spans.json.gz"

KEY_OPERATIONAL = "ofds_fibre_operational"
KEY_UNKNOWN = "ofds_fibre_unknown"
# The same plum and grey as ITU's fibre (section 7.4, set M): it is fibre in operation, or fibre with no status.
STYLES: dict[str, dict[str, Any]] = {
    KEY_OPERATIONAL: {"color": itu.STYLES["fibre_operational"]["color"], "priority": 9},
    KEY_UNKNOWN: {"color": itu.GREY, "priority": 11},
}
ALL_STYLES: dict[str, dict[str, Any]] = {**itu.STYLES, **STYLES}

CREDIT_OFDS = "OFDS public data, ofds.info, approximate routes from operators' public maps"
CREDIT_ITU = ("ITU Broadband Maps (BBmaps), bbmaps.itu.int, © ITU, schematic links from node to node")
PLACED = "placed on the map by Live Track Internet"


def attribution(has_itu: bool, has_ofds: bool) -> str:
    """D4d: one line, no full stop, so the box shows all of it. ITU's alone is unchanged from 0.3.0."""
    parts = ([CREDIT_ITU] if has_itu else []) + ([CREDIT_OFDS] if has_ofds else [])
    if not parts:
        return itu.ATTRIBUTION
    return "Terrestrial links: " + "; ".join(parts) + ", " + PLACED


class Shapes:
    """The shipped OFDS shapes, read once."""

    def __init__(self, shapes: dict[str, Any], meta: dict[str, Any]) -> None:
        self.shapes = shapes
        self.meta = meta

    @classmethod
    def from_gz(cls, gz: bytes) -> "Shapes":
        try:
            doc = json.loads(gzip.decompress(gz))
        except (OSError, EOFError, ValueError) as err:
            raise ValueError("not an OFDS shapes file") from err
        if not isinstance(doc, dict) or not isinstance(doc.get("shapes"), dict):
            raise ValueError("not an OFDS shapes file")
        shapes = {k: v for k, v in doc["shapes"].items()
                  if k in STYLES and isinstance(v, dict) and v.get("type") == "MultiLineString"
                  and isinstance(v.get("coordinates"), list) and v["coordinates"]}
        if not shapes:
            raise ValueError("no OFDS keys")
        meta = doc.get("meta") if isinstance(doc.get("meta"), dict) else {}
        return cls(shapes, meta)

    @property
    def drawn(self) -> int:
        return sum(len(v["coordinates"]) for v in self.shapes.values())


def combine(itu_links: itu.Links | None, ofds_shapes: Shapes | None) -> itu.Links | None:
    """The file the layer serves: ITU's shapes and OFDS's in one D12 file. ITU's meta keys stay at the top
    (`fetched_at`, `number_matched`), so the sensor's `links_total` and `last_success` are still ITU's;
    `links_drawn` counts both. None when there is neither."""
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
    doc = {"meta": meta, "shapes": {k: shapes[k] for k in sorted(shapes)}}
    body = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return itu.Links.from_gz(gzip.compress(body, 9, mtime=0), styles=ALL_STYLES)


def has_itu(links: itu.Links | None) -> bool:
    return links is not None and any(k in itu.STYLES for k in links.keys)


def has_ofds(links: itu.Links | None) -> bool:
    return links is not None and any(k in STYLES for k in links.keys)
