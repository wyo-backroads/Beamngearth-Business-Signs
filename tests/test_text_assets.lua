local now = 10
local originalTime = os.time
os.time = function() return now end

local text = dofile('mod/lua/ge/extensions/businessSigns/text.lua')
assert(not text.ready())

local shop = {width = 2, height = 1, rects = {{0, 0, 2, 1}}}
local localShop = {width = 3, height = 2, rects = {{0, 0, 3, 2}}}
local assets = {
  headings = {labels = {en = {shop = 'Local Shop'}, ja = {shop = '町の商店'}},
    shapes = {['Local Shop'] = shop, ['町の商店'] = localShop}},
  countries = {names = {Japan = 'ja'}, codes = {JP = 'ja'}, regions = {}},
}

local reads = {}
local mounted = {}
function jsonReadFile(path)
  local name = path:match('/([^/]+)%.json$')
  reads[name] = (reads[name] or 0) + 1
  if mounted[name] then return assets[name] end
  if name == 'headings' then return {} end
  return nil
end

for _ = 1, 10 do
  assert(not text.ready())
  assert(text.plan('shop', 'en') == nil)
  assert(text.language('Japan') == 'en')
end
assert(reads.headings == 1 and reads.countries == 1)

mounted.headings, mounted.countries = true, true
now = 11
assert(not text.ready())
assert(reads.headings == 1)
now = 12
assert(text.ready())
assert(text.language('Japan') == 'ja')
assert(text.labels('ja').shop == '町の商店')
assert(text.plan('shop', 'en') == shop and text.plan('shop', 'ja') == localShop)
assert(text.plan('shop', 'unsupported') == shop)
assert(text.plan('Actual Business Name', 'en') == nil)
assert(reads.headings == 2 and reads.countries == 2)

now = 30
assert(text.ready() and text.language('JP') == 'ja')
assert(reads.headings == 2 and reads.countries == 2 and reads.glyphs == nil)
os.time = originalTime
print('Text assets retry after the ZIP mounts and cache successful reads')
