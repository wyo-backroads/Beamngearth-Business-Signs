local placement = dofile('mod/lua/ge/extensions/businessSigns/placement.lua')

local function close(got, want, tolerance)
  assert(math.abs(got - want) <= (tolerance or 0.001), tostring(got) .. ' vs ' .. tostring(want))
end

local function rect(id, x0, y0, x1, y1)
  -- Public API rings are pairs of latitude, longitude. Supply a clockwise ring to exercise winding correction.
  return { id = id, outline = { {y0,x0}, {y1,x0}, {y1,x1}, {y0,x1}, {y0,x0} }, class = 'retail' }
end

local function poi(id, x, y, category, variant)
  return { id = id, lat = y, lon = x, category = category or 'bakery', variant = variant }
end

local buildings = {rect('b', 0, 0, 12, 8)}
local api = {toGame = function(lat, lon) return lon, lat, 0 end}
local pose = {x = 6, y = -5, z = 0, alt = 0}
local labels = {bakery = {'Ofenfreunde', 'Brotstube'}, cafe = {'Kaffeepause'}}
function vec3(x, y, z) return {x=x, y=y, z=z} end

local function mockCollision(wallRise, frontY, slope, wallX)
  local rays = 0
  castRayStatic = function(p, direction, reach)
    rays = rays + 1
    if direction.z < 0 then return math.min(p.z, reach) end
    if p.z < 0 or p.z > wallRise then return reach end
    local best = reach
    local function hit(distance, within)
      if distance > 0 and distance < best and within then best = distance end
    end
    if direction.y ~= 0 then
      local distance = (8 - p.y) / direction.y
      local x = p.x + direction.x * distance
      hit(distance, x >= 0 and x <= 12)
      local slopeDenominator = direction.y - slope * direction.x
      if slopeDenominator ~= 0 then
        distance = (frontY + slope * (p.x - 6) - p.y) / slopeDenominator
        x = p.x + direction.x * distance
        hit(distance, x >= 0 and x <= 12)
      end
    end
    if direction.x ~= 0 and wallX then
      for _, tx in ipairs({0, 12}) do
        local distance = (tx - p.x) / direction.x
        local y = p.y + direction.y * distance
        hit(distance, y >= frontY + slope * (tx - 6) and y <= 8)
      end
    end
    return best
  end
  return function() return rays end
end

mockCollision(7, 0.3, 0.06, true)
local onlyCategory = setmetatable(poi('p', 6, 1), {__index = function(_, key)
  assert(key ~= 'name' and key ~= 'label', 'placement read a mapped name')
end})
local signs = placement.place(api, {onlyCategory}, buildings, pose, labels)
assert(#signs == 1)
close(signs[1].x, 6)
close(signs[1].y, 0.292)
close(signs[1].z, 3.15)
close(signs[1].dx, 1 / math.sqrt(1 + 0.06 * 0.06))
close(signs[1].dy, 0.06 / math.sqrt(1 + 0.06 * 0.06))
close(signs[1].width, 0.30 * #labels.bakery[1] + 0.8)
assert(signs[1].category == 'bakery' and signs[1].variant == 1 and signs[1].label == nil)

local distantPose = {x = -286, y = -5, z = 0, alt = 0}
signs = placement.place(api, {poi('far', 6, 1, 'bakery', 2)}, buildings, distantPose, labels)
assert(#signs == 1 and signs[1].variant == 2, 'places 292 m away with loaded walls can get signs')
close(signs[1].width, 0.30 * #labels.bakery[2] + 0.8)
distantPose.x = -295
assert(#placement.place(api, {poi('too-far', 6, 1)}, buildings, distantPose, labels) == 0)

mockCollision(3.0, 0, 0, true)
signs = placement.place(api, {poi('p', 6, 1)}, buildings, pose, labels)
assert(#signs == 1)
close(signs[1].z, 2.55)

mockCollision(8, 0, 0, true)
local road = {drivability = 1}
map = {
  findClosestRoad = function() return 'a', 'b' end,
  getMap = function() return {nodes = {
    a = {pos = vec3(-8, 13, 0), links = {b = road}},
    b = {pos = vec3(20, 13, 0)},
  }} end,
}
signs = placement.place(api, {poi('p', 6, 1)}, buildings, pose, labels)
assert(#signs == 1)
close(signs[1].y, 8.008)
close(signs[1].dx, -1)
road.drivability = 0
signs = placement.place(api, {poi('p', 6, 1)}, buildings, pose, labels)
close(signs[1].y, -0.008)
map = nil

signs = placement.place(api, {poi('p', 4, 1), poi('p2', 8, 1), poi('p3', 3.9, 1),
                              poi('p2', 10, 1)}, buildings, pose, labels)
assert(#signs == 2)
assert(signs[1].id == 'p' and signs[2].id == 'p2')
assert(signs[1].category == signs[2].category)
local room = math.abs(signs[2].x - signs[1].x) - (signs[1].width + signs[2].width) / 2
assert(room >= 0.349)

signs = placement.place(api, {poi('p', 6, 1), poi('different-category', 6.05, 1, 'cafe')}, buildings, pose, labels)
assert(#signs == 2, 'nearby pins for different business categories can coexist')
assert(#placement.place(api, {poi('undefined-category', 6, 1, 'unlisted')}, buildings, pose, labels) == 0)

local shared = {buildings[1], rect('s', 0, -6, 12, 0)}
signs = placement.place(api, {poi('p', 6, 1)}, shared, pose, labels)
assert(#signs == 1 and signs[1].y > 0)
assert(#placement.place(api, {poi('outside', 6, -1, 'cafe')}, buildings, pose, labels) == 0)
assert(#placement.place(api, {poi('p', 6, 1)}, {rect('bad', 0, 0, 12, 8),
  {id='bad2', outline={{0,0}, {0,12}, {8,12}, {nil,0}, {0,0}}, class='retail'}}, pose, labels) == 1)
assert(#placement.place(api, {poi('p', 6, 1)},
  {{id='bad2', outline={{0,0}, {0,12}, {8,12}, {nil,0}, {0,0}}, class='retail'}}, pose, labels) == 0)

mockCollision(0, 0, 0, true)
assert(#placement.place(api, {poi('p', 6, 1)}, buildings, pose, labels) == 0)

local rays = mockCollision(0, 0, 0, true)
local many = {}
for i = 1, 100 do many[i] = poi('p' .. tostring(i), 6, 1) end
assert(#placement.place(api, many, buildings, pose, labels) == 0 and rays() == 512)

local complex = {id = 'many-walls', outline = {}, class = 'commercial'}
for i = 0, 190 do
  local angle = i * 2 * math.pi / 190
  complex.outline[#complex.outline + 1] = {100 * math.sin(angle), -160 + 100 * math.cos(angle)}
end
rays = mockCollision(7, 0, 0, true)
local approaching = {x = -140, y = 0, z = 0, alt = 0}
signs = placement.place(api, {poi('failed-facade', -160, 0), poi('available', 6, 1)},
                        {complex, buildings[1]}, approaching, labels)
assert(#signs == 1 and signs[1].id == 'available' and rays() <= 64,
       'one failed high-complexity footprint cannot spend the other places’ ray budget')
print('Storefront façade placement passed')
