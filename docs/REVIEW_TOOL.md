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
- Your own fixes: red dashed = erased areas, purple = paint you drew, green = signs you placed, blue = notes.

## Fixing things

| Tool | Use it for | How |
|---|---|---|
| Select | inspecting | click a mark: it shows the size, and the line of code that generated it. "Erase this whole mark" or "Erase paint within 3 m" from there |
| Erase area | wrong paint, signs or parked cars in an area | pick paint / signs / parked cars / everything, click round the area, Enter (or double-click) to finish |
| Draw paint | paint that is missing or in the wrong place | pick the marking type (centre, hazard, lane, give way, stop, double yellow ...), click along the real line, Enter |
| Place sign | a missing sign | pick the sign, click where the post is, then click a second point in the direction the face looks (towards the drivers who read it) |
| Note | anything the tools can't fix (road too narrow, wrong junction shape, wrong speed limit) | click, type what is wrong. The next agent session works through open notes |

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
