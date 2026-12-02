# Data sources

| Source | What it gives the map | Licence | How to get it |
|---|---|---|---|
| OpenStreetMap (Geofabrik extracts) | roads, buildings, landuse, water, railways, paths, barriers, crossings, signals, traffic calming, post boxes | ODbL 1.0 — © OpenStreetMap contributors | Download `kent-latest.osm.pbf` and `east-sussex-latest.osm.pbf` from download.geofabrik.de (Europe -> Great Britain -> England) into `cache3/pbf/`, then `python osm_extract.py` |
| Environment Agency LIDAR Composite (DTM, first & last return DSM, 1 m) | terrain, building heights/roofs, trees, hedges, bridge decks, road widths | Open Government Licence v3.0 | `python fetch3.py lidar` (WCS, 2 km tiles), then `python lidar.py` |
| HM Land Registry INSPIRE Index Polygons | property boundaries; public vs private land for pavements | Open Government Licence v3.0, © Crown copyright and database right | Per council zip from use-land-property-data.service.gov.uk/datasets/inspire (needs a cookie jar, see AGENTS.md): Tunbridge_Wells, Tonbridge_and_Malling, Sevenoaks, Wealden -> unzip to `cache3/inspire/<Council>/`, then `python inspire.py` |
| Mapillary map features + images | real positions of signs, road markings, street furniture; yellow box confirmation | CC BY-SA 4.0 — © Mapillary contributors | Free client token in `mapillary_token.txt`; `python fetch_mapillary.py`, `python fetch_mapillary_detail.py`, `python fetch_mapillary_detail.py --objects` |
| Esri World Imagery (aerial photos) | QA only: `sat_qa.py` compares the build with the photos. Nothing from it is copied into the map | Esri terms of use; analysis/viewing only, not redistributed | `python sat_fetch.py` (export endpoint, 500 m tiles at 0.3 m in EPSG:27700) into `cache3/sat/` |
| OSTN15 (Ordnance Survey) | exact WGS84 <-> British National Grid transformation | via PROJ (open) | fetched automatically by pyproj |

## Hand-curated data

`data/box_junctions.json` — yellow box junctions confirmed by looking at Mapillary photos:

```json
[
 {"x": 667.0, "y": 4492.0, "label": "Tonbridge High St / London Rd / Shipbourne Rd", "source": "Mapillary photo review"},
 {"x": 268.0, "y": 3394.0, "label": "Tonbridge station, Quarry Hill Rd / Vale Rd", "source": "Mapillary photo review"}
]
```

Coordinates are level metres (BNG E − 558500, N − 142600). To add one: confirm it in a photo (`find_boxes.py` ranks
candidates and saves photos in `cache3/box_photos/`), add an entry, rebuild, and mention the photo in the pull request.

## Attribution in the map

`info.json` credits OpenStreetMap contributors, the Environment Agency, HM Land Registry and Mapillary contributors.
Keep that line when changing `build3.py`.
