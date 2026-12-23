# Data sources

| Source | What it gives the map | Licence | How to get it |
|---|---|---|---|
| OpenStreetMap (Geofabrik extracts) | roads, buildings, landuse, water, railways, paths, barriers, crossings, signals, traffic calming, post boxes | ODbL 1.0 — © OpenStreetMap contributors | Download `kent-latest.osm.pbf` and `east-sussex-latest.osm.pbf` from download.geofabrik.de (Europe -> Great Britain -> England) into `cache3/pbf/`, then `python osm_extract.py` |
| Environment Agency LIDAR Composite (DTM, first & last return DSM, 1 m) | terrain, building heights/roofs, trees, hedges, bridge decks, road widths | Open Government Licence v3.0 | `python fetch3.py lidar` (WCS, 2 km tiles), then `python lidar.py` |
| HM Land Registry INSPIRE Index Polygons | property boundaries; public vs private land for pavements | Open Government Licence v3.0, © Crown copyright and database right | Per council zip from use-land-property-data.service.gov.uk/datasets/inspire (needs a cookie jar, see AGENTS.md): Tunbridge_Wells, Tonbridge_and_Malling, Sevenoaks, Wealden -> unzip to `cache3/inspire/<Council>/`, then `python inspire.py` |
| Mapillary map features + images | real positions of signs, road markings, street furniture; yellow box confirmation | CC BY-SA 4.0 — © Mapillary contributors | Free client token in `mapillary_token.txt`; `python fetch_mapillary.py`, `python fetch_mapillary_detail.py`, `python fetch_mapillary_detail.py --objects` |
| Mapillary street photos | road widths, centre / edge line types (`observed.py`); names of signs Mapillary left unnamed (`data/sign_labels.json`); wording of direction signs (`data/direction_signs.json`); cycle boxes (`data/cycle_boxes.json`, two of the seven seen only in the Esri photo); all derived data, CC BY-SA 4.0 | CC BY-SA 4.0 — © Mapillary contributors | same token; the survey scripts in README; photos stay in `cache3/` |
| Esri World Imagery (aerial photos) | QA only: `sat_qa.py` compares the build with the photos. Nothing from it is copied into the map | Esri terms of use; analysis/viewing only, not redistributed | `python sat_fetch.py` (export endpoint, 500 m tiles at 0.3 m in EPSG:27700) into `cache3/sat/` |
| Your own corrections (review tool) | erased / redrawn markings, placed signs, notes � `data/overrides.json` | yours | `python review/serve.py` |
| OS NGD API Features, "Road Track Or Path" (optional) | surveyed carriageway / pavement outlines (~1:1250) | **OS premium data** (free monthly allowance on the OS Data Hub) � not redistributable: personal builds only, never commit derived data | free OS Data Hub key in `os_api_key.txt`, `python fetch_os_ngd.py` |
| EA National LIDAR Programme point cloud (optional) | paint visible as laser intensity, also under trees (review-tool background) | Open Government Licence v3.0 | download LAZ from environment.data.gov.uk/survey into `cache3/lidar_pc/`, `python lidar_paint.py` |
| DfT D-TRO (Kent County Council's traffic regulation orders) | legal yellow lines (no waiting at any time / at set times), parking bays, speed limits; also one-way, banned turns, loading bans, width/weight limits | free registration; check the D-TRO consumer terms before redistributing derived data | consumer app credentials in `dtro_credentials.json` (git-ignored), `python fetch_dtro.py` |
| OSTN15 (Ordnance Survey) | exact WGS84 <-> British National Grid transformation | via PROJ (open) | fetched automatically by pyproj |

## Hand-curated data

All coordinates are level metres (BNG E − 558500, N − 142600); way ids are OpenStreetMap ids.

| File | What | Entry |
|---|---|---|
| `data/box_junctions.json` | yellow box junctions | `x`, `y` (junction), optional `polygon` (outline, for boxes that cover only some lanes or run along the road), `label`, `source` |
| `data/hatched_centres.json` | hatched centre strips (TSRGD 1040) | `way`, `from_m`/`to_m` (metres along the OSM way), `width` |
| `data/centreline_offsets.json` | OSM centrelines known to be off | `way`, `shift` (m, + = real centre lies left of the way direction) |

Add an entry only for something seen in a photo (Mapillary, or the aerial check with `sat_qa.py crop`), say where
in `source`, rebuild, and mention it in the pull request. `find_boxes.py` ranks box candidates from Mapillary photos.
OSM errors are better fixed upstream at openstreetmap.org too; `centreline_offsets.json` entries can then be removed.
Outlines and extents measured on the Esri aerial photos are a small amount of hand-measured data; if the photo licence is
a concern, re-measure them from Mapillary or a survey.

**Parked cars** (`parking_detect.py`) are positioned from the Esri photo (where cars were parked when it was taken),
and fixes drawn in the review tool are traced over it. Both are small derived datasets like the box outlines above:
fine for personal use; before publishing a zip, decide whether you are comfortable with that or re-derive them from
Mapillary / your own footage. Delete `cache3/parking_obs.json` to build without photo-derived parking (OSM-tagged
parking stays).

## Attribution in the map

`info.json` credits OpenStreetMap contributors, the Environment Agency, HM Land Registry and Mapillary contributors.
Keep that line when changing `build3.py`.
