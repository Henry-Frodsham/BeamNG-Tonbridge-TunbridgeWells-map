"""Hand corrections from the review tool (review/serve.py) - the top authority over every other source.

data/overrides.json (tracked):
  {"erase":  [{"id", "poly": [[x, y], ...], "what": "paint" | "signs" | "parking" | "all", "note"}],
   "paint":  [{"id", "pts": [[x, y], ...], "style": <PAINT_STYLES key>, "note"}],
   "signs":  [{"id", "x", "y", "heading": deg (direction the sign FACE points, 0 = +y north, clockwise), "face", "note"}],
   "notes":  [{"id", "x", "y", "text", "done": bool}],        # free-text flags for the next agent to fix by hand
   "nodes":  [{"id", "node": OSM node id, "x", "y", "from": [x, y], "note"}],   # move an OSM node (road shape;
                                                                                #   junctions stay connected)
   "widths": [{"id", "way": OSM way id, "width": m, "note"}]}  # kerb-to-kerb width of a whole OSM way
Coordinates are level metres (BNG - (558500, 142600)).

The build also writes everything it painted / placed to cache3/review/ (see uk_road.REVIEW) so the tool can draw it
over the aerial photo.
"""
import json, math, os

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "data", "overrides.json")

# TSRGD 2016 marking presets: (width m, pattern (mark, gap) or None, offsets across the line m, material)
W, Y = "tw_paint_white", "tw_paint_yellow"
PAINT_STYLES = {
    "centre":        (0.10, (4.0, 5.0), (0.0,), W),        # 1004 urban centre line
    "centre_fast":   (0.10, (3.0, 6.0), (0.0,), W),        # 1004 >40 mph
    "hazard":        (0.15, (4.0, 2.0), (0.0,), W),        # 1004.1 hazard warning line
    "hazard_fast":   (0.15, (6.0, 3.0), (0.0,), W),
    "lane":          (0.10, (1.0, 5.0), (0.0,), W),        # 1005 lane line
    "lane_fast":     (0.10, (2.0, 7.0), (0.0,), W),
    "double_white":  (0.10, None, (-0.15, 0.15), W),       # 1013.1 no overtaking
    "white_solid_broken": (0.10, None, (-0.15,), W),       # 1013.1 - solid on the left of the drawn line; use with
    "white_broken_half":  (0.10, (4.0, 2.0), (0.15,), W),  #   white_broken_half for a solid+broken pair
    "edge":          (0.15, None, (0.0,), W),              # 1012.1 edge line
    "edge_broken":   (0.15, (1.0, 1.0), (0.0,), W),        # 1010 junction mouth / bus stop edge
    "giveway":       (0.20, (0.6, 0.3), (-0.25, 0.25), W), # 1003 double broken give way (draw along the line)
    "stop":          (0.30, None, (0.0,), W),              # 1002.1 stop / signal stop line
    "double_yellow": (0.10, None, (-0.1, 0.1), Y),         # 1018.1
    "single_yellow": (0.10, None, (0.0,), Y),              # 1017
    "box_outline":   (0.20, None, (0.0,), Y),              # 1043 box junction border
    "bus_lane":      (0.30, None, (0.0,), W),              # 1049 bus lane line
    "cycle_lane":    (0.15, (1.0, 1.0), (0.0,), W),        # 1004/1057 mandatory=solid, advisory=broken
    "cycle_lane_solid": (0.15, None, (0.0,), W),
}

_data = None


def load():
    global _data
    if _data is None:
        _data = {"erase": [], "paint": [], "signs": [], "notes": [], "nodes": [], "widths": []}
        if os.path.exists(PATH):
            d = json.load(open(PATH, encoding="utf-8"))
            for k in _data:
                _data[k] = d.get(k, [])
        for e in _data["erase"]:
            xs = [p[0] for p in e["poly"]]
            ys = [p[1] for p in e["poly"]]
            e["_bb"] = (min(xs), min(ys), max(xs), max(ys))
    return _data


def _pip(x, y, poly):
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def erased(x, y, what):
    """True if (x, y) lies in an erase polygon that covers this kind ('paint', 'signs' or 'parking')."""
    for e in load()["erase"]:
        if e.get("what", "all") not in (what, "all"):
            continue
        x0, y0, x1, y1 = e["_bb"]
        if x0 <= x <= x1 and y0 <= y <= y1 and _pip(x, y, e["poly"]):
            return True
    return False


def heading_to_normal(deg):
    a = math.radians(deg)
    return math.sin(a), math.cos(a)


def node_moves():
    """{osm node id: (x, y)} - hand-moved road points."""
    return {int(e["node"]): (float(e["x"]), float(e["y"])) for e in load()["nodes"]}


def way_widths():
    """{osm way id: kerb-to-kerb width}."""
    return {int(e["way"]): float(e["width"]) for e in load()["widths"]}
