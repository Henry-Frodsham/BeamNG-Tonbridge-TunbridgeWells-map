# AGENTS.md — handover notes for AI agents

Read this before touching the code. It is the accumulated working memory of the agents that built this generator:
what exists, how it fits together, what has been verified against the BeamNG engine, and what the maintainer expects.
Keep it current: when you learn something non-obvious (an engine fact, a data gotcha, a user preference), add it here
in the same pull request.

## Ground rules (from the maintainer)

1. **Never commit to `main`.** Work on a branch (`feature/…`, `fix/…`, `data/…`, `docs/…`) and open a pull request;
   the maintainer reviews and merges. See CONTRIBUTING.md.
2. **Vanilla BeamNG content only.** Reference textures/meshes/materials by their game paths; never copy game assets
   into the repo or the mod. Flat colours are made by tinting vanilla textures (`baseColorFactor`).
3. **Accuracy matters more than prettiness.** The maintainer uses the map to practise for the UK driving test: road
   markings, signs, signals and speed limits must match reality. Observed data > OSM tags > TSRGD rules. Never invent
   features you cannot verify (yellow boxes are only added where a photo shows one).
4. **Never replace the installed mod zip while BeamNG is running** — the game hot-reloads the half-copied zip and
   crashes. Check `tasklist | findstr BeamNG.drive.exe` first; copy to `*.zip.tmp`, then rename. If the game is open,
   wait for it to close (a background loop polling tasklist works).
5. **Secrets**: the Mapillary token lives in `mapillary_token.txt` (git-ignored). Never print it into code, logs, docs,
   commits or memory files.
6. User preferences learned so far: no unsurfaced ("dirt") roads anywhere — every road is paved; off-road land is not
   driven, so filling it with realistic clutter (houses at dead ends, fences, gates) is welcome; the maintainer prefers
   that work is done rather than discussed, and checked with measurements/renders before being reported.
7. You (the agent) have never driven the map. Say what you verified (scripts, renders) vs. what needs in-game testing.

## Layout

| File | Role |
|---|---|
| `build3.py` | **The level builder** (~4k lines, one big `main()`): terrain, roads, bridges, water, buildings, vegetation, writes the BeamNG level and zips it. `--clip x0,y0,x1,y1` for small test builds. |
| `osm_extract.py` | Geofabrik `kent` + `east-sussex` PBFs (`cache3/pbf/`) -> Overpass-style JSON layers in `cache3/` |
| `fetch3.py lidar` / `lidar.py` | EA LIDAR 1 m tiles (DTM, first-return FZ, last-return LZ) -> `cache3/grid_{dtm,lz,fz,veg}.npy` on the 2 m terrain grid |
| `inspire.py` | HM Land Registry INSPIRE parcels -> `cache3/parcels.json` (level coords) |
| `fetch_mapillary.py` | Mapillary map features (all classes, positions) -> `cache3/mapillary.json` |
| `fetch_mapillary_detail.py [--objects]` | signs/markings (or street furniture) **with the camera poses of every image** -> `cache3/mapillary_detail.json` / `mapillary_objects.json` |
| `road_widths.py` | LIDAR kerb-to-kerb width + centreline offset per OSM way -> `cache3/road_widths.json` (DTM) and `rw_lz25.json` (LZ 25th percentile) |
| `corridor_widths.py` | public corridor width between Land Registry parcels per OSM way -> `cache3/corridor_widths.json` (town-street widths where LIDAR loses the kerb) |
| `find_boxes.py` | ranks junctions by yellow-pixel lattice in Mapillary photos -> `cache3/box_candidates.json` (a human/agent must look at the photos; confirmed boxes go in `data/box_junctions.json`) |
| `uk_signs.py` | pure geometry: stroke font, UK sign faces (TSRGD shapes), carriageway glyphs (arrows, give-way triangle, roundels, hump triangles) |
| `uk_road.py` | markings + signs + speed limits + traffic calming + Mapillary denoising (`refine_mapillary`) + yellow boxes |
| `streetscape.py` | Catmull-Rom centreline densification; unified carriageway/kerb/pavement surface (shapely, per 512 m tile) |
| `walkways.py` | footpaths, steps, footbridges, path barriers; property boundaries from INSPIRE parcels |
| `furniture.py` | street furniture at Mapillary/OSM positions; road wear decals; gullies/manholes |
| `overrides.py` | hand corrections from the review tool, `data/overrides.json` � **top authority**: erase polygons are checked inside `uk_road.paint_line` / `ground` / `sign` and `parking_sites`; added paint (TSRGD presets in `PAINT_STYLES`) and signs (Mapillary face names, `uk_signs.FACE_TABLE`) are placed by `uk_road.apply_overrides` at the end of `uk_road.build`; moved OSM nodes (`nodes`, applied to every element in `build3.load`, so junctions stay joined and the LIDAR centreline shift is skipped for those roads) and per-way kerb-to-kerb widths (`widths`, applied after every measured width) |
| `review/serve.py` + `review/index.html` | local review tool (http://127.0.0.1:8765): aerial photo + everything the build painted/placed (`cache3/review/t_<ix>_<iy>.json`, written by `build3.dump_review` from `uk_road.REVIEW`), road width bands, parking spots; erase / draw paint / place sign / note tools write `data/overrides.json`; squares marked reviewed are tracked there too |
| `parking_detect.py` | parked cars seen in the aerial photo along both kerbs of town roads -> `cache3/parking_obs.json` (`--debug X Y` draws the runs over the photo) |
| `inference.py` | common-sense cleanup rules applied on top of every source (user request 2026-12-03: "use your own inference"): sign de-duplication / contradiction removal / stacking (`resolve_signs`; signs are queued in `uk_road.sign` and drawn by `uk_road.flush_signs`), STOP signs only on a minor junction arm (`plausible_stops`; kept ones turn the junction into a stop junction), give way lines along the major kerb (`giveway_geometry`), double yellows that carry on across driveways / piece joints with short gaps filled (`yellow_lines`), yellow boxes inside the kerbs and snapped to whole lanes (`fit_box`). Parking sanity (kerb snap, room to pass, no pinch points, no bends) is `parking_sites.sensible`. Crossings: `zebra_ok` (OSM "uncontrolled"/"marked" is usually a dropped kerb in the UK: zebra only if OSM says zebra or the aerial photo shows the stripes, `zebra_stripes`), `signal_crossing_ok` (signal crossing dropped where Mapillary drove past and saw no lights) |
| `mod_files/` | hand-written files packed into the mod zip as-is: the in-game F1 issue reporter (`lua/ge/extensions/tw/issues.lua`, extension `tw_issues`; action `tw_reportIssue` in `lua/ge/extensions/core/input/actions/tw_issues.json`; `settings/inputmaps/keyboard_tw_issues.diff` binds F1 and removes the default F1 help binding). Reports land in `<BeamNG user folder>/tw_issues/issues.json` + `issue_<id>.jpg`; `overrides.import_ingame_issues` (run by the review tool, or `python overrides.py --import-issues`) turns them into notes - treat them like any open note |
| `structures.py` | bridges a car can use: 5.1 m headroom under every deck that crosses a road (`raise_for_headroom`; road maxheight tags respected), parapets left out where they would stand on another road at deck level (`parapet_runs`: slip roads merging on the A26 bridge at Morleys), footbridges not hung over a road they run beside (`alongside_mask`). Refuge / splitter islands are `uk_road.refuge` (OSM crossing:island / traffic_calming=island + Mapillary keep-left signs) |
| `parking_sites.py` | kerbside parking spots -> `levels/tunbridge_wells/city.sites.json` for the game's parked-traffic system (photo runs + OSM `parking:*`, minus 10 m junction mouths, yellow paint, glyphs, override erases) |
| `fetch_os_ngd.py` | OS NGD "Road Track Or Path" surveyed carriageway polygons (needs `os_api_key.txt`; premium licence � must not reach the public repo/zip). Fetched only, not yet used by the build |
| `fetch_dtro.py` / `dtro.py` | Kent County Council's legal traffic orders from DfT D-TRO (needs `dtro_credentials.json`, git-ignored: `client_id`/`client_secret` of a D-TRO consumer app; token from `POST https://dtro.dft.gov.uk/v1/oauth-generator` with HTTP basic auth, `POST /v1/search` pages of <= 50, `GET /v1/dtros/{id}`). `python fetch_dtro.py` -> `cache3/dtro.json` (provisions in the map, level metres). The build uses them as the top authority after hand overrides: no-waiting lines ARE the yellow lines (any time = double, timed = single; every line is a 2-point chord, so long ones follow the named street between its two ends - `dtro._follow`), legal parking bays feed the parked-car spots, speed limit polygons set `p.mph` (named-street order beats an area zone, then the lowest). Place names carry a ' - side of road: ...' suffix (`dtro.street`). One-way orders agree with OSM (60/66 checked); kerbside 'no stopping' (clearways, crossing zig-zag zones, access H-bars), loading bans, banned turns, width/weight limits are fetched but not yet drawn |
| `lidar_paint.py` | road-paint intensity images from EA NLP point clouds (`cache3/lidar_pc/*.laz` -> `cache3/lidar_int/`), shown as a review-tool background. Needs `laspy[lazrs]`; not yet run on real data |
| `regulations.py` / `osm_restrictions.py` | OSM stop / give-way nodes resolved to the approach they stand on (they sit mid-way, not on the junction node); banned turns, no entry, width / weight / height limits from Kent's orders + OSM turn restrictions (`cache3/restrictions.json`) as signs |
| `lanes.py` | with-flow bus lanes from Kent's orders (paint, centre line moved over, AI kept out) and OSM on-road cycle lanes. The order's chord runs with the traffic, lane on its LEFT (seen from the air on St John's Road) |
| Street photo survey: `fetch_mapillary_images.py` -> `photo_frames.py` -> `photo_segment.py` (GPU) -> `photo_lines.py` -> `road_observations.py` | every usable Mapillary photo (26k) segmented and measured: kerb-to-kerb width, centre line type (none / centre / hazard / double white with its solid side), edge lines -> `cache3/survey/observed.json`. `photo_lines.py` resumes; delete `lines.json` + `horizons.json` after changing `measure()`. Runs in its own environment (torch, transformers, opencv), not needed to build |
| `observed.py` | looks the survey up while building: widths (photo > LIDAR + 0.4 m > same road nearby > measured class median), centre line classes, edge lines. Rules only fill in where there is no photo |
| `fetch_mapillary_detail.py --signs`, `fetch_mapillary_signs.py`, `read_signs.py` -> `data/sign_labels.json` | the ~3,100 signs Mapillary could not name: crops, first guess by SigLIP 2, then every crop looked at. The label file is what the build uses |
| `direction_signs.py` + `data/direction_signs.json` | direction signs: every sign's wording, arrows and colours written down by eye from its photo as a one-line spec (syntax in the module docstring), drawn as flat polygons (`face(spec, capital height)`), placed after all other signs (`place`). `fetch_direction_signs.py` (needs `mapbox_vector_tile`, run it in the photo-survey environment) downloads the crops; `refine_direction_signs.py` (same environment) corrects the positions from the sight lines and picture size in every photo. Add or fix a sign by editing its line in the JSON file |
| `cycle_boxes.py` + `data/cycle_boxes.json` | advanced stop lines at signals (cycle box, lead-in lane, red surface), only where a photo shows one. The vehicles' stop line and the AI's stop point move behind the box; the signal stays at the front line; lane arrows are kept behind it |
| `bumps.py`, `signs_qa.py`, `render_top.py` | QA (see below) |
| `count_tags.py`, `scan_tags.py`, `kerbtest.py` | one-off data exploration helpers |
| `vendor/` | small JSON configs derived from vanilla levels (tree forest items + material defs, groundcover, waterblock template, tree heights) |
| `legacy/` | v1/v2 builder (`build.py`, `fetch.py`) and a v3 snapshot — not used |

Data lives in `cache3/` (~5 GB, git-ignored). Build output in `build/` and `*.zip` (git-ignored).

## Coordinates

- Level origin = British National Grid E 558500, N 142600 (OSTN15 via pyproj, network grids enabled). Level x = east,
  y = north, metres. `proj(lat, lon)` in build3 applies the OSM->LIDAR registration shift (measured, ~16 cm).
- Terrain: 8192² vertices, 2 m spacing, origin −8192 (so ±8192 m). Vertex (i, j) at x = −8192 + 2i, y = −8192 + 2j.
  `.ter` v9 heightmap is indexed `[y][x]` with y north (verified against vanilla). 8192 terrain loads fine in-game.
- `px_index(x, y)` -> (j, i) for the 2 m grids. INSPIRE parcels are already BNG: level = E − 558500, N − 142600.

## Build pipeline inside `build3.py main()` (order matters)

1. Load LIDAR grids, parcels; register OSM buildings against LIDAR roofs (shift).
2. `build_pieces` (roads split at shared nodes) -> `streetscape.densify_pieces` (smooth 3 m centrelines; `p.nids`
   stay aligned with `p.pts`, `None` for inserted vertices) -> LIDAR widths/centreline shifts -> Mapillary load +
   `refine_mapillary` -> `resolve_speeds` -> barriers close road pieces to AI.
3. Landuse/water parse, bridge decks (`make_deck` from LZ), **deck extension** where OSM bridge ways are too short,
   node heights, approach ramps that follow LZ until the DTM is trustworthy, `solve_road_profiles` (Whittaker smoother
   over the whole network), `flatten_corridors` (inverse-distance blending), deck cut-under, abutment pads, roundabout
   islands, lake/river carving (roads protected), water blocks (every channel pixel owned by one block).
4. Quantise terrain, `hs()` = final terrain height; `finish_deck`; layer painting; LIDAR building detection; dead-end
   houses/gates.
5. Road decals (with AI fields), traffic signals (`build_signals`), `uk_road.build` (markings/signs/boxes/humps),
   furniture + road wear, `streetscape.build` (pavements/kerbs), lamps, hedges/walls/fences, walkways + boundaries,
   railways, buildings, trees, then write terrain/meshes/materials/forest/scene/info.json and zip.

Full build ≈ 10 min (run it in the background); a `--clip` build of central Tonbridge ≈ 2–3 min.

## Verified BeamNG engine facts (don't re-derive; these cost real debugging)

- **Vanilla decal-road textures**: `decalroad/asphalt/AsphaltRoad_variation_01/*_o` (opacity) is an overlay mask
  (median 23/255) - a road using it is ~90 % transparent. Use `m_asphalt_02/t_road_asphalt2_o` (opaque) for any road.
  `m_asphalt_02/t_road_asphalt1_b` is beige (127,122,110) - tint it to grey. `tileable/tile/rooftiles/t_rooftiles_b` is
  near-white greyscale (231) meant to be tinted; `concrete/sidewalk1` is pale concrete (193). (Measured from the dds in
  content/assets/materials/*.zip.)
- **Some DecalRoads never generate geometry in-game** (no log entry): in v10/v11 most residential/service street decals
  in places (Judd Rd, TW centre side streets) did not draw, while others with identical material/settings did.
  Changing material, width, renderPriority, `regenerate()`, raising maxDecalCount, hiding meshes/terrain: no effect.
  Root cause not found. Workaround (v12): streetscape.py lays the whole kerb-to-kerb carriageway as a mesh in the
  decal-receiving `d` tiles, so a road surface exists regardless; decals (markings, wear) project onto it.
- **DecalRoads do not draw over meshes** (not with decalType "Visible Mesh" d-tiles, not with `overObjects: true`):
  since the carriageway mesh (v12+), every road marking must be a paint mesh (uk_road.paint_line /
  build3.paint_mesh, lift >= 0.04 above the road mesh at +0.006). Zebras, double yellows, edge lines and signal stop
  lines were converted; road-wear decals are now hidden under the mesh (cosmetic, candidates for removal).
- Generated TSStatics must use `collisionType: "Visible Mesh Final"`: with "Visible Mesh" every tile logs a
  performance warning and the level log (capped at 1001 entries) was full before anything else could be reported.
- **Mesh coordinates are written with 2 decimals** (`write_dae`), except materials `tw_sign_*` (4 decimals): sign faces are
  layers 4 mm apart, and at 1 cm the layers fell together (half a face hidden, strokes of letters missing). Anything
  else built from thin layers needs the same treatment.
- Top-down captures: distant forest trees are drawn as camera-facing impostor cards and vanish when looking straight
  down - judge tree cover from counts (LIDAR canopy vs crown area), not from overhead renders.

- **rotationMatrix** (TSStatic, WaterBlock, SpawnSphere, forest items): the three ROWS are the object's x, y, z axes in
  world space. (Verified from west_coast_usa `trafficlight_city1.prefab` vs its `signals.json`.)
- **WaterBlock** surface = `position.z`; the box hangs below it.
- **Left-hand traffic**: `info.json` `"roadRules": {"rightHandDrive": true}`.
- **AI navgraph** (`lua/ge/map.lua`): DecalRoads with `drivability > 0`; default drivability of a decal is ≤ 0, so
  marking decals are not roads. With rightHandDrive the lane string is `'+'*lanesLeft .. '-'*lanesRight`, `'+'` = node
  order -> **one-way forward lanes go in `lanesLeft`**. Set `autoLanes: false` and `autoJunction: false` explicitly; road
  END nodes always merge with coincident ends, interior nodes never do. `speedLimit` is a string in m/s.
  `gatedRoad: true` for private roads.
- **Traffic signals**: the level's `signals.json` (instances at the stop line with `pos`/`dir`, controllers of type
  `lightsBasicEU`, sequences of phases) is what the AI obeys. Visible heads are TSStatics with the dynamic field
  `signalInstance: <instance name>`, `dynamic: true`, `useInstanceRenderData: true`; the vanilla head
  `/art/shapes/objects/trafficlight_city1.dae` has its lamps on object **+x** and needs a level material with
  `mapTo: "trafficlight"` (copied from west_coast_usa's definition).
- **Decals on meshes**: generated TSStatics use `decalType: "None"`; meshes that must show road decals (bridge decks,
  junction asphalt fills) go in the per-tile `*d.dae` shapes with `decalType: "Visible Mesh"`.
- Vanilla `/assets/meshes` foliage has no global materials; trees use east_coast_usa level copies with their material
  definitions copied into the level (`vendor/trees.json`).
- Renderer warns about >8192 material slots ("material cbv array exhausted"): it is a fallback, not a crash.
- Mapillary `aligned_direction` on signs = compass bearing the sign FACE points to (checked on no-entry signs).
- **AI navgraph on bridges**: `map.lua` builds AI paths from a DecalRoad's SUBDIVISIONS (`useSubdivisions`, the
  default), and DecalRoad node positions are projected onto the TERRAIN unless `overObjects` is set - a deck road's
  AI path dipped to the railway/stream under it and AI cars crawled or stuck on bridges. Deck decals set
  `overObjects: true` + `useSubdivisions: false` (verified in game: nodes on the deck, AI crosses at speed).
  Check with an in-game dump of `map.getMap().nodes` (mods/unpacked/tw_capture/.../tw/aitest.lua).
- BeamNG AI keeps to its lane centre and won't cross the centre line to pass a parked car: parked cars on two-way
  B roads and up are dropped where they reach into the AI's lane.
- Traffic islands the data misses go in `data/islands.json` (hand-confirmed x, y on the road): unclassified
  Mapillary sign posts on a centre line hint at islands but gave 17 candidates of which most were plain road.
- Groundcover (vendor/groundcover.json) grows on the `tw_grass` / `tw_field` terrain layers only; it pokes ~0.3 m
  through any road mesh lying just above such terrain (road edges, low decks) - asphalt/gravel layer there.
- **Blocking game input while an imgui text box is open**: `core_input_actionFilter` by action name does NOT catch
  vehicle actions (ignition, clutch, gears live in the vehicle's own action maps) - typed letters toggled the engine
  and cameras (F1 reports 2026-12-03). Mask every `*ActionMap` from `ActionMap:getList()` with
  `core_input_actionFilter.setActionMapPlayerMask(owner, name, 0)` and undo with `clearActionMapPlayerMasks(owner)`
  (the mechanism `gameplay/seatOccupants.lua` uses to take driving away from passengers).

- **After a BeamNG update** (seen 0.40.6 -> 0.41, 2026-12-23) the first launch moves loose files of the user folder
  (`tw_capture/`, `tw_issues/`) into `BeamNG.drive/<date>__v..__update_to_v../` and sets `disableModsAfterUpdate`, so no mod
  loads until the player re-enables them. That is the player's choice: do not flip it. Test with
  `BEAMNG_USERPATH=<empty folder>` for `game_capture.py` (put the zip in `current/mods/repo`, `tw_capture` in
  `current/mods/unpacked`; its first launch moves `jobs.json` away too - write it again).
- AI test cars spawned on a map node next to a traffic island stand on the island: start runs 50 m away.
- Hand-checked places where a photographed keep-left/right sign is NOT an island: `data/islands_rejected.json`.

## Data gotchas

- Public Overpass times out on this area -> use Geofabrik PBFs + pyosmium. Tunbridge Wells straddles Kent/East Sussex:
  both extracts are needed.
- EA LIDAR WCS works in 2 km tiles; HTTP 429s are transient. The EA **DTM removes roads 10–25 m beyond mapped bridge
  ends** and interpolates under bridges — never trust DTM near decks; LZ (last return) sees the real road.
- OSM bridge ways are often shorter than the real span; decks are extended while LZ−DTM > 2 m with no vegetation.
  Decks never sag below the straight line between their ends (narrow bridges: the mapped line can miss the deck).
- Mid-air deck joints (deck pieces meeting over another road, e.g. A26 over A21 at Morleys) keep deck height: ground
  pads/pins only where an ordinary road continues.
- LIDAR building detector thresholds measured on this data: roof roughness < 4.6 and vegetation signal < 1.8 keep
  97.5 % of mapped buildings and pass 6 % of garden trees.
- Road widths from LIDAR: the kerb shows as the channel minimum either side of the camber (bare-earth DTM median
  stack; LZ 25th percentile stack where the DTM smoothed it). About 2.1k road sections measured.
- Mapillary: detections are noisy ±5–10 m; `refine_mapillary` uses the cameras that photographed each object for road
  + direction, drops < 2 images, stale (newer imagery facing it no longer shows it) and duplicates. "trash-can" includes
  wheelie bins put out on collection day. Pillar boxes are rarely detected -> OSM `amenity=post_box`.
  Speed-sign classes get misread (20/30/50): signs that match neither their road's limit nor an adjoining one are
  dropped; painted roundels always show the resolved limit.
- OSM in this area has no `area:highway`, no kerb lines and no yellow-box tagging. Yellow boxes come from looking at
  Mapillary photos (two confirmed in Tonbridge, listed in `data/box_junctions.json`).
- INSPIRE download needs a cookie jar: `curl -c jar -b jar -L https://use-land-property-data.service.gov.uk/datasets/inspire/download/<Council>.zip`
  (Tunbridge_Wells, Tonbridge_and_Malling, Sevenoaks, Wealden). Only the 2023 snapshot is served.
- The road-profile smoother's lambda depends on sample spacing: solver and flatten both use `resample_uniform(…, 4.0)`.
- `bumps.py` results depend on the polylines walked; compare two builds along the SAME polylines.
- Terrain vs decks: the deck cut-under runs again after the abutment pads; the pads follow the deck gradient both
  ways (a flat pad under a sloping deck stood 35 cm proud of it). Each deck segment cuts only its own strip (round
  caps around 1.5 m segments reached 5 m along a climbing deck and dropped its end 0.8 m). Road decks are never lifted
  more than 0.6 m for headroom: a bigger shortfall means the road underneath is wrong (DTM interpolates under
  bridges). OSM bridges become decks when the deck stands >= 1.5 m above the DTM (was 2.5).
- Deck profiles are smoothed per chain of deck pieces (Whittaker, ends held, cutoff wavelength L/2.5 clamped
  30-120 m): LZ on a long viaduct has 0.2-0.6 m humps/steps.
- Headroom raise (`structures.need_over`): a road that ENDS at the deck at about deck height joins the bridge, it does
  not pass under it, however it falls away afterwards (Mount Pleasant Rd station bridge was lifted 4.7 m).
- Unmapped bridges / culverts: the DTM dips under the road where OSM has no bridge tag; `dtm_gap_fix` makes the
  profile follow LZ where LZ stays level with the road either side over a short (<= 48 m) DTM dip.
- `flatten_corridors`: inside a road's carriageway only roads of the same or higher rank shape the terrain (driveways
  dented the main road's lane); minor roads are held level with the junction across the major road's half-width.

- **Street photo survey, learned the hard way**: (1) some drives are REAR-facing (2019 survey car): the near kerb is on
  the right; read as forward-facing they show "no centre line" on roads that have one. (2) Camera height differs per
  drive (dashcam 1.25 m, some mounts 3 - 4 m) and scales every width: `solve_heights` ties all drives together through
  the roads they share, anchored on the A21's 3.65 m lanes. Do not anchor on LIDAR widths: they read ~0.6 m narrow
  (against the kerbs in the aerial photo). (3) On wide busy roads the far edge reads short; twice the near lane is
  better. Remaining error of a photo width against the aerial photo: about +-0.6 m (10 spots looked at).
- Photographed fact (230 roads): every A and B road has a centre line, in 20 mph zones too; C roads from ~5.3 m wide.
- The old class widths were 1 - 2 m too wide (B roads are ~6 m here, not 7.5).
- `speed_limit` is the LEGAL limit (signs, roundels); `ai_speed` is what the AI drives on narrow lanes.
- Measuring widths or dash patterns from the 0.3 m aerial photo automatically was tried and FAILED validation
  (correlation 0.14 with LIDAR); looking at a straightened strip by eye works.
- `signs_qa.py` counts the two keep-left posts of every traffic island as "on a carriageway": expect 2 x `refuge_islands`.

## QA before reporting

- `python bumps.py [build/levels/tunbridge_wells] [x0,y0,x1,y1]` — kinks per 3 m along every drivable decal.
- `python signs_qa.py` — sign posts on a carriageway (should be ~0).
- Shared road-end height mismatch (all ends meeting at a node should agree < 5 cm) — see past PRs / inline snippets.
- `python render_top.py X Y HALF out.png` — top-down render (roads, paint, signs with facing arrows, buildings,
  fences/hedges). Look at it before claiming a visual fix.
- For data questions, look at actual Mapillary photos (images API, `thumb_1024_url`) rather than guessing.
- In-game top-down renders: `python game_capture.py jobs NAME:x0,y0,x1,y1[:tile] ...` then
  `BEAMNG_DISPLAY=//./DISPLAY1 BEAMNG_RES="1920 1080" python game_capture.py run` (launches BeamNG on the level with the
  capture mod `tools/beamng_capture` copied to `mods/unpacked/tw_capture/`, true orthographic free camera straight down,
  midday, no motion blur/DoF, textures High; quits by itself; restores display/quality settings) and
  `python game_capture.py pairs OUT` for game|aerial side-by-sides. Jobs can carry `lua` (run before the shot) and a
  global `pre_lua`; `mode: "persp"` uses a narrow-FOV camera instead. Never leave a console variable changed by Lua:
  the game saves it into the user's settings on exit (this happened once with maxDecalCount - restored).
  A job with `"eye":[x,y,h], "at":[x,y,h]` is a view from the ground (e.g. a driver looking at a sign).
  `game_colours.py` = median colour per surface class, game vs photo; `building_gaps.py` = LIDAR roofs missing from
  the build.
- Aerial check: `python sat_fetch.py` (Esri World Imagery, 0.3 m, BNG, ~0.6 GB into `cache3/sat/`, ~25 min), then
  `python sat_qa.py index && python sat_qa.py scan && python sat_qa.py hotspots`, and
  `python sat_qa.py crop X Y HALF out.png` to look at a spot with the map drawn over the photo.
  `python nearest_way.py X Y [R]` prints the OSM ways (and tags) near a level point. The automatic flags are noisy;
  confirm by eye. Imagery is analysis-only — never trace or copy it into the map.

- **Review tool** (the route to 1:1 markings): `python review/serve.py`, open http://127.0.0.1:8765. Generated paint is
  cyan (white) / orange (yellow) over the photo; clicking a mark shows the `file:line function: source` that painted it
  (so a systematic error can be fixed at its rule, not only erased). The maintainer's fixes land in
  `data/overrides.json`; rebuild to apply. Treat open `notes` there as a work queue (set `done: true` when fixed).

## Performance budget (last full build)

~16.4 M mesh vertices in 2,732 shapes, ~640 k forest items (incl. ~270 k hedge "tufts"), ~14.5 k road decals plus
~17.5 k road-wear decals. Maintainer reported FPS fine up to v3; later additions are untested for FPS. First things to
cut if performance drops: hedge tufts, road-wear decals, property-boundary hedges.

## Known gaps / ideas

- Aerial audit of v9 (2026-12-02) findings were fixed on branch fix/aerial-audit (v10):
  boxes from measured outlines (`polygon` in `data/box_junctions.json`); widths of town streets from the Land
  Registry corridor (`corridor_widths.py`, corridor minus 2 x 2 m footway, only urban two-way tertiary-and-below, corridor
  8-14.5 m, and only when wider than the LIDAR/default width); hatched centres from `data/hatched_centres.json`;
  chevrons auto-generated where a one-way splits/merges (>= 30 mph); bay lines along every aisle in surface car parks;
  double yellows now OSM `parking:*` tags first, then full length only on secondary+ roads in the centre, else only the
  10 m junction mouths; no default centre line in 20 mph zones / `lane_markings=no`; edge lines also on urban 40 mph+
  A/B roads; hand-checked OSM centreline errors in `data/centreline_offsets.json` (A21 near Tonbridge +3.5 m).
- Still open from the audit: A228 Pembury Northern Bypass is a 2+1 road (overtaking lane switches sides) but OSM only
  says lanes=3 - needs `lanes:forward/backward` per section (in OSM) before the map can lay it out; on-street parking
  bays (no open data: OSM has < 20 parking-tagged ways here).
- LIDAR (EA composite LZ) does NOT show parked cars, and the DTM smooths kerbs away under them, so neither can say
  where people park; the Land Registry corridor is the usable width signal on terraced streets.
- Yellow lines (parking restrictions) are still a town-centre heuristic — no open data.
- Mapillary's position of a big sign can be 10 - 30 m out along the line of sight, and some drives have a GPS track up to
  80 m beside the road. A rule "signs stand near a road" made positions worse when tested on held-out photos; it is only
  used for signs seen from > 18 m away. Hedges and trees right in front of a placed sign are left out
  (`direction_signs.in_sight`): the photo was taken from the road, so nothing hides it there.
- Direction signs: only the ones Mapillary detected and that can be read are drawn. Left out on purpose: street
  nameplates, shop / estate agent / housing-development signs, roadworks and diversion signs, and signs too blurred to
  read (e.g. the two double-roundabout map signs at the A21 Longfield Road junction), and four whose drives have no usable
  GPS (printed by `refine_direction_signs.py`). Letter size follows the speed limit
  (Traffic Signs Manual ch. 7), it is not measured. Some ~1,200 other small Mapillary signs are too blurred to name.
- Signal stop lines come from OSM nodes and sit 1 - 14 m from the ones in the aerial photo at many junctions; only the
  approaches with a cycle box use a measured position.
- No street photos exist of A26 St John's
  Road, Upper Grosvenor Road, Frant Road, Bayham Road, Mount Ephraim (most), Sandhurst Road, Longfield Road: widths and
  markings there still follow LIDAR and rules. Dashcam footage of them would help most.
- Junction-on-a-bend warnings, chicanes (OSM's three show nothing from the air) and zone / plate text are not drawn.
- Ideas not yet done: night lighting, land-use ground cover, LOD for distant buildings/boundaries.
- Observed-data sources investigated 2026-12-03 (branch feature/observed-markings):
  - EA Vertical Aerial Photography (open, 10-25 cm): only a 2013 20 cm flood-response strip over north Tonbridge
    covers the map (checked every index layer of the `vertical-aerial-photography` WMS). Not usable for markings.
  - EA NLP point cloud intensity: the survey portal's search API refuses scripted cross-site calls, so the LAZ tiles
    must be downloaded by the maintainer through https://environment.data.gov.uk/survey; then run `lidar_paint.py`.
  - OS NGD Road Track Or Path (surveyed kerb polygons): `fetch_os_ngd.py` ready; needs a free OS Data Hub key. Premium
    licence: keep anything derived from it out of the public repo/zip (personal builds only). OS NGD has no road
    marking feature type (Road Line = traffic-calming edges only).
  - DfT D-TRO (digital traffic orders: yellow lines, bus lanes, speed limits): API docs are behind the portal login
    (https://d-tro.dft.gov.uk) � needs the maintainer to register; no client written yet.
  - Parked cars: `parking_detect.py` + `parking_sites.py` (above). Tuned on Judd Road / Silverdale Road; positions
    come from the Esri photo, so the same caveat as hand-measured box outlines applies (see docs/DATA_SOURCES.md).
    Several town streets look too narrow for the cars parked on them (Judd Road modelled 5.8 m, cars sit 2-3 m off
    the centreline both sides): check widths with the review tool's "road widths" layer.
