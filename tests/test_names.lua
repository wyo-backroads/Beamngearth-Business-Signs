package.path = 'mod/lua/ge/extensions/?.lua;' .. package.path
local names = require('businessSigns/names')

local function row(id, lon, lat, category)
  return {id = id, category = category or 'bakery', lat = lat or 0, lon = lon or 0}
end

local dense, reversed = {}, {}
for i = 1, 24 do
  local id = string.format('shop-%02d', i)
  dense[i] = row(id, i * 0.00001)
  reversed[25 - i] = row(id, i * 0.00001)
end
assert(names.assign(dense) == dense)
names.assign(reversed)
local firstTwenty = {}
for i, place in ipairs(dense) do
  assert(place.id == string.format('shop-%02d', i), 'nearest-first order must survive allocation')
  assert(place.variant >= 1 and place.variant <= 20)
  assert(place.variant == reversed[25 - i].variant, 'allocation must not depend on row order')
  if i <= 20 then
    assert(not firstTwenty[place.variant], 'avoid repeats while an alternative exists')
    firstTwenty[place.variant] = true
  end
end

local memory = names.new()
local west = row('u', 179.9998)
local east = row('a', -179.9998)
local westPreference = names.assign({row('u', 179.9998)})[1].variant
local eastPreference = names.assign({row('a', -179.9998)})[1].variant
assert(westPreference == eastPreference, 'antimeridian fixture needs two equal hash preferences')
names.assign({west}, memory)
names.assign({east}, memory)
assert(west.variant == westPreference and east.variant ~= west.variant, 'nearby choices survive separate queries')
local repeatEast, repeatWest = row('a', -179.9998), row('u', 179.9998)
names.assign({repeatEast, repeatWest}, memory)
assert(repeatEast.variant == east.variant and repeatWest.variant == west.variant, 'overlapping requests keep both choices')
assert(names.assign({row('p', 0, 0, 'police')}, memory)[1].variant == 1)

for batch = 1, 10 do
  local rows = {}
  for i = 1, 120 do rows[i] = row(batch .. ':' .. i, 0, i / 100) end
  names.assign(rows, memory)
end
local saved = 0
for _ in pairs(memory.assignments) do saved = saved + 1 end
assert(saved == 1024 and not memory.assignments['bakery\0u'], 'long drives evict least recently seen entries')

print('business sign variant tests passed')
