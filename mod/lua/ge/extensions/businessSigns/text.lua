-- Game-side sign text. Names use compact glyph masks. Category headings are
-- whole lines shaped at build time, including scripts with contextual shaping.
local M = {}

local assetRoot = '/art/businessSigns/'
local alphabet = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_'
local value = {}
for i = 1, #alphabet do value[alphabet:byte(i)] = i - 1 end
local maxRects, maxChars = 384, 60
local data, nextRead = {}, {}
local retrySeconds = 2
local countryNames

local function validAsset(name, result)
  if type(result) ~= 'table' then return false end
  if name == 'glyphs' then return type(result['65'] or result[65]) == 'table' end
  if name == 'headings' then
    return type(result.labels) == 'table' and type(result.labels.en) == 'table' and type(result.shapes) == 'table'
  end
  return type(result.names) == 'table' and type(result.codes) == 'table' and type(result.regions) == 'table'
end

local function asset(name)
  if data[name] then return data[name] end
  if not jsonReadFile then return nil end
  -- An enabled mod can receive an update while its ZIP is still mounting.
  -- Retry failed reads without opening the same file for each nearby sign.
  local now = os.time()
  if nextRead[name] and now < nextRead[name] then return nil end
  nextRead[name] = now + retrySeconds
  local ok, result = pcall(jsonReadFile, assetRoot .. name .. '.json')
  if ok and validAsset(name, result) then
    data[name] = result
  end
  return data[name]
end

function M.ready()
  local glyphs, headings = asset('glyphs'), asset('headings')
  if not glyphs and not headings then return false, 'sign lettering files are not ready' end
  -- Include availability in the renderer cache key so fallback headings can be replaced by mapped names.
  return true, nil, (glyphs and 1 or 0) + (headings and 2 or 0)
end

local function trim(text)
  if type(text) ~= 'string' then return '' end
  return text:gsub('[%c%s]+', ' '):match('^%s*(.-)%s*$')
end

local function inside(points, x, y)
  local hit = false
  local x0, y0 = points[#points - 1], points[#points]
  for i = 1, #points, 2 do
    local x1, y1 = points[i], points[i + 1]
    if (y0 > y) ~= (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0 then
      hit = not hit
    end
    x0, y0 = x1, y1
  end
  return hit
end

function M.language(country, override, lat, lon)
  local requested = trim(override):lower():gsub('_', '-')
  local headings = requested ~= '' and asset('headings')
  if headings and headings.labels[requested] then return requested end
  local geo = asset('countries')
  if not geo then return 'en' end
  if not countryNames then
    countryNames = {}
    for name, code in pairs(geo.names) do countryNames[trim(name):lower()] = code end
  end
  local name = trim(country)
  local match = geo.codes[name:upper()] or countryNames[name:lower()]
  -- The status bar name can lag just after teleporting. If it is missing,
  -- prefer a coarse country outline to guessing a language from the UI.
  if match then return match end
  if type(lat) == 'number' and type(lon) == 'number' then
    for _, region in ipairs(geo.regions) do
      if lon >= region[2] and lon <= region[4] and lat >= region[3] and lat <= region[5]
          and inside(region[6], lon, lat) then
        return region[1]
      end
    end
  end
  return 'en'
end

local function codepoint(char)
  local a, b, c, d = char:byte(1, 4)
  if d then return (a - 240) * 262144 + (b - 128) * 4096 + (c - 128) * 64 + d - 128 end
  if c then return (a - 224) * 4096 + (b - 128) * 64 + c - 128 end
  if b then return (a - 192) * 64 + b - 128 end
  return a
end

local function addGlyph(rects, glyph, cursor)
  local dx, dy, packed = glyph[2] + cursor, glyph[3], glyph[4]
  for i = 1, #packed, 4 do
    local a, b, c, d = packed:byte(i, i + 3)
    rects[#rects + 1] = {value[a] + dx, value[b] + dy, value[c] + dx, value[d] + dy}
  end
end

local function namePlan(name)
  local glyphs = asset('glyphs')
  if not glyphs then return nil end
  local rects, cursor, count = {}, 0, 0
  local ellipsis = glyphs['8230'] or glyphs[8230]
  local spare = ellipsis and #ellipsis[4] / 4 or 0
  for char in name:gmatch('[%z\1-\127\194-\244][\128-\191]*') do
    local gap = char == ' ' or char == '\194\160' or char == '\227\128\128'
    local code = not gap and codepoint(char)
    local glyph = code and (glyphs[tostring(code)] or glyphs[code])
    if not gap and not glyph then return nil end
    if count >= maxChars or glyph and #rects + #glyph[4] / 4 > maxRects - spare then
      if ellipsis then addGlyph(rects, ellipsis, cursor) end
      break
    end
    if glyph then
      addGlyph(rects, glyph, cursor)
      cursor = cursor + glyph[1]
    else
      cursor = cursor + 5
    end
    count = count + 1
  end
  if #rects == 0 then return nil end

  local x0, y0, x1, y1 = math.huge, math.huge, -math.huge, -math.huge
  for _, rect in ipairs(rects) do
    x0, y0 = math.min(x0, rect[1]), math.min(y0, rect[2])
    x1, y1 = math.max(x1, rect[3]), math.max(y1, rect[4])
  end
  for _, rect in ipairs(rects) do
    rect[1], rect[2], rect[3], rect[4] = rect[1] - x0, rect[2] - y0, rect[3] - x0, rect[4] - y0
  end
  return {width = x1 - x0, height = y1 - y0, rects = rects}
end

function M.plan(name, category, language)
  name = trim(name)
  local plan = name ~= '' and namePlan(name)
  if plan then return plan end
  local headings = asset('headings')
  if not headings then return nil end
  local labels = headings.labels[language] or headings.labels.en
  return headings.shapes[labels[category]]
end

return M
