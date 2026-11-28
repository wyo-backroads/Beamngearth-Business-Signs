"""Business and public-place pins from OpenStreetMap US Layercake and Overture Places.

Read only compact POI columns in spatially relevant row groups. If the raw
OSM source cannot serve a cell, Overture's already-streamed places still work.
"""
from collections import OrderedDict, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import hashlib
import json
import logging
import math
import os
from pathlib import Path
import re
import threading
import time
import unicodedata

import gasstations
import osmfuel
import osmtags
import rangeread
import revisit
import staging
import xproc

log = logging.getLogger('earthd.storefronts')

OSM_CACHE_VERSION = 1
OSM_RETRY_S = 300
OSM_MAX_BYTES = 8 * 1024 * 1024
OSM_MAX_GROUPS = 12
OSM_MAX_PENDING = 8
OSM_BUDGET_SHARE = 0.25
OSM_ON = os.environ.get('BNE_OSM_STOREFRONTS', '0') == '1'

_CIVIC = {'townhall', 'police', 'hospital'}
_DINING = {'bar', 'pub', 'cafe', 'restaurant', 'fast_food'}
_SHOPS = {'bakery': 'bakery', 'pastry': 'bakery', 'pharmacy': 'pharmacy',
          'supermarket': 'supermarket', 'convenience': 'convenience'}
_NON_SHOPS = {'no', 'yes', 'vacant', 'disused', 'abandoned', 'closed', 'construction', 'proposed'}
_OVERTURE = {
    'bakery': 'bakery', 'bagel_shop': 'bakery', 'pastry_shop': 'bakery',
    'pharmacy': 'pharmacy', 'drugstore': 'pharmacy',
    'bar': 'bar', 'pub': 'pub', 'cafe': 'cafe', 'coffee_shop': 'cafe',
    'restaurant': 'restaurant', 'fast_food': 'fast_food', 'fast_food_restaurant': 'fast_food',
    'supermarket': 'supermarket', 'grocery_store': 'supermarket', 'convenience_store': 'convenience',
    'townhall': 'townhall', 'town_hall': 'townhall', 'city_hall': 'townhall',
    'police': 'police', 'police_station': 'police', 'police_department': 'police', 'hospital': 'hospital',
    'retail': 'shop', 'shop': 'shop', 'shopping': 'shop', 'department_store': 'shop',
    'florist': 'shop', 'bookstore': 'shop', 'butcher': 'shop', 'optician': 'shop',
}
_STORE_SUFFIXES = ('_shop', '_store', '_retailer')
_NON_STORES = {'online_store', 'repair_shop', 'workshop'}
_DETAIL = ('type', 'id', 'brand', 'name', 'names', 'amenity', 'shop', 'healthcare', 'bbox')
_OSM_TYPE = {'node': 'n', 'way': 'w', 'relation': 'r', 'n': 'n', 'w': 'w', 'r': 'r'}
_OSM_RECORD = re.compile(r'([nwr]\d+)(?:@\d+)?')
_DEDUP_M = 8.0


@dataclass(frozen=True)
class Place:
    id: str
    x: float
    y: float
    category: str
    name: str = ''
    names: dict = field(default_factory=dict)
    brand: str = ''
    osm_id: str = ''
    area_size: float = 0.0
    lat: float = 0.0
    lon: float = 0.0
    local_name: str = ''


def osm_category(amenity, shop, healthcare):
    if amenity == 'pharmacy' or healthcare == 'pharmacy':
        return 'pharmacy'
    if amenity in _CIVIC:
        return amenity
    if healthcare == 'hospital':
        return 'hospital'
    if shop in _SHOPS:
        return _SHOPS[shop]
    if amenity in _DINING:
        return amenity
    if shop and shop not in _NON_SHOPS:
        return 'shop'
    return None


def overture_category(basic, taxonomy, status):
    if status in gasstations.CLOSED:
        return None
    for value in (taxonomy, basic):
        category = _OVERTURE.get(value)
        if category is not None:
            return category
        if value in _NON_STORES or value.startswith('gas_station'):
            continue
        if value.endswith(('_restaurant', '_cafe', '_bar', '_pub')):
            return value.rsplit('_', 1)[-1]
        if value.endswith(_STORE_SUFFIXES):
            return 'shop'
    return None


def _first_text(value):
    if isinstance(value, (tuple, list)):
        return next((text for v in value if (text := _first_text(v))), '')
    return value.strip() if isinstance(value, str) else ''


def _osm_record(row):
    element_type, number, brand, name, names, amenity, shop, healthcare, x0, y0, x1, y1 = row
    prefix = _OSM_TYPE.get(element_type)
    category = osm_category(amenity, shop, healthcare)
    if not prefix or not category or number is None or None in (x0, y0, x1, y1):
        return None
    if not (-180 <= x0 <= x1 <= 180 and -90 <= y0 <= y1 <= 90):
        return None
    name_at = {}
    for language, value in (names or {}).items():
        text = _first_text(value)
        if text:
            name_at[language] = text
    return (f'{prefix}{number}', category, _first_text(name), name_at, _first_text(brand), (x0, y0, x1, y1))


class Source(osmfuel.OsmFuel):
    """Versioned, optional Layercake POIs with bounded background reads and disk caching."""

    def __init__(self, raw_dir, fetcher, url=osmfuel.URL):
        super().__init__(raw_dir, fetcher, url)
        self._pending_lock = threading.Lock()
        self._pending = set()
        self._failed = OrderedDict()
        self._pool = ThreadPoolExecutor(1, thread_name_prefix='osm-storefronts')
        self._closed = False

    def close(self):
        with self._pending_lock:
            self._closed = True
            self._pool.shutdown(wait=False, cancel_futures=True)
        self._reader.close()

    def _pin(self):
        try:
            etag, _, when = (Path(self.raw_dir) / self.DIR / 'pinned').read_text(encoding='utf-8').splitlines()[:3]
            return etag, float(when)
        except (OSError, ValueError):
            return '', 0.0

    def revision(self):
        etag, when = self._pin()
        if time.time() - when > osmtags.VERSION_TTL_S and not getattr(self.fetcher, 'offline_flag', False):
            return ''
        return etag

    def _cache_path(self, key, etag):
        digest = hashlib.sha256(etag.encode()).hexdigest()[:16]
        return Path(self.raw_dir) / 'osmstorefronts_cells' / f'v{OSM_CACHE_VERSION}' / digest / str(key.z) / str(key.x) / f'{key.y}.json'

    def cached(self, key):
        """Rows for key, or None to signal that there is no usable cell yet."""
        etag = self.revision()
        if not etag:
            return None
        return self._read(self._cache_path(key, etag))

    @staticmethod
    def _read(path):
        try:
            records = json.loads(path.read_bytes())
            return records if isinstance(records, list) else None
        except (OSError, ValueError):
            return None

    def queue(self, key):
        """Start a background download; the future returns True when the cell gained storefront rows."""
        if getattr(self.fetcher, 'offline_flag', False):
            return None
        if not osmfuel.budget_ok(self.fetcher, OSM_BUDGET_SHARE):
            return None
        with self._pending_lock:
            if (self._closed or len(self._pending) >= OSM_MAX_PENDING or key in self._pending
                    or self._failed.get(key, 0) > time.monotonic()):
                return None
            self._pending.add(key)
            return self._pool.submit(self._load, key)

    def _load(self, key):
        try:
            etag, remote = self.version('prefetch')
            path = self._cache_path(key, etag)
            lock = f'{path}.lock'
            cached = self._read(path)
            if cached is not None:
                return bool(cached)
            if not xproc.take(lock, 'prefetch'):
                return False
            try:
                cached = self._read(path)
                if cached is not None:
                    return bool(cached)
                rows = self._query(remote, key.bounds(), 'prefetch')
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = f'{path}.{os.getpid()}.{threading.get_ident()}.tmp'
                try:
                    with open(tmp, 'w', encoding='utf-8') as fp:
                        json.dump(rows, fp, ensure_ascii=False, separators=(',', ':'))
                    staging.replace_cached(tmp, str(path))
                finally:
                    Path(tmp).unlink(missing_ok=True)
                now = time.monotonic()
                if now - getattr(self, '_pruned', -1e9) >= osmfuel.PRUNE_EVERY_S:
                    self._pruned = now
                    osmfuel.prune_blocks(remote.cache_dir, remote.size)
                return bool(rows)
            finally:
                xproc.release(lock)
        except Exception as error:
            if isinstance(error, rangeread.Changed):
                self._forget()
            log.debug('OpenStreetMap storefronts of cell %s: %s', key, error)
            with self._pending_lock:
                self._failed[key] = time.monotonic() + OSM_RETRY_S
                self._failed.move_to_end(key)
                if len(self._failed) > 512:
                    self._failed.popitem(last=False)
            return False
        finally:
            with self._pending_lock:
                self._pending.discard(key)

    def _query(self, remote, bounds, kind):
        files = {osmfuel.PATH: remote}
        reader = self._reader
        con, proto, errors = reader._connect(files, kind)
        try:
            uri = f"'{proto}://{osmfuel.PATH}'"
            groups = self._groups(con, uri, remote, kind)
            candidates = self._candidates(groups, bounds)
            if not candidates or len(candidates) > OSM_MAX_GROUPS:
                return []
            ranges = [r for group in candidates for col in _DETAIL for r in groups[group]['cols'].get(col, ())]
            if sum(b - a for a, b in ranges) > OSM_MAX_BYTES:
                return []
            reader._fetch(files, {osmfuel.PATH: ranges}, kind)
            rows = ' OR '.join(f"file_row_number BETWEEN {groups[g]['first']} AND "
                               f"{groups[g]['first'] + groups[g]['n'] - 1}" for g in candidates)
            lon0, lat0, lon1, lat1 = bounds
            # Apply POI tags after the query so DuckDB need not read bloom filters for each group of the file.
            query = f'''SELECT type, id, brand, name, names, amenity, shop, healthcare,
                               bbox.xmin, bbox.ymin, bbox.xmax, bbox.ymax
                        FROM read_parquet({uri}, file_row_number = true)
                        WHERE ({rows}) AND (bbox.xmin + bbox.xmax) / 2 >= ?
                          AND (bbox.xmin + bbox.xmax) / 2 < ?
                          AND (bbox.ymin + bbox.ymax) / 2 > ?
                          AND (bbox.ymin + bbox.ymax) / 2 <= ?'''
            found = con.execute(query, [lon0, lon1, lat0, lat1]).fetchall()
            records = (record for row in found if (record := _osm_record(row)) is not None)
            return sorted(records, key=lambda record: record[0])
        except Exception:
            for error in errors:
                if isinstance(error, rangeread.Changed):
                    raise error
            raise
        finally:
            con.close()


def overture_candidates(features):
    """Compact Overture candidate tuples, cached by MapData.places_slim."""
    stored = getattr(features, '_storefront_candidates', None)
    if stored is not None:
        return stored

    def value(key, i):
        return str(features.attrs[key][i] or '') if key in features.attrs else ''

    result = []
    for i in range(len(features.ids)):
        category = overture_category(value('basic_category', i), value('taxonomy', i), value('operating_status', i))
        if not category:
            continue
        match = _OSM_RECORD.fullmatch(value('src_record', i)) if value('src_dataset', i).lower() == 'openstreetmap' else None
        result.append((i, category, value('name', i), value('brand_name', i), match[1] if match else ''))
    return result


def _overture_places(features, frame, box):
    xy = features.xy_in(frame)
    x0, y0, x1, y1 = box
    for i, category, name, brand, osm_id in overture_candidates(features):
        offset = features.coord_off[features.ring_off[features.part_off[i]]]
        x, y = map(float, xy[offset])
        if x0 <= x < x1 and y0 <= y < y1:
            lon, lat = map(float, features.lonlat[offset])
            yield Place(str(features.ids[i]), x, y, category, name=name, brand=brand, osm_id=osm_id, lat=lat, lon=lon)


def _osm_places(records, frame, box):
    x0, y0, x1, y1 = box
    for osm_id, category, name, names, brand, bounds in records:
        west, south, east, north = bounds
        lat, lon = (south + north) / 2, (west + east) / 2
        x, y, _ = frame.geodetic_to_enu(lat, lon, 0)
        if x0 <= x < x1 and y0 <= y < y1:
            area_size = 111_320 * max(north - south, (east - west) * math.cos(math.radians(lat)))
            yield Place(f'osm:{osm_id}', float(x), float(y), category, name, names, brand, osm_id, area_size, lat, lon)


def _norm(text):
    return ''.join(ch for ch in unicodedata.normalize('NFKC', text).casefold() if ch.isalnum())


def _merge(places):
    """Prefer OSM geometry and wording when the sources describe the same place."""
    seen = set()
    seen_osm = set()
    bins = defaultdict(list)
    for place in sorted(places, key=lambda p: (not p.id.startswith('osm:'), p.id)):
        if place.id in seen or place.osm_id in seen_osm:
            continue
        seen.add(place.id)
        if place.osm_id:
            seen_osm.add(place.osm_id)
        name = _norm(place.name or place.brand)
        gx, gy = math.floor(place.x / _DEDUP_M), math.floor(place.y / _DEDUP_M)
        matches = (other for dx in (-1, 0, 1) for dy in (-1, 0, 1) for other in bins[gx + dx, gy + dy])
        if name and any(name == other_name and place.category == other.category
                        and math.hypot(place.x - other.x, place.y - other.y) <= _DEDUP_M
                        for other_name, other in matches):
            continue
        bins[gx, gy].append((name, place))
        yield place


def tile_places(md, frame, tx, ty, margin=32.0):
    """Pins within a margin of the road tile, available regardless of the optional source's health."""
    import mapdata
    import roads

    x0, y0, x1, y1 = roads.tile_bbox(tx, ty)
    box = x0 - margin, y0 - margin, x1 + margin, y1 + margin
    source = getattr(md, 'storefront_osm', None)
    places = []
    for key in roads.cells_of_tile(frame, tx, ty, margin=margin):
        if source is not None:
            records = source.cached(key)
            if records is None:
                revisit.fault(here=True)
            else:
                places.extend(_osm_places(records, frame, box))
        try:
            features = mapdata.places_of(md, key)
        except Exception as error:
            revisit.fault(here=True)
            log.debug('Overture storefronts of cell %s: %s', key, error)
            continue
        if features is not None:
            places.extend(_overture_places(features, frame, box))
    return list(_merge(places))
