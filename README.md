# BeamNG.Earth Business Signs

Business Signs is a game mod that adds street-facing signs to mapped shops, restaurants, pharmacies, town halls, police stations, hospitals, and other places. It uses BeamNG.Earth's nearby Places and Buildings data and places signs on building walls that have loaded in the game.

## Install

Use **BeamNG.Earth v1.10.1-beta** or a later version with the Places and Buildings add-on API. Close BeamNG.drive, then replace the Business Signs ZIP in your active `mods` folder with the game-mod ZIP linked in the release notes. Keep it zipped and leave one copy of Business Signs in that folder. Start the game with your regular BeamNG.Earth launcher. [Download the game mod](https://github.com/wyo-backroads/Beamngearth-Business-Signs/releases/latest)

If the release links to the ZIP in its notes, use the manual installation above. BeamNG.Earth's **Add from GitHub** requires an attached release asset.

In **Freeroam → BeamNG.Earth**, drive along a commercial street with 3D buildings enabled. Overture Places supplies the locations and categories. Each business type has 20 fictional sign names in each of the add-on's 50 supported language variants. Nearby businesses of the same type get different names while choices are available. Public buildings use their local category labels. Roboto Condensed Bold is the main sign font, with Noto as a fallback.

Signs can appear up to 300 m away once BeamNG.Earth has sent the building outline and loaded the wall's collision mesh. While driving, the add-on looks ahead along your direction of travel to find buildings earlier.

## If signs are missing

Confirm Business Signs is active in BeamNG.drive's Mods Manager. The `businessSigns` entries in `beamng.log` identify the loaded version and any renderer errors. In the game engine Lua console, run `dump(extensions.beamngBusinessSigns.status())` to see whether the add-on received nearby places and building outlines and how many signs it placed.

## Remove

Disable or remove Business Signs in BeamNG.drive's Mods Manager. If you installed the old v0.1.0 companion server, close it and use its `Uninstall.cmd` before returning to your regular BeamNG.Earth launcher.

## Build

```sh
python3 tools/build_game_mod.py
```

The build writes the game ZIP to `dist/`. Game code lives under `mod/`.
