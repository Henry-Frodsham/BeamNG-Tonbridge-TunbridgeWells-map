"""Top-down orthographic renders of the built level from inside BeamNG.drive, side by side with aerial photos.

  python game_capture.py jobs AREA [AREA ...]      # write the job list (AREA = name:x0,y0,x1,y1[:tile])
  python game_capture.py run                       # launch BeamNG on the level, capture every job, quit
  python game_capture.py pairs [OUT_DIR]           # game | aerial pairs (+ the map overlay) per job

Needs the capture mod in mods/unpacked/tw_capture (lua/ge/extensions/tw/capture.lua, see tools/beamng_capture/).
The mod: free camera straight down, core_orthoCamera (true orthographic), midday, motion blur / depth of field off,
texture/terrain/mesh quality raised to High for the session and restored afterwards, one PNG per job.
Close BeamNG before `run`; it is started with -level tunbridge_wells -onLevelLoad_ext tw_capture."""
import sys, os, json, math, subprocess, time, glob
from PIL import Image, ImageDraw
# BEAMNG_USERPATH = a separate user folder for test runs (mods and settings of the real one are then never touched)
USERPATH = os.environ.get("BEAMNG_USERPATH")
USER = os.path.join(USERPATH or os.path.join(os.environ["LOCALAPPDATA"], "BeamNG", "BeamNG.drive"), "current")
GAME = os.environ.get("BEAMNG_EXE", r"D:\SteamLibrary\steamapps\common\BeamNG.drive\Bin64\BeamNG.drive.x64.exe")
JOBS = os.path.join(USER, "tw_capture", "jobs.json")
SHOTS = os.path.join(USER, "screenshots", "tw_capture")


def make_jobs(areas, size=None):
    jobs = []
    for a in areas:
        parts = a.split(":")
        name, (x0, y0, x1, y1) = parts[0], map(float, parts[1].split(","))
        tile = float(parts[2]) if len(parts) > 2 else (size or 120.0)
        nx, ny = max(1, math.ceil((x1 - x0) / tile)), max(1, math.ceil((y1 - y0) / tile))
        for j in range(ny):
            for i in range(nx):
                cx, cy = x0 + (i + 0.5) * tile, y0 + (j + 0.5) * tile
                jobs.append({"name": f"{name}_{int(round(cx))}_{int(round(cy))}", "x": cx, "y": cy, "size": tile})
    os.makedirs(os.path.dirname(JOBS), exist_ok=True)
    json.dump({"height": float(os.environ.get("CAP_HEIGHT", 70)), "settle": 5, "first_settle": 25, "quit": True, "hq": True, "jobs": jobs}, open(JOBS, "w"))
    print(len(jobs), "jobs ->", JOBS)


def run():
    done = os.path.join(USER, "tw_capture", "done.txt")
    if os.path.exists(done):
        os.remove(done)
    out = subprocess.run(["tasklist"], capture_output=True, text=True).stdout
    if "BeamNG.drive" in out:
        sys.exit("BeamNG is running - close it first")
    # run on another monitor (BEAMNG_DISPLAY, default the second display) and put the user's settings back afterwards
    sp = os.path.join(USER, "settings", "settings.json")
    keep = ("GraphicDisplayDriver", "GraphicDisplayResolutions", "GraphicTextureQuality", "GraphicTerrainQuality",
            "GraphicMeshQuality", "PostFXMotionBlurEnabled", "GraphicMaxDecalCount")
    orig = json.load(open(sp))
    json.dump(orig, open(os.path.join(USER, "tw_capture", "settings_backup.json"), "w"), indent=2)
    disp = os.environ.get("BEAMNG_DISPLAY")
    tmp = dict(orig)
    if os.environ.get("BEAMNG_MAXDECALS"):
        tmp["GraphicMaxDecalCount"] = int(os.environ["BEAMNG_MAXDECALS"])
    if disp:
        tmp["GraphicDisplayDriver"] = disp
        tmp["GraphicDisplayResolutions"] = os.environ.get("BEAMNG_RES", "1920 1080")
    if tmp != orig:
        json.dump(tmp, open(sp, "w"), indent=2)
    try:
        proc = subprocess.Popen([GAME, "-level", "tunbridge_wells", "-onLevelLoad_ext", "tw_capture", "-nosteam"]
                                + (["-userpath", USERPATH] if USERPATH else []),
                                cwd=os.path.dirname(os.path.dirname(GAME)))
        n = len(json.load(open(JOBS))["jobs"])
        t0 = time.time()
        limit = float(os.environ.get("CAP_TIMEOUT", 540))
        while not os.path.exists(done):
            if proc.poll() is not None or time.time() - t0 > limit:
                print("game closed" if proc.poll() is not None else "timed out", "before the captures were done")
                proc.kill()                                   # only the game this script started
                break
            time.sleep(10)
            k = len(glob.glob(os.path.join(SHOTS, "*.png")))
            print(f"{time.time() - t0:5.0f}s  {k}/{n} shots", flush=True)
        for _ in range(60):                                   # wait for the game to quit by itself
            if "BeamNG.drive" not in subprocess.run(["tasklist"], capture_output=True, text=True).stdout:
                break
            time.sleep(2)
        else:
            proc.kill()
            time.sleep(3)
    finally:
        cur = json.load(open(sp))
        for k in keep:
            if k in orig:
                cur[k] = orig[k]
        json.dump(cur, open(sp, "w"), indent=2)
        print("settings restored:", {k: cur.get(k) for k in keep})
    print("done")


def pairs(out_dir):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import sat_qa as q
    os.makedirs(out_dir, exist_ok=True)
    cfg = json.load(open(JOBS))
    for j in cfg["jobs"]:
        p = os.path.join(SHOTS, j["name"] + ".png")
        if not os.path.exists(p):
            continue
        im = Image.open(p).convert("RGB")
        w, h = im.size
        game = im.crop(((w - h) // 2, 0, (w + h) // 2, h)).resize((900, 900), Image.LANCZOS)
        x0, y0, size = j["x"] - j["size"] / 2, j["y"] - j["size"] / 2, j["size"]
        sat = Image.new("RGB", (900, 900))
        sc = 900 / size
        for ix in range(int(math.floor(x0 / 500)), int(math.floor((x0 + size) / 500)) + 1):
            for iy in range(int(math.floor(y0 / 500)), int(math.floor((y0 + size) / 500)) + 1):
                f = f"cache3/sat/s_{ix}_{iy}.jpg"
                if os.path.exists(f):
                    t = Image.open(f).convert("RGB")
                    ww = int(round(500 * sc))
                    sat.paste(t.resize((ww, ww), Image.LANCZOS), (int(round((ix * 500 - x0) * sc)), int(round((y0 + size - (iy * 500 + 500)) * sc))))
        both = Image.new("RGB", (1808, 930), (20, 20, 20))
        both.paste(game, (0, 30)); both.paste(sat, (908, 30))
        d = ImageDraw.Draw(both)
        d.text((6, 8), f"BeamNG  {j['name']}  ({j['x']:.0f},{j['y']:.0f}) {size:.0f} m", fill=(255, 255, 0))
        d.text((914, 8), "aerial photo (Esri World Imagery, analysis only)", fill=(255, 255, 0))
        for X in (0, 908):                                   # 10 m tick grid on both halves
            for k in range(0, int(size) + 1, 10):
                v = int(k * sc)
                d.line([(X + v, 30), (X + v, 36)], fill=(255, 255, 0)); d.line([(X, 30 + v), (X + 6, 30 + v)], fill=(255, 255, 0))
        both.save(os.path.join(out_dir, j["name"] + ".jpg"), quality=88)
    print("pairs ->", out_dir)


if __name__ == "__main__":
    c = sys.argv[1]
    if c == "jobs": make_jobs(sys.argv[2:])
    elif c == "run": run()
    elif c == "pairs": pairs(sys.argv[2] if len(sys.argv) > 2 else "cache3/game_pairs")
