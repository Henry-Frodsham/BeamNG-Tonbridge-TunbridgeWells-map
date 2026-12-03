# BeamNG top-down capture mod

`lua/ge/extensions/tw/capture.lua` is a tiny GE extension used by `game_capture.py`. Copy this folder's `lua/` into
`%LOCALAPPDATA%\BeamNG\BeamNG.drive\current\mods\unpacked\tw_capture\` (the extension name `tw_capture` maps to
`tw/capture.lua`). It does nothing unless the game is started with `-onLevelLoad_ext tw_capture` and
`<user>/tw_capture/jobs.json` exists. Only vanilla APIs are used (core_camera free camera, core_orthoCamera,
screenshot.createScreenshotTracked).
