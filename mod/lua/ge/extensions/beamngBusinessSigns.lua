local M = {}

local names = require('businessSigns/names')
local places = require('businessSigns/places')
local placement = require('businessSigns/placement')
local renderer = require('businessSigns/renderer')
local text = require('businessSigns/text')
local version = require('businessSigns/version')

local POLL_SECONDS = 0.5
local QUERY_MIN_SECONDS = 6
local QUERY_RETRY_SECONDS = 18
local QUERY_REFRESH_SECONDS = 45
local QUERY_DISTANCE = 75
local QUERY_RADIUS = 500
local QUERY_LEAD = 90
local QUERY_LEAD_MIN_SPEED = 3
local QUERY_PENDING_DISTANCE = QUERY_RADIUS - placement.MAX_DISTANCE
local QUERY_PENDING_TIMEOUT = 155 -- API v1 times out its own callbacks after 150 seconds.
local PLACEMENT_SECONDS = 4
local PLACEMENT_DISTANCE = 25

local clock, nextPoll, nextQuery = 0, 0, 0
local anchorLat, anchorLon
local request, response, previousResponse, lastPlacement, shown
local variantMemory = names.new()
local apiReason = 'waiting for BeamNG.Earth'
local placedCount = 0
local rendererResult, rendererError

local function reset()
  request, response, previousResponse, lastPlacement = nil, nil, nil, nil
  anchorLat, anchorLon = nil, nil
  nextPoll, nextQuery = clock, clock
  if shown then renderer.clear() end
  shown = nil
  placedCount, rendererResult, rendererError = 0, nil, nil
end

local function distanceSquared(pose, point)
  local dx, dy = pose.x - point.x, pose.y - point.y
  return dx * dx + dy * dy
end

local function queryCenter(api, pose)
  local east, north = pose.ve or 0, pose.vn or 0
  local speed = math.sqrt(east * east + north * north)
  if speed >= QUERY_LEAD_MIN_SPEED and speed < math.huge and type(api.toGeo) == 'function' then
    local x = pose.x + QUERY_LEAD * east / speed
    local y = pose.y + QUERY_LEAD * north / speed
    local lat, lon = api.toGeo(x, y, pose.z)
    if type(lat) == 'number' and lat >= -90 and lat <= 90 and type(lon) == 'number' and lon >= -180 and lon <= 180 then
      return {x = x, y = y, lat = lat, lon = lon}
    end
  end
  return {x = pose.x, y = pose.y, lat = pose.lat, lon = pose.lon}
end

local function mergedRows(current, previous)
  if not previous then return current end
  local rows, seen = {}, {}
  for _, snapshot in ipairs({ current, previous }) do
    for _, row in ipairs(snapshot) do
      local id = row.id or row
      if not seen[id] then
        seen[id] = true
        rows[#rows + 1] = row
      end
    end
  end
  return rows
end

local function readyApi()
  local api = rawget(_G, 'beamngEarth_api')
  if not api then return nil, 'BeamNG.Earth API is not loaded' end
  if api.version() ~= 1 or not api.has('buildings') or not api.has('transform') or not api.has('rebase') then
    return nil, 'supported Places, Buildings and transform API required'
  end
  if api.rebasing() then return nil, 'BeamNG.Earth is rebasing' end
  if not api.ready() then return nil, 'BeamNG.Earth world is not ready' end
  return api
end

local function requestPlaces(api, pose)
  local center = queryCenter(api, pose)
  local query = { x = pose.x, y = pose.y, center = center, time = clock, pending = true }
  request = query
  nextQuery = clock + QUERY_MIN_SECONDS

  local id, why = api.buildings(center.lat, center.lon, {
    radius = QUERY_RADIUS, limit = 200, categories = places.categories,
  }, function(result)
    if request ~= query then return end
    query.pending = result.pending == true
    query.error = result.error
    if not query.pending then query.finished = clock end
    if query.error then return end
    local buildings = result.buildings or {}
    local filtered = places.filter(result.places or {})
    query.buildings, query.places = #buildings, #filtered
    query.incomplete = result.complete == false
    -- The first callback can contain only cached rows. Keep a usable snapshot until it can be replaced.
    if result.complete ~= true and (#buildings == 0 or #filtered == 0) then return end
    -- Follow-up callbacks refine this query without displacing its previous area.
    if response and response.query ~= query then previousResponse = response end
    if result.complete == true and previousResponse and distanceSquared(center, previousResponse.query.center) < 1 then
      previousResponse = nil
    end
    response = {
      query = query, buildings = buildings, places = filtered,
    }
    lastPlacement = nil
  end)
  if not id then
    query.pending, query.finished, query.error = false, clock, why or 'Buildings request was declined'
    nextQuery = clock + QUERY_RETRY_SECONDS
  end
end

local function shouldQuery(pose)
  if not request then return true end
  local distance2 = distanceSquared(pose, request)
  if request.pending then
    local coverage2 = QUERY_PENDING_DISTANCE * QUERY_PENDING_DISTANCE
    return distance2 >= coverage2 or distanceSquared(pose, request.center) >= coverage2
        or clock - request.time >= QUERY_PENDING_TIMEOUT
  end
  local interval = (request.error or request.incomplete) and QUERY_RETRY_SECONDS or QUERY_REFRESH_SECONDS
  return distance2 >= QUERY_DISTANCE * QUERY_DISTANCE or clock - request.finished >= interval
end

local function updateSigns(api, pose)
  if not response then return end
  local radius2 = QUERY_RADIUS * QUERY_RADIUS
  if previousResponse and distanceSquared(pose, previousResponse.query.center) > radius2 then
    previousResponse = nil
  end
  if distanceSquared(pose, response.query.center) > radius2 then
    response, previousResponse, lastPlacement = previousResponse, nil, nil
  end
  if not response then
    if shown then renderer.clear() end
    shown = nil
    placedCount, rendererResult, rendererError = 0, nil, nil
    return
  end
  if lastPlacement and clock - lastPlacement.time < PLACEMENT_SECONDS
      and distanceSquared(pose, lastPlacement) < PLACEMENT_DISTANCE * PLACEMENT_DISTANCE then return end
  lastPlacement = { x = pose.x, y = pose.y, time = clock }

  local place = api.place()
  local language = text.language(place and place.country, nil, pose.lat, pose.lon)
  local labels = text.labels(language)
  if not labels then
    rendererResult, rendererError = 'failed', 'sign lettering is not ready'
    return
  end
  local placesForPlacement = mergedRows(response.places, previousResponse and previousResponse.places)
  local buildingsForPlacement = mergedRows(response.buildings, previousResponse and previousResponse.buildings)
  names.assign(placesForPlacement, variantMemory)
  local signs = placement.place(api, placesForPlacement, buildingsForPlacement, pose, labels)
  placedCount = #signs
  for _, sign in ipairs(signs) do
    sign.language = sign.language or language
  end
  rendererResult, rendererError = nil, nil
  if #signs > 0 or shown then
    local ok, errorMessage = renderer.replace(signs)
    rendererResult = ok and 'accepted' or 'failed'
    rendererError = errorMessage
    if ok then shown = #signs > 0 end
  end
end

function M.onUpdate(dtReal)
  clock = clock + (dtReal or 0)
  if clock < nextPoll then return end
  nextPoll = clock + POLL_SECONDS

  local api, reason = readyApi()
  local pose = api and api.pose()
  apiReason = reason or (not pose and 'player position is not ready') or nil
  if not pose then
    if request or response or shown then reset() end
    return
  end

  if anchorLat ~= pose.anchorLat or anchorLon ~= pose.anchorLon then
    reset()
    anchorLat, anchorLon = pose.anchorLat, pose.anchorLon
    nextPoll = clock + POLL_SECONDS
  end

  if clock >= nextQuery and shouldQuery(pose) then requestPlaces(api, pose) end
  updateSigns(api, pose)
end

function M.status()
  local phase
  if apiReason then phase = 'waiting for API or world'
  elseif rendererResult == 'failed' then phase = 'renderer failed'
  elseif shown then phase = 'signs accepted by renderer'
  elseif request and request.error then phase = 'map request failed'
  elseif not response or request and request.pending then phase = 'waiting for map data'
  else phase = 'no sign placements' end
  return {
    version = version, phase = phase, apiReady = apiReason == nil, apiReason = apiReason,
    requestPending = not not (request and request.pending), requestError = request and request.error,
    places = response and #response.places or 0, buildings = response and #response.buildings or 0,
    requestPlaces = request and request.places, requestBuildings = request and request.buildings,
    placed = placedCount, renderer = rendererResult, rendererError = rendererError,
  }
end

M.onBeamNGEarthRebased = reset
M.onBeamNGEarthTeleported = reset
M.onClientEndMission = reset
function M.onExtensionLoaded()
  renderer.clear()
  if log then log('I', 'businessSigns', 'Business Signs ' .. version .. ' loaded') end
end
M.onExtensionUnloaded = reset

return M
