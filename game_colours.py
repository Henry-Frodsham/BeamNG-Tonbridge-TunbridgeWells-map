"""Colour of each surface class in the BeamNG renders vs the aerial photos (game_capture.py jobs).

python game_colours.py -> per-class median sRGB and lightness, game vs photo, over every captured tile.
Classes come from the built level (sat_qa raster): carriageway, footway, roof (by roof material), open ground;
LIDAR canopy masked out so trees over a road don't count as road colour."""
import os, sys, json, math, pickle, numpy as np
from PIL import Image
from scipy import ndimage
import sat_qa as q
import game_capture as gc

S = 600
V = pickle.load(open('cache3/sat_map.pkl', 'rb'))
cfg = json.load(open(gc.JOBS))
acc = {}


def sat_window(x0, y0, size):
    img = Image.new('RGB', (S, S)); sc = S / size
    for ix in range(int(math.floor(x0 / 500)), int(math.floor((x0 + size) / 500)) + 1):
        for iy in range(int(math.floor(y0 / 500)), int(math.floor((y0 + size) / 500)) + 1):
            f = f'cache3/sat/s_{ix}_{iy}.jpg'
            if os.path.exists(f):
                w = int(round(500 * sc))
                img.paste(Image.open(f).convert('RGB').resize((w, w), Image.LANCZOS),
                          (int(round((ix * 500 - x0) * sc)), int(round((y0 + size - (iy * 500 + 500)) * sc))))
    return np.array(img)


for j in cfg['jobs']:
    p = os.path.join(gc.SHOTS, j['name'] + '.png')
    if not os.path.exists(p):
        continue
    im = Image.open(p).convert('RGB'); w, h = im.size
    game = np.array(im.crop(((w - h) // 2, 0, (w + h) // 2, h)).resize((S, S), Image.LANCZOS))
    size = j['size']; x0, y0 = j['x'] - size / 2, j['y'] - size / 2
    sat = sat_window(x0, y0, size)
    M = q.raster_tile(V, 0, 0, j['x'], j['y'], size / 2, S)
    chm, nds = q.lidar_window(x0, y0, size, S)
    z = np.zeros((S, S), bool)
    er = lambda m: ndimage.binary_erosion(m, iterations=3)
    road = er(M.get('road', z)) & ~ndimage.binary_dilation(M.get('white', z) | M.get('yellow', z), iterations=2)
    pave = er(M.get('pave', z))
    roof = er(M.get('roof', z))
    ground = ~ndimage.binary_dilation(M.get('road', z) | M.get('pave', z) | M.get('roof', z) | M.get('hedge', z) | M.get('fence', z), iterations=4)
    open_sky = chm < 1.0
    for cls, m in (('carriageway', road & open_sky), ('footway', pave & open_sky), ('roof', roof), ('open ground', ground & open_sky & (nds < 0.5))):
        if m.sum() < 200:
            continue
        a = acc.setdefault(cls, {'game': [], 'photo': []})
        a['game'].append(np.median(game[m], 0)); a['photo'].append(np.median(sat[m], 0))


def L_star(rgb):
    c = np.asarray(rgb) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    Y = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    return 116 * (Y ** (1 / 3) if Y > 0.008856 else 7.787 * Y + 16 / 116) - 16


for cls, a in acc.items():
    g, s = np.median(a['game'], 0), np.median(a['photo'], 0)
    print(f"{cls:12s} n={len(a['game']):3d}  game RGB {g.astype(int)} L*{L_star(g):5.1f}   photo RGB {s.astype(int)} L*{L_star(s):5.1f}")
