# BeamNG.Earth Business Signs

Business Signs is a game mod that adds street-facing signs to mapped shops, restaurants, pharmacies, town halls, police stations, hospitals, and other places. It uses BeamNG.Earth's nearby Places and Buildings data and places signs on building walls that have loaded in the game.

## Install

Use **BeamNG.Earth v1.10.1-beta** or a later version with Add-ons. Start BeamNG.Earth as usual, then open **Pause → Mods → BeamNG.Earth → Add-ons → Add from GitHub**. Paste this repository's URL and click **Install** on the Business Signs card. [Repository](https://github.com/wyo-backroads/Beamngearth-Business-Signs)

You can also put `beamng-earth-business-signs.zip` in your BeamNG.drive `mods` folder as-is and restart the game. [Download the game mod](https://github.com/wyo-backroads/Beamngearth-Business-Signs/releases/latest)

In **Freeroam → BeamNG.Earth**, drive along a commercial street with 3D buildings enabled. Signs appear as nearby places and building walls load. Overture Places supplies mapped names and categories. The mod uses a localized category label if the bundled glyphs can't draw a mapped name. Businesses without a name in the Places API can't be placed by this add-on.

## Remove

Use **Turn off** or **Remove** on the add-on card. For a manual install, remove the ZIP from the game's Mods Manager. If you installed the old v0.1.0 companion server, close it and use its `Uninstall.cmd` before returning to your regular BeamNG.Earth launcher.

## Build

```sh
python3 tools/build_game_mod.py
```

The build writes the game ZIP to `dist/`. Game code lives under `mod/`. The earlier companion is available at the `v0.1.0` tag. [Legacy release](https://github.com/wyo-backroads/Beamngearth-Business-Signs/releases/tag/v0.1.0)
