local places = dofile('mod/lua/ge/extensions/businessSigns/places.lua')

local requested = {}
for _, category in ipairs(places.categories) do requested[category] = true end
assert(#places.categories <= 32)
for _, category in ipairs({'group:shop', 'bakery', 'pharmacy_and_drug_store', 'bar', 'grocery_store',
                          'town_hall', 'police_station', 'hospital'}) do
  assert(requested[category], 'missing category request: ' .. category)
end
assert(not requested['group:food'] and not requested.government_office)

local function row(id, category, name, open)
  return {id = id, category = category, name = name, open = open, lat = 48.85, lon = 2.35}
end

local rows = {
  row('b', 'casual_eatery', '  Boulangerie\n Saint-Honoré '),
  row('p', 'pharmacy_and_drug_store', 'Pharmacie du Marché', 'open'),
  row('j', 'government_office', '市役所'),
  row('a', 'police_station', 'Policía municipal'),
  row('h', 'hospital', 'مستشفى المدينة'),
  row('s', 'food_and_beverage_store', 'Supermarché Central'),
  row('g', 'grocery_store', 'Alimentación Sol'),
  row('r', 'books_music_and_video_store', 'Librairie espagnole'),
  row('u', 'bar', 'Le Pont'),
  row('u2', 'pub', 'Real Pub'),
  row('f', 'fast_food_restaurant', 'Comida rápida'),
  row('b', 'bakery', 'Duplicate ID'),
  row('c1', 'bakery', 'Old bakery', 'closed'),
  row('c2', 'bakery', 'Closed this month', 'temporarily_closed'),
  row('c3', 'bakery', 'Former bakery', 'permanently_closed'),
  row('o', 'online_store', 'Online retailer'),
  row('v', 'virtual_store', 'Online only'),
  row('x', 'gas_station_store', 'Fuel pumps'),
  row('i', 'corporate_office', 'Unrelated office'),
  row('n', 'bakery', '\t\n '),
  row('', 'hospital', 'No ID'),
  {id = 'bad-lat', category = 'hospital', name = 'Invalid coordinates', lat = 99, lon = 0},
  {id = 'bad-lon', category = 'hospital', name = 'Invalid coordinates', lat = 0, lon = math.huge},
}

local found = places.filter(rows)
local expected = {'bakery', 'pharmacy', 'townhall', 'police', 'hospital', 'shop', 'supermarket', 'shop', 'bar', 'pub', 'fast_food', 'bakery'}
assert(#found == #expected)
for i, category in ipairs(expected) do assert(found[i].category == category, found[i].category) end
for _, place in ipairs(found) do assert(place.name == nil and place.label == nil) end
assert(found[#found].id == 'n', 'accept categorized places even when the API row has no usable name')
assert(found[4].id == 'a' and found[4].lat == 48.85 and found[4].lon == 2.35)
assert(#places.filter(nil) == 0)
print('Storefront Places filtering passed')
