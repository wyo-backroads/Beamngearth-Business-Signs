"""A mapped storefront sign follows the near-building mesh through CDAE writing."""

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import buildings  # noqa: E402
import cdae  # noqa: E402
import geotiles  # noqa: E402
import roads  # noqa: E402
import storefrontmesh  # noqa: E402


class StorefrontMeshTest(unittest.TestCase):
    def test_localized_bakery_is_baked_only_into_the_visible_near_detail(self):
        tx, ty = 1, -1
        x0, y0, _, _ = roads.tile_bbox(tx, ty)
        ring = np.array([(0, 0), (14, 0), (14, 8), (0, 8)], float)
        spec = buildings.plan(ring, {"class": "retail", "height": 5.0, "roof_shape": "flat"})
        items = [(spec, 100.0, 100.0)]
        road = (np.array([[-5, -4], [20, -4]]) + [x0, y0], 2.0, "secondary", True)
        poi = SimpleNamespace(x=x0 + 7, y=y0 + 2, category="bakery", local_name="", name="The Bread Shop",
                              names={"fr": "Au Pain Doré"}, brand="", osm_id="n123", area_size=0.0)
        frame, md = object(), object()
        props, sign_props = [], {}
        props.extend(buildings.doors(items, [road], x0, y0, sign_props=sign_props))
        with patch("storefrontdata.tile_places", return_value=[poi]):
            signs = buildings.storefronts(frame, tx, ty, md, items, [road], "FR")
            result, entries = buildings.road_tile(frame, tx, ty, md, None, props=props, items=items,
                                                   storefront_lines=[road], country="FR", sign_props=sign_props)
        self.assertEqual(entries, [])
        sign, = signs[id(spec)]
        self.assertEqual(sign.label, "Au Pain Doré")
        self.assertEqual(sign.edge, 0)

        meshes, _boxes, collision = result
        full, = meshes
        positions, colors = full[0], full[5]
        ink_mask = np.all(colors == storefrontmesh.INK, axis=1)
        ink_pos = positions[ink_mask]
        self.assertGreater(len(ink_pos), 0)
        front = sign.center[1] - storefrontmesh.DEPTH - storefrontmesh.LETTER_OFFSET
        np.testing.assert_allclose(ink_pos[:, 1], front, rtol=0, atol=1e-6)
        self.assertLess(np.ptp(ink_pos[:, 0]), sign.width)
        self.assertLess(np.ptp(ink_pos[:, 2]), sign.height)
        np.testing.assert_array_equal(collision[0], buildings.collision_mesh(items)[0])
        self.assertFalse(np.any(np.all(collision[5] == storefrontmesh.INK, axis=1)))

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "buildings.cdae"
            buildings.write(str(path), full)
            shape = cdae.read(path)
        self.assertEqual(shape["names"], ["buildings", f"detail{int(buildings.BLD_LOD_PX)}", "detail2"])
        high, low = [np.frombuffer(level["colors"][2], dtype=np.uint8).reshape(-1, 4) for level in shape["meshes"]]
        panel = storefrontmesh.COLORS["bakery"] + (255,)
        for color in storefrontmesh.INK, panel:
            self.assertTrue(np.any(np.all(high == color, axis=1)))
            self.assertFalse(np.any(np.all(low == color, axis=1)))

    def test_japanese_category_text_has_glyph_geometry(self):
        self.assertIsNotNone(storefrontmesh.letters("市役所", "JP"))

    def test_geotile_sign_uses_local_category_when_mapped_name_has_no_glyphs(self):
        tile = geotiles.geobox(32000, 23000)
        x0, y0, _, _ = roads.tile_bbox(tile, None)
        ring = np.array([(25, 25), (39, 25), (39, 33), (25, 33)], float)
        spec = buildings.plan(ring, {"class": "retail", "height": 5.0, "roof_shape": "flat"})
        items = [(spec, 0.0, 0.0)]
        poi = SimpleNamespace(x=x0 + 31, y=y0 + 27, category="bakery", name="✨", names={}, brand="",
                              osm_id="n123", area_size=0.0)
        with patch("storefrontdata.tile_places", return_value=[poi]):
            signs = buildings.storefronts(tile.frame, tile, None, object(), items, [], "DE")
        sign, = signs[id(spec)]
        self.assertEqual(sign.label, "Bäckerei")
        self.assertAlmostEqual(sign.center[0], 31.0)

    def test_sign_does_not_displace_the_stock_mesh_when_the_part_is_full(self):
        ring = np.array([(0, 0), (14, 0), (14, 8), (0, 8)], float)
        spec = buildings.plan(ring, {"class": "retail", "height": 5.0, "roof_shape": "flat"})
        items = [(spec, 0.0, 0.0)]
        poi = SimpleNamespace(x=5.0, y=2.0, category="bakery", name="Boulangerie", names={},
                              brand="", osm_id="n123", area_size=0.0)
        with patch("storefrontdata.tile_places", return_value=[poi]):
            signs = buildings.storefronts(object(), 0, 0, object(), items, [], "FR")
        baseline, = buildings.build_parts(items)
        signed = set()
        result, = buildings.build_parts(items, max_verts=len(baseline[0]), signs=signs, country="FR", signed=signed)
        np.testing.assert_array_equal(result[0], baseline[0])
        self.assertEqual(signed, set())


if __name__ == "__main__":
    unittest.main()
