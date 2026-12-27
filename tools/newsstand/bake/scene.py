"""The cabinet and the papers, modelled at real size (metres) for Cycles.

x runs right, y runs away from the viewer, z runs up. The camera is orthographic and
looks down by THETA, so every bay of the shelf is seen from the same angle and a baked
paper fits any bay. A point's height on the page is v = z*cos(THETA) + y*sin(THETA).
"""
import math
import os
import random

import bpy
import bmesh
from mathutils import Vector

THETA = math.radians(14)
ROW = 0.42            # page height of one shelf bay
PITCH = ROW / math.cos(THETA)
ROWS = 5
LIP = 0.034           # thickness of a shelf board
DEPTH = 0.15          # lip to back panel
PERIOD = 2.6          # the grain repeats after this width, so the wall tiles
HEADER = 0.092
SPLAY = 0.05          # how far a side wall leans in towards the back
FOOT = 0.052          # where a paper stands on the shelf
LEAN = math.radians(17)

S, C = math.sin(THETA), math.cos(THETA)


def v(y, z):
    return z * C + y * S


def reset(textures):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type == "METAL"
    sc.cycles.device = "GPU"
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.cycles.max_bounces = 6
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.01
    sc.view_settings.view_transform = "Raw"
    sc.render.image_settings.file_format = "OPEN_EXR"
    sc.render.image_settings.color_depth = "16"
    lights(sc)
    return sc


def lights(sc):
    w = bpy.data.worlds.new("room")
    sc.world = w
    w.use_nodes = True
    n, l = w.node_tree.nodes, w.node_tree.links
    # A room that is brighter overhead: gives the round-overs and the varnish something to catch.
    geo, sep = n.new("ShaderNodeNewGeometry"), n.new("ShaderNodeSeparateXYZ")
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = 0.30, (.17, .13, .10, 1)
    ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = 0.95, (1.0, .97, .92, 1)
    m = n.new("ShaderNodeMapRange")
    m.inputs["From Min"].default_value, m.inputs["From Max"].default_value = -1, 1
    l.new(geo.outputs["Incoming"], sep.inputs[0])
    neg = n.new("ShaderNodeMath")
    neg.operation, neg.inputs[1].default_value = "MULTIPLY", -1
    l.new(sep.outputs["Z"], neg.inputs[0])
    l.new(neg.outputs[0], m.inputs["Value"])
    l.new(m.outputs[0], ramp.inputs[0])
    l.new(ramp.outputs[0], n["Background"].inputs[0])
    n["Background"].inputs[1].default_value = 0.72
    sun = bpy.data.lights.new("lamp", "SUN")
    sun.energy, sun.angle, sun.color = 2.7, math.radians(30), (1.0, .955, .88)
    o = bpy.data.objects.new("lamp", sun)
    o.rotation_euler = Vector((.34, 1.0, -1.18)).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(o)


def camera(sc, x0, x1, v0, v1, ppm):
    cam = bpy.data.cameras.new("cam")
    cam.type = "ORTHO"
    o = bpy.data.objects.new("cam", cam)
    sc.collection.objects.link(o)
    sc.camera = o
    w, h = x1 - x0, v1 - v0
    sc.render.resolution_x, sc.render.resolution_y = round(w * ppm), round(h * ppm)
    cam.ortho_scale = max(w, h)
    mid = (v0 + v1) / 2
    d = Vector((0, C, -S))
    up = Vector((0, S, C))
    o.location = Vector(((x0 + x1) / 2, 0, 0)) + up * mid - d * 5
    o.rotation_euler = (math.pi / 2 - THETA, 0, 0)
    cam.clip_end = 20


def wood(tex, name, colour, off=(0, 0), flip=False, tone=1.0, carve=None, vscale=1.8):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    b = n["Principled BSDF"]
    uv, mp = n.new("ShaderNodeUVMap"), n.new("ShaderNodeMapping")
    uv.uv_map = "uv"
    mp.inputs["Location"].default_value = (off[0], off[1], 0)
    mp.inputs["Scale"].default_value = (1 / PERIOD, 1 / vscale, 1)
    l.new(uv.outputs[0], mp.inputs[0])

    def img(kind, space):
        t = n.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(os.path.join(tex, f"cherry_veneer_{kind}.jpg"), check_existing=True)
        t.image.colorspace_settings.name = space
        t.interpolation = "Cubic"
        l.new(mp.outputs[0], t.inputs[0])
        return t

    d = img("Diffuse", "sRGB")
    # Oil the raw veneer: deepen the figure, then pull it from pink towards honey.
    g = n.new("ShaderNodeGamma")
    g.inputs[1].default_value = 1.9
    l.new(d.outputs[0], g.inputs[0])
    mul = n.new("ShaderNodeMix")
    mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
    mul.inputs["Factor"].default_value = 1
    l.new(g.outputs[0], mul.inputs[6])
    mul.inputs[7].default_value = (*[c * tone for c in colour], 1)
    out = mul.outputs[2]
    if carve is not None:
        # The cut face is scorched, as a routed letter is.
        geo, sep = n.new("ShaderNodeNewGeometry"), n.new("ShaderNodeSeparateXYZ")
        l.new(geo.outputs["Position"], sep.inputs[0])
        r = n.new("ShaderNodeMapRange")
        r.inputs["From Min"].default_value, r.inputs["From Max"].default_value = carve + .0002, carve + .0011
        l.new(sep.outputs["Y"], r.inputs["Value"])
        mix = n.new("ShaderNodeMix")
        mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
        l.new(r.outputs[0], mix.inputs["Factor"])
        l.new(out, mix.inputs[6])
        mix.inputs[7].default_value = (.23, .15, .10, 1)
        out = mix.outputs[2]
    l.new(out, b.inputs["Base Color"])
    ro = img("Rough", "Non-Color")
    r = n.new("ShaderNodeMapRange")
    r.inputs["To Min"].default_value, r.inputs["To Max"].default_value = .30, .62
    l.new(ro.outputs[0], r.inputs["Value"])
    l.new(r.outputs[0], b.inputs["Roughness"])
    nm, nt = n.new("ShaderNodeNormalMap"), img("nor_gl", "Non-Color")
    nm.uv_map = "uv"
    nm.inputs["Strength"].default_value = .55
    l.new(nt.outputs[0], nm.inputs["Color"])
    l.new(nm.outputs[0], b.inputs["Normal"])
    b.inputs["Coat Weight"].default_value = .32
    b.inputs["Coat Roughness"].default_value = .16
    return m


def board(sc, name, lo, hi, mat, along="x", radius=0.0):
    """A box from lo to hi with box-projected UVs whose u follows the grain direction."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for p in bm.verts:
        p.co = Vector([(a + b) / 2 + c * (b - a) for a, b, c in zip(lo, hi, p.co)])
    if radius:
        bmesh.ops.bevel(bm, geom=[e for e in bm.edges if abs((e.verts[0].co - e.verts[1].co).x) > .5],
                        offset=radius, segments=6, profile=.5, affect="EDGES", clamp_overlap=True)
    project(bm, along)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = bool(radius)
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    sc.collection.objects.link(o)
    if radius:
        me.set_sharp_from_angle(angle=math.radians(40))
    return o


def project(bm, along="x"):
    layer = bm.loops.layers.uv.get("uv") or bm.loops.layers.uv.new("uv")
    bm.normal_update()
    for f in bm.faces:
        n = f.normal
        for lp in f.loops:
            c = lp.vert.co
            if along == "x":
                # Wrap the grain over the edge: top face continues the front face.
                lp[layer].uv = (c.x, c.z - c.y)
            else:
                lp[layer].uv = (c.z, c.x - c.y)


HONEY = (1.12, 1.74, 2.30)   # takes the oiled veneer to pale honey


def cabinet(sc, tex, half, walls=False, title=None, font=None, title_x=0.0, rows=ROWS):
    """Bay 0 is the top one. Its lower lip ends at v = -ROW, the header's lower edge at v = 0."""
    rnd = random.Random(7)
    top = LIP  # z of the header board's lower edge is 0; the first shelf sits one pitch down
    for k in range(-1, rows):
        z = -(k + 1) * PITCH + LIP      # walking surface of shelf k
        # Back panel: its own sheet per bay, a shade darker than the shelves.
        voff = [0.02, .40, .74, .55, .21][k % 5]
        back = wood(tex, f"back{k}", HONEY, (rnd.random(), voff), tone=.84)
        board(sc, f"back{k}", (-half, DEPTH, z - .001), (half, DEPTH + .01, z + PITCH), back)
        if k == -1:
            continue
        lip = wood(tex, f"shelf{k}", HONEY, (rnd.random(), [.62, .33, .86, .47, .10][k % 5]), tone=1.12)
        board(sc, f"shelf{k}", (-half, 0, z - LIP), (half, DEPTH, z), lip, radius=.0032)
    # The plinth under the last shelf, set back so the lip throws a shadow on it.
    foot = -rows * PITCH
    board(sc, "plinth", (-half, .012, foot - .3), (half, .03, foot + .002),
          wood(tex, "plinth", HONEY, (.44, .52), tone=1.0))
    face = -.007
    hm = wood(tex, "header", HONEY, (.12, .29), tone=1.10, carve=face if title else None)
    head = board(sc, "header", (-half, face, 0), (half, DEPTH, HEADER + .03), hm, radius=.0032)
    if title:
        engrave(sc, head, title, font, title_x, face, hm)
    if walls:
        wm = wood(tex, "wall", HONEY, (.3, .45), tone=1.0)
        lo, hi = -(rows + 1) * PITCH, .05
        for side in (-1, 1):
            bm = bmesh.new()
            pts = [(side * half, .004), (side * (half - SPLAY), DEPTH), (side * (half + .1), DEPTH), (side * (half + .1), .004)]
            a = [bm.verts.new((x, y, lo)) for x, y in pts]
            b = [bm.verts.new((x, y, hi)) for x, y in pts]
            for i in range(4):
                bm.faces.new((a[i], a[(i + 1) % 4], b[(i + 1) % 4], b[i]))
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            project(bm, "z")
            me = bpy.data.meshes.new("wall")
            bm.to_mesh(me)
            bm.free()
            me.materials.append(wm)
            sc.collection.objects.link(bpy.data.objects.new("wall", me))


def engrave(sc, head, text, font, x, face, mat):
    cu = bpy.data.curves.new("title", "FONT")
    cu.body, cu.size = text, .056
    cu.font = bpy.data.fonts.load(font)
    cu.align_x, cu.align_y = "LEFT", "CENTER"
    cu.extrude, cu.bevel_depth, cu.bevel_resolution, cu.resolution_u = .0016, 0, 0, 24
    cu.space_character = 1.01
    o = bpy.data.objects.new("title", cu)
    sc.collection.objects.link(o)
    o.location, o.rotation_euler = (x, face, HEADER * .5 / C), (math.pi / 2, 0, 0)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    cut = bpy.data.objects.new("cut", me)
    cut.matrix_world = o.matrix_world
    sc.collection.objects.link(cut)
    bpy.data.objects.remove(o)
    md = head.modifiers.new("cut", "BOOLEAN")
    md.operation, md.solver, md.object = "DIFFERENCE", "EXACT", cut
    md.use_self = True
    cut.hide_render = True
    bpy.context.view_layer.update()
    ev = bpy.data.meshes.new_from_object(head.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    head.modifiers.clear()
    bm = bmesh.new()
    bm.from_mesh(ev)
    project(bm, "x")
    bm.to_mesh(ev)
    bm.free()
    for p in ev.polygons:
        p.use_smooth = False
    ev.materials.clear()
    ev.materials.append(mat)
    head.data = ev
    bpy.data.objects.remove(cut)


def render(sc, path, samples):
    sc.cycles.samples = samples
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


# ---- papers -------------------------------------------------------------------------

def flat(name, colour, rough=.7, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*colour, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    return m


PAPER = .84     # albedo of the blank sheet; the light map is divided by it


def paper(sc, w, h, sheets, seed, bay=1):
    """A stapled stack leaning on the back panel of a bay. Returns (front sheet, others)."""
    rnd = random.Random(seed)
    z0 = -(bay + 1) * PITCH + LIP
    roll = math.radians(rnd.uniform(-.55, .55))
    curl, bow, sag = rnd.uniform(.006, .015), rnd.uniform(.0015, .004), rnd.uniform(.002, .0045)
    gap = .0005
    white = flat("sheet", (PAPER, PAPER * .995, PAPER * .975), .62)
    up, out = Vector((0, math.sin(LEAN), math.cos(LEAN))), Vector((0, -math.cos(LEAN), math.sin(LEAN)))
    nx, ny = 48, 64
    made = []
    for i in range(sheets):                      # sheet 0 is the front page
        k = i / max(sheets - 1, 1)
        dx, db = (i * .00016 + rnd.uniform(-.0005, .0009), rnd.uniform(0, .0006)) if i else (0, 0)
        turn = rnd.uniform(-.0016, .0016) if i else 0
        c = curl * (1 - .72 * k) * (1 if i == 0 else rnd.uniform(.75, 1))
        me = bpy.data.meshes.new(f"sheet{i}")
        vs, fs, uvs = [], [], []
        for q in range(ny + 1):
            for p in range(nx + 1):
                s, t = p / nx, q / ny
                a, b = (s - .5) * w, t * h
                e = max(0.0, s + (1 - t) * .8 - 1.36) / .44
                n = -sag * math.sin(math.pi * t) - bow * (2 * s - 1) ** 2 + c * e * e - i * gap
                a, b = a + dx + turn * (b - h), b + db - turn * a + .35 * c * e * e
                a, b = a * math.cos(roll) - b * math.sin(roll), b * math.cos(roll) + a * math.sin(roll) + abs(math.sin(roll)) * w / 2
                vs.append(Vector((a, FOOT, z0)) + up * b + out * (n + sheets * gap + .004))
                uvs.append((s, t))
        for q in range(ny):
            for p in range(nx):
                j = q * (nx + 1) + p
                fs.append((j, j + 1, j + nx + 2, j + nx + 1))
        me.from_pydata(vs, [], fs)
        layer = me.uv_layers.new(name="page")
        for lp in me.loops:
            layer.data[lp.index].uv = uvs[lp.vertex_index]
        for f in me.polygons:
            f.use_smooth = True
        me.materials.append(white)
        o = bpy.data.objects.new(f"sheet{i}", me)
        sc.collection.objects.link(o)
        made.append(o)
    if sheets == 1:
        return made, None
    # The staple, 14 mm in from the top left corner.
    g = made[0].data.vertices[(ny - 3) * (nx + 1) + 3].co
    n = made[0].data.polygons[(ny - 3) * nx + 3].normal
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for x in bm.verts:
        x.co = Vector((x.co.x * .0125, x.co.y * .0009, x.co.z * .0007))
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=.0002, segments=2, affect="EDGES")
    me = bpy.data.meshes.new("staple")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(flat("steel", (.62, .62, .64), .28, 1.0))
    st = bpy.data.objects.new("staple", me)
    st.rotation_mode = "QUATERNION"
    n = n if n.y < 0 else -n
    st.rotation_quaternion = n.to_track_quat("Z", "Y")
    st.location = g + n * .0005
    sc.collection.objects.link(st)
    bpy.context.view_layer.update()
    st.rotation_quaternion = st.rotation_quaternion @ __import__("mathutils").Quaternion((0, 0, 1), math.radians(45))
    return made, st


def id_pass(sc, sheets, staple):
    """Flat colours instead of light: front page -> (u, v, 1), other sheets -> blue .5, staple -> .25."""
    def emit(name, rgb=None):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        n, l = m.node_tree.nodes, m.node_tree.links
        n.clear()
        e, o = n.new("ShaderNodeEmission"), n.new("ShaderNodeOutputMaterial")
        l.new(e.outputs[0], o.inputs[0])
        if rgb is None:
            uv, sep, com = n.new("ShaderNodeUVMap"), n.new("ShaderNodeSeparateXYZ"), n.new("ShaderNodeCombineXYZ")
            uv.uv_map = "page"
            l.new(uv.outputs[0], sep.inputs[0])
            l.new(sep.outputs[0], com.inputs[0])
            l.new(sep.outputs[1], com.inputs[1])
            com.inputs[2].default_value = 1
            l.new(com.outputs[0], e.inputs[0])
        else:
            e.inputs[0].default_value = (*rgb, 1)
        return m
    black, rest = emit("black", (0, 0, 0)), emit("rest", (0, 0, .5))
    for o in sc.objects:
        if o.type == "MESH":
            o.data.materials.clear()
            o.data.materials.append(black)
    for o in sheets:
        o.data.materials[0] = rest
    sheets[0].data.materials[0] = emit("front")
    if staple:
        staple.data.materials[0] = emit("staple", (0, 0, .25))
    sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0
    for o in sc.objects:
        if o.type == "LIGHT":
            o.hide_render = True
    sc.cycles.use_denoising = False
    sc.cycles.use_adaptive_sampling = False
    sc.cycles.pixel_filter_type = "BOX"
    sc.cycles.filter_width = .01
    sc.render.image_settings.color_depth = "32"
