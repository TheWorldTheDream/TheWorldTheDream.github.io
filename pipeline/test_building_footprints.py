"""Run from the repository root with python3 pipeline/test_building_footprints.py."""

import json
import tempfile
import unittest
from pathlib import Path

from audit_building_registrations import check, classify
from building_footprints import (
    BuildingIndex,
    canonical_ring,
    cutout_matches,
    member_aliases,
)


def ring(x):
    return [(x, 0), (x + 10, 0), (x + 10, 10), (x, 10), (x, 0)]


def way(uid, x):
    return {
        "properties": {"osm_id": uid, "osm_type": "way"},
        "geometry": {"type": "Polygon", "coordinates": [ring(x)]},
    }


class Ownership(unittest.TestCase):
    def test_repeat_vs_detached(self):
        a = ring(0)
        b = list(reversed(a[2:] + a[1:3]))
        self.assertEqual(canonical_ring(a), canonical_ring(b))
        index = BuildingIndex(Path("regions/city/district/landmarks/registry.json"), [])
        source = {"osm_type": "relation"}
        self.assertTrue(index.accept(source, "123", [a]))
        self.assertFalse(index.accept(source, "123", [b]))
        self.assertTrue(index.accept(source, "123", [ring(10)]))
        self.assertTrue(index.accept(dict(source, layer=1), "123", [a]))

    def test_cutout_guards(self):
        props = {"osm_type": "way"}
        outer = ring(0)
        self.assertTrue(cutout_matches(props, "5", outer, {"way/5"}, []))
        self.assertFalse(cutout_matches(props, "5", outer, {"relation/5"}, []))
        self.assertTrue(cutout_matches(props, "5", outer, set(), [(5, 5, 12)]))
        self.assertFalse(cutout_matches(props, "5", outer, set(), [(12, 5, 145)]))
        self.assertFalse(
            cutout_matches(props, "5", outer, set(), [(5, 5, 12)], holes=[[(2, 2), (8, 2), (8, 8), (2, 8)]])
        )

    def test_individual_members(self):
        a, b = way(1, 0), way(2, 10)
        relation = {
            "properties": {"osm_id": 9, "osm_type": "relation"},
            "geometry": {"type": "MultiPolygon", "coordinates": [[ring(0)], [ring(10)]]},
        }
        self.assertEqual(set(member_aliases([a, b, relation]).values()), {"way/1", "way/2"})
        a["properties"]["min_height"] = 12
        self.assertEqual(set(member_aliases([a, b, relation]).values()), {"way/2"})

    def test_holes_and_layers_stay_distinct(self):
        index = BuildingIndex(Path("landmarks/registry.json"), [])
        props = {"osm_type": "way"}
        shell = [ring(0)]
        self.assertTrue(index.accept(props, "15", shell))
        self.assertTrue(index.accept(props, "15", shell + [[(2, 2), (2, 8), (8, 8), (2, 2)]]))
        self.assertTrue(index.accept(dict(props, min_height=8), "15", shell))
        self.assertTrue(index.accept({"osm_type": "relation"}, "15", shell))

    def test_coincident_registration_straddling_a_coordinate_cell(self):
        base = {"lon": 120.99999999, "lat": 30.0, "baseAltM": 1, "heightM": 25}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "landmarks").mkdir()
            entries = [
                dict(base, id="a", file="landmarks/a.glb"),
                dict(base, id="b", file="landmarks/b.glb", lon=121.00000001),
            ]
            for row in entries:
                (root / row["file"]).write_bytes(b"identical-payload")
            (root / "landmarks/registry.json").write_text(json.dumps({"landmarks": entries}))
            self.assertEqual(check("city", [root])["confirmedDuplicates"], 1)
            (root / "landmarks/b.glb").write_bytes(b"different-payload")
            self.assertEqual(check("city", [root])["confirmedDuplicates"], 0)

    def test_registration_requires_evidence(self):
        a = {"lon": 120.0, "lat": 30.0, "baseAltM": 3, "heightM": 88, "replacesOsmIds": [8]}
        self.assertFalse(classify(a, a)["confirmed"])
        self.assertTrue(classify(a, a, same_asset=True)["confirmed"])
        self.assertTrue(classify(a, dict(a, lon=120.00002), reviewed=True)["confirmed"])
        self.assertFalse(classify(a, dict(a, baseAltM=91), same_asset=True)["confirmed"])
        self.assertFalse(
            classify(dict(a, towerPartId=1), dict(a, towerPartId=2), reviewed=True)["confirmed"]
        )


if __name__ == "__main__":
    unittest.main()
