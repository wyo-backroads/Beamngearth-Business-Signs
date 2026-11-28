"""The storefront categories, source precedence and OSM Range/cache path."""
import asyncio
from concurrent.futures import Future
import sys
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import geodesy
import mapcells
import mapdata
import mapgeom
import netfetch
import osmfuel
import rangeread
import roads
import storefrontdata as sd

try:
    import duckdb
except ImportError:
    duckdb = None


class StorefrontDataTest(unittest.TestCase):
    def test_osm_categories(self):
        for amenity in ('bar', 'pub', 'restaurant', 'cafe', 'pharmacy', 'townhall', 'police', 'hospital'):
            self.assertEqual(sd.osm_category(amenity, None, None), amenity)
        for shop in ('bakery', 'supermarket', 'convenience'):
            self.assertEqual(sd.osm_category(None, shop, None), shop)
        self.assertEqual(sd.osm_category('cafe', 'bakery', None), 'bakery')
        self.assertEqual(sd.osm_category(None, None, 'hospital'), 'hospital')
        self.assertEqual(sd.osm_category(None, 'books', None), 'shop')
        self.assertIsNone(sd.osm_category('fuel', None, None))
        self.assertIsNone(sd.osm_category(None, 'vacant', None))

    def test_default_places_keep_their_local_name_and_skip_closed(self):
        frame = geodesy.EnuFrame(48.85, 2.35, 0)
        arr = np.arange(3)
        places = SimpleNamespace(ids=['bakery', 'closed', 'hall'], xy_in=lambda _frame: [[10, 10], [20, 20], [30, 30]],
                                 part_off=arr, ring_off=arr, coord_off=arr, lonlat=[[2.35, 48.85]] * 3,
                                 attrs={'name': ['Le Fournil', 'L’Ancienne Pharmacie', 'Mairie'],
                                        'basic_category': ['casual_eatery', 'pharmacy', 'public_service_and_government'],
                                        'taxonomy': ['bakery', 'pharmacy', 'town_hall'],
                                        'operating_status': ['open', 'permanently_closed', 'open'],
                                        'src_dataset': ['Meta', 'Meta', 'OpenStreetMap'],
                                        'src_record': ['', '', 'w42@4']})
        key = mapcells.cell_of(48.85, 2.35)
        md = SimpleNamespace(cell=mock.Mock(return_value=SimpleNamespace(layers={'places': places})))
        with mock.patch.object(roads, 'cells_of_tile', return_value=[key, key]):
            result = sd.tile_places(md, frame, 0, 0)
        self.assertEqual([(p.category, p.name, p.osm_id) for p in result],
                         [('bakery', 'Le Fournil', ''), ('townhall', 'Mairie', 'w42')])
        md.cell.assert_any_call(key, layers=('places',), kind='demand')

    def test_duplicate_records_prefer_osm_location_and_names(self):
        osm = sd.Place('osm:n1', 400, 200, 'bakery', 'Bäckerei Müller', {'de': 'Bäckerei Müller'}, osm_id='n1')
        overture = sd.Place('a', 403, 202, 'bakery', 'bäckerei müller')
        same_id = sd.Place('b', 405, 235, 'bakery', 'Müller Bakery', osm_id='n1')
        neighbour = sd.Place('c', 404, 202, 'pharmacy', 'Apotheke Müller')
        self.assertEqual(list(sd._merge([same_id, overture, neighbour, osm])), [osm, neighbour])

    def test_source_owned_by_mapdata_only_when_enabled(self):
        with tempfile.TemporaryDirectory() as cache, mock.patch.object(sd, 'OSM_ON', True):
            md = mapdata.MapData(cache, fetcher=netfetch.Fetcher(offline=True))
            self.addCleanup(md.close)
            self.assertIsInstance(md.storefront_osm, sd.Source)
            self.assertIs(md.osmfuel, md.storefront_osm)
            self.assertEqual(md.storefront_osm.revision(), '')

    def test_compact_place_rows_keep_storefront_candidates(self):
        step = np.arange(4, dtype=np.int64)
        features = mapgeom.Features('places', np.array(['atm', 'bakery', 'hospital']), np.ones(3, dtype=np.uint8),
                                    step, step.copy(), step.copy(), np.zeros((3, 2)), attrs={
                                        'name': np.array(['Unrelated ATM', 'Panadería Sol', 'Hospital Central']),
                                        'basic_category': np.array(['atm', 'casual_eatery', 'hospital']),
                                        'taxonomy': np.array(['atm', 'bakery', 'hospital']),
                                    })
        compact = mapdata.slim_places(features)
        self.assertTrue(set(compact.ids) >= {'bakery', 'hospital'})
        rows = sd.overture_candidates(compact)
        self.assertEqual([(str(compact.ids[index]), name) for index, _, name, _, _ in rows],
                         [('bakery', 'Panadería Sol'), ('hospital', 'Hospital Central')])
        self.assertEqual(compact.attrs, {})


class StorefrontRefreshTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        import earthd
        self.make_server = earthd.Server

    async def test_cell_refreshes_existing_and_in_flight_road_tiles(self):
        class Connection:
            pass

        cell = mapcells.cell_of(48.85, 2.35)
        frame = geodesy.EnuFrame(48.85, 2.35, 0)
        future = Future()
        source = SimpleNamespace(revision=lambda: 'fixture-v1', cached=mock.Mock(return_value=None),
                                 queue=mock.Mock(return_value=future))
        server = self.make_server.__new__(self.make_server)
        server.mapdata = SimpleNamespace(storefront_osm=source)
        server.buildings = True
        server.anchors = {1: SimpleNamespace(frame=frame)}
        server.fuel_cells = lambda aid, frame, tile, geo: (cell,) if tile in {(0, 0), (1, 0)} else ()
        conn = Connection()
        conn.roads = roads.Tracker()
        conn.roads.aid = 1
        conn.roads.car = [(0, 0), (1, 0), (2, 0)]
        conn.roads.sent = {(0, 0), (2, 0)}
        server.osm_storefront_want(conn, 1, conn.roads.car)
        source.queue.assert_called_once_with(cell)

        source.cached.return_value = [('place',)]
        future.set_result(True)
        await asyncio.sleep(0)
        server.osm_storefront_want(conn, 1, conn.roads.car)
        self.assertEqual(conn.roads.sent, {(2, 0)})
        self.assertEqual(conn.roads.storefront_updates, {(1, 0)})

        conn.roads.sent.add((1, 0))
        server.osm_storefront_want(conn, 1, conn.roads.car)
        self.assertEqual(conn.roads.sent, {(2, 0)})
        self.assertFalse(conn.roads.storefront_updates)
        source.queue.assert_called_once_with(cell)


@unittest.skipUnless(duckdb is not None and rangeread.NetfetchFS is not None, 'needs duckdb and fsspec')
class LayercakeRangeTest(unittest.TestCase):
    def test_filtered_range_read_and_offline_cache(self):
        class LayercakeTransport:
            def __init__(self, data):
                self.data = data
                self.log = []

            def request(self, url, headers, timeout):
                rng = headers.get('Range', '')
                self.log.append(rng)
                self.assert_range(rng)
                start, end = map(int, rng.removeprefix('bytes=').split('-'))
                end = min(end, len(self.data) - 1)
                return 206, {'Content-Range': f'bytes {start}-{end}/{len(self.data)}',
                             'ETag': 'layercake-fixture'}, self.data[start:end + 1]

            @staticmethod
            def assert_range(header):
                if not header.startswith('bytes='):
                    raise AssertionError('Layercake must only be read via Range requests')

        with tempfile.TemporaryDirectory() as cache:
            path = Path(cache) / 'poi.parquet'
            key = mapcells.cell_of(48.85, 2.35)
            west, south, _, _ = key.bounds()
            con = duckdb.connect()
            con.execute('''CREATE TABLE pois (type VARCHAR, id BIGINT, brand VARCHAR, name VARCHAR[],
                           names MAP(VARCHAR, VARCHAR[]), amenity VARCHAR, shop VARCHAR, healthcare VARCHAR,
                           bbox STRUCT(xmin DOUBLE, ymin DOUBLE, xmax DOUBLE, ymax DOUBLE))''')
            con.executemany('INSERT INTO pois VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)', [
                ('node', 19, None, ['Boulangerie du Centre'], {'fr': ['Boulangerie'], 'en': ['Bakery']},
                 None, 'bakery', None, {'xmin': 2.35, 'xmax': 2.35, 'ymin': 48.85, 'ymax': 48.85}),
                ('way', 19, None, [], {}, 'townhall', None, None,
                 {'xmin': 2.3501, 'xmax': 2.3502, 'ymin': 48.8501, 'ymax': 48.8502}),
                ('node', 3, None, ['Vacant'], {}, None, 'vacant', None,
                 {'xmin': 2.35, 'xmax': 2.35, 'ymin': 48.85, 'ymax': 48.85}),
                ('node', 4, None, ['Neighbour Cell Pharmacy'], {}, 'pharmacy', None, None,
                 {'xmin': west - 0.001, 'xmax': west - 0.001, 'ymin': south + 0.001, 'ymax': south + 0.001}),
            ])
            con.execute('COPY pois TO ? (FORMAT PARQUET)', [str(path)])
            con.close()
            transport = LayercakeTransport(path.read_bytes())
            policies = netfetch.with_policy(netfetch.POLICIES, osmfuel.HOST, rate=100., burst=100.)
            fetcher = netfetch.Fetcher(transport=transport, policies=policies)
            source = sd.Source(cache, fetcher)
            try:
                self.assertIsNone(source.cached(key))
                source._load(key)
                rows = source.cached(key)
                self.assertEqual([r[0:3] for r in rows], [['n19', 'bakery', 'Boulangerie du Centre'],
                                                          ['w19', 'townhall', '']])
                self.assertEqual(rows[0][3], {'fr': 'Boulangerie', 'en': 'Bakery'})
                self.assertTrue(transport.log and all(transport.log))
                frame = geodesy.EnuFrame(48.85, 2.35, 0)
                places = list(sd._osm_places(rows, frame, (-30, -30, 30, 30)))
                self.assertEqual(places[0].area_size, 0)
                self.assertGreater(places[1].area_size, 10)
            finally:
                source.close()
            offline = sd.Source(cache, netfetch.Fetcher(offline=True))
            try:
                self.assertEqual(offline.cached(key), rows)
            finally:
                offline.close()


if __name__ == '__main__':
    unittest.main()
