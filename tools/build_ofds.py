"""Release-time builder: the Open Fibre Data Standard's public data -> the file Live Track Internet ships.

    python tools/build_ofds.py <a clone of Open-Telecoms-Data/OFDS-public-data> <its commit>

Reads every `*_ofds-spans_*.geojson` (one per network, in `<Country>/<Operator>/`) and writes, into
custom_components/live_track_internet/ofds/:

* `ofds_spans.json.gz`: the spans as D12 shapes (06_MAP_CONTRACT_OVERLAYS.md D12), one key per style:
  `ofds_fibre_operational` (OFDS `status` "operational") and `ofds_fibre_unknown` (no status), one MultiLineString
  each. Merged at runtime into the Terrestrial links file beside ITU's links (ofds.py); never served on its own.
* `CREDIT.md`: the credit, the permission, the source commit, every network and what this builder changed.

Re-published with the permission of Steve Song (Internet Society), 2026-11-27, who asked for one thing: credit
https://ofds.info as the source. The repository has no licence file; the permission is the email, filed in the SAW
corpus. This data is NOT covered by the repository's MIT licence.

What it changes: coordinates rounded to 3 decimals (about 110 m, as ITU's links); repeated points dropped; each line
simplified (Douglas-Peucker) to within one rounding step, 0.001 degree latitude-scaled, which cannot move a line by
more than the rounding already does; a line left with one point dropped; the same line twice within a style kept
once. No property is kept: no name, operator or owner reaches the file.

Deterministic: files in sorted path order, features in file order, sorted keys, gzip mtime 0, so the content digest
changes only when the data does. Standard library only.
"""

from __future__ import annotations

import gzip
import io
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "custom_components", "live_track_internet", "ofds")

SOURCE_REPO = "Open-Telecoms-Data/OFDS-public-data"
DECIMALS = 3
TOLERANCE = 0.001
KEY_OPERATIONAL = "ofds_fibre_operational"
KEY_UNKNOWN = "ofds_fibre_unknown"
SPANS = re.compile(r"_ofds-spans(_[^/\\]*)?\.geojson$", re.I)
MAX_SPANS = 100_000       # measured 3,136 on 2026-11-27: anything past this is not the repository we know
COUNTRY_NAMES = {"Cote dIvoire": "Côte d'Ivoire", "Congo Republic": "Republic of the Congo"}   # folder names


class BuildError(Exception):
    """The input is not what this builder was written for. Nothing has been written."""


def style_key(props: dict) -> str:
    st = props.get("status") if isinstance(props, dict) else None
    if st is None or st == "":
        return KEY_UNKNOWN
    if str(st).lower() == "operational":
        return KEY_OPERATIONAL
    raise BuildError(f"a status this builder does not know: {st!r}")


def _point(c: object) -> list[float]:
    if not isinstance(c, (list, tuple)) or len(c) < 2:
        raise BuildError("a coordinate is not a pair")
    lon, lat = float(c[0]), float(c[1])
    if not (math.isfinite(lon) and math.isfinite(lat) and -180 <= lon <= 180 and -90 <= lat <= 90):
        raise BuildError(f"a coordinate out of range: {c!r}")
    return [round(lon, DECIMALS), round(lat, DECIMALS)]


def _dist(p: list[float], a: list[float], b: list[float]) -> float:
    k = math.cos(math.radians((a[1] + b[1]) / 2))
    ax, ay, bx, by, px, py = a[0] * k, a[1], b[0] * k, b[1], p[0] * k, p[1]
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def simplify(pts: list[list[float]], tol: float = TOLERANCE) -> list[list[float]]:
    """Douglas-Peucker, iterative; the ends always kept."""
    if len(pts) < 3:
        return list(pts)
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        best, idx = -1.0, -1
        for k in range(i + 1, j):
            d = _dist(pts[k], pts[i], pts[j])
            if d > best:
                best, idx = d, k
        if best > tol:
            keep[idx] = True
            stack += [(i, idx), (idx, j)]
    return [p for p, k in zip(pts, keep) if k]


def line(coords: object) -> list[list[float]] | None:
    """One span's line as drawn, or None when nothing is left of it."""
    if not isinstance(coords, list):
        raise BuildError("a span's coordinates are not a list")
    out: list[list[float]] = []
    for c in coords:
        p = _point(c)
        if not out or out[-1] != p:
            out.append(p)
    out = simplify(out)
    return out if len(out) >= 2 else None


def spans_files(root: str) -> list[str]:
    found = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for f in sorted(files):
            if SPANS.search(f):
                found.append(os.path.join(dirpath, f))
    return sorted(found, key=lambda p: os.path.relpath(p, root).replace("\\", "/").lower())


def build(root: str, commit: str) -> tuple[bytes, dict, list[dict]]:
    files = spans_files(root)
    if not files:
        raise BuildError("no *_ofds-spans_*.geojson under " + root)
    groups: dict[str, list] = {KEY_OPERATIONAL: [], KEY_UNKNOWN: []}
    seen: dict[str, set] = {KEY_OPERATIONAL: set(), KEY_UNKNOWN: set()}
    networks = []
    spans = points_in = points_out = dropped_short = dropped_dup = 0
    for fp in files:
        rel = os.path.relpath(fp, root).replace("\\", "/")
        parts = rel.split("/")
        if len(parts) < 3:
            raise BuildError(f"{rel}: not in <Country>/<Operator>/")
        with io.open(fp, encoding="utf-8") as fh:
            doc = json.load(fh)
        feats = doc.get("features") if isinstance(doc, dict) else None
        if not isinstance(feats, list):
            raise BuildError(f"{rel}: not a feature collection")
        country = parts[0].replace("_", " ")
        net = {"country": COUNTRY_NAMES.get(country, country), "operator": parts[1].replace("_", " "), "file": rel,
               "spans": 0, "drawn": 0, "operational": 0, "no_status": 0}
        names = set()
        for ft in feats:
            geom = ft.get("geometry") if isinstance(ft, dict) else None
            if not isinstance(geom, dict) or geom.get("type") != "LineString":
                raise BuildError(f"{rel}: a span that is not a LineString")
            props = ft.get("properties") or {}
            key = style_key(props)
            nm = (props.get("network") or {}).get("name") if isinstance(props.get("network"), dict) else None
            if nm:
                names.add(str(nm))
            spans += 1
            net["spans"] += 1
            net["operational" if key == KEY_OPERATIONAL else "no_status"] += 1
            points_in += len(geom.get("coordinates") or [])
            ln = line(geom.get("coordinates"))
            if ln is None:
                dropped_short += 1
                continue
            sig = tuple(sorted(tuple(p) for p in ln))
            if sig in seen[key]:
                dropped_dup += 1
                continue
            seen[key].add(sig)
            groups[key].append(ln)
            points_out += len(ln)
            net["drawn"] += 1
        net["network"] = "; ".join(sorted(names)) or net["operator"]
        networks.append(net)
    if spans > MAX_SPANS:
        raise BuildError(f"{spans} spans: more than this builder was written for")
    drawn = sum(len(v) for v in groups.values())
    meta = {"source": f"{SOURCE_REPO} @ {commit}", "credit": "ofds.info", "networks": len(networks),
            "countries": len({n['country'] for n in networks}), "spans": spans, "drawn": drawn,
            "points_in": points_in, "points_out": points_out,
            "dropped": {"one_point_left": dropped_short, "duplicate": dropped_dup},
            "decimals": DECIMALS, "tolerance_deg": TOLERANCE}
    doc = {"meta": meta, "shapes": {k: {"type": "MultiLineString", "coordinates": v}
                                    for k, v in sorted(groups.items()) if v}}
    body = json.dumps(doc, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return gzip.compress(body, 9, mtime=0), meta, networks


CREDIT = """# Terrestrial fibre routes from the Open Fibre Data Standard's public data: credit and permission

`ofds_spans.json.gz` in this folder is built from the network data published by the Open Telecoms Data project in
the Open Fibre Data Standard (OFDS) format:

> Source: https://ofds.info (Open Fibre Data Standard). Repository https://github.com/{repo}, commit `{commit}`,
> every `*_ofds-spans_*.geojson`.

**Permission:** re-published with the explicit permission of Steve Song (Internet Society), given by email on
27 November 2026, who asked that https://ofds.info be credited as the source. The source repository carries no
licence file. This file is **not** covered by Live Track Internet's MIT licence; anyone who wants to re-use the data
should take it from the source and read its terms there.

**What the data is:** each network was digitised by the OFDS project from a map the operator, a regulator or a
report made public. The project says the routes are approximations, not authoritative network records: points of
presence may be approximate and the routes between them are often notional, in several networks guessed from
driving directions. Each operator's README in the source repository names the map it was drawn from.

**What Live Track Internet changed:** kept only the lines and whether a span is operational (no name, operator,
owner or other property reaches this file); rounded the coordinates to {decimals} decimals (about 110 m); dropped
repeated points; simplified each line to within one rounding step ({tolerance} degree, latitude-scaled); left out
{short} with one point left and {dup} repeated. Nothing was added to or corrected in the data.

**On the map:** the Terrestrial links layer, beside ITU's links, off until the box is ticked; operational spans
plum, spans with no status grey; not clickable. The credit line names ofds.info.

Built by `tools/build_ofds.py`: {networks} networks in {countries} countries, {spans} spans ({operational}
operational, {no_status} with no status), {drawn} drawn; {points_in} coordinate pairs in, {points_out} kept.

| Country | Operator | Network | Spans | Drawn |
|---|---|---|---|---|
{rows}
"""


def _n(count: int, one: str, many: str) -> str:
    return f"{count:,} {one if count == 1 else many}"


def credit_md(meta: dict, networks: list[dict], commit: str) -> str:
    rows = "\n".join(f"| {n['country']} | {n['operator']} | {n['network']} | {n['spans']:,} | {n['drawn']:,} |"
                     for n in networks)
    return CREDIT.format(repo=SOURCE_REPO, commit=commit, decimals=DECIMALS, tolerance=TOLERANCE,
                         short=_n(meta["dropped"]["one_point_left"], "span", "spans"),
                         dup=_n(meta["dropped"]["duplicate"], "span", "spans"),
                         networks=f"{meta['networks']:,}", countries=f"{meta['countries']:,}",
                         spans=f"{meta['spans']:,}", operational=f"{sum(n['operational'] for n in networks):,}",
                         no_status=f"{sum(n['no_status'] for n in networks):,}", drawn=f"{meta['drawn']:,}",
                         points_in=f"{meta['points_in']:,}", points_out=f"{meta['points_out']:,}", rows=rows)


def main(argv: list[str]) -> int:
    if len(argv) != 3 or not re.fullmatch(r"[0-9a-f]{7,40}", argv[2]):
        print(__doc__.split("\n\n")[1])
        return 2
    root, commit = argv[1], argv[2][:7]
    try:
        gz, meta, networks = build(root, commit)
    except BuildError as err:
        print("refused:", err)
        return 1
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "ofds_spans.json.gz"), "wb") as fh:
        fh.write(gz)
    with io.open(os.path.join(OUT, "CREDIT.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(credit_md(meta, networks, commit))
    print(json.dumps(meta), len(gz), "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
