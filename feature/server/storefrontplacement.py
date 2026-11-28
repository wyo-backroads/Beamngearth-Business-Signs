"""Mount mapped businesses and public facilities on the buildings drawn in a road tile."""

import math
import unicodedata
from collections import defaultdict
from dataclasses import dataclass

import numpy as np

import buildings
import polygon


PANEL_OUT = 0.08
EDGE_CLEARANCE = 0.30
PANEL_GAP = 0.35
MIN_WIDTH = 1.6
MIN_HEIGHT = 0.38
MAX_SIGNS = 96
MAX_SIGNS_PER_BUILDING = 8  # keep one building's panel geometry comfortably within a mesh part


@dataclass(frozen=True)
class Place:
    """A localized OSM POI in anchor ENU; area_size is an area POI's largest bbox dimension in metres."""

    x: float
    y: float
    label: str
    category: str
    source_id: str = ""
    area_size: float = 0.0


@dataclass(frozen=True)
class Sign:
    """A panel centre (tile-local x/y, anchor z) and tangent along a CCW wall, with dimensions in metres."""

    label: str
    category: str
    center: tuple[float, float, float]
    direction: tuple[float, float]
    width: float
    height: float
    edge: int


def _footprint(items, points):
    """Map exact OSM areas first, then points inside a footprint. An area can cover an entire campus."""
    rings = [item[0].ring for item in items]
    lo, hi = np.array([r.min(0) for r in rings]), np.array([r.max(0) for r in rings])
    sizes = (hi - lo).max(1)
    areas = [buildings._area2(r) for r in rings]
    sources = defaultdict(list)
    for i, (spec, _, _) in enumerate(items):
        if spec.source_id:
            sources[spec.source_id.partition("@")[0]].append(i)

    def inside(i, point):
        return buildings._inside(rings[i], point) and not any(
            buildings._inside(hole, point) for hole in (items[i][0].holes or ()))

    for poi, p in points:
        exact = sources.get(poi.source_id)
        if exact:
            # Overlapping ground parts may share the same OSM parent. Use the part at the POI when possible.
            hits = [i for i in exact if inside(i, p)]
            best = min(hits, key=areas.__getitem__) if hits else max(exact, key=areas.__getitem__)
        else:
            bbox = np.flatnonzero(((lo <= p) & (p <= hi)).all(1) & (poi.area_size <= sizes * 1.25 + 4))
            hits = [i for i in bbox if inside(i, p)]
            if not hits:
                continue
            best = min(hits, key=areas.__getitem__)
        yield best, poi, p, bool(exact)


def _roads(lines, origin):
    """Tile-local roads as segment arrays, once for all POIs."""
    roads, minor = [], []
    for line in lines or ():
        p = np.asarray(line[0], np.float64)[:, :2] - origin
        if len(p) >= 2:
            roads.append(np.column_stack([p[:-1], p[1:]]))
            minor.append(np.full(len(p) - 1, len(line) > 2 and line[2] in buildings.BACK_ROAD_CLASSES))
    if not roads:
        return None
    segments = np.concatenate(roads)
    start = segments[:, :2]
    direction = segments[:, 2:] - start
    return start, direction, np.maximum((direction * direction).sum(1), 1e-12), np.concatenate(minor)


def _road_distance(road, point, outward):
    if road is None:
        return buildings.DOOR_ROAD_M + 6.0
    start, direction, length2, minor = road
    along = np.clip(((point - start) * direction).sum(1) / length2, 0.0, 1.0)
    delta = start + direction * along[:, None] - point
    distance = np.hypot(*delta.T)
    faces = ((delta @ outward) > np.maximum(0.15, 0.2 * distance)) & (distance <= buildings.DOOR_ROAD_M)
    if not faces.any():
        return buildings.DOOR_ROAD_M + 6.0
    return float(np.min(distance[faces] + minor[faces] * 6.0))


def _facades(spec, ring, point, road):
    """Prefer a usable road-facing, POI-side wall, including the building generator's chosen storefront."""
    preferred = spec.sign if spec.sign is not None else spec.front
    if preferred is None and spec.door:
        preferred = spec.door[0]
    candidates = []
    for edge, a in enumerate(ring):
        delta = ring[(edge + 1) % len(ring)] - a
        length = float(math.hypot(*delta))
        if length < MIN_WIDTH + 2 * EDGE_CLEARANCE:
            continue
        d = delta / length
        outward = np.array([d[1], -d[0]])
        along = float(np.clip((point - a) @ d, 0, length))
        closest = a + along * d
        road_dist = _road_distance(road, closest, outward)
        poi_dist = float(math.hypot(*(point - closest)))
        score = road_dist + 0.65 * poi_dist - (5.0 if edge == preferred else 0.0)
        candidates.append((score, edge, a, length, d, outward, along))
    return sorted(candidates, key=lambda wall: wall[:2])


def _slots(occupied, length, desired_width, along):
    """Nearest feasible, non-overlapping slots along the wall. Use narrower signs on crowded facades."""
    ends = [EDGE_CLEARANCE]
    for start, end in sorted(occupied):
        ends.extend((start - PANEL_GAP, end + PANEL_GAP))
    ends.append(length - EDGE_CLEARANCE)
    candidates = []
    for start, end in zip(ends[::2], ends[1::2]):
        width = min(desired_width, end - start)
        if width >= MIN_WIDTH:
            center = min(max(along, start + width / 2), end - width / 2)
            candidates.append((abs(center - along), center, width))
    return [(center, width) for _, center, width in sorted(candidates)]


def _height(spec, gmin, gmax, edge, length, along, width):
    """Use the ground-floor fascia, below an eave and above any door or porch at the same position."""
    base = buildings.base_z(spec, gmin, gmax) + (spec.min_h or 0.0)
    eave = base + spec.height
    ceiling = eave - (buildings.CORNICE_DOWN_M if spec.roof == "flat" and not spec.plain and spec.floors <= 6 else 0.0)
    ceiling -= 0.08
    top = min(ceiling, base + (buildings.GROUND_FLOOR_SHOP_M + 1.0
                              if spec.windows is False else max(spec.floor_h, 3.20) - 0.15))
    bottom = base + 1.60
    if spec.wall and spec.windows is not False:
        # Detached buildings use actual sash quads over the wall. Leave them visible and use the fascia above.
        bays = int(length // buildings.HOUSE_BAY_M)
        overlaps = [k for k in range(bays)
                    if abs(along - length * (k + 0.5) / bays) < (width + buildings.WIN_W) / 2 + 0.04]
        window_top = base + buildings.WIN_SILL + buildings.WIN_H
        if any(bays % 2 == 0 or k != bays // 2 for k in overlaps) and window_top <= eave - 0.2:
            bottom = max(bottom, window_top + 0.04)
        if overlaps and spec.floors > 1 and window_top + spec.floor_h <= eave - 0.2:
            ceiling = min(ceiling, base + spec.floor_h + buildings.WIN_SILL - 0.04)
    if spec.door and spec.door[0] == edge:
        door_at = spec.door[1]
        if spec.porch and length >= 4.0:
            porch_w = min(length * 0.75, 7.5)
            porch_at = min(max(door_at, porch_w / 2), length - porch_w / 2)
            if abs(along - porch_at) < (width + porch_w) / 2 + 0.15:
                bottom = max(bottom, gmax + buildings.PORCH_DECK_M + buildings.PORCH_H_M + 0.24)
        if abs(along - door_at) < width / 2 + 0.65:
            door_base = buildings.door_ground(spec, edge, door_at, gmax) + buildings.STOOP_H if spec.stoop else gmax
            bottom = max(bottom, door_base + (buildings.PORCH_DECK_M if spec.porch else 0.0) + 2.25)
    top = min(ceiling, max(top, bottom + 0.72))
    height = min(0.9, top - bottom)
    return top - height / 2, height


def _clear(ring, obstacles, low, high, center, d, outward, width):
    """Keep a panel clear where two buildings meet or where another wall conceals the chosen facade."""
    offsets = np.linspace(-width / 2, width / 2, max(3, math.ceil(width) + 1))
    face = center + offsets[:, None] * d
    probes = np.vstack([face + outward * distance for distance in (0.06, 0.5, 1.5)])
    if polygon.contains_points(ring, probes).any():
        return False
    lo, hi = probes.min(0), probes.max(0)
    hits = np.flatnonzero(((low <= hi) & (lo <= high)).all(1))
    return all(other is ring or not polygon.contains_points(other, probes).any() for other in (obstacles[i] for i in hits))


def place(items, pois, lines, x0, y0):
    """Map visible POI panels to id(Spec) in this near road tile; its building mesh owns their lifetime."""
    origin = np.array([x0, y0])
    points = [(poi, np.array([poi.x, poi.y]) - origin) for poi in pois
              if poi.label and math.isfinite(poi.x) and math.isfinite(poi.y)]
    grounded = [item for item in items if (item[0].min_h or 0.0) <= 0.5]
    special = buildings.BRIDGE_CLASSES | buildings.CANOPY_CLASSES | buildings.TANK_CLASSES | {
        buildings.landmarks.LANDMARK, "ship", "toll_booth",
    }
    candidates = [(s, lo, hi) for s, lo, hi in grounded
                  if s.cls not in special and not s.deck and not s.fr_house]
    if not points or not candidates:
        return {}

    matches = list(_footprint(candidates, points))
    if not matches:
        return {}
    road = _roads(lines, origin)
    drawn = {id(spec): buildings.drawn_ring(spec) for spec, _, _ in grounded}
    obstacles = list(drawn.values())
    low, high = np.array([p.min(0) for p in obstacles]), np.array([p.max(0) for p in obstacles])
    placed, occupied = defaultdict(list), defaultdict(list)
    seen = set()
    for i, poi, point, _ in sorted(matches, key=lambda m: (not m[3], m[1].label.casefold(), m[1].category, *m[2])):
        spec, gmin, gmax = candidates[i]
        bid = id(spec)
        key = (bid, poi.category, poi.label.casefold())
        if key in seen or len(placed.get(bid, ())) >= MAX_SIGNS_PER_BUILDING:
            continue
        chars = sum(2 if unicodedata.east_asian_width(c) in ("F", "W") else 1 for c in poi.label)
        width = min(11.0, max(2.2, 0.35 * chars + 0.75))
        ring = drawn[bid]
        sign = None
        for _, edge, a, length, d, outward, along in _facades(spec, ring, point, road):
            slots = occupied[bid, edge]
            for at, w in _slots(slots, length, width, along):
                z, h = _height(spec, gmin, gmax, edge, length, at, w)
                center = a + d * at
                if h >= MIN_HEIGHT and _clear(ring, obstacles, low, high, center, d, outward, w):
                    x, y = center + outward * PANEL_OUT
                    sign = Sign(poi.label, poi.category, (float(x), float(y), z), tuple(d.tolist()), w, h, edge)
                    slots.append((at - w / 2, at + w / 2))
                    break
            if sign is not None:
                break
        if sign is not None:
            placed[bid].append(sign)
            seen.add(key)
            if len(seen) == MAX_SIGNS:
                break
    return dict(placed)
