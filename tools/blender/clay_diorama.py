"""Stylised 'tiny clay diorama' shot: a forest island, a meteor streaks in, trees fall outward in a ring.
blender -b -P clay_diorama.py -- out_dir [frames] [width] [height] [samples]"""
import bpy, sys, math, random
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
out = a[0]
N = int(a[1]) if len(a) > 1 else 72
W = int(a[2]) if len(a) > 2 else 540
H = int(a[3]) if len(a) > 3 else 960
SAMPLES = int(a[4]) if len(a) > 4 else 24
random.seed(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = True
try:
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
except Exception:
    pass
sc.cycles.max_bounces = 4
sc.render.resolution_x, sc.render.resolution_y = W, H
sc.render.fps = 24
sc.frame_start, sc.frame_end = 1, N
sc.render.image_settings.file_format = "PNG"
sc.view_settings.view_transform = "Filmic" if "Filmic" in bpy.types.ColorManagedViewSettings.bl_rna.properties["view_transform"].enum_items.keys() else "Standard"


def mat(name, col, rough=0.55, emit=0.0, emit_col=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color" if "Emission Color" in b.inputs else "Emission"].default_value = (*(emit_col or col), 1)
        b.inputs["Emission Strength"].default_value = emit
    return m


def soft(o, level=2, bevel=0.03):
    bv = o.modifiers.new("b", "BEVEL"); bv.width = bevel; bv.segments = 3
    if level:
        ss = o.modifiers.new("s", "SUBSURF"); ss.levels = level; ss.render_levels = level
    bpy.ops.object.shade_smooth()


def obj(op, m, **kw):
    op(**kw)
    o = bpy.context.active_object
    o.data.materials.append(m)
    return o


GRASS = mat("grass", (0.36, 0.62, 0.25), 0.8)
SOIL = mat("soil", (0.35, 0.2, 0.12), 0.9)
TRUNK = mat("trunk", (0.38, 0.24, 0.14), 0.8)
LEAF = [mat("l1", (0.12, 0.45, 0.2), 0.75), mat("l2", (0.18, 0.55, 0.22), 0.75), mat("l3", (0.1, 0.38, 0.22), 0.75)]
ROCK = mat("rock", (0.25, 0.22, 0.2), 0.6, emit=6, emit_col=(1.0, 0.35, 0.05))
FIRE = mat("fire", (1, 0.5, 0.1), 0.5, emit=14, emit_col=(1.0, 0.45, 0.08))

# island
top = obj(bpy.ops.mesh.primitive_cylinder_add, GRASS, vertices=64, radius=5.2, depth=0.5, location=(0, 0, -0.05)); soft(top, 1, 0.15)
base = obj(bpy.ops.mesh.primitive_cone_add, SOIL, vertices=64, radius1=5.1, radius2=3.2, depth=2.4, location=(0, 0, -1.5)); soft(base, 1, 0.1)

# trees in rings; those inside the blast radius fall outward
trees = []
for _ in range(110):
    r = 5.0 * math.sqrt(random.random()) * 0.93
    t = random.random() * math.tau
    x, y = r * math.cos(t), r * math.sin(t)
    s = random.uniform(0.7, 1.25)
    tr = obj(bpy.ops.mesh.primitive_cylinder_add, TRUNK, vertices=10, radius=0.07 * s, depth=0.5 * s, location=(0, 0, 0.25 * s))
    parts = [tr]
    for k in range(3):
        c = obj(bpy.ops.mesh.primitive_cone_add, random.choice(LEAF), vertices=12, radius1=(0.42 - 0.08 * k) * s,
                radius2=0.02, depth=0.55 * s, location=(0, 0, (0.55 + 0.3 * k) * s))
        soft(c, 1, 0.03); parts.append(c)
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = tr
    bpy.ops.object.join()
    tree = bpy.context.active_object
    bpy.context.scene.cursor.location = (0, 0, 0)
    bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
    tree.location = (x, y, 0.2)
    tree.rotation_euler = (0, 0, random.random() * 6)
    trees.append((tree, math.hypot(x, y), math.atan2(y, x)))

IMPACT = 34  # frame of impact
for tree, d, ang in trees:
    tree.keyframe_insert("rotation_euler", frame=1)
    tree.keyframe_insert("location", frame=1)
    if d < 3.8:
        delay = int(d * 1.6)
        f0 = IMPACT + delay
        z0 = tree.rotation_euler[2]
        tree.keyframe_insert("rotation_euler", frame=f0)
        tilt = math.radians(88)
        # fall radially outward: rotate about the axis perpendicular to the radial direction
        tree.rotation_mode = "XYZ"
        tree.rotation_euler = (math.sin(ang) * -tilt, math.cos(ang) * tilt, z0)
        tree.keyframe_insert("rotation_euler", frame=f0 + 14)
        tree.location = (tree.location.x, tree.location.y, 0.12)
        tree.keyframe_insert("location", frame=f0 + 14)

# meteor
m = obj(bpy.ops.mesh.primitive_ico_sphere_add, ROCK, radius=0.45, subdivisions=3, location=(-9, -3, 12)); soft(m, 0, 0.0)
tail = obj(bpy.ops.mesh.primitive_cone_add, FIRE, vertices=24, radius1=0.4, radius2=0.0, depth=7, location=(0, 0, 0))
tail.parent = m
direction = Vector((9, 3, -12))
tail.rotation_euler = (0, math.radians(0), 0)
tail.location = (0, 0, 0)
# orient: cone points +Z, we want tail behind meteor along -direction
q = (-direction).to_track_quat("Z", "Y")
tail.rotation_mode = "QUATERNION"
tail.rotation_quaternion = q
tail.location = (-direction.normalized() * 3.5)
m.keyframe_insert("location", frame=1)
m.location = (0, 0, 0.3)
m.keyframe_insert("location", frame=IMPACT)
m.scale = (1, 1, 1); m.keyframe_insert("scale", frame=IMPACT)
m.scale = (0.001, 0.001, 0.001); m.keyframe_insert("scale", frame=IMPACT + 1)
m.location = (-9, -3, 12)
bpy.context.view_layer.update()
m.location = (-9, -3, 12); m.keyframe_insert("location", frame=1)
m.location = (0, 0, 0.3); m.keyframe_insert("location", frame=IMPACT)

# blast: glowing expanding shock sphere
bl = obj(bpy.ops.mesh.primitive_uv_sphere_add, FIRE, radius=1, segments=48, ring_count=24, location=(0, 0, 0.2))
bl.scale = (0.001,) * 3; bl.keyframe_insert("scale", frame=IMPACT)
bl.scale = (3.4, 3.4, 1.7); bl.keyframe_insert("scale", frame=IMPACT + 16)
bl.scale = (0.001,) * 3; bl.keyframe_insert("scale", frame=IMPACT + 34)
bl.hide_render = True; bl.keyframe_insert("hide_render", frame=1)
bl.hide_render = False; bl.keyframe_insert("hide_render", frame=IMPACT)

# light / world
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.75, 0.85, 1.0, 1); bg.inputs[1].default_value = 0.9
sun = bpy.data.lights.new("sun", "SUN"); sun.energy = 3.2; sun.angle = math.radians(12)
so = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so); so.rotation_euler = (math.radians(50), 0, math.radians(35))
fl = bpy.data.lights.new("fl", "POINT"); fl.energy = 9000; fl.color = (1, 0.5, 0.2); fl.shadow_soft_size = 1.5
fo = bpy.data.objects.new("fl", fl); sc.collection.objects.link(fo); fo.location = (0, 0, 2)
fl.energy = 0; fl.keyframe_insert("energy", frame=IMPACT - 1)
fl.energy = 9000; fl.keyframe_insert("energy", frame=IMPACT + 6)
fl.energy = 0; fl.keyframe_insert("energy", frame=IMPACT + 40)

# camera orbits slowly, DOF on the island centre
tgt = bpy.data.objects.new("tgt", None); sc.collection.objects.link(tgt); tgt.location = (0, 0, 0.6)
cam_d = bpy.data.cameras.new("cam"); cam_d.lens = 50
cam_d.dof.use_dof = True; cam_d.dof.focus_object = tgt; cam_d.dof.aperture_fstop = 5.6
cam = bpy.data.objects.new("cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
tc = cam.constraints.new("TRACK_TO"); tc.target = tgt; tc.track_axis = "TRACK_NEGATIVE_Z"; tc.up_axis = "UP_Y"
for f in (1, N):
    ang = math.radians(-25 + 55 * (f - 1) / (N - 1))
    dist = 19 - 4 * (f - 1) / (N - 1)
    cam.location = (dist * math.sin(ang), -dist * math.cos(ang), 9.5 - 2 * (f - 1) / (N - 1))
    cam.keyframe_insert("location", frame=f)

sc.render.filepath = out + "/f_"
import os
os.makedirs(out, exist_ok=True)
bpy.ops.render.render(animation=True)
