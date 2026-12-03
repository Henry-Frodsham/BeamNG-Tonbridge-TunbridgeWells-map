# Review tool: making markings and signs 1:1

The generator works out markings from rules (OSM tags + the Traffic Signs Regulations), with real positions from
Mapillary where it has them. That gets most roads right, but only you can say what is actually painted on the roads
you drive. The review tool lets you check every mark against the aerial photo and fix it. Your fixes are the top
authority in the build.

## Start it

```
python review/serve.py
```

Open http://127.0.0.1:8765. It needs one full build first (for `cache3/review/`) and the aerial tiles
(`python sat_fetch.py`). It runs only on your PC; nothing is uploaded.

## What you see

- The aerial photo (Esri, about 0.3 m per pixel; zoom right in).
- **Cyan** = white paint the build generated, **orange** = yellow paint, filled shapes = arrows, text, triangles and
  zig-zags. These colours make it easy to tell the generated paint from the real paint in the photo. Tick
  "true paint colours" to see white and yellow instead.
- **Red dots with a tick** = signs; the tick points the way the sign face looks.
- Optional layers: **road widths** (yellow band = the modelled kerb-to-kerb width, so you can see a road that is too
  narrow or off-centre) and **parked cars** (the parking spots the game will fill).
- Your own fixes: red dashed = erased areas, purple = paint you drew, green = signs you placed, orange = road points
  you moved (dashed line from where it was), blue = notes.

## Reporting issues while you drive (F1)

Press **F1** in game (the map mod rebinds it; the game's help screen is still in the main menu). The game pauses,
takes a screenshot and opens a small box: type what is wrong and press **Enter** to save, or **Esc** to cancel. While
the box is open your keys only type text; they don't drive the car or open menus.

Each report records where your car was, which way it faced, how fast it was going and the screenshot, in
`%LOCALAPPDATA%\BeamNG\BeamNG.drive\current\tw_issues\`. The review tool picks them up automatically: they show as
blue notes at the spot, with the screenshot when you click them. (`python overrides.py --import-issues` does the
same without the tool.) The next agent session works through open notes.

## Fixing things

| Tool | Use it for | How |
|---|---|---|
| Select | inspecting | click a mark: it shows the size, and the line of code that generated it. "Erase this whole mark" or "Erase paint within 3 m" from there |
| Erase area | wrong paint, signs or parked cars in an area | pick paint / signs / parked cars / everything, click round the area, Enter (or double-click) to finish |
| Draw paint | paint that is missing or in the wrong place | pick the marking type (centre, hazard, lane, give way, stop, double yellow ...), click along the real line, Enter |
| Place sign | a missing sign | pick the sign, click where the post is, then click a second point in the direction the face looks (towards the drivers who read it) |
| Move road point | a road or junction in the wrong place or the wrong shape | zoom in until the white OSM points show, click one, then click where the centre of the road really is in the photo. Points where roads meet (junctions) keep every road joined, so you can reshape a junction by moving its point and the points next to it |
| Set width (Select a road) | a road that is too wide or too narrow | tick "road widths", click the band, "Set kerb-to-kerb width...". It applies to the whole OSM way. **Red** bands are widths the build only guessed from the road type, so start with those; yellow ones were measured (LIDAR or Land Registry), green ones are yours |
| Note | anything the tools can't fix (wrong speed limit, missing road) | click, type what is wrong. The next agent session works through open notes |

Everything saves automatically to `data/overrides.json`. **Rebuild** to see it in game. A fix that replaces something
is usually an erase plus a drawn line: erase the generated mark first, then draw the correct one. Your drawn paint is
never erased by your own erase areas.

**Mark this 500 m square reviewed** keeps track of where you've been (green squares). Start with the roads you
practise on.

Keep `data/overrides.json` in the repository (commit it on a branch like any other change) so the fixes survive.

## Tips

- If many marks of the same kind are wrong (say, every give-way line at a certain kind of junction), leave one note.
  It is better to fix the rule than to erase hundreds of marks.
- The photo can be a few years old. If you know a road was repainted, trust what you know.
- If you download EA lidar point clouds and run `lidar_paint.py`, a "lidar paint" background appears. It shows paint
  as bright laser returns, even under trees.
