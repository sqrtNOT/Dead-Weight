"""Turn chosen generations into the game's sprite atlas and ground tile, and embed both in dead-weight.html.

    PYTHONPATH=tools/art/work/pylib /mnt/14TBD/ComfyUI/.venv/bin/python tools/art/build_atlas.py tools/art/picks.json

picks.json maps sprite name -> {"src": image path, "px": longest side in the atlas, "crop"?: [x0,y0,x1,y1],
"rotate"?: degrees counter-clockwise, "guide"?: depth guide whose silhouette is kept even where BiRefNet drops it
(a dark robe on a dark background)}. The special name "ground" is made tileable instead of cut out.
Backgrounds are removed with BiRefNet (from the local Hugging Face cache); sprites keep the orientation of their
depth guides (facing right). Atlas and ground are written as WebP data URIs between the ART markers in the game.
"""
import base64, io, json, pathlib, re, sys
import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

ROOT = pathlib.Path(__file__).resolve().parents[2]
GAME = ROOT / "dead-weight.html"
WORK = ROOT / "tools/art/work"


def load_birefnet():
    import torch
    from transformers import AutoModelForImageSegmentation
    m = AutoModelForImageSegmentation.from_pretrained("ZhengPeng7/BiRefNet", trust_remote_code=True, local_files_only=True)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    return m.to(dev).eval().float(), dev


def cutout(img, model, guide=None):
    """RGBA image with the background removed (soft alpha from BiRefNet, plus the guide's silhouette if given)."""
    import torch
    net, dev = model
    rgb = img.convert("RGB")
    x = np.asarray(rgb.resize((1024, 1024), Image.BICUBIC), np.float32) / 255
    x = (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    t = torch.from_numpy(x.transpose(2, 0, 1)).float()[None].to(dev)
    with torch.no_grad():
        pred = net(t)[-1].sigmoid()[0, 0].cpu().numpy()
    a = Image.fromarray((pred * 255).astype(np.uint8)).resize(rgb.size, Image.BICUBIC)
    # firm up the edge: faint halo pixels go, solid body stays
    a = a.point(lambda v: 0 if v < 40 else 255 if v > 215 else int((v - 40) * 255 / 175))
    if guide:
        g = Image.open(guide).convert("L").resize(rgb.size).point(lambda v: 255 if v > 12 else 0).filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(4))
        a = Image.fromarray(np.maximum(np.asarray(a), np.asarray(g)))
    out = rgb.copy()
    out.putalpha(a)
    return out


def trim(img, pad=2):
    a = np.asarray(img.getchannel("A"))
    ys, xs = np.nonzero(a > 8)
    box = (max(0, xs.min() - pad), max(0, ys.min() - pad), min(img.width, xs.max() + 1 + pad), min(img.height, ys.max() + 1 + pad))
    return img.crop(box)


def fit(img, px):
    k = px / max(img.size)
    return img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)


def tileable(img, size):
    """Blend the image with itself shifted by half, weighting the original in the middle, so the edges wrap."""
    img = img.convert("RGB").resize((size, size), Image.LANCZOS)
    a = np.asarray(img, np.float32)
    b = np.roll(np.roll(a, size // 2, 0), size // 2, 1)
    r = np.linspace(-1, 1, size)
    w = np.clip(1 - np.maximum(np.abs(r)[None, :], np.abs(r)[:, None]), 0, 1) ** .6
    w = w[..., None]
    out = a * w + b * (1 - w)
    return Image.fromarray(out.clip(0, 255).astype(np.uint8))


def pack(sprites, width=1024):
    """Shelf-pack sprites (tallest first) into one RGBA sheet; returns sheet and name -> [x, y, w, h]."""
    order = sorted(sprites, key=lambda n: -sprites[n].height)
    x = y = shelf = 0
    rects = {}
    for n in order:
        im = sprites[n]
        if x + im.width > width:
            x, y, shelf = 0, y + shelf + 2, 0
        rects[n] = [x, y, im.width, im.height]
        x += im.width + 2
        shelf = max(shelf, im.height)
    sheet = Image.new("RGBA", (width, y + shelf), (0, 0, 0, 0))
    for n, (x, y, w, h) in rects.items():
        sheet.paste(sprites[n], (x, y))
    return sheet, rects


def data_uri(img, **kw):
    buf = io.BytesIO()
    img.save(buf, "WEBP", **kw)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()


def embed(marker, value):
    html = GAME.read_text()
    pat = re.compile(r"/\*%s\*/.*?/\*%s-END\*/" % (marker, marker), re.S)
    assert pat.search(html), marker
    html = pat.sub(lambda m: f"/*{marker}*/{value}/*{marker}-END*/", html)
    GAME.write_text(html)


def main(picks_path):
    picks = json.load(open(picks_path))
    model = load_birefnet()
    sprites = {}
    for name, p in picks.items():
        img = Image.open(ROOT / p["src"] if not p["src"].startswith("/") else p["src"])
        if "crop" in p:
            img = img.crop(tuple(p["crop"]))
        if name == "ground":
            g = tileable(img, p.get("px", 512))
            g = ImageEnhance.Brightness(ImageEnhance.Color(g).enhance(p.get("sat", .7))).enhance(p.get("bright", .55))
            ground = g
            continue
        cut = trim(cutout(img, model, p.get("guide") and str(ROOT / p["guide"])))
        if p.get("rotate"):
            cut = trim(cut.rotate(p["rotate"], Image.BICUBIC, expand=True))
        sprites[name] = fit(cut, p["px"])
        print(f"{name:12s} {img.size} -> {sprites[name].size}", flush=True)
    sheet, rects = pack(sprites)
    (WORK / "atlas.png").parent.mkdir(parents=True, exist_ok=True)
    sheet.save(WORK / "atlas.png")
    ground.save(WORK / "ground.png")
    atlas_uri, ground_uri = data_uri(sheet, quality=88, method=6), data_uri(ground, quality=80, method=6)
    embed("ART-MAP", json.dumps(rects, separators=(",", ":")))
    embed("ART-SRC", f"'{atlas_uri}'")
    embed("GROUND-SRC", f"'{ground_uri}'")
    print(f"atlas {sheet.size} {len(atlas_uri) // 1024} KB, ground {ground.size} {len(ground_uri) // 1024} KB")


if __name__ == "__main__":
    main(sys.argv[1])
