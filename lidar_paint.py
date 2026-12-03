"""Road paint from the EA National LIDAR Programme point cloud: retro-reflective paint returns much stronger laser
intensity than asphalt, so a ground-return intensity image shows lines even under tree cover (where the photo can't).

    1. Download the NLP point cloud (LAZ) tiles for the map from https://environment.data.gov.uk/survey
       (draw the area, product "National LIDAR Programme Point Cloud"), unzip them into cache3/lidar_pc/
    2. pip install "laspy[lazrs]"
    3. python lidar_paint.py            -> cache3/lidar_int/i_<ix>_<iy>.png (same 500 m tiles as cache3/sat, 0.25 m/px)

The review tool shows these as the "lidar paint" background (toggle under Show). Not yet run on real data: check the
first tiles look right (bright = paint) before relying on it.
"""
import glob, os, sys
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "cache3", "lidar_pc")
OUT = os.path.join(HERE, "cache3", "lidar_int")
E0, N0, T = 558500, 142600, 500
RES = 0.25
PX = int(T / RES)


def main():
    try:
        import laspy
    except ImportError:
        sys.exit('needs laspy: pip install "laspy[lazrs]"')
    files = sorted(glob.glob(os.path.join(SRC, "**", "*.la[sz]"), recursive=True))
    if not files:
        sys.exit(f"no .laz files in {SRC} - see the docstring")
    os.makedirs(OUT, exist_ok=True)
    acc = {}                                   # tile -> (sum, count) at RES
    for k, fn in enumerate(files):
        with laspy.open(fn) as f:
            for pts in f.chunk_iterator(5_000_000):
                cls = np.asarray(pts.classification)
                keep = cls == 2                          # ground returns (the carriageway surface)
                if "return_number" in pts.point_format.dimension_names:
                    keep &= np.asarray(pts.return_number) == np.asarray(pts.number_of_returns)
                x = np.asarray(pts.x)[keep] - E0
                y = np.asarray(pts.y)[keep] - N0
                it = np.asarray(pts.intensity)[keep].astype(np.float32)
                ix = np.floor(x / T).astype(int)
                iy = np.floor(y / T).astype(int)
                for key in set(zip(ix.tolist(), iy.tolist())):
                    m = (ix == key[0]) & (iy == key[1])
                    px = np.clip(((x[m] - key[0] * T) / RES).astype(int), 0, PX - 1)
                    py = np.clip(((key[1] * T + T - y[m]) / RES).astype(int), 0, PX - 1)
                    s, c = acc.setdefault(key, (np.zeros((PX, PX), np.float32), np.zeros((PX, PX), np.uint16)))
                    np.add.at(s, (py, px), it[m])
                    np.add.at(c, (py, px), 1)
        print(f"  {k + 1}/{len(files)} {os.path.basename(fn)}  ({len(acc)} tiles)", flush=True)
    for (ix, iy), (s, c) in acc.items():
        mean = np.where(c > 0, s / np.maximum(c, 1), np.nan)
        # normalise per tile: asphalt median -> 64, paint (99.5th pct) -> 255
        v = mean[~np.isnan(mean)]
        if not len(v):
            continue
        lo, hi = np.percentile(v, 30), np.percentile(v, 99.5)
        img = np.clip((mean - lo) / max(hi - lo, 1e-3) * 191 + 64, 0, 255)
        img = np.nan_to_num(img, nan=0).astype(np.uint8)
        Image.fromarray(img).save(os.path.join(OUT, f"i_{ix}_{iy}.png"))
    print(f"lidar paint: {len(acc)} tiles -> {OUT}")


if __name__ == "__main__":
    main()
