"""End-to-end check of the lot screen against a small made-up town.

The live services are replaced with a fake so the geometry and the
arithmetic can be checked without a network.
"""
import math
import unittest

from screen import arcgis, lot_screen

LAT0, LON0 = -33.4, 151.3
KX = 111320.0 * math.cos(math.radians(LAT0))
KY = 110574.0


def rect(x0, y0, x1, y1):
    """Clockwise rectangle in lon/lat from metre offsets."""
    def ll(x, y):
        return [LON0 + x / KX, LAT0 + y / KY]
    return [ll(x0, y0), ll(x0, y1), ll(x1, y1), ll(x1, y0), ll(x0, y0)]


ZONES = [{"attributes": {"SYM_CODE": "R1", "PCO_REF_KEY": "2022-308"},
          "geometry": {"rings": [rect(0, 0, 500, 500)]}}]
LOTS = [
    {"attributes": {"objectid": 1, "cadid": 11, "lotidstring": "1//DP1", "urbanity": "U", "classsubtype": 1},
     "geometry": {"rings": [rect(10, 10, 160, 110)]}},      # 1.5 ha, all inside
    {"attributes": {"objectid": 2, "cadid": 12, "lotidstring": "2//DP1", "urbanity": "U", "classsubtype": 1},
     "geometry": {"rings": [rect(425, 200, 575, 300)]}},    # 1.5 ha, half inside
    {"attributes": {"objectid": 3, "cadid": 13, "lotidstring": "3//DP1", "urbanity": "U", "classsubtype": 1},
     "geometry": {"rings": [rect(200, 200, 400, 350)]}},    # 3 ha, all inside
]
HAZ = {
    "230": [{"attributes": {"LAY_CLASS": "Flood Planning Area"},
             "geometry": {"rings": [rect(200, 200, 400, 250)]}}],        # a third of lot 3
    "229": [{"attributes": {"d_Category": "Vegetation Category 1"},
             "geometry": {"rings": [rect(350, 250, 400, 350)]}},         # 0.5 ha of lot 3
            {"attributes": {"d_Category": "Vegetation Buffer"},
             "geometry": {"rings": [rect(300, 250, 350, 350)]}}],
}


def fake_query(layer, params, **_):
    key = layer.rstrip("/").split("/")[-1]
    if layer == arcgis.LAND_ZONING:
        if params.get("returnIdsOnly"):
            return {"objectIds": [1]}
        return {"features": ZONES}
    if layer == arcgis.LOTS:
        return {"features": LOTS if params.get("resultOffset", 0) == 0 else []}
    feats = HAZ.get(key, [])
    if params.get("returnIdsOnly"):
        return {"objectIds": list(range(1, len(feats) + 1))}
    return {"features": feats}


class LotScreenTest(unittest.TestCase):
    def setUp(self):
        self._q, self._ids = arcgis.query, arcgis.object_ids
        arcgis.query = fake_query
        arcgis.object_ids = lambda layer, where: [1]

    def tearDown(self):
        arcgis.query, arcgis.object_ids = self._q, self._ids

    def test_screen(self):
        res = lot_screen.screen("CENTRAL COAST")
        by_id = {s["id"]: s for s in res["sites"]}
        self.assertEqual(set(by_id), {"1//DP1", "3//DP1"})   # half-inside lot dropped
        a, c = by_id["1//DP1"], by_id["3//DP1"]
        self.assertAlmostEqual(a["lot_ha"], 1.5, delta=0.02)
        self.assertAlmostEqual(a["ll_ha"], 1.5, delta=0.02)
        self.assertAlmostEqual(a["clear_ha"], 1.5, delta=0.02)
        self.assertEqual(a["flood_pct"], 0)
        self.assertAlmostEqual(c["lot_ha"], 3.0, delta=0.03)
        self.assertEqual(c["flood_pct"], 33)
        self.assertEqual(c["bush_veg_pct"], 17)
        self.assertEqual(c["bush_buf_pct"], 17)
        self.assertAlmostEqual(c["clear_ha"], 1.5, delta=0.03)   # 3 less 1 flood less 0.5 bush
        self.assertEqual(c["zones"], {"R1": 3.0})
        self.assertEqual(res["sites"][0]["id"], "1//DP1")        # ties broken by id
        self.assertTrue(c["outline"] and len(c["outline"][0]) >= 5)
        self.assertAlmostEqual(c["lat"], LAT0 + 275 / KY, delta=0.002)

    def test_ring_orientation_fallback(self):
        proj = lot_screen.Projection(LAT0)
        ccw = list(reversed(rect(0, 0, 100, 100)))
        g = lot_screen.rings_to_geom([ccw], proj)
        self.assertAlmostEqual(g.area, 10000, delta=50)
        outer, hole = rect(0, 0, 100, 100), list(reversed(rect(25, 25, 75, 75)))
        g = lot_screen.rings_to_geom([outer, hole], proj)
        self.assertAlmostEqual(g.area, 7500, delta=50)


if __name__ == "__main__":
    unittest.main()


class ScaleModeTest(unittest.TestCase):
    """Large holdings: rural land counts only where it adjoins a town."""

    def setUp(self):
        zones = [
            {"attributes": {"SYM_CODE": "RU2", "PCO_REF_KEY": "2014-179"},   # caravan parks permitted
             "geometry": {"rings": [rect(0, 0, 4000, 1000)]}},
            {"attributes": {"SYM_CODE": "R1", "PCO_REF_KEY": "2014-179"},    # the town
             "geometry": {"rings": [rect(-600, 0, 0, 1000)]}},
            {"attributes": {"SYM_CODE": "E1", "PCO_REF_KEY": "2014-179"},    # the shops
             "geometry": {"rings": [rect(-600, 400, -500, 500)]}},
        ]
        lots = [
            {"attributes": {"objectid": 1, "cadid": 21, "lotidstring": "A//DP9", "urbanity": "R", "classsubtype": 1},
             "geometry": {"rings": [rect(20, 100, 420, 400)]}},      # 12 ha, 20 m from town
            {"attributes": {"objectid": 2, "cadid": 22, "lotidstring": "B//DP9", "urbanity": "R", "classsubtype": 1},
             "geometry": {"rings": [rect(2000, 100, 2400, 400)]}},   # 12 ha, 2 km from town
            {"attributes": {"objectid": 3, "cadid": 23, "lotidstring": "C//DP9", "urbanity": "R", "classsubtype": 1},
             "geometry": {"rings": [rect(20, 850, 420, 1150)]}},     # 12 ha, only half in the zone
        ]

        def fake(layer, params, **_):
            if layer == arcgis.LAND_ZONING:
                return {"features": zones}
            if layer == arcgis.LOTS:
                return {"features": lots if params.get("resultOffset", 0) == 0 else []}
            return {"objectIds": []} if params.get("returnIdsOnly") else {"features": []}

        self._q, self._ids = arcgis.query, arcgis.object_ids
        arcgis.query = fake
        arcgis.object_ids = lambda layer, where: [1]

    def tearDown(self):
        arcgis.query, arcgis.object_ids = self._q, self._ids

    def test_scale(self):
        res = lot_screen.screen("SHOALHAVEN", "scale")
        self.assertEqual([s["id"] for s in res["sites"]], ["A//DP9"])
        a = res["sites"][0]
        self.assertAlmostEqual(a["ll_ha"], 12.0, delta=0.1)
        self.assertAlmostEqual(a["town_m"], 20, delta=3)
        self.assertAlmostEqual(a["centre_km"], 0.5, delta=0.1)
        self.assertEqual(res["mode"], "scale")
