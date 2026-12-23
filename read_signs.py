"""Name the signs Mapillary could not (crops from fetch_mapillary_signs.py) by comparing each crop with descriptions of
UK signs (SigLIP 2, local GPU). -> cache3/survey/sign_names.json {feature: [name, score, runner-up, margin]}.
This is only a first guess: the model knows the KIND of sign but not left from right (chevrons, bends, side roads,
keep left). data/sign_labels.json - what the build uses - holds the names after looking at every crop."""
import json, os, sys
import numpy as np, torch
from transformers import AutoModel, AutoProcessor

C3 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache3")
T, W = "a red bordered triangular warning road sign with ", "a photo of "
CLASSES = {
    "speed-20": ["a round speed limit sign with the number 20", "a 20 zone speed limit sign"],
    "speed-30": ["a round speed limit sign with the number 30", "a sign with 30 and 20 zone ends"],
    "speed-40": ["a round speed limit sign with the number 40"], "speed-50": ["a round speed limit sign with the number 50"],
    "speed-60": ["a round speed limit sign with the number 60"], "speed-70": ["a round speed limit sign with the number 70"],
    "speed-10": ["a round speed limit sign with the number 10", "a 10 mph sign"], "speed-5": ["a round speed limit sign with the number 5"],
    "nsl": ["a white round sign with a black diagonal stripe, national speed limit"],
    "keep-left": ["a blue round sign with a white arrow pointing diagonally down left"],
    "keep-right": ["a blue round sign with a white arrow pointing diagonally down right"],
    "bollard": ["a yellow traffic island bollard", "a yellow bollard with a blue keep left arrow"],
    "turn-left": ["a blue round sign with a white arrow pointing left"], "turn-right": ["a blue round sign with a white arrow pointing right"],
    "ahead": ["a blue round sign with a white arrow pointing up"], "one-way": ["a blue rectangular one way sign with a white up arrow"],
    "mini-roundabout": ["a blue round mini roundabout sign with three white circular arrows"],
    "chevron-left": ["a black and white chevron sign pointing left", "a sharp bend chevron board with arrows to the left"],
    "chevron-right": ["a black and white chevron sign pointing right", "a sharp bend chevron board with arrows to the right"],
    "bend-left": [T + "a bend to the left arrow"], "bend-right": [T + "a bend to the right arrow"],
    "reduce-bend-left": ["a bend to the left warning triangle above a red reduce speed now plate"],
    "reduce-bend-right": ["a bend to the right warning triangle above a red reduce speed now plate"],
    "double-bend": [T + "a double bend"], "side-left": [T + "a side road on the left"], "side-right": [T + "a side road on the right"],
    "t-junction": [T + "a T junction"], "crossroads": [T + "a crossroads"], "staggered": [T + "a staggered junction"],
    "roundabout-ahead": [T + "circular arrows, roundabout ahead"],
    "narrows": [T + "road narrows on both sides"], "narrows-right": [T + "road narrows on the right"], "narrows-left": [T + "road narrows on the left"],
    "two-way": [T + "two arrows up and down, two way traffic"], "hump": [T + "a road hump"], "uneven": [T + "two bumps, uneven road"],
    "slippery": [T + "a skidding car"], "deer": [T + "a leaping deer"], "horse": [T + "a horse rider"], "cattle": [T + "a cow"],
    "children": [T + "two children walking, school"], "elderly": [T + "elderly people"], "pedestrians": [T + "a person walking"],
    "zebra-ahead": [T + "a person walking on a zebra crossing"], "signals-ahead": [T + "traffic lights"],
    "cyclists": [T + "a bicycle"], "danger": [T + "an exclamation mark"], "queues": [T + "a line of cars, queues likely"],
    "steep": [T + "a steep hill percentage"], "low-bridge": [T + "a low bridge height"], "roadworks": [T + "a man digging, road works"],
    "level-crossing": [T + "a train or gate, level crossing"],
    "merge": [T + "traffic merging from a slip road"], "dual-ends": [T + "dual carriageway ends"],
    "give-way": ["an inverted red bordered triangle give way sign"], "stop": ["a red octagon stop sign"],
    "no-entry": ["a red round no entry sign with a white bar"],
    "no-right-turn": ["a no right turn sign, red ring with a right turn arrow crossed out"],
    "no-left-turn": ["a no left turn sign, red ring with a left turn arrow crossed out"], "no-u-turn": ["a no u-turn sign"],
    "priority-over": ["a blue square sign with a large white up arrow and a small red down arrow, priority over oncoming vehicles"],
    "give-way-oncoming": ["a red ring round sign with a red up arrow and a black down arrow, give way to oncoming vehicles"],
    "no-stopping": ["a blue round sign with a red cross, clearway no stopping"], "no-waiting": ["a blue round sign with one red diagonal line, no waiting"],
    "no-motor": ["a red ring round sign with a motorbike above a car, no motor vehicles"], "hgv-limit": ["a red ring round sign with a lorry, weight limit"],
    "width-limit": ["a red ring round sign with a width limit and arrows"], "height-limit": ["a red ring round sign with a height limit in feet"],
    "cycle-route": ["a blue sign with a white bicycle", "a blue round sign with a bicycle and pedestrians"],
    "no-through-road": ["a blue sign with a white T shape and a red bar, no through road"], "parking": ["a blue P parking sign"],
    "camera": ["a white sign with a black speed camera symbol"], "bus-stop": ["a white bus stop flag on a pole", "a bus stop sign"],
    "countdown": ["a green countdown marker sign with white diagonal bars"], "direction": ["a road direction sign with place names", "a green route sign with an arrow"],
    "marker": ["a blue rectangular distance marker post sign with text"], "estate-agent": ["an estate agent for sale or sold board"],
    "plate": ["a white plate with black text under a road sign", "a red reduce speed now text sign"], "diversion": ["a yellow diverted traffic sign"],
    "new-layout": ["a red sign saying new road layout ahead"], "new-zebra": ["a red sign saying new zebra crossing ahead"], "new-signals": ["a red sign saying new traffic signals ahead"],
    "unsuitable-hgv": ["a blue unsuitable for HGVs sign with a crossed out lorry"], "traffic-light": ["a traffic light"],
    "street-name": ["a street name plate"], "advert": ["an advertising board", "a poster on a fence"], "back": ["the grey back of a road sign"],
    "blur": ["a blurry unrecognisable object", "a blurry white rectangle", "dark leaves"], "hazard-marker": ["a yellow and black striped hazard marker"],
}


def main():
    n = "google/siglip2-so400m-patch14-384"
    m = AutoModel.from_pretrained(n, dtype=torch.float16).cuda().eval()
    p = AutoProcessor.from_pretrained(n)
    names, texts = [], []
    for k, v in CLASSES.items():
        for t in v:
            names.append(k)
            texts.append((W + t).lower())
    x = p(text=texts, padding="max_length", max_length=64, truncation=True, return_tensors="pt").to("cuda")
    with torch.no_grad():
        o = m.get_text_features(**{k: v for k, v in x.items() if k in ("input_ids", "attention_mask")})
        o = o if torch.is_tensor(o) else o.pooler_output
    A = torch.nn.functional.normalize(o.float(), dim=-1).cpu().numpy()
    Z = np.load(os.path.join(C3, "survey", "sign_emb.npz"))
    L = Z["E"] @ A.T * float(m.logit_scale.exp()) 
    keys = list(CLASSES)
    G = np.stack([L[:, [i for i, q in enumerate(names) if q == k]].max(1) for k in keys], 1)
    by = {}
    for f, g in zip(Z["f"], G):
        by.setdefault(f[:-4].rsplit("_", 1)[0], []).append((f, g))
    out = {}
    for fid, v in by.items():
        g = np.max([q[1] for q in v], 0) * 0.5 + np.mean([q[1] for q in v], 0) * 0.5
        o_ = np.argsort(-g)
        out[fid] = [keys[o_[0]], round(float(g[o_[0]]), 2), keys[o_[1]], round(float(g[o_[0]] - g[o_[1]]), 2)]
    json.dump(out, open(os.path.join(C3, "survey", "sign_names.json"), "w"))
    from collections import Counter
    print(Counter(v[0] for v in out.values()).most_common())


if __name__ == "__main__":
    main()
