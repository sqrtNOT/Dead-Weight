"""Depth-map guides for top-down sprites: white is nearest the camera, black is the ground.

    python3 tools/art/guides.py out_dir

Every guide faces right (+x), the game's angle 0, so sprites can be rotated to any heading in the game.
Shapes are built from ellipsoids and capsules whose heights are combined with max().
"""
import sys, pathlib
import numpy as np
from PIL import Image

N = 1024
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)


def ellipsoid(cx, cy, rx, ry, base, h, ang=0.0):
    c, s = np.cos(ang), np.sin(ang)
    dx, dy = xx - cx, yy - cy
    u, v = (dx * c + dy * s) / rx, (-dx * s + dy * c) / ry
    r2 = u * u + v * v
    return np.where(r2 < 1, base + h * np.sqrt(np.clip(1 - r2, 0, 1)), 0)


def capsule(x0, y0, x1, y1, w, base, h):
    dx, dy = x1 - x0, y1 - y0
    t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / (dx * dx + dy * dy), 0, 1)
    d = np.hypot(xx - (x0 + t * dx), yy - (y0 + t * dy)) / w
    return np.where(d < 1, base + h * np.sqrt(np.clip(1 - d * d, 0, 1)), 0)


def box(cx, cy, hx, hy, base, h, bevel=30):
    """A bevelled block: flat top at base+h, edges sloping down over `bevel` px."""
    e = np.minimum(hx - np.abs(xx - cx), hy - np.abs(yy - cy))
    return np.where(e > 0, base + h * np.clip(e / bevel, 0, 1), 0)


def save(name, *parts, out):
    d = np.max(np.stack(parts), axis=0)
    Image.fromarray((np.clip(d, 0, 1) * 255).astype(np.uint8)).convert("RGB").save(out / f"{name}.png")


def build(out):
    C = N / 2
    # walker: shoulders, head pushed forward, both arms reaching ahead, feet peeking out behind
    walker = [ellipsoid(C - 20, C, 110, 210, .35, .3), ellipsoid(C + 50, C, 90, 85, .55, .4),
              capsule(C + 10, C - 170, C + 300, C - 120, 48, .3, .25), capsule(C + 10, C + 170, C + 290, C + 135, 48, .3, .25),
              ellipsoid(C - 170, C - 80, 70, 45, .1, .1), ellipsoid(C - 150, C + 85, 70, 45, .1, .1)]
    save("walker", *walker, out=out)
    # runner: leaner, hunched far forward, one arm back mid-stride
    save("runner", ellipsoid(C, C, 95, 170, .35, .3), ellipsoid(C + 95, C, 80, 75, .55, .4),
         capsule(C + 20, C - 140, C + 300, C - 90, 40, .3, .25), capsule(C - 10, C + 140, C - 230, C + 190, 40, .3, .2),
         ellipsoid(C - 200, C - 60, 70, 40, .1, .1), ellipsoid(C + 120, C + 120, 70, 40, .1, .1), out=out)
    # brute: very wide shoulders, small head, thick arms
    save("brute", ellipsoid(C - 20, C, 160, 300, .35, .35), ellipsoid(C + 70, C, 85, 80, .6, .35),
         capsule(C, C - 260, C + 260, C - 220, 85, .3, .3), capsule(C, C + 260, C + 250, C + 230, 85, .3, .3), out=out)
    # corpses lying on their backs, head to the right; three splays of the limbs
    for k, (ax, lx) in enumerate([(330, 170), (180, 90), (380, 240)]):
        save(f"corpse{k}", ellipsoid(C + 40, C, 200, 120, .15, .2), ellipsoid(C + 300, C + (k - 1) * 30, 80, 75, .2, .2),
             capsule(C + 180, C - 110, C + 180 + ax * .5 * (k % 2 or 1), C - ax, 42, .1, .15),
             capsule(C + 180, C + 110, C + 250 - ax * .3, C + ax * .9, 42, .1, .15),
             capsule(C - 120, C - 60, C - 380, C - lx, 50, .1, .15), capsule(C - 120, C + 60, C - 390, C + lx * .8, 50, .1, .15), out=out)
    # mech: armoured hull, two leg blocks to the sides, a long cannon forward
    save("mech", box(C - 10, C, 170, 150, .45, .35), box(C - 40, C - 220, 120, 70, .2, .2), box(C - 40, C + 220, 120, 70, .2, .2),
         box(C + 250, C - 70, 170, 38, .55, .25, 15), box(C + 60, C + 90, 90, 60, .75, .2), out=out)
    # witch: a broad hat brim with its peak at the centre, cloak spreading behind, a staff forward
    save("witch", ellipsoid(C - 120, C, 230, 200, .1, .25), ellipsoid(C, C, 210, 210, .5, .12),
         ellipsoid(C + 15, C, 90, 90, .62, .38), capsule(C + 60, C + 150, C + 360, C + 170, 22, .45, .1), out=out)
    # ninja: compact body, head, a scarf trailing far behind, a blade forward
    save("ninja", ellipsoid(C, C, 100, 150, .35, .3), ellipsoid(C + 30, C, 80, 78, .6, .35),
         capsule(C - 60, C + 40, C - 380, C + 110, 30, .3, .05), capsule(C + 20, C - 120, C + 280, C - 150, 30, .35, .2),
         capsule(C + 10, C + 120, C + 150, C + 170, 40, .3, .2), out=out)
    # scientist: lab coat shoulders, head, a backpack behind
    save("scientist", ellipsoid(C - 10, C, 110, 190, .35, .3), ellipsoid(C + 40, C, 82, 80, .62, .35),
         box(C - 140, C, 70, 110, .45, .2), capsule(C + 20, C - 160, C + 190, C - 120, 42, .3, .2),
         capsule(C + 20, C + 160, C + 190, C + 120, 42, .3, .2), out=out)
    # bosses
    save("juggernaut", ellipsoid(C - 30, C, 230, 330, .35, .35), ellipsoid(C + 120, C, 95, 95, .65, .3),
         capsule(C, C - 300, C + 330, C - 250, 110, .35, .3), capsule(C, C + 300, C + 330, C + 250, 110, .35, .3),
         box(C - 30, C, 120, 230, .55, .15, 40), out=out)
    save("conductor", ellipsoid(C - 60, C, 300, 260, .1, .3), ellipsoid(C + 20, C, 100, 100, .6, .35),
         capsule(C + 40, C + 150, C + 330, C + 260, 20, .5, .1), capsule(C + 40, C - 150, C + 240, C - 280, 40, .35, .2), out=out)
    save("wake", ellipsoid(C - 40, C, 280, 280, .1, .3), ellipsoid(C + 20, C, 100, 100, .6, .35),
         ellipsoid(C + 280, C - 200, 90, 90, .55, .35), capsule(C + 60, C - 120, C + 240, C - 190, 36, .4, .15), out=out)
    save("lord", ellipsoid(C - 30, C, 210, 320, .35, .35), ellipsoid(C + 90, C, 120, 120, .6, .3),
         capsule(C, C - 290, C + 320, C - 240, 100, .35, .3), capsule(C, C + 290, C + 320, C + 240, 100, .35, .3), out=out)


if __name__ == "__main__":
    o = pathlib.Path(sys.argv[1])
    o.mkdir(parents=True, exist_ok=True)
    build(o)
