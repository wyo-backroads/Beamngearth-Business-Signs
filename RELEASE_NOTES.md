Business Signs v0.2.2 keeps Roboto Condensed Bold and fixes cases where signs could stay hidden after an update or while nearby map data was loading.

- Waits for nearby place and building results that are still loading.
- Retries loading lettering assets and uses a fresh mesh cache for this version.
- Reports the loaded version and the sign-loading stage in the game engine Lua console.

Close BeamNG.drive, replace the old Business Signs ZIP in the active `mods` folder, and restart with the regular launcher. Keep one copy of the ZIP. Requires BeamNG.Earth v1.10.1-beta or a later version with the Places and Buildings add-on API.
