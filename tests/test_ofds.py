"""OFDS fibre routes beside ITU's links (ofds.py, tools/build_ofds.py): the builder's rules on MADE-UP spans in the
shape the OFDS public data had on 2026-11-27, the merge into one D12 file, the credit, and the shipped file itself."""

import gzip
import importlib.util
import json
import os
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


def span(coords, status="operational", name="Net"):
    props = {"id": "x", "name": "s", "network": {"id": "n", "name": name}, "featureType": "span",
             "transmissionMediumOwner": {"name": "Owner"}, "networkProviders": [{"name": "Provider"}]}
    if status is not None:
        props["status"] = status
    return {"type": "Feature", "geometry": {"type": "LineString", "coordinates": coords}, "properties": props}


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


class TestBuilder(unittest.TestCase):
    def test_status(self):
        self.assertEqual(build_ofds.style_key({"status": "operational"}), "ofds_fibre_operational")
        self.assertEqual(build_ofds.style_key({"status": "Operational"}), "ofds_fibre_operational")
        self.assertEqual(build_ofds.style_key({}), "ofds_fibre_unknown")
        self.assertEqual(build_ofds.style_key({"status": None}), "ofds_fibre_unknown")
        with self.assertRaises(build_ofds.BuildError):
            build_ofds.style_key({"status": "planned"})      # not in the data on 2026-11-27: refuse, do not guess

    def test_line_rounds_dedupes_and_simplifies(self):
        # Rounded to 3 decimals, the repeated point goes, and the middle point within 0.001 of the chord goes too.
        self.assertEqual(build_ofds.line([[10.00012, 50.0], [10.00049, 50.0], [10.5, 50.0003], [11.0, 50.0]]),
                         [[10.0, 50.0], [11.0, 50.0]])
        # A bend larger than the tolerance stays, however small: 0.003 degree is three rounding steps.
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

    def test_build_deterministic_and_no_properties(self):
        with tempfile.TemporaryDirectory() as d:
            write_repo(d, {
                "Kenya/BCS_Kenya/BCS_ofds-spans_02nov2026.geojson": [
                    span([[36.8, -1.3], [37.0, -1.0]]), span([[37.0, -1.0], [36.8, -1.3]])],   # the same line twice
                "Botswana/Bofinet/B_ofds-spans_11nov2025.geojson": [span([[25.9, -24.6], [26.5, -24.0]], status=None)],
                "Botswana/Bofinet/B_ofds-nodes_11nov2025.geojson": [],                          # nodes: not read
            })
            gz1, meta, nets = build_ofds.build(d, "abcdef1")
            gz2, _, _ = build_ofds.build(d, "abcdef1")
        self.assertEqual(gz1, gz2)
        doc = json.loads(gzip.decompress(gz1))
        self.assertEqual(sorted(doc["shapes"]), ["ofds_fibre_operational", "ofds_fibre_unknown"])
        self.assertEqual(len(doc["shapes"]["ofds_fibre_operational"]["coordinates"]), 1)
        self.assertEqual(meta["dropped"], {"one_point_left": 0, "duplicate": 1})
        self.assertEqual((meta["networks"], meta["countries"], meta["spans"], meta["drawn"]), (2, 2, 3, 2))
        text = gzip.decompress(gz1).decode()
        for word in ("Owner", "Provider", "BCS", "Net"):
            self.assertNotIn(word, text)
        self.assertEqual([n["country"] for n in nets], ["Botswana", "Kenya"])

    def test_refuses_what_it_does_not_know(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(build_ofds.BuildError):
                build_ofds.build(d, "abcdef1")                                  # nothing there
            write_repo(d, {"X/Y/a_ofds-spans_1.geojson": [
                {"type": "Feature", "geometry": {"type": "Point", "coordinates": [1, 1]}, "properties": {}}]})
            with self.assertRaises(build_ofds.BuildError):
                build_ofds.build(d, "abcdef1")


class TestCombine(unittest.TestCase):
    def setUp(self):
        gz, _, _ = self._ofds_gz()
        self.shapes = ofds.Shapes.from_gz(gz)

    @staticmethod
    def _ofds_gz():
        with tempfile.TemporaryDirectory() as d:
            write_repo(d, {"Kenya/BCS/k_ofds-spans_1.geojson": [span([[36.8, -1.3], [37.0, -1.0]]),
                                                                span([[36.0, -1.0], [36.4, -0.5]], status=None)]})
            return build_ofds.build(d, "abcdef1")

    def test_neither(self):
        self.assertIsNone(ofds.combine(None, None))

    def test_itu_alone_is_untouched(self):
        links = itu_links()
        self.assertIs(ofds.combine(links, None), links)

    def test_ofds_alone(self):
        links = ofds.combine(None, self.shapes)
        self.assertEqual(links.keys, ("ofds_fibre_operational", "ofds_fibre_unknown"))
        self.assertEqual(links.links_drawn, 2)
        self.assertIsNone(links.number_matched)
        self.assertIsNone(links.fetched_at)
        attrs = itu.publisher_attrs(links, ofds.ALL_STYLES)
        self.assertNotIn("links_total", attrs)
        self.assertNotIn("last_success", attrs)
        self.assertEqual(attrs["styles"]["ofds_fibre_operational"], {"color": "#861360", "priority": 9})
        self.assertEqual(attrs["styles"]["ofds_fibre_unknown"], {"color": "#808080", "priority": 11})
        self.assertEqual(ofds.attribution(ofds.has_itu(links), ofds.has_ofds(links)),
                         "Terrestrial links: OFDS public data, ofds.info, approximate routes from operators' public "
                         "maps, placed on the map by Live Track Internet")

    def test_both(self):
        il = itu_links(3)
        links = ofds.combine(il, self.shapes)
        self.assertEqual(links.keys, ("fibre_operational", "ofds_fibre_operational", "ofds_fibre_unknown"))
        self.assertEqual(links.links_drawn, 3 + 2)
        self.assertEqual(links.number_matched, 3)
        self.assertEqual(links.fetched_at, "2026-11-27T00:00:00+00:00")
        self.assertNotEqual(links.digest, il.digest)
        doc = json.loads(gzip.decompress(links.gz))
        itu_doc = json.loads(gzip.decompress(il.gz))
        self.assertEqual(doc["shapes"]["fibre_operational"], itu_doc["shapes"]["fibre_operational"])
        self.assertEqual(doc["meta"]["ofds"]["source"], "Open-Telecoms-Data/OFDS-public-data @ abcdef1")
        attrs = itu.publisher_attrs(links, ofds.ALL_STYLES)
        self.assertEqual(attrs["zones"], {k: k for k in links.keys})
        self.assertEqual(attrs["links_total"], 3)
        self.assertEqual(attrs["layer_default"], "off")
        self.assertEqual(attrs["shape_order"], -12)
        self.assertNotIn("info", attrs)
        credit = ofds.attribution(ofds.has_itu(links), ofds.has_ofds(links))
        self.assertTrue(credit.startswith("Terrestrial links: ITU Broadband Maps (BBmaps), bbmaps.itu.int, © ITU"))
        self.assertIn("ofds.info", credit)
        self.assertNotRegex(credit, r"\.\s|\.$")       # D4d: no full stop, so the box shows all of it
        # The same inputs give the same file, so the served URL changes only with the data.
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

    def test_unknown_keys_ignored(self):
        line = {"type": "MultiLineString", "coordinates": [[[1, 1], [2, 2]]]}
        s = ofds.Shapes.from_gz(gzip.compress(json.dumps(
            {"shapes": {"fibre_operational": line, "ofds_fibre_unknown": line}}).encode()))
        self.assertEqual(list(s.shapes), ["ofds_fibre_unknown"])     # an ITU key in the OFDS file is not taken

    def test_keys_never_clash(self):
        self.assertFalse(set(ofds.STYLES) & set(itu.STYLES))


class TestShipped(unittest.TestCase):
    DIR = COMP / "ofds"

    def test_file_and_credit(self):
        gz = (self.DIR / "ofds_spans.json.gz").read_bytes()
        shapes = ofds.Shapes.from_gz(gz)
        self.assertEqual(sorted(shapes.shapes), ["ofds_fibre_operational", "ofds_fibre_unknown"])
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
            for ln in v["coordinates"]:
                self.assertGreaterEqual(len(ln), 2)
                for lon, lat in ln:
                    self.assertEqual(round(lon, 3), lon)
                    self.assertTrue(-180 <= lon <= 180 and -90 <= lat <= 90)

    def test_gitattributes_keeps_the_bytes(self):
        self.assertIn("custom_components/*/ofds/*.gz -text -diff", (ROOT / ".gitattributes").read_text())


if __name__ == "__main__":
    unittest.main()
