package.path = 'mod/lua/ge/extensions/?.lua;' .. package.path
local available = false
local chosenVariant
package.loaded['businessSigns/text'] = {
  ready = function() return available, 'waiting for lettering' end,
  plan = function(category, language, variant)
    assert(category == 'shop' and language == 'en')
    chosenVariant = variant
    return {width = 4, height = 4, rects = {{0, 0, 4, 4}}}
  end,
}

local files, objects = {}, {}
local writes, failed = 0, false
FS = {
  directoryExists = function() return true end,
  fileExists = function(_, path) return files[path] ~= nil end,
  removeFile = function(_, path) files[path] = nil end,
}
function writeFile(path, contents)
  if failed then return false end
  writes = writes + 1
  files[path] = contents
end
function vec3(x, y, z) return {x, y, z} end
function loadJsonMaterialsFile()
  objects.bneBusinessSigns_ink = {}
end
scenetree = {
  MissionGroup = {addObject = function() end},
  findObject = function(name) return objects[name] end,
}
function createObject(class)
  local object = {children = {}}
  function object:setField(key, _, value) self[key] = value end
  function object:setPosition() end
  function object:registerObject(name)
    if class == 'TSStatic' then assert(self.collisionType == 'None') end
    self.name = name
    objects[name] = self
    return true
  end
  function object:addObject(child) self.children[#self.children + 1] = child end
  function object:delete()
    if self.name then objects[self.name] = nil end
    for _, child in ipairs(self.children) do child:delete() end
  end
  return object
end

local renderer = require('businessSigns/renderer')
local version = require('businessSigns/version'):gsub('[^%w]', '_')
local folder = '/temp/beamngBusinessSigns_' .. version .. '/'
local originalShape = '/temp/beamngBusinessSigns/boards_1_1.dae'
local signs = {{id = 'shop', label = 'Actual Business Name', category = 'shop', language = 'en', variant = 1,
  x = 10, y = 20, z = 30, dx = 1, dy = 0, width = 3, height = 1}}

files[originalShape] = '<old mesh>'
local ok, why = renderer.replace(signs)
assert(not ok and why == 'waiting for lettering' and writes == 0)
available = true
assert(renderer.replace(signs) and writes == 1 and files[folder .. 'boards_1_1.dae'])
assert(chosenVariant == 1)
assert(files[originalShape] == '<old mesh>', 'a new version must not reuse the old mod mesh path')

signs[1].label = 'Different Actual Business Name'
assert(renderer.replace(signs) and writes == 1, 'mapped names do not affect fictional signs')
signs[1].variant = 2
local compiled = '/temp' .. folder:lower() .. 'boards_2_1.cdae'
files[compiled] = '<stale compiled mesh>'
assert(renderer.replace(signs) and writes == 2 and files[folder .. 'boards_2_1.dae'])
assert(chosenVariant == 2, 'a variant change must replace the existing mesh')
assert(not files[compiled], 'reusing a bank must remove the compiled shape in BeamNG’s cache')

failed = true
signs[1].x = 30
assert(not renderer.replace(signs))
local previous = 'BeamNGBusinessSignsBoard_' .. version .. '_2_1'
assert(objects[previous], 'preserve the displayed mesh if replacing it fails')
renderer.clear()
assert(not objects[previous] and not files[folder .. 'boards_2_1.dae'])
print('Renderer recovery preserves mounted and versioned meshes')
