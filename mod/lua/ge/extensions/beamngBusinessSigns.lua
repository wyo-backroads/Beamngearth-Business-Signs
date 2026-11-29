local M = {}

local places = require('businessSigns/places')
local placement = require('businessSigns/placement')
local renderer = require('businessSigns/renderer')
local text = require('businessSigns/text')

local POLL_SECONDS = 0.5
local QUERY_MIN_SECONDS = 6
local QUERY_RETRY_SECONDS = 18
local QUERY_REFRESH_SECONDS = 45
local QUERY_DISTANCE = 75
local QUERY_RADIUS = 325
local PLACEMENT_SECONDS = 4
local PLACEMENT_DISTANCE = 25

local clock, nextPoll, nextQuery = 0, 0, 0
local anchorLat, anchorLon
local request, response, lastPlacement, shown

local function reset()
  request, response, lastPlacement = nil, nil, nil
  anchorLat, anchorLon = nil, nil
  nextPoll, nextQuery = clock, clock
  if shown then renderer.clear() end
  shown = nil
end

local function distanceSquared(pose, point)
  local dx, dy = pose.x - point.x, pose.y - point.y
  return dx * dx + dy * dy
end

local function readyApi()
  local api = rawget(_G, 'beamngEarth_api')
  if not api or api.version() ~= 1 then return nil end
  if not api.has('buildings') or not api.has('transform') or not api.has('rebase') then return nil end
  if api.rebasing() or not api.ready() then return nil end
  return api
end

local function requestPlaces(api, pose)
  local query = { x = pose.x, y = pose.y, time = clock, answered = false }
  request = query
  nextQuery = clock + QUERY_MIN_SECONDS

  local id = api.buildings(pose.lat, pose.lon, {
    radius = QUERY_RADIUS, limit = 200, categories = places.categories,
  }, function(result)
    if request ~= query then return end
    query.answered = true
    query.failed = result.error ~= nil
    if query.failed then return end
    response = {
      x = query.x, y = query.y, buildings = result.buildings or {},
      places = places.filter(result.places or {}),
    }
    lastPlacement = nil
  end)
  if not id then
    query.answered = true
    query.failed = true
    nextQuery = clock + QUERY_RETRY_SECONDS
  end
end

local function updateSigns(api, pose)
  if not response then return end
  if distanceSquared(pose, response) > QUERY_RADIUS * QUERY_RADIUS then
    if shown then renderer.clear() end
    shown, response, lastPlacement = nil, nil, nil
    return
  end
  if lastPlacement and clock - lastPlacement.time < PLACEMENT_SECONDS
      and distanceSquared(pose, lastPlacement) < PLACEMENT_DISTANCE * PLACEMENT_DISTANCE then return end
  lastPlacement = { x = pose.x, y = pose.y, time = clock }

  local place = api.place()
  local language = text.language(place and place.country, nil, pose.lat, pose.lon)
  local signs = placement.place(api, response.places, response.buildings, pose)
  for _, sign in ipairs(signs) do
    sign.language = sign.language or language
  end
  if (#signs > 0 or shown) and renderer.replace(signs) then
    shown = #signs > 0
  end
end

function M.onUpdate(dtReal)
  clock = clock + (dtReal or 0)
  if clock < nextPoll then return end
  nextPoll = clock + POLL_SECONDS

  local api = readyApi()
  local pose = api and api.pose()
  if not pose then
    if request or response or shown then reset() end
    return
  end

  if anchorLat ~= pose.anchorLat or anchorLon ~= pose.anchorLon then
    reset()
    anchorLat, anchorLon = pose.anchorLat, pose.anchorLon
    nextPoll = clock + POLL_SECONDS
  end

  if clock >= nextQuery then
    local age = request and clock - request.time
    if not request or age >= QUERY_REFRESH_SECONDS
        or (age >= QUERY_RETRY_SECONDS and (not request.answered or request.failed))
        or (request.answered and distanceSquared(pose, request) >= QUERY_DISTANCE * QUERY_DISTANCE) then
      requestPlaces(api, pose)
    end
  end
  updateSigns(api, pose)
end

M.onBeamNGEarthRebased = reset
M.onBeamNGEarthTeleported = reset
M.onClientEndMission = reset
M.onExtensionLoaded = renderer.clear
M.onExtensionUnloaded = reset

return M
