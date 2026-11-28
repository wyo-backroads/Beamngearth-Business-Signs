"""Placement of OSM shop and public building signs on streamed facades."""

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import buildings  # noqa: E402
from storefrontplacement import MAX_SIGNS_PER_BUILDING, PANEL_GAP, PANEL_OUT, Place, place  # noqa: E402


def box(x, y, w, h):
    return np.array([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], float)


def building(ring, source_id=None):
    spec = buildings.plan(ring, {"class": "retail", "height": 5.0, "roof_shape": "flat"})
    spec.source_id = source_id
    return spec, 100.0, 100.0


class StorefrontPlacementTest(unittest.TestCase):
    def test_two_mapped_tenants_share_the_street_wall_without_overlap(self):
        item = building(box(0, 0, 16, 8))
        origin = np.array([512.0, -256.0])
        road = (np.array([[-5, -4], [20, -4]]) + origin, 2.0, "residential")
        shops = [Place(520.0, -254.0, "Apotheke", "pharmacy"),
                 Place(520.1, -254.0, "Bäckerei", "bakery"),
                 Place(520.2, -253.9, "Bäckerei", "bakery")]
        signs = place([item], shops, [road], *origin)[id(item[0])]
        self.assertEqual({s.label for s in signs}, {"Apotheke", "Bäckerei"})
        self.assertEqual(len(signs), 2)
        left, right = sorted(signs, key=lambda sign: sign.center[0])
        gap = right.center[0] - left.center[0] - (left.width + right.width) / 2
        self.assertGreaterEqual(gap + 1e-9, PANEL_GAP)
        for sign in signs:
            self.assertEqual(sign.edge, 0)
            self.assertAlmostEqual(sign.center[1], -PANEL_OUT)
            self.assertEqual(sign.direction, (1.0, 0.0))

    def test_exact_area_can_match_a_concave_building(self):
        ring = np.array([(0, 0), (12, 0), (12, 3), (3, 3), (3, 12), (0, 12)], float)
        item = building(ring, "w123@4")
        point = Place(6, 6, "Mairie", "townhall", "w123", 12)
        signs = place([item], [point], [], 0, 0)[id(item[0])]
        self.assertEqual([s.label for s in signs], ["Mairie"])

    def test_unmatched_points_and_campus_areas_stay_unsigned(self):
        item = building(box(0, 0, 14, 8))
        pois = [Place(7, -1, "Café", "cafe"),
                Place(7, 4, "Hôpital", "hospital", "r147", 200)]
        self.assertEqual(place([item], pois, [], 0, 0), {})

    def test_a_poi_in_a_courtyard_does_not_match_the_outer_building(self):
        item = building(box(0, 0, 14, 10))
        item[0].holes = [box(3, 3, 7, 4)[::-1]]
        self.assertEqual(place([item], [Place(5, 5, "Marché", "shop")], [], 0, 0), {})

    def test_shared_wall_is_not_used(self):
        item = building(box(0, 0, 10, 8))
        neighbor = building(box(10, 0, 6, 8))
        signs = place([item, neighbor], [Place(9.9, 4, "Bar", "bar")], [], 0, 0)
        self.assertNotIn(id(neighbor[0]), signs)
        self.assertNotEqual(signs[id(item[0])][0].edge, 1)

    def test_porch_sign_clears_roof(self):
        item = building(box(0, 0, 16, 8))
        spec = item[0]
        spec.door = (0, 8)
        spec.porch = True
        road = (np.array([[-5, -4], [20, -4]]), 2.0, "residential")
        signs = place([item], [Place(8, 1, "Police", "police")], [road], 0, 0)
        sign = signs[id(spec)][0]
        roof_top = 100 + buildings.PORCH_DECK_M + buildings.PORCH_H_M + 0.18
        self.assertEqual(sign.edge, 0)
        self.assertGreater(sign.center[2] - sign.height / 2, roof_top)

    def test_board_clears_a_detached_buildings_sash(self):
        item = building(box(0, 0, 16, 8))
        spec = item[0]
        spec.wall = f"{buildings.SIDING}|0"
        spec.windows = True
        road = (np.array([[-5, -4], [20, -4]]), 2.0, "residential")
        signs = place([item], [Place(2, 1, "Apotheke", "pharmacy")], [road], 0, 0)
        sign = signs[id(spec)][0]
        self.assertEqual(sign.edge, 0)
        self.assertGreater(sign.center[2] - sign.height / 2, 100 + buildings.WIN_SILL + buildings.WIN_H)

    def test_a_large_mall_has_a_bounded_number_of_signs(self):
        item = building(box(0, 0, 90, 10))
        stores = [Place(5 + 5 * i, 1, f"Shop {i}", "shop") for i in range(14)]
        road = (np.array([[-5, -4], [95, -4]]), 2.0, "residential")
        signs = place([item], stores, [road], 0, 0)[id(item[0])]
        self.assertEqual(len(signs), MAX_SIGNS_PER_BUILDING)


if __name__ == "__main__":
    unittest.main()
