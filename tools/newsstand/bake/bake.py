"""Path-trace the newsstand once, into assets the page builder can reuse for any PDF.

    uv venv --python 3.13 blend && uv pip install --python blend/bin/python bpy==5.2.6 numpy opencv-python-headless
    blend/bin/python bake.py TEXTURES wall|sides|title|pose:letter:8:1 ...

TEXTURES holds cherry_veneer_{Diffuse,nor_gl,Rough}.jpg from polyhaven.com/a/cherry_veneer (CC0).
Only needed when the cabinet itself changes. New papers need nothing but build_newsstand.py.
"""
import io
import os
import sys
import tempfile

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import exr       # noqa: E402
import scene as s  # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), "assets")
FONT = os.path.join(HERE, "cabin-bold.ttf")
WALL_PPM, SPRITE_PPM, OVER = 1600, 2400, 2
SIDE = .22                 # width of a side wall and the shade it throws
CELL = .34                 # width of a paper sprite, a little more than a bay
TITLE = "Tinfoil Orchestra"
FORMATS = {"letter": (612, 792), "press": (600, 800)}   # points


def shoot(sc, samples):
    path = os.path.join(tempfile.mkdtemp(), "r.exr")
    s.render(sc, path, samples)
    a = exr.read(path)
    os.remove(path)
    return a


def save(name, rgb, alpha=None, q=84):
    """rgb and alpha are 0..1 page values."""
    a = (np.clip(rgb, 0, 1) * 255 + np.random.default_rng(1).random(rgb.shape[:2])[..., None]).astype(np.uint8)[..., ::-1]
    if alpha is not None:
        a = np.dstack([a, (np.clip(alpha, 0, 1) * 255 + .5).astype(np.uint8)])
    path = os.path.join(OUT, name)
    cv2.imwrite(path, a, [cv2.IMWRITE_WEBP_QUALITY, q])
    print(name, a.shape, os.path.getsize(path) // 1024, "KB", flush=True)


def overlay(plain, lit):
    """The least opaque layer that turns `plain` into `lit` when laid over it."""
    down = 1 - lit / np.maximum(plain, 1e-4)
    up = (lit - plain) / np.maximum(1 - plain, 1e-4)
    a = np.clip(np.maximum(down, up).max(-1), 0, 1)
    c = (lit - plain * (1 - a[..., None])) / np.maximum(a, 1e-3)[..., None]
    a = a * np.clip((a - .006) / .02, 0, 1)
    # A nearly clear pixel has no reliable hue of its own.
    c = c + (c.mean(-1, keepdims=True) - c) * np.clip(1.2 - a * 5, 0, 1)[..., None]
    return np.clip(c, 0, 1), a


def fill(a, known):
    """Push-pull: carry known values outwards so later resampling never mixes in the background."""
    if known.all() or min(a.shape[:2]) < 3:
        return a
    w = known.astype(np.float32)
    size = (max(a.shape[1] // 2, 1), max(a.shape[0] // 2, 1))
    wl = cv2.resize(w, size, interpolation=cv2.INTER_AREA)
    al = cv2.resize(a * w[..., None], size, interpolation=cv2.INTER_AREA).reshape(size[1], size[0], -1)
    al = al / np.maximum(wl, 1e-6)[..., None]
    al = fill(al, wl > 1e-3)
    big = cv2.resize(al, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_LINEAR).reshape(a.shape)
    return np.where(known[..., None], a, big)


def wall(tex):
    sc = s.reset(tex)
    s.cabinet(sc, tex, s.PERIOD / 2 + 1)
    low = -s.ROWS * s.ROW
    s.camera(sc, -s.PERIOD / 2, s.PERIOD / 2, low - .08, s.HEADER, WALL_PPM)
    a = exr.tone(shoot(sc, 160)[..., :3])
    h, r = round(s.HEADER * WALL_PPM), round(s.ROW * WALL_PPM) * s.ROWS
    print("seam", float(np.abs(a[:, 0] - a[:, -1]).mean()), "neighbour", float(np.abs(a[:, 0] - a[:, 1]).mean()))
    for name, part in (("header", a[:h]), ("wall", a[h:h + r]), ("plinth", a[h + r:])):
        save(name + ".webp", part)
        half = cv2.resize(part.astype(np.float32), None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
        save(name + "-1x.webp", half)


def sides(tex):
    edge = s.PERIOD / 2
    for name, x0, x1 in (("left", -edge, -edge + SIDE), ("right", edge - SIDE, edge)):
        got = []
        for walls in (False, True):
            sc = s.reset(tex)
            s.cabinet(sc, tex, edge if walls else edge + 1, walls=walls)
            s.camera(sc, x0, x1, -s.ROWS * s.ROW, 0, WALL_PPM)
            got.append(exr.tone(shoot(sc, 160)[..., :3]))
        # Which pixels are the wall itself.
        for m in bpy_objects(sc):
            if m.name.startswith("wall"):
                m["iswall"] = 1
        mask = wall_mask(sc)
        mask = cv2.dilate(mask.astype(np.uint8), np.ones((1, 7), np.uint8)) > 0   # no blended edge
        c, a = overlay(*got)
        c, a = np.where(mask[..., None], got[1], c), np.where(mask, 1, a)
        save(f"side-{name}.webp", c, a)


def bpy_objects(sc):
    return [o for o in sc.objects if o.type == "MESH"]


def wall_mask(sc):
    import bpy
    def emit(v):
        m = bpy.data.materials.new("id")
        m.use_nodes = True
        n = m.node_tree.nodes
        n.clear()
        e, o = n.new("ShaderNodeEmission"), n.new("ShaderNodeOutputMaterial")
        e.inputs[0].default_value = (v, v, v, 1)
        m.node_tree.links.new(e.outputs[0], o.inputs[0])
        return m
    on, off = emit(1), emit(0)
    for o in bpy_objects(sc):
        o.data.materials.clear()
        o.data.materials.append(on if "iswall" in o else off)
    sc.cycles.use_denoising = False
    return shoot(sc, 16)[..., 0] > .5


def title(tex):
    x, w, got = .05, .62, []
    for text in (None, TITLE):
        sc = s.reset(tex)
        s.cabinet(sc, tex, 2.4, title=text, font=FONT, title_x=x)
        s.camera(sc, 0, w, 0, s.HEADER, SPRITE_PPM)
        got.append(exr.tone(shoot(sc, 200)[..., :3]))
    c, a = overlay(*got)
    a = np.where(a < .03, 0, a)
    cols = np.where(a.max(0) > .2)[0]
    pad = round(.004 * SPRITE_PPM)
    lo, hi = max(cols[0] - pad, 0), cols[-1] + pad
    save("title.webp", c[:, lo:hi], a[:, lo:hi], q=92)


def pose(tex, fmt, sheets, seed):
    wpt, hpt = FORMATS[fmt]
    w, h = wpt / 72 * .0254, hpt / 72 * .0254
    frame = (-CELL / 2, CELL / 2, -2 * s.ROW, -s.ROW)
    sc = s.reset(tex)
    s.cabinet(sc, tex, 2.0)
    s.camera(sc, *frame, SPRITE_PPM)
    plain = exr.tone(shoot(sc, 160)[..., :3])
    made = s.paper(sc, w, h, sheets, seed)
    s.camera(sc, *frame, SPRITE_PPM * OVER)
    lit = shoot(sc, 96)[..., :3]
    s.id_pass(sc, made)
    ids = shoot(sc, 1)
    kind = np.round(ids[..., 2] * 4).astype(np.uint8)      # 0 wall, 2 lower sheets, 4 front page
    front = kind == 4
    light = fill(lit / np.array([s.PAPER, s.PAPER * .995, s.PAPER * .975], np.float32), front)
    uv = fill(ids[..., :2], front)
    H, W = front.shape
    small = lambda a, k: cv2.resize(a, (W // k, H // k), interpolation=cv2.INTER_AREA)
    rest = np.where((kind == 2)[..., None], exr.tone(lit), 0)
    png = lambda a: np.frombuffer(cv2.imencode(".png", a)[1].tobytes(), np.uint8)
    name = f"{fmt}-{sheets:02d}-{seed}"
    path = os.path.join(OUT, "poses", name + ".npz")
    np.savez_compressed(path, kind=png(kind), uv=small(uv, 8).astype(np.float32), light=small(light, 4).astype(np.float16),
                        rest=png((np.clip(rest, 0, 1) * 255 + .5).astype(np.uint8)[..., ::-1]))
    print(name, os.path.getsize(path) // 1024, "KB")
    # The shade it throws, with the part hidden behind the paper filled in for when it is lifted.
    seen = small((kind > 0).astype(np.float32), OVER) < .004
    seen = cv2.erode(seen.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    c, a = overlay(plain, exr.tone(small(lit, OVER)))
    # Bright spill is a trace of the sheet mirrored in the varnish; keep it, but only below the paper.
    f = fill(np.dstack([c * a[..., None], a]).astype(np.float32), seen)
    a = f[..., 3]
    f = cv2.resize(cv2.GaussianBlur(f, (0, 0), 1.2), None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
    a = f[..., 3]
    save(f"shade-{name}.webp", f[..., :3] / np.maximum(a, 1e-3)[..., None], a, q=70)


if __name__ == "__main__":
    tex = sys.argv[1]
    os.makedirs(os.path.join(OUT, "poses"), exist_ok=True)
    for job in sys.argv[2:]:
        part = job.split(":")
        if part[0] == "pose":
            pose(tex, part[1], int(part[2]), int(part[3]))
        else:
            {"wall": wall, "sides": sides, "title": title}[part[0]](tex)
