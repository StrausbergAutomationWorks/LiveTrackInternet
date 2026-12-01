"""OFDS fibre routes beside ITU's links, and the OFDS points of presence (ofds.py, tools/build_ofds.py): the builder's
rules on MADE-UP spans and nodes in the shape the OFDS public data had on 2026-11-27 and 2026-12-01, the click text,
the merge into one D12 file, the D19 point file, the credit, and the shipped files themselves."""

import gzip
import importlib.util
import json
import pathlib
import tempfile
import unittest

from _load import COMP, ROOT, load

itu = load("itu")
ofds = load("ofds")

_spec = importlib.util.spec_from_file_location("build_ofds", ROOT / "tools" / "build_ofds.py")
build_ofds = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_ofds)

ITU_ALONE = ("Terrestrial links: ITU Broadband Maps (BBmaps), bbmaps.itu.int, © ITU, schematic links from node to "
             "node, placed on the map by Live Track Internet")
UUID = "9834f257-23a6-4bc2-a27e-569b518a6499"


def span(coords, status="operational", name="Net", title="Mandera - Rhamu", owner="Owner", provider="Provider",
         start="Mandera", end="Rhamu"):
    props = {"id": UUID, "name": title, "network": {"id": UUID, "name": name}, "featureType": "span",
             "stroke": "#ff0000", "start": {"name": start, "id": UUID}, "end": {"name": end, "id": UUID}}
    if owner:
        props["transmissionMediumOwner"] = {"id": UUID, "name": owner}
    if provider:
        props["networkProviders"] = [{"id": UUID, "name": provider}]
    if status is not None:
        props["status"] = status
    return {"type": "Feature", "geometry": {"type": "LineString", "coordinates": coords}, "properties": props}


def node(lon, lat, name="Marsabit", status="operational", net="Net", provider="Provider", owner="Provider"):
    props = {"id": UUID, "name": name, "network": {"id": UUID, "name": net}, "featureType": "node", "fill": "#00f",
             "networkProviders": [{"id": UUID, "name": provider}], "transmissionMediumOwner": {"name": owner}}
    if status is not None:
        props["status"] = status
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]}, "properties": props}


def write_repo(root, files):
    for rel, feats in files.items():
        p = pathlib.Path(root, rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"type": "FeatureCollection", "features": feats}), encoding="utf-8")


def itu_links(n=2):
    b = itu.LinksBuilder()
    feats = [{"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[i, 1], [i + 0.5, 1.5]]},
              "properties": {"uid": i, "type_inf": "Fibre Operational", "status": "Operational"}} for i in range(n)]
    b.add_page({"features": feats, "numberMatched": n})
    assert b.verdict() is None
    return b.build("2026-11-27T00:00:00+00:00")


def docs(spans_gz, pops_gz):
    return json.loads(gzip.decompress(spans_gz)), json.loads(gzip.decompress(pops_gz))


class TestBuilder(unittest.TestCase):
    def test_status(self):
        self.assertEqual(build_ofds.style_key({"status": "operational"}), "ofds_op")
        self.assertEqual(build_ofds.style_key({"status": "Operational"}), "ofds_op")
        self.assertEqual(build_ofds.style_key({}), "ofds_unk")
        self.assertEqual(build_ofds.style_key({"status": None}), "ofds_unk")
        self.assertEqual(build_ofds.pop_style({"status": "operational"}), "pop")
        self.assertEqual(build_ofds.pop_style({}), "pop_unk")
        for f in (build_ofds.style_key, build_ofds.pop_style):
            with self.assertRaises(build_ofds.BuildError):
                f({"status": "planned"})      # not in the data on 2026-12-01: refuse, do not guess

    def test_line_rounds_dedupes_and_simplifies(self):
        self.assertEqual(build_ofds.line([[10.00012, 50.0], [10.00049, 50.0], [10.5, 50.0003], [11.0, 50.0]]),
                         [[10.0, 50.0], [11.0, 50.0]])
        self.assertEqual(build_ofds.line([[10.0, 50.0], [10.5, 50.2], [11.0, 50.0]]),
                         [[10.0, 50.0], [10.5, 50.2], [11.0, 50.0]])
        self.assertEqual(build_ofds.line([[10.0, 50.0], [10.5, 50.003], [11.0, 50.0]]),
                         [[10.0, 50.0], [10.5, 50.003], [11.0, 50.0]])
        self.assertIsNone(build_ofds.line([[10.00001, 50.00001], [10.00002, 50.00002]]))
        with self.assertRaises(build_ofds.BuildError):
            build_ofds.line([[200, 0], [1, 1]])

    def test_simplify_bound(self):
        """No point dropped lies further than the tolerance from the line kept (latitude-scaled)."""
        pts = [[i * 0.01, 0.0004 * ((-1) ** i)] for i in range(200)]
        kept = build_ofds.simplify(pts)
        self.assertLess(len(kept), len(pts))
        for p in pts:
            d = min(build_ofds._dist(p, a, b) for a, b in zip(kept, kept[1:]))
            self.assertLessEqual(d, build_ofds.TOLERANCE + 1e-12)

    def test_b36(self):
        self.assertEqual([build_ofds.b36(n) for n in (0, 9, 10, 35, 36, 3076)], ["0", "9", "a", "z", "10", "2dg"])

    def test_span_info(self):
        i = build_ofds.span_info(span([[0, 0], [1, 1]])["properties"], "Kenya", "BCS Kenya")
        self.assertEqual(i["title"], "Mandera - Rhamu")
        self.assertEqual(i["text"].split("\n"), [
            "Network: Net", "Operator: Provider", "Cable owner: Owner", "Status: operational", "Country: Kenya",
            "Approximate, from the operator's public map. Source: OFDS public data, ofds.info"])
        # The ends when the title does not name them; the owner left out when it is the operator.
        i = build_ofds.span_info(span([[0, 0], [1, 1]], status=None, title="Phase2", owner="Provider")["properties"],
                                 "Angola", "Angola Telecom")
        self.assertEqual(i["title"], "Phase2")
        self.assertEqual(i["text"].split("\n")[:4],
                         ["Between Mandera and Rhamu", "Network: Net", "Operator: Provider", "Status: not given"])
        # No providers: the owner is the operator; no network: the folder's name; no name: the ends.
        p = span([[0, 0], [1, 1]], provider=None, title="")["properties"]
        del p["network"]
        i = build_ofds.span_info(p, "Kenya", "BCS Kenya")
        self.assertEqual(i["title"], "Mandera - Rhamu")
        self.assertEqual(i["text"].split("\n")[:2], ["Network: BCS Kenya", "Operator: Owner"])
        long = build_ofds.span_info(span([[0, 0], [1, 1]], title="x" * 300)["properties"], "K", "K")
        self.assertEqual(len(long["title"]), 200)

    def test_build(self):
        with tempfile.TemporaryDirectory() as d:
            write_repo(d, {
                "Kenya/BCS_Kenya/BCS_ofds-spans_02nov2026.geojson": [
                    span([[36.8, -1.3], [37.0, -1.0]]), span([[37.0, -1.0], [36.8, -1.3]], title="again")],
                "Kenya/BCS_Kenya/BCS_ofds-nodes_02nov2026.geojson": [
                    node(36.80004, -1.3), node(36.8, -1.3), node(37.0, -1.0, name="Isiolo", status=None,
                                                                  owner="Other")],
                "Botswana/Bofinet/B_ofds-spans_11nov2025.geojson": [span([[25.9, -24.6], [26.5, -24.0]], status=None)],
                "Botswana/Bofinet/B_ofds-nodes_11nov2025.geojson": [],
            })
            s1, p1, meta, nets = build_ofds.build(d, "abcdef1")
            s2, p2, _, _ = build_ofds.build(d, "abcdef1")
        self.assertEqual((s1, p1), (s2, p2))                     # deterministic
        sd, pd = docs(s1, p1)
        self.assertEqual(set(sd), {"meta", "shapes", "events", "info"})
        self.assertEqual(list(sd["shapes"]), ["o0", "o1"])        # one key per span; the repeat dropped
        self.assertEqual(sd["events"], {"o0": "ofds_unk", "o1": "ofds_op"})   # Botswana sorts first
        self.assertEqual(sd["shapes"]["o1"], {"type": "LineString", "coordinates": [[36.8, -1.3], [37.0, -1.0]]})
        self.assertEqual(sd["info"]["o1"]["title"], "Mandera - Rhamu")
        self.assertIn("Country: Kenya", sd["info"]["o1"]["text"])
        self.assertEqual(meta["dropped"], {"one_point_left": 0, "duplicate": 1})
        self.assertEqual((meta["networks"], meta["countries"], meta["spans"], meta["drawn"]), (2, 2, 3, 2))
        self.assertEqual((meta["pops_in"], meta["pops"], meta["pops_dropped_duplicate"]), (3, 2, 1))
        self.assertEqual([c["key"] for c in pd["columns"]],
                         ["name", "network", "operator", "owner", "status", "country", "source"])
        self.assertEqual(pd["points"], [
            [36.8, -1.3, "pop", "Marsabit", "Net", "Provider", None, "operational", "Kenya",
             "OFDS public data, ofds.info (approximate)"],
            [37.0, -1.0, "pop_unk", "Isiolo", "Net", "Provider", "Other", None, "Kenya",
             "OFDS public data, ofds.info (approximate)"]])
        for p in pd["points"]:
            self.assertEqual(len(p), 3 + len(pd["columns"]))
        self.assertEqual([(n["country"], n["pops"]) for n in nets], [("Botswana", 0), ("Kenya", 2)])
        # Kept: names and status. Not kept: ids, feature types, styling fields.
        text = (gzip.decompress(s1) + gzip.decompress(p1)).decode()
        for word in (UUID, "featureType", "stroke", "fill", "#ff0000"):
            self.assertNotIn(word, text)

    def test_refuses_what_it_does_not_know(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(build_ofds.BuildError):
                build_ofds.build(d, "abcdef1")                                  # nothing there
            write_repo(d, {"X/Y/a_ofds-spans_1.geojson": [
                {"type": "Feature", "geometry": {"type": "Point", "coordinates": [1, 1]}, "properties": {}}]})
            with self.assertRaises(build_ofds.BuildError):
                build_ofds.build(d, "abcdef1")
        with tempfile.TemporaryDirectory() as d:
            write_repo(d, {"X/Y/a_ofds-spans_1.geojson": [span([[0, 0], [1, 1]])],
                           "X/Y/a_ofds-nodes_1.geojson": [span([[0, 0], [1, 1]])]})     # a node that is a line
            with self.assertRaises(build_ofds.BuildError):
                build_ofds.build(d, "abcdef1")
        with tempfile.TemporaryDirectory() as d:
            write_repo(d, {"X/Y/a_ofds-spans_1.geojson": [span([[0, 0], [1, 1]])],
                           "X/Y/a_ofds-nodes_1.geojson": [node(1, 1, status="planned")]})
            with self.assertRaises(build_ofds.BuildError):
                build_ofds.build(d, "abcdef1")


def ofds_files():
    with tempfile.TemporaryDirectory() as d:
        write_repo(d, {"Kenya/BCS/k_ofds-spans_1.geojson": [span([[36.8, -1.3], [37.0, -1.0]]),
                                                            span([[36.0, -1.0], [36.4, -0.5]], status=None)],
                       "Kenya/BCS/k_ofds-nodes_1.geojson": [node(36.8, -1.3)]})
        return build_ofds.build(d, "abcdef1")


class TestCombine(unittest.TestCase):
    def setUp(self):
        self.shapes = ofds.Shapes.from_gz(ofds_files()[0])

    def test_neither(self):
        self.assertIsNone(ofds.combine(None, None))

    def test_itu_alone_is_untouched(self):
        links = itu_links()
        self.assertIs(ofds.combine(links, None), links)

    def test_ofds_alone(self):
        links = ofds.combine(None, self.shapes)
        self.assertEqual(links.keys, ("o0", "o1"))
        self.assertEqual(links.zones, {"o0": "ofds_op", "o1": "ofds_unk"})
        self.assertEqual(links.links_drawn, 2)
        self.assertIsNone(links.number_matched)
        self.assertIsNone(links.fetched_at)
        attrs = itu.publisher_attrs(links, ofds.ALL_STYLES)
        self.assertNotIn("links_total", attrs)
        self.assertNotIn("last_success", attrs)
        self.assertEqual(attrs["zones"], {"o0": "ofds_op", "o1": "ofds_unk"})
        self.assertEqual(attrs["styles"], {"ofds_op": {"color": "#861360", "priority": 9},
                                           "ofds_unk": {"color": "#808080", "priority": 11}})
        self.assertEqual(ofds.attribution(ofds.has_itu(links), ofds.has_ofds(links)),
                         "Terrestrial links: OFDS public data, ofds.info, approximate routes from operators' public "
                         "maps, placed on the map by Live Track Internet")

    def test_both(self):
        il = itu_links(3)
        links = ofds.combine(il, self.shapes)
        self.assertEqual(links.keys, ("fibre_operational", "o0", "o1"))
        self.assertEqual(links.zones, {"fibre_operational": "fibre_operational", "o0": "ofds_op", "o1": "ofds_unk"})
        self.assertEqual(links.links_drawn, 3 + 2)
        self.assertEqual(links.number_matched, 3)
        self.assertEqual(links.fetched_at, "2026-11-27T00:00:00+00:00")
        self.assertNotEqual(links.digest, il.digest)
        doc = json.loads(gzip.decompress(links.gz))
        itu_doc = json.loads(gzip.decompress(il.gz))
        self.assertEqual(doc["shapes"]["fibre_operational"], itu_doc["shapes"]["fibre_operational"])
        self.assertEqual(doc["meta"]["ofds"]["source"], "Open-Telecoms-Data/OFDS-public-data @ abcdef1")
        # D12 as amended 2026-11-24: the file's `info` beside `shapes`; OFDS keys clickable, ITU's not.
        self.assertEqual(set(doc), {"meta", "shapes", "info"})
        self.assertEqual(sorted(doc["info"]), ["o0", "o1"])
        self.assertEqual(doc["info"]["o0"]["title"], "Mandera - Rhamu")
        self.assertNotIn("fibre_operational", doc["info"])
        attrs = itu.publisher_attrs(links, ofds.ALL_STYLES)
        self.assertEqual(attrs["zones"], links.zones)
        self.assertEqual(set(attrs["styles"]), {"fibre_operational", "ofds_op", "ofds_unk"})
        self.assertEqual(attrs["links_total"], 3)
        self.assertEqual(attrs["layer_default"], "off")
        self.assertEqual(attrs["shape_order"], -12)
        self.assertNotIn("info", attrs)                  # the text travels in the file, not in the attributes
        credit = ofds.attribution(ofds.has_itu(links), ofds.has_ofds(links))
        self.assertTrue(credit.startswith("Terrestrial links: ITU Broadband Maps (BBmaps), bbmaps.itu.int, © ITU"))
        self.assertIn("ofds.info", credit)
        self.assertNotRegex(credit, r"\.\s|\.$")       # D4d: no full stop, so the box shows all of it
        self.assertEqual(ofds.combine(il, self.shapes).digest, links.digest)
        # The merged file is never taken for ITU's cache: read with ITU's table it has only ITU's keys.
        self.assertEqual(itu.Links.from_gz(links.gz).keys, ("fibre_operational",))

    def test_itu_credit_unchanged(self):
        self.assertEqual(itu.ATTRIBUTION, ITU_ALONE)
        self.assertEqual(ofds.attribution(True, False), ITU_ALONE)
        self.assertEqual(ofds.attribution(False, False), ITU_ALONE)

    def test_bad_files(self):
        for bad in (b"", b"not gzip", gzip.compress(b"[]"), gzip.compress(b'{"shapes": {"other": {}}}')):
            with self.assertRaises(ValueError):
                ofds.Shapes.from_gz(bad)

    def test_keys_it_does_not_take(self):
        line = {"type": "LineString", "coordinates": [[1, 1], [2, 2]]}
        s = ofds.Shapes.from_gz(gzip.compress(json.dumps({
            "shapes": {"fibre_operational": line, "o0": line, "o1": line, "o2": {"type": "Point"}},
            "events": {"fibre_operational": "ofds_op", "o0": "ofds_unk", "o1": "fibre_operational", "o2": "ofds_op"},
            "info": {"o0": {"title": "t" * 300, "text": ""}}}).encode()))
        self.assertEqual(list(s.shapes), ["o0"])     # an ITU key, an ITU event and a point are not taken
        self.assertEqual(s.info, {"o0": {"title": "t" * 200}})

    def test_keys_never_clash(self):
        self.assertFalse(set(ofds.STYLES) & set(itu.STYLES))
        self.assertFalse(any(k.startswith("o") for k in itu.STYLES))


class TestPops(unittest.TestCase):
    def test_pops(self):
        pops = ofds.Pops(ofds_files()[1])
        self.assertEqual(pops.count, 1)
        self.assertRegex(pops.digest, r"^[0-9a-f]{12}$")
        a = pops.attrs("/api/live_track_internet/points")
        self.assertEqual(a["points_url"], f"/api/live_track_internet/points/ofds_pops/{pops.digest}")
        self.assertRegex(a["points_url"], r"^/api/[A-Za-z0-9_/-]{1,196}$")          # D19's path rule
        self.assertEqual(set(a["point_styles"]), {"pop", "pop_unk"})
        self.assertEqual(a["point_order"], -1)
        self.assertEqual(a["layer_default"], "off")
        for s in a["point_styles"].values():
            self.assertRegex(s["color"], r"^#[0-9A-F]{6}$")
            self.assertTrue(2 <= s["radius"] <= 10)
        self.assertNotRegex(ofds.POPS_ATTRIBUTION, r"\.\s|\.$")

    def test_bad(self):
        for bad in (b"", gzip.compress(b"{}"), gzip.compress(b'{"columns": [], "points": []}')):
            with self.assertRaises(ValueError):
                ofds.Pops(bad)


class TestShipped(unittest.TestCase):
    DIR = COMP / "ofds"

    def test_spans_and_credit(self):
        gz = (self.DIR / "ofds_spans.json.gz").read_bytes()
        shapes = ofds.Shapes.from_gz(gz)
        doc = json.loads(gzip.decompress(gz))
        self.assertEqual(len(shapes.shapes), len(doc["shapes"]))        # every key taken
        self.assertEqual(set(shapes.events.values()), {"ofds_op", "ofds_unk"})
        self.assertEqual(set(shapes.info), set(shapes.shapes))          # every span clickable
        self.assertEqual(shapes.drawn, shapes.meta["drawn"])
        self.assertRegex(shapes.meta["source"], r"^Open-Telecoms-Data/OFDS-public-data @ [0-9a-f]{7}$")
        commit = shapes.meta["source"][-7:]
        credit = (self.DIR / "CREDIT.md").read_text(encoding="utf-8")
        self.assertIn(f"commit `{commit}`", credit)
        self.assertIn("https://ofds.info", credit)
        self.assertIn("Steve Song", credit)
        self.assertIn("not** covered by Live Track Internet's MIT licence", credit)
        self.assertEqual(gzip.decompress(gz)[:1], b"{")
        for k, v in shapes.shapes.items():
            self.assertRegex(k, r"^o[0-9a-z]+$")
            self.assertGreaterEqual(len(v["coordinates"]), 2)
            for lon, lat in v["coordinates"]:
                self.assertEqual(round(lon, 3), lon)
                self.assertTrue(-180 <= lon <= 180 and -90 <= lat <= 90)
        for i in shapes.info.values():
            self.assertTrue(i["title"] and len(i["title"]) <= 200 and len(i["text"]) <= 4000)
            self.assertIn("ofds.info", i["text"])
        # The cost of one key per span: the zones the sensor sends (measured 2026-12-01, about 51 KB).
        zones = json.dumps(shapes.events, separators=(",", ":"))
        self.assertLess(len(zones), 80_000)

    def test_pops_shipped(self):
        gz = (self.DIR / "ofds_pops.json.gz").read_bytes()
        pops = ofds.Pops(gz)
        doc = json.loads(gzip.decompress(gz))
        spans_meta = ofds.Shapes.from_gz((self.DIR / "ofds_spans.json.gz").read_bytes()).meta
        self.assertEqual(pops.count, spans_meta["pops"])
        self.assertEqual(doc["meta"]["source"], spans_meta["source"])
        for p in doc["points"]:
            self.assertEqual(len(p), 3 + len(doc["columns"]))
            self.assertIn(p[2], ofds.POINT_STYLES)
            self.assertEqual(round(p[0], 3), p[0])
            self.assertTrue(-180 <= p[0] <= 180 and -90 <= p[1] <= 90)
            self.assertTrue(p[3])

    def test_gitattributes_keeps_the_bytes(self):
        self.assertIn("custom_components/*/ofds/*.gz -text -diff", (ROOT / ".gitattributes").read_text())


if __name__ == "__main__":
    unittest.main()
