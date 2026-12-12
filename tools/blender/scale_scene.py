"""Blender scene: real 3D height comparison. Run:
blender -b -P scale_scene.py -- spec.json out_dir
spec: {"seconds": 12, "fps": 24, "items": [{"name":"Eiffel Tower","height":330,"shape":"tower","color":[0.6,0.6,0.7]}]}
shapes: tower | mountain | box | person | sphere
Rendered with the Workbench engine (CPU, no GPU needed, fast)."""
import bpy, sys, json, math
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
spec = json.load(open(argv[0]))
out = argv[1]
fps = spec.get("fps", 24)
secs = spec.get("seconds", 12)
items = spec["items"]
W, H = spec.get("width", 540), spec.get("height", 960)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.render.resolution_x, sc.render.resolution_y = W, H
sc.render.fps = fps
sc.frame_start, sc.frame_end = 1, int(secs * fps)
sc.render.image_settings.file_format = "PNG"
sh = sc.display.shading
sh.light = "STUDIO"
sh.color_type = "OBJECT"
sh.show_shadows = True
sh.shadow_intensity = 0.35
sh.show_cavity = False
sc.display.render_aa = "8"
sc.view_settings.view_transform = "Standard"
world = bpy.data.worlds.new("w"); sc.world = world
world.color = (0.55, 0.78, 0.95)

maxh = max(i["height"] for i in items)
gap = maxh * 0.28


def mat_obj(o, color):
    o.color = (*color, 1.0)


def add(kind, h, color):
    objs = []
    if kind == "mountain":
        bpy.ops.mesh.primitive_cone_add(vertices=7, radius1=h * 0.55, depth=h, location=(0, 0, h / 2))
        o = bpy.context.active_object; mat_obj(o, color); objs.append(o)
        bpy.ops.mesh.primitive_cone_add(vertices=7, radius1=h * 0.16, depth=h * 0.3, location=(0, 0, h * 0.85))
        c = bpy.context.active_object; mat_obj(c, (0.97, 0.97, 1.0)); objs.append(c)
    elif kind == "tower":
        w = h * 0.09
        bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=w * 1.5, radius2=w * 0.25, depth=h * 0.9, location=(0, 0, h * 0.45))
        o = bpy.context.active_object; mat_obj(o, color); objs.append(o)
        bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=w * 0.25, depth=h * 0.1, location=(0, 0, h * 0.95))
        t = bpy.context.active_object; mat_obj(t, color); objs.append(t)
    elif kind == "person":
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=h * 0.12, depth=h * 0.8, location=(0, 0, h * 0.4))
        o = bpy.context.active_object; mat_obj(o, color); objs.append(o)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=h * 0.1, location=(0, 0, h * 0.9))
        s = bpy.context.active_object; mat_obj(s, (0.95, 0.8, 0.7)); objs.append(s)
    elif kind == "sphere":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=h / 2, location=(0, 0, h / 2))
        o = bpy.context.active_object; mat_obj(o, color); objs.append(o)
    else:  # box skyscraper
        w = h * 0.12
        bpy.ops.mesh.primitive_cube_add(location=(0, 0, h / 2))
        o = bpy.context.active_object; o.scale = (w, w, h / 2); mat_obj(o, color); objs.append(o)
    return objs


xs = []
x = 0.0
for it in items:
    xs.append(x)
    for o in add(it.get("shape", "box"), it["height"], it.get("color", [0.8, 0.8, 0.85])):
        o.location.x += x
    x += max(it["height"] * 0.55, maxh * 0.12) + gap

# ground
bpy.ops.mesh.primitive_plane_add(size=1, location=(x / 2, 0, 0))
g = bpy.context.active_object; g.scale = (x * 3, maxh * 30, 1); g.color = (0.42, 0.62, 0.38, 1)

# labels (face camera which looks toward +y), sized relative to their own item
for it, px in zip(items, xs):
    ts = it["height"] * 0.06
    bpy.ops.object.text_add(location=(px, -it["height"] * 0.35, ts * 0.3))
    t = bpy.context.active_object
    t.data.body = f"{it['name']}  {it['height']:,} m"
    t.data.size = ts; t.data.align_x = "CENTER"
    t.rotation_euler = (math.radians(90), 0, 0)
    t.color = (1, 1, 1, 1)

# camera: dolly from item to item, framing each by its own height
cam_d = bpy.data.cameras.new("c"); cam_d.lens = 28; cam_d.sensor_fit = "VERTICAL"
cam_d.clip_start = max(0.5, maxh * 0.003); cam_d.clip_end = maxh * 60
cam = bpy.data.objects.new("c", cam_d); sc.collection.objects.link(cam); sc.camera = cam
f0, f1 = sc.frame_start, sc.frame_end
n = len(items)
focus = spec.get("focus") or [{"t": secs * i / max(1, n - 1), "i": i} for i in range(n)]
row_w = (xs[-1] - xs[0]) + maxh * 0.8
for fk in focus:
    f = f0 + int(fk["t"] * fps)
    f = min(max(f, f0), f1)
    if fk["i"] < 0:   # wide shot of the whole row
        cam.location = ((xs[0] + xs[-1]) / 2, -max(row_w * 1.5, maxh * 2.2), maxh * 0.5)
    else:
        h = items[fk["i"]]["height"]
        cam.location = (xs[fk["i"]], -h * 2.0, h * 0.45)
    cam.rotation_euler = (math.radians(90), 0, 0)
    cam.keyframe_insert("location", frame=f)

sc.render.filepath = out.rstrip("/") + "/f_"
bpy.ops.render.render(animation=True)
