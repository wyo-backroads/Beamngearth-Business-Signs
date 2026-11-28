# BeamNG.Earth Storefront Signs

Storefront Signs adds street-facing signs to mapped businesses and public buildings in BeamNG.Earth. It covers bakeries, pharmacies, cafés, bars, restaurants, supermarkets, other shops, town halls, police stations, and hospitals. Signs use mapped local names where the bundled fonts support them, with translated category labels as a fallback. The signs are generated with nearby 3D buildings and use simple panels and lettering.

## Install and play

This preview is built for **BeamNG.Earth v1.10.1-beta** on 64-bit Windows and Linux. Run that version's launcher once to install its game mod. Use 64-bit Python 3.10 or newer with `pip` and internet access for setup. [Matching BeamNG.Earth release](https://github.com/TecnaGamer/BeamNG.Earth/releases/tag/v1.10.1-beta) · [Python downloads](https://www.python.org/downloads/)

1. Download and extract `BeamNG-Earth-Storefront-Signs-Installer.zip`. [GitHub release](https://github.com/wyo-backroads/Beamngearth-Business-Signs/releases/tag/v0.1.0)
2. Close the regular BeamNG.Earth launcher. On Windows, run `Install.cmd`. On Linux, run `python3 addon.py install` from the extracted directory.
3. Run `Play.cmd` in the same directory on Windows, or `python3 addon.py play` on Linux. Leave its server window open.
4. Start BeamNG.drive normally and choose **Freeroam → BeamNG.Earth**. Drive past street-level shops to see their signs.

Installation uses a separate companion server and download cache. It uses your installed BeamNG.Earth game mod and checks its version at install and launch. If you use a custom BeamNG.drive user folder, pass `--user-dir "path to your user folder"` to the installer. The installer also accepts `--overture-only` to skip the optional direct OpenStreetMap lookup.

If BeamNG.Earth is missing from Freeroam after a game update, re-enable the mod in BeamNG.drive's Mods menu.

## Uninstall

Close the add-on server window and run `Uninstall.cmd` on Windows or `python3 addon.py uninstall` on Linux. This removes the add-on's server, Python environment, and cache. Start the normal BeamNG.Earth launcher to return to your usual setup.

## Map and language coverage

The first pass uses Overture Places. The add-on also checks OpenStreetMap US Layercake for `shop`, `amenity`, and `healthcare` tags. When a background download delivers relevant places, the nearby affected tiles update. Placement needs a matching rendered building and a clear façade, so coverage depends on the local mapping. The category catalog includes 50 language variants. Local variants and scripts depend on the map's names and the bundled fonts.

Map data © OpenStreetMap contributors via OpenStreetMap US Layercake, ODbL. Overture Places attribution and the font licenses are included in the installer. [OpenStreetMap attribution](https://www.openstreetmap.org/copyright) · [Layercake datasets](https://layercake.openstreetmap.us/layers/)

## Build from source

Use a clean checkout of the pinned `v1.10.1-beta` tag. For a sparse checkout, include `server/`, the root Python files, `mod/beamng_earth/lua/ge/extensions/beamngEarth/core.lua`, and `mod/beamng_earth/ui/ui-vue/mods/beamngEarth/maplayers.js`. The build applies the feature patch to a temporary copy and writes the installer ZIP to `dist/`.

```sh
python3 tools/build_release.py /path/to/BeamNG.Earth
```
