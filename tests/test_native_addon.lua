local queryCalls, converted, rendered, assignmentMemory, clears = {}, {}, {}, {}, 0
local canPlace = false
local supported = true
local rebasing = false
local pose = { x = 0, y = 0, z = 15, lat = 48.85, lon = 2.35, anchorLat = 48.85, anchorLon = 2.35 }

package.loaded['businessSigns/version'] = dofile('mod/lua/ge/extensions/businessSigns/version.lua')
package.loaded['businessSigns/places'] = dofile('mod/lua/ge/extensions/businessSigns/places.lua')
local names = dofile('mod/lua/ge/extensions/businessSigns/names.lua')
package.loaded['businessSigns/names'] = {
  new = names.new,
  assign = function(rows, memory)
    assignmentMemory[#assignmentMemory + 1] = memory
    return names.assign(rows, memory)
  end,
}
package.loaded['businessSigns/placement'] = {
  MAX_DISTANCE = 300,
  place = function(_, p, buildings, _, labels)
    assert(buildings[1].id == 'footprint')
    assert(#buildings == 1, 'overlapping footprint IDs are deduplicated')
    assert(labels.bakery[1] == 'Boulangerie du Bourg')
    assert(p[1].name == nil and p[1].label == nil)
    assert(p[1].variant and p[1].variant >= 1 and p[1].variant <= 20)
    return canPlace and p or {}
  end,
}
package.loaded['businessSigns/renderer'] = {
  replace = function(signs)
    rendered[#rendered + 1] = signs
    return true
  end,
  clear = function() clears = clears + 1 end,
}
package.loaded['businessSigns/text'] = {
  language = function(country, override, lat, lon)
    assert(country == 'France' and override == nil and lat == pose.lat and lon == pose.lon)
    return 'fr'
  end,
  labels = function(language)
    assert(language == 'fr')
    return {bakery = {'Boulangerie du Bourg', 'Le Four du Village'}}
  end,
}

beamngEarth_api = {
  version = function() return supported and 1 or 2 end,
  has = function() return true end,
  ready = function() return true end,
  rebasing = function() return rebasing end,
  pose = function() return pose end,
  place = function() return {country = 'France'} end,
  toGeo = function(x, y, z)
    converted[#converted + 1] = {x = x, y = y, z = z}
    return pose.lat + (y - pose.y) / 100000, pose.lon + (x - pose.x) / 100000
  end,
  buildings = function(lat, lon, opts, callback)
    assert(opts.radius == 500 and opts.limit == 200 and opts.categories[1] == 'group:shop')
    queryCalls[#queryCalls + 1] = {lat = lat, lon = lon, callback = callback}
    return #queryCalls
  end,
}

local extension = assert(loadfile('mod/lua/ge/extensions/beamngBusinessSigns.lua'))()
local function result(id)
  return {complete = true, buildings = {{id = 'footprint'}},
    places = {{id = id, name = 'Actual Business Name', category = 'bakery', lat = pose.lat, lon = pose.lon}}}
end

extension.onExtensionLoaded()
assert(clears == 1)
supported = false
extension.onUpdate(0)
assert(#queryCalls == 0)
supported = true
extension.onUpdate(1)
assert(#queryCalls == 1)
assert(queryCalls[1].lat == pose.lat and queryCalls[1].lon == pose.lon and #converted == 0)
queryCalls[1].callback(result('first'))
extension.onUpdate(1)
assert(#rendered == 0, 'buildings may still be loading when a request arrives')
canPlace = true
extension.onUpdate(4)
assert(#rendered == 1 and rendered[1][1].language == 'fr')
local firstVariant = rendered[1][1].variant

pose.x = 80
pose.ve, pose.vn = 3, 4
extension.onUpdate(1)
assert(#queryCalls == 2)
assert(converted[1].x == 134 and converted[1].y == 72 and converted[1].z == pose.z)
assert(math.abs(queryCalls[2].lat - pose.lat - 0.00072) < 1e-9)
assert(math.abs(queryCalls[2].lon - pose.lon - 0.00054) < 1e-9)
queryCalls[2].callback({pending = true, complete = false, places = {}, buildings = {}})
pose.x = 160
extension.onUpdate(6)
local status = extension.status()
assert(#queryCalls == 2 and status.requestPending, 'keep the nearby pending request after moving 80 m')
assert(status.places == 1 and status.buildings == 1 and status.requestPlaces == 0,
  'a cached-empty result must preserve previously usable map data')
assert(rendered[#rendered][1].id == 'first')
pose.x = 150
queryCalls[2].callback(result('current'))
extension.onUpdate(1)
assert(rendered[#rendered][1].id == 'current')
assert(#rendered[#rendered] == 2 and rendered[#rendered][2].id == 'first',
  'a forward snapshot preserves nearby coverage from the previous centre')
assert(rendered[#rendered][2].variant == firstVariant)
assert(extension.status().renderer == 'accepted')

rebasing = true
extension.onUpdate(1)
assert(clears == 2)
queryCalls[2].callback(result('old anchor'))
rebasing = false
pose.anchorLon = 2.351
pose.x = 0
pose.ve, pose.vn = 0, 0
extension.onUpdate(1)
assert(#queryCalls == 3 and rendered[#rendered][1].id == 'current')
queryCalls[3].callback(result('new anchor'))
extension.onUpdate(1)
assert(rendered[#rendered][1].id == 'new anchor')
assert(#rendered[#rendered] == 1, 'rebase clears footprints and snapshots from the old anchor')
assert(assignmentMemory[1] == assignmentMemory[#assignmentMemory], 'rebase preserves fictional name choices')

pose.x = 80
pose.ve, pose.vn = 5, 0
extension.onUpdate(6)
assert(#queryCalls == 4)
queryCalls[4].callback({pending = true, complete = false})
pose.x = -40
extension.onUpdate(6)
assert(#queryCalls == 5, 'moving opposite the lead can leave useful coverage before the origin threshold')
queryCalls[4].callback(result('stale'))
queryCalls[5].callback(result('in range'))
extension.onUpdate(1)
assert(rendered[#rendered][1].id == 'in range')
assert(#rendered[#rendered] == 2 and rendered[#rendered][2].id == 'new anchor',
  'only current and previous accepted snapshots are retained')

pose.x = 600
extension.onUpdate(6)
assert(#queryCalls == 6 and clears == 3, 'snapshots expire outside their geographic query centres')
assert(extension.status().places == 0)
extension.onExtensionUnloaded()
assert(clears == 3)
print('Native add-on lifecycle tests passed')
