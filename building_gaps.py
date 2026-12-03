"""Roofs the LIDAR sees that the built level doesn't have (and map roofs where LIDAR sees nothing).

python building_gaps.py  -> cache3/sat_qa/building_gaps.json  [{x, y, area_m2, kind}]
LIDAR building = last-return height above ground > 2.8 m with little vegetation signal (same test as
build3.detect_buildings), opened once; map roof = roof materials in the last build (cache3/sat_map.pkl)."""
import json, pickle, math, numpy as np
from scipy import ndimage
import sat_qa as q

dtm = np.load('cache3/grid_dtm.npy', mmap_mode='r'); lz = np.load('cache3/grid_lz.npy', mmap_mode='r')
veg = np.load('cache3/grid_veg.npy', mmap_mode='r')
V = pickle.load(open('cache3/sat_map.pkl', 'rb'))
out = []
S = 250                                              # 500 m tile at 2 m
for (ix, iy), v in V.items():
    if 'roof' not in v['tris']:
        continue
    j0, i0 = int((iy * 500 + 8192) / 2), int((ix * 500 + 8192) / 2)
    if j0 < 0 or i0 < 0 or j0 + S > 8192 or i0 + S > 8192:
        continue
    nds = np.asarray(lz[j0:j0 + S, i0:i0 + S]) - np.asarray(dtm[j0:j0 + S, i0:i0 + S])
    vg = np.asarray(veg[j0:j0 + S, i0:i0 + S])
    lid = ndimage.binary_opening((nds > 2.8) & (vg <= 2), structure=np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], bool))
    M = q.raster_tile({(ix, iy): v}, ix, iy, ix * 500 + 250, iy * 500 + 250, 250, S)   # north-up, 2 m px
    roof = M.get('roof', np.zeros((S, S), bool))[::-1]                                 # -> south-up like the grids
    roof_d = ndimage.binary_dilation(roof, iterations=1)
    lid_d = ndimage.binary_dilation(lid, iterations=1)
    for kind, mask in (('missing_in_map', lid & ~roof_d), ('not_in_lidar', roof & ~lid_d & (nds < 1.0))):
        lab, n = ndimage.label(mask)
        for k, sl in enumerate(ndimage.find_objects(lab), 1):
            m = lab[sl] == k
            a = int(m.sum()) * 4
            if a < 40:
                continue
            jj, ii = np.nonzero(m)
            x = (i0 + sl[1].start + ii.mean()) * 2 - 8192 + 1
            y = (j0 + sl[0].start + jj.mean()) * 2 - 8192 + 1
            out.append({'x': round(float(x), 1), 'y': round(float(y), 1), 'area_m2': a, 'kind': kind})
json.dump(out, open('cache3/sat_qa/building_gaps.json', 'w'))
for kind in ('missing_in_map', 'not_in_lidar'):
    L = [o for o in out if o['kind'] == kind]
    print(kind, len(L), 'total m2', sum(o['area_m2'] for o in L))
    for o in sorted(L, key=lambda o: -o['area_m2'])[:12]: print('  ', o)
