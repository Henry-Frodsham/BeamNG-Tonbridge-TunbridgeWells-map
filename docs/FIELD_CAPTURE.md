# Filming your own routes (fresh, dense sign and marking data)

Mapillary coverage here is patchy and some of it is years old, so signs can be missing or outdated. The cheapest
way to get certain, current data for the roads you practise on is to film them yourself and upload the footage to
Mapillary. Mapillary detects signs and markings in the uploaded images automatically, and the map generator then
picks them up like any other Mapillary data.

## Capture

- **Camera:** a phone in a windscreen mount, a GoPro, or a dashcam that saves GPS. Point it straight ahead, mount it
  high in the centre, and keep the wipers and glass clean.
- **Mode:** time-lapse photos every 0.5–1 s (or 1 photo every 3–5 m), or video with GPS. The Mapillary app can capture
  directly.
- **Drive** each route in both directions; that's the only way to see the signs facing the other way. Daylight and dry
  roads give the best detections.
- **Passenger, or the app recording on its own:** never handle the phone while driving.

## Upload

- Mapillary app: uploads directly.
- GoPro / dashcam: use the Mapillary Desktop Uploader, or `mapillary_tools process_and_upload <folder>`.
- Images are public under CC BY-SA, and Mapillary blurs faces and number plates.
- Processing (sign and marking detection) takes from a few hours to a couple of days.

## Use it in the map

```
python fetch_mapillary.py
python fetch_mapillary_detail.py
python fetch_mapillary_detail.py --objects
python build3.py tunbridge_wells.zip
```

The denoiser (`uk_road.refine_mapillary`) prefers newer images: a sign that older images show but your fresh images
of the same spot don't is dropped as stale. So driving a route also removes signs that have been taken down.
Afterwards, check the route in the review tool (`docs/REVIEW_TOOL.md`).
