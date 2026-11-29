local now = 10
local originalTime = os.time
os.time = function() return now end

local text = dofile('mod/lua/ge/extensions/businessSigns/text.lua')
assert(not text.ready())

local shop = {width = 2, height = 1, rects = {{0, 0, 2, 1}}}
local assets = {
  glyphs = {['65'] = {1, 0, 0, '0011'}},
  headings = {labels = {en = {shop = 'SHOP'}, ja = {shop = 'SHOP'}}, shapes = {SHOP = shop}},
  countries = {names = {Japan = 'ja'}, codes = {JP = 'ja'}, regions = {}},
}

local reads = {}
local mounted = {}
function jsonReadFile(path)
  local name = path:match('/([^/]+)%.json$')
  reads[name] = (reads[name] or 0) + 1
  if mounted[name] then return assets[name] end
  if name == 'glyphs' then error('ZIP has not mounted') end
  if name == 'headings' then return {} end
  return nil
end

for _ = 1, 10 do
  assert(not text.ready())
  assert(text.plan('A', 'shop', 'en') == nil)
  assert(text.language('Japan') == 'en')
end
assert(reads.glyphs == 1 and reads.headings == 1 and reads.countries == 1)

mounted.headings, mounted.countries = true, true
now = 11
assert(not text.ready())
assert(reads.glyphs == 1)
now = 12
local ready, _, revision = text.ready()
assert(ready and revision == 2)
assert(text.language('Japan') == 'ja')
assert(text.plan('A', 'shop', 'en') == shop)
assert(reads.glyphs == 2 and reads.headings == 2 and reads.countries == 2)

now = 14
mounted.glyphs = true
ready, _, revision = text.ready()
assert(ready and revision == 3)
local named = text.plan('A', 'shop', 'en')
assert(named and named.width == 1 and named.height == 1 and #named.rects == 1)
assert(text.plan('店', 'shop', 'ja') == shop)
assert(reads.glyphs == 3 and reads.headings == 2 and reads.countries == 2)

now = 30
assert(text.ready() and text.language('JP') == 'ja')
assert(reads.glyphs == 3 and reads.headings == 2 and reads.countries == 2)
os.time = originalTime
print('Text assets retry after the ZIP mounts and cache successful reads')
