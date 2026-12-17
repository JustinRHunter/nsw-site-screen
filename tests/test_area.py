"""Checks on the area arithmetic. Run with: python -m unittest discover tests"""
import math
import unittest

from screen import arcgis


def mercator_to_lonlat(x: float, y: float) -> list[float]:
    r = 6378137.0
    return [math.degrees(x / r),
            math.degrees(2 * math.atan(math.exp(y / r)) - math.pi / 2)]


class AreaTests(unittest.TestCase):
    def test_small_square(self):
        # 0.01 degree square at 34.5 S: about 1,112 m by 916 m.
        ring = [[150.0, -34.505], [150.0, -34.495], [150.01, -34.495],
                [150.01, -34.505], [150.0, -34.505]]
        self.assertAlmostEqual(arcgis.polygon_area_ha([ring]), 101.9, delta=0.3)

    def test_hole_is_subtracted(self):
        outer = [[150.0, -34.505], [150.0, -34.495], [150.01, -34.495],
                 [150.01, -34.505], [150.0, -34.505]]
        hole = [[150.0025, -34.5025], [150.0075, -34.5025], [150.0075, -34.4975],
                [150.0025, -34.4975], [150.0025, -34.5025]]
        self.assertAlmostEqual(arcgis.polygon_area_ha([outer, hole]),
                               101.9 * 0.75, delta=0.3)

    def test_known_lot(self):
        # Lot 28 Section 2 DP977031 at Moss Vale Golf Club, measured by hand
        # at 2.29 ha from the state title boundary.
        pts = [(1034, 795), (802, 753), (759, 745), (739, 865), (802, 876),
               (1014, 914), (1034, 795)]
        ring = [mercator_to_lonlat(x + 16739000, -(y + 4103000)) for x, y in pts]
        self.assertAlmostEqual(arcgis.polygon_area_ha([ring]), 2.29, delta=0.03)


if __name__ == "__main__":
    unittest.main()
