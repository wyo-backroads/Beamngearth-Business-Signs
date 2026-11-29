-- Fictional category labels are shaped at build time, including scripts with contextual shaping.
local M = {}

local assetRoot = '/art/businessSigns/'
local data, nextRead = {}, {}
local retrySeconds = 2
local countryNames

local function validAsset(name, result)
  if type(result) ~= 'table' then return false end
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
  if not asset('headings') then return false, 'sign lettering is not ready' end
  return true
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

function M.labels(language)
  local headings = asset('headings')
  return headings and (headings.labels[language] or headings.labels.en)
end

function M.plan(category, language)
  local headings = asset('headings')
  if not headings then return nil end
  local labels = headings.labels[language] or headings.labels.en
  return headings.shapes[labels[category]]
end

return M
