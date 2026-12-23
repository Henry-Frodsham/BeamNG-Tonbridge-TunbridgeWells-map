"""Segment the survey photos (photo_frames.py) with Mask2Former / Mapillary Vistas on the GPU: road, kerb, lane
marking, crossing, signs, vehicles... -> cache3/mly_seg/<id>.png (class ids, 1024 px wide like the photo).
Runs in its own environment (torch, transformers, opencv); waits for photos that are still downloading."""
import json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
import cv2, numpy as np, torch
from transformers import Mask2FormerForUniversalSegmentation

C3 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache3")
PH, SEG = os.path.join(C3, "mly_photos"), os.path.join(C3, "mly_seg")
NAME = "facebook/mask2former-swin-large-mapillary-vistas-semantic"


def main():
    os.makedirs(SEG, exist_ok=True)
    ids = [f["id"] for f in json.load(open(os.path.join(C3, "survey", "frames.json")))["frames"]]
    if len(sys.argv) > 1:
        ids = open(sys.argv[1]).read().split()
    m = Mask2FormerForUniversalSegmentation.from_pretrained(NAME).cuda().eval()
    mean = torch.tensor([.485, .456, .406]).view(3, 1, 1).cuda()
    sd = torch.tensor([.229, .224, .225]).view(3, 1, 1).cuda()
    todo = [i for i in ids if not os.path.exists(os.path.join(SEG, i + ".png"))]
    print(len(todo), "to segment", flush=True)
    t0, n, idle = time.time(), 0, 0
    pool = ThreadPoolExecutor(6)

    def read(i):
        im = cv2.imread(os.path.join(PH, i + ".jpg"))
        return None if im is None else (i, im.shape[:2], cv2.resize(im, (1024, 576), interpolation=cv2.INTER_AREA))

    while todo and idle < 60:
        ready = [i for i in todo[:3000] if os.path.exists(os.path.join(PH, i + ".jpg"))][:256]
        if len(ready) < 8 and len(todo) > 8:
            idle += 1
            todo = todo[3000:] + todo[:3000]
            time.sleep(5)
            continue
        idle = 0
        rows = [r for r in pool.map(read, ready) if r]
        for k in range(0, len(rows), 4):
            b = rows[k:k + 4]
            x = torch.from_numpy(np.stack([r[2][..., ::-1] for r in b]).copy()).permute(0, 3, 1, 2).cuda().float() / 255
            with torch.no_grad(), torch.autocast("cuda", torch.float16):
                o = m(pixel_values=(x - mean) / sd, pixel_mask=torch.ones(len(b), 576, 1024, dtype=torch.long).cuda())
                c = o.class_queries_logits.float().softmax(-1)[..., :-1]
                q = torch.nn.functional.interpolate(o.masks_queries_logits.float(), (576, 1024), mode="bilinear").sigmoid()
                s = torch.einsum("bqc,bqhw->bchw", c, q).argmax(1).byte().cpu().numpy()
            for (i, (h, w), _), a in zip(b, s):
                pool.submit(cv2.imwrite, os.path.join(SEG, i + ".png"), cv2.resize(a, (w, h), interpolation=cv2.INTER_NEAREST))
        n += len(rows)
        gone = set(ready)
        todo = [i for i in todo if i not in gone]
        print(f"  {n} done, {len(todo)} left, {n / (time.time() - t0):.1f}/s", flush=True)
    pool.shutdown()
    print("finished", n, "left", len(todo))


if __name__ == "__main__":
    main()
