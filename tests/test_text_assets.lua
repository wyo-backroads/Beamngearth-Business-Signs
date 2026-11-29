local now = 10
local originalTime = os.time
os.time = function() return now end

local text = dofile('mod/lua/ge/extensions/businessSigns/text.lua')
assert(not text.ready())

local shop = {width = 2, height = 1, rects = {{0, 0, 2, 1}}}
local localShop = {width = 3, height = 2, rects = {{0, 0, 3, 2}}}
local alternate = {width = 4, height = 2, rects = {{0, 0, 4, 2}}}
local assets = {
  en = {labels = {shop = {'Local Shop', 'Cedar Lane Shop'}},
    shapes = {['Local Shop'] = shop, ['Cedar Lane Shop'] = alternate}},
  ja = {labels = {shop = {'町の商店'}}, shapes = {['町の商店'] = localShop}},
  countries = {names = {Japan = 'ja'}, codes = {JP = 'ja'}, locales = {en = true, ja = true}, regions = {}},
}

local reads = {}
local mounted = {}
function jsonReadFile(path)
  local name = path:match('/([^/]+)%.json$')
  reads[name] = (reads[name] or 0) + 1
  if mounted[name] then return assets[name] end
  if name == 'en' then return {} end
  return nil
end

for _ = 1, 10 do
  assert(not text.ready())
  assert(text.plan('shop', 'en') == nil)
  assert(text.language('Japan') == 'en')
end
assert(reads.en == 1 and reads.countries == 1)

mounted.en, mounted.ja, mounted.countries = true, true, true
now = 11
assert(not text.ready())
assert(reads.en == 1)
now = 12
assert(text.ready())
assert(text.language('Japan') == 'ja')
assert(text.plan('shop', 'en') == shop and text.plan('shop', 'en', 2) == alternate)
assert(text.plan('Actual Business Name', 'en') == nil)
assert(reads.en == 2 and reads.countries == 2)
assert(text.labels('ja').shop[1] == '町の商店' and text.plan('shop', 'ja') == localShop)

now = 30
assert(text.ready('ja') and text.language('JP') == 'ja')
assert(reads.ja == 1 and reads.en == 2 and reads.countries == 2 and reads.glyphs == nil)
assert(text.plan('shop', 'unsupported') == shop and reads.en == 3)
os.time = originalTime
print('Text assets retry after the ZIP mounts and cache successful reads')
