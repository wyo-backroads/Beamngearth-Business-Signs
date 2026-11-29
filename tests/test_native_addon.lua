local queryCalls, rendered, clears = {}, {}, 0
local canPlace = false
local supported = true
local rebasing = false
local pose = { x = 0, y = 0, lat = 48.85, lon = 2.35, anchorLat = 48.85, anchorLon = 2.35 }

package.loaded['businessSigns/version'] = dofile('mod/lua/ge/extensions/businessSigns/version.lua')
package.loaded['businessSigns/places'] = dofile('mod/lua/ge/extensions/businessSigns/places.lua')
package.loaded['businessSigns/placement'] = {
  place = function(_, p, buildings, _, labels)
    assert(buildings[1].id == 'footprint')
    assert(labels.bakery == 'Boulangerie du Bourg')
    assert(p[1].name == nil and p[1].label == nil)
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
    return {bakery = 'Boulangerie du Bourg'}
  end,
}

beamngEarth_api = {
  version = function() return supported and 1 or 2 end,
  has = function() return true end,
  ready = function() return true end,
  rebasing = function() return rebasing end,
  pose = function() return pose end,
  place = function() return {country = 'France'} end,
  buildings = function(lat, lon, opts, callback)
    assert(lat == pose.lat and lon == pose.lon and opts.categories[1] == 'group:shop')
    queryCalls[#queryCalls + 1] = callback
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
queryCalls[1](result('first'))
extension.onUpdate(1)
assert(#rendered == 0, 'buildings may still be loading when a request arrives')
canPlace = true
extension.onUpdate(4)
assert(#rendered == 1 and rendered[1][1].language == 'fr')

pose.x = 80
extension.onUpdate(1)
assert(#queryCalls == 2)
queryCalls[2]({pending = true, complete = false, places = {}, buildings = {}})
pose.x = 160
extension.onUpdate(6)
local status = extension.status()
assert(#queryCalls == 2 and status.requestPending, 'keep the nearby pending request after moving 80 m')
assert(status.places == 1 and status.buildings == 1 and status.requestPlaces == 0,
  'a cached-empty result must preserve previously usable map data')
assert(rendered[#rendered][1].id == 'first')
pose.x = 150
queryCalls[2](result('current'))
extension.onUpdate(1)
assert(rendered[#rendered][1].id == 'current')
assert(extension.status().renderer == 'accepted')

rebasing = true
extension.onUpdate(1)
assert(clears == 2)
queryCalls[2](result('old anchor'))
rebasing = false
pose.anchorLon = 2.351
pose.x = 0
extension.onUpdate(1)
assert(#queryCalls == 3 and rendered[#rendered][1].id == 'current')
queryCalls[3](result('new anchor'))
extension.onUpdate(1)
assert(rendered[#rendered][1].id == 'new anchor')

pose.x = 80
extension.onUpdate(6)
assert(#queryCalls == 4)
queryCalls[4]({pending = true, complete = false})
pose.x = 300
extension.onUpdate(6)
assert(#queryCalls == 5, 'refresh a pending request once the player moves outside its useful coverage')
queryCalls[4](result('stale'))
queryCalls[5](result('in range'))
extension.onUpdate(1)
assert(rendered[#rendered][1].id == 'in range')

extension.onExtensionUnloaded()
assert(clears == 3)
print('Native add-on lifecycle tests passed')
