"""Release-time builder: the Open Fibre Data Standard's public data -> the files Live Track Internet ships.

    python tools/build_ofds.py <a clone of Open-Telecoms-Data/OFDS-public-data> <its commit>

Reads every `*_ofds-spans_*.geojson` and `*_ofds-nodes_*.geojson` (one each per network, in `<Country>/<Operator>/`)
and writes, into custom_components/live_track_internet/ofds/:

* `ofds_spans.json.gz`: the spans as D12 shapes (06_MAP_CONTRACT_OVERLAYS.md D12), ONE KEY PER SPAN (`o` + a base-36
  number), each a LineString, with `info` (the click text: the span's name, network, operator, owner, status and
  country) and `events` (each key's style: `ofds_op`, OFDS `status` "operational"; `ofds_unk`, no status). Merged at
  runtime into the Terrestrial links file beside ITU's links (ofds.py); never served on its own.
* `ofds_pops.json.gz`: the points of presence as a D19 point file (styles `pop` and `pop_unk`), each with its name,
  network, operator, owner and status as columns. Served signed in under /api/ (views.py).
* `CREDIT.md`: the credit, the permission, the source commit, every network and what this builder changed.

Re-published with the permission of Steve Song (Internet Society), 2026-11-27, who asked for one thing: credit
https://ofds.info as the source. The repository has no licence file; the permission is the email, filed in the SAW
corpus. This data is NOT covered by the repository's MIT licence.

What it changes: coordinates rounded to 3 decimals (about 110 m, as ITU's links); repeated points dropped; each line
simplified (Douglas-Peucker) to within one rounding step, 0.001 degree latitude-scaled, which cannot move a line by
more than the rounding already does; a line left with one point dropped; the same line twice within a style kept
once (the first one's text); the same point of presence twice in one network kept once. Kept from the properties:
names of spans, points, networks and organisations, and the status. Nothing else (no ids, no styling fields). OFDS
carries no personal data in these files (checked 2026-12-01: no contributor, contact or email field).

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
EV_OPERATIONAL = "ofds_op"      # short: every span key names one in the sensor's `zones` (about 3,000 of them)
EV_UNKNOWN = "ofds_unk"
POP_OPERATIONAL = "pop"
POP_UNKNOWN = "pop_unk"
SPANS = re.compile(r"_ofds-spans(_[^/\\]*)?\.geojson$", re.I)
NODES = re.compile(r"_ofds-nodes(_[^/\\]*)?\.geojson$", re.I)
MAX_SPANS = 100_000       # measured 3,136 on 2026-11-27: anything past this is not the repository we know
MAX_NODES = 100_000       # measured 2,927 on 2026-12-01
TITLE_MAX, TEXT_MAX = 200, 4000                      # D12's info limits
COUNTRY_NAMES = {"Cote dIvoire": "Côte d'Ivoire", "Congo Republic": "Republic of the Congo"}   # folder names
SOURCE_LINE = "Approximate, from the operator's public map. Source: OFDS public data, ofds.info"
POP_COLUMNS = [{"key": "name", "label": "Name"}, {"key": "network", "label": "Network"},
               {"key": "operator", "label": "Operator"}, {"key": "owner", "label": "Owner"},
               {"key": "status", "label": "Status"}, {"key": "country", "label": "Country"},
               {"key": "source", "label": "Source"}]
POP_SOURCE = "OFDS public data, ofds.info (approximate)"


class BuildError(Exception):
    """The input is not what this builder was written for. Nothing has been written."""


def _status(props: dict, known: str, unknown: str) -> str:
    st = props.get("status") if isinstance(props, dict) else None
    if st is None or st == "":
        return unknown
    if str(st).lower() == "operational":
        return known
    raise BuildError(f"a status this builder does not know: {st!r}")


def style_key(props: dict) -> str:
    return _status(props, EV_OPERATIONAL, EV_UNKNOWN)


def pop_style(props: dict) -> str:
    return _status(props, POP_OPERATIONAL, POP_UNKNOWN)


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


def b36(n: int) -> str:
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    s = ""
    while True:
        n, r = divmod(n, 36)
        s = digits[r] + s
        if n == 0:
            return s


# ------------------------------------------------------------------ the words a click shows


def _text(v: object) -> str:
    return " ".join(str(v).split()) if isinstance(v, (str, int, float)) and not isinstance(v, bool) else ""


def _org(v: object) -> str:
    return _text(v.get("name")) if isinstance(v, dict) else ""


def _orgs(v: object) -> list[str]:
    out: list[str] = []
    for o in v if isinstance(v, list) else []:
        n = _org(o)
        if n and n not in out:
            out.append(n)
    return out


def who(props: dict, folder_operator: str) -> dict[str, str]:
    """Network, operator, owner and infrastructure provider as OFDS gives them. The owner and the infrastructure
    provider only when they differ from the operator."""
    providers = _orgs(props.get("networkProviders"))
    owner = _org(props.get("transmissionMediumOwner"))
    infra = _org(props.get("physicalInfrastructureProvider"))
    operator = ", ".join(providers) or owner or folder_operator
    network = _org(props.get("network")) or folder_operator
    return {"network": network, "operator": operator,
            "owner": owner if owner and owner != operator else "",
            "infra": infra if infra and infra not in (operator, owner) else ""}


def span_info(props: dict, country: str, folder_operator: str) -> dict[str, str]:
    name = _text(props.get("name"))
    a, b = _org(props.get("start")), _org(props.get("end"))
    if not name:
        name = f"{a} - {b}" if a and b else "Fibre route"
    w = who(props, folder_operator)
    lines = []
    # The ends, unless the title already names both (most do: "Mandera - Rhamu"; some do not: "Phase2").
    if a and b and a != b and not (a.lower() in name.lower() and b.lower() in name.lower()):
        lines.append(f"Between {a} and {b}")
    lines += [f"Network: {w['network']}", f"Operator: {w['operator']}"]
    if w["owner"]:
        lines.append(f"Cable owner: {w['owner']}")
    if w["infra"]:
        lines.append(f"Infrastructure: {w['infra']}")
    lines.append("Status: " + ("operational" if style_key(props) == EV_OPERATIONAL else "not given"))
    lines.append(f"Country: {country}")
    lines.append(SOURCE_LINE)
    return {"title": name[:TITLE_MAX], "text": "\n".join(lines)[:TEXT_MAX]}


# ------------------------------------------------------------------ the files


def _files(root: str, pattern: re.Pattern) -> list[str]:
    found = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for f in sorted(files):
            if pattern.search(f):
                found.append(os.path.join(dirpath, f))
    return sorted(found, key=lambda p: os.path.relpath(p, root).replace("\\", "/").lower())


def spans_files(root: str) -> list[str]:
    return _files(root, SPANS)


def nodes_files(root: str) -> list[str]:
    return _files(root, NODES)


def _features(fp: str, root: str) -> tuple[str, str, str, list]:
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
    return rel, COUNTRY_NAMES.get(country, country), parts[1].replace("_", " "), feats


def _gz(doc: dict) -> bytes:
    body = json.dumps(doc, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return gzip.compress(body, 9, mtime=0)


def build(root: str, commit: str) -> tuple[bytes, bytes, dict, list[dict]]:
    """(spans file, points file, meta, networks)."""
    files = spans_files(root)
    if not files:
        raise BuildError("no *_ofds-spans_*.geojson under " + root)
    shapes: dict[str, dict] = {}
    events: dict[str, str] = {}
    info: dict[str, dict] = {}
    seen: dict[str, set] = {EV_OPERATIONAL: set(), EV_UNKNOWN: set()}
    networks: dict[tuple[str, str], dict] = {}
    spans = points_in = points_out = dropped_short = dropped_dup = 0
    for fp in files:
        rel, country, operator, feats = _features(fp, root)
        net = networks.setdefault((country, operator), {
            "country": country, "operator": operator, "file": rel, "spans": 0, "drawn": 0, "operational": 0,
            "no_status": 0, "pops": 0, "names": set()})
        for ft in feats:
            geom = ft.get("geometry") if isinstance(ft, dict) else None
            if not isinstance(geom, dict) or geom.get("type") != "LineString":
                raise BuildError(f"{rel}: a span that is not a LineString")
            props = ft.get("properties") or {}
            ev = style_key(props)
            w = who(props, operator)
            net["names"].add(w["network"])
            spans += 1
            net["spans"] += 1
            net["operational" if ev == EV_OPERATIONAL else "no_status"] += 1
            points_in += len(geom.get("coordinates") or [])
            ln = line(geom.get("coordinates"))
            if ln is None:
                dropped_short += 1
                continue
            sig = tuple(sorted(tuple(p) for p in ln))
            if sig in seen[ev]:
                dropped_dup += 1
                continue
            seen[ev].add(sig)
            key = "o" + b36(len(shapes))
            shapes[key] = {"type": "LineString", "coordinates": ln}
            events[key] = ev
            info[key] = span_info(props, country, operator)
            points_out += len(ln)
            net["drawn"] += 1
    if spans > MAX_SPANS:
        raise BuildError(f"{spans} spans: more than this builder was written for")

    pts: list[list] = []
    pop_seen: set = set()
    nodes = dropped_pop_dup = 0
    for fp in nodes_files(root):
        rel, country, operator, feats = _features(fp, root)
        net = networks.get((country, operator))
        for ft in feats:
            geom = ft.get("geometry") if isinstance(ft, dict) else None
            if not isinstance(geom, dict) or geom.get("type") != "Point":
                raise BuildError(f"{rel}: a node that is not a Point")
            props = ft.get("properties") or {}
            nodes += 1
            lon, lat = _point(geom.get("coordinates"))
            w = who(props, operator)
            name = _text(props.get("name")) or "Point of presence"
            sig = (lon, lat, name, w["network"])
            if sig in pop_seen:
                dropped_pop_dup += 1
                continue
            pop_seen.add(sig)
            style = pop_style(props)
            pts.append([lon, lat, style, name, w["network"], w["operator"], w["owner"] or None,
                        "operational" if style == POP_OPERATIONAL else None, country, POP_SOURCE])
            if net is not None:
                net["pops"] += 1
    if nodes > MAX_NODES:
        raise BuildError(f"{nodes} nodes: more than this builder was written for")

    nets = []
    for n in networks.values():
        n["network"] = "; ".join(sorted(n.pop("names"))) or n["operator"]
        nets.append(n)
    drawn = len(shapes)
    meta = {"source": f"{SOURCE_REPO} @ {commit}", "credit": "ofds.info", "networks": len(nets),
            "countries": len({n['country'] for n in nets}), "spans": spans, "drawn": drawn,
            "points_in": points_in, "points_out": points_out,
            "dropped": {"one_point_left": dropped_short, "duplicate": dropped_dup},
            "pops_in": nodes, "pops": len(pts), "pops_dropped_duplicate": dropped_pop_dup,
            "decimals": DECIMALS, "tolerance_deg": TOLERANCE}
    spans_gz = _gz({"meta": meta, "shapes": shapes, "events": events, "info": info})
    pops_gz = _gz({"meta": {"source": meta["source"], "credit": "ofds.info", "points": len(pts)},
                   "columns": POP_COLUMNS, "points": pts})
    return spans_gz, pops_gz, meta, nets


CREDIT = """# Terrestrial fibre routes and points of presence from the Open Fibre Data Standard's public data: credit and permission

`ofds_spans.json.gz` and `ofds_pops.json.gz` in this folder are built from the network data published by the Open
Telecoms Data project in the Open Fibre Data Standard (OFDS) format:

> Source: https://ofds.info (Open Fibre Data Standard). Repository https://github.com/{repo}, commit `{commit}`,
> every `*_ofds-spans_*.geojson` and `*_ofds-nodes_*.geojson`.

**Permission:** re-published with the explicit permission of Steve Song (Internet Society), given by email on
27 November 2026, who asked that https://ofds.info be credited as the source. The source repository carries no
licence file. These files are **not** covered by Live Track Internet's MIT licence; anyone who wants to re-use the
data should take it from the source and read its terms there.

**What the data is:** each network was digitised by the OFDS project from a map the operator, a regulator or a
report made public. The project says the routes are approximations, not authoritative network records: points of
presence may be approximate and the routes between them are often notional, in several networks guessed from
driving directions. Each operator's README in the source repository names the map it was drawn from.

**What Live Track Internet changed:** kept the lines and points, and from their properties only the names (of the
span or point, its network and the organisations OFDS names as operator, cable owner and infrastructure provider)
and whether it is operational; no ids or styling fields. Rounded the coordinates to {decimals} decimals (about
110 m); dropped repeated points; simplified each line to within one rounding step ({tolerance} degree,
latitude-scaled); left out {short} with one point left, {dup} repeated and {pop_dup} repeated in the same network.
Nothing was added to or corrected in the data.

**On the map:** the routes in the Terrestrial links layer, beside ITU's links, off until the box is ticked;
operational spans plum, spans with no status grey; a click on a route shows its name, network, operator and status.
The points of presence are their own layer, Points of presence, also off until ticked; a click shows the same.
Each credit line names ofds.info.

Built by `tools/build_ofds.py`: {networks} networks in {countries} countries, {spans} spans ({operational}
operational, {no_status} with no status), {drawn} drawn; {points_in} coordinate pairs in, {points_out} kept;
{pops_in} points of presence in, {pops} kept.

| Country | Operator | Network | Spans | Drawn | Points of presence |
|---|---|---|---|---|---|
{rows}
"""


def _n(count: int, one: str, many: str) -> str:
    return f"{count:,} {one if count == 1 else many}"


def credit_md(meta: dict, networks: list[dict], commit: str) -> str:
    rows = "\n".join(f"| {n['country']} | {n['operator']} | {n['network']} | {n['spans']:,} | {n['drawn']:,} | "
                     f"{n['pops']:,} |" for n in networks)
    return CREDIT.format(repo=SOURCE_REPO, commit=commit, decimals=DECIMALS, tolerance=TOLERANCE,
                         short=_n(meta["dropped"]["one_point_left"], "span", "spans"),
                         dup=_n(meta["dropped"]["duplicate"], "span", "spans"),
                         pop_dup=_n(meta["pops_dropped_duplicate"], "point of presence", "points of presence"),
                         networks=f"{meta['networks']:,}", countries=f"{meta['countries']:,}",
                         spans=f"{meta['spans']:,}", operational=f"{sum(n['operational'] for n in networks):,}",
                         no_status=f"{sum(n['no_status'] for n in networks):,}", drawn=f"{meta['drawn']:,}",
                         points_in=f"{meta['points_in']:,}", points_out=f"{meta['points_out']:,}",
                         pops_in=f"{meta['pops_in']:,}", pops=f"{meta['pops']:,}", rows=rows)


def main(argv: list[str]) -> int:
    if len(argv) != 3 or not re.fullmatch(r"[0-9a-f]{7,40}", argv[2]):
        print(__doc__.split("\n\n")[1])
        return 2
    root, commit = argv[1], argv[2][:7]
    try:
        spans_gz, pops_gz, meta, networks = build(root, commit)
    except BuildError as err:
        print("refused:", err)
        return 1
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "ofds_spans.json.gz"), "wb") as fh:
        fh.write(spans_gz)
    with open(os.path.join(OUT, "ofds_pops.json.gz"), "wb") as fh:
        fh.write(pops_gz)
    with io.open(os.path.join(OUT, "CREDIT.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(credit_md(meta, networks, commit))
    print(json.dumps(meta), len(spans_gz), len(pops_gz), "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
