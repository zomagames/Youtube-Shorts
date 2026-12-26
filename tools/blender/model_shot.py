"""Real-model PBR shot: import a .glb, light it with a real HDRI, orbit/dolly camera with depth of field + glints.
blender -b -P model_shot.py -- model.glb hdri.hdr out_dir frames width height samples [style]"""
import bpy, sys, math, os
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
model, hdri, out = a[0], a[1], a[2]
N, W, H, S = int(a[3]), int(a[4]), int(a[5]), int(a[6])
STYLE = a[7] if len(a) > 7 else "studio"

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = S
sc.cycles.use_denoising = True; sc.cycles.max_bounces = 6
sc.cycles.sample_clamp_indirect = 8
sc.render.resolution_x, sc.render.resolution_y = W, H
sc.render.fps = 24; sc.frame_start, sc.frame_end = 1, N
sc.render.image_settings.file_format = "PNG"
sc.render.use_motion_blur = False
try:
    sc.view_settings.view_transform = "AgX"
except Exception:
    sc.view_settings.view_transform = "Filmic"
sc.view_settings.look = "None"

bpy.ops.import_scene.gltf(filepath=model)
bpy.context.view_layer.update()
objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
# normalise: centre and scale to ~4 units
lo = Vector((1e9,) * 3); hi = Vector((-1e9,) * 3)
for o in objs:
    for c in o.bound_box:
        v = o.matrix_world @ Vector(c)
        lo = Vector(map(min, lo, v)); hi = Vector(map(max, hi, v))
size = max(hi - lo); ctr = (lo + hi) / 2
root = bpy.data.objects.new("root", None); sc.collection.objects.link(root)
for o in bpy.context.scene.objects:
    if o.parent is None and o is not root:
        o.parent = root
ext = hi - lo
k = 3.0 / max(math.hypot(ext.x, ext.y), ext.z, 0.001)
root.scale = (k, k, k); root.location = -ctr * k
bpy.context.view_layer.update()
pivot = bpy.data.objects.new("pivot", None); sc.collection.objects.link(pivot)
root.parent = pivot
# make materials a bit more physical if the model came without PBR detail
for o in objs:
    for m in o.data.materials:
        if m and m.use_nodes:
            b = m.node_tree.nodes.get("Principled BSDF")
            if b:
                bc = b.inputs["Base Color"]
                lum = sum(bc.default_value[:3]) / 3
                if not bc.links and lum < 0.2:
                    bc.default_value = (0.62, 0.62, 0.66, 1)   # model came out black: give it a neutral metal/foil colour
                b.inputs["Metallic"].default_value = min(b.inputs["Metallic"].default_value, 0.4)
                b.inputs["Roughness"].default_value = min(max(b.inputs["Roughness"].default_value, 0.25), 0.5)

# HDRI world + a dark backdrop option
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
nt = w.node_tree; nt.nodes.clear()
env = nt.nodes.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(hdri)
bgn = nt.nodes.new("ShaderNodeBackground"); outn = nt.nodes.new("ShaderNodeOutputWorld")
bgn.inputs[1].default_value = 1.0 if STYLE == "studio" else 1.6
nt.links.new(env.outputs[0], bgn.inputs[0]); nt.links.new(bgn.outputs[0], outn.inputs[0])
if STYLE == "studio":
    lp = nt.nodes.new("ShaderNodeLightPath"); mix = nt.nodes.new("ShaderNodeMixShader"); blk = nt.nodes.new("ShaderNodeBackground")
    blk.inputs[0].default_value = (0.012, 0.014, 0.02, 1)
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0]); nt.links.new(bgn.outputs[0], mix.inputs[1])
    nt.links.new(blk.outputs[0], mix.inputs[2]); nt.links.new(mix.outputs[0], outn.inputs[0])
    for nm, loc, col, en, sz in (("key", (5, -6, 5), (1.0, 0.82, 0.62), 1400, 3), ("rim", (-6, 5, 4), (0.5, 0.7, 1.0), 1100, 3)):
        L = bpy.data.lights.new(nm, "AREA"); L.energy = en; L.color = col; L.size = sz
        Lo = bpy.data.objects.new(nm, L); sc.collection.objects.link(Lo); Lo.location = loc
        c = Lo.constraints.new("TRACK_TO"); c.target = pivot; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"
if STYLE == "space":
    sc.render.film_transparent = False
    # dark space look: HDRI only reflected, camera sees black
    lp = nt.nodes.new("ShaderNodeLightPath"); mix = nt.nodes.new("ShaderNodeMixShader")
    blk = nt.nodes.new("ShaderNodeBackground")
    tc2 = nt.nodes.new("ShaderNodeTexCoord"); nz = nt.nodes.new("ShaderNodeTexVoronoi")
    nz.feature = "F1"; nz.inputs["Scale"].default_value = 140; ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0; ramp.color_ramp.elements[0].color = (25, 25, 30, 1)
    ramp.color_ramp.elements[1].position = 0.045; ramp.color_ramp.elements[1].color = (0.003, 0.005, 0.014, 1)
    nt.links.new(tc2.outputs["Window"] if False else tc2.outputs["Generated"], nz.inputs["Vector"]); nt.links.new(nz.outputs["Distance"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], blk.inputs[0])
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0]); nt.links.new(bgn.outputs[0], mix.inputs[1])
    nt.links.new(blk.outputs[0], mix.inputs[2]); nt.links.new(mix.outputs[0], outn.inputs[0])
    sun = bpy.data.lights.new("sun", "SUN"); sun.energy = 9; sun.angle = math.radians(2)
    so = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so); so.rotation_euler = (math.radians(55), 0, math.radians(-40))
# warm key + cool rim for shape and gloss on the metal
for nm, loc, col, en, sz in (("rim", (-6, 5, 4), (0.5, 0.7, 1.0), 900, 3), ("fill", (6, -6, 2), (1.0, 0.85, 0.7), 500, 4)):
    L = bpy.data.lights.new(nm, "AREA"); L.energy = en; L.color = col; L.size = sz
    Lo = bpy.data.objects.new(nm, L); sc.collection.objects.link(Lo); Lo.location = loc
    c = Lo.constraints.new("TRACK_TO"); c.target = pivot; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"

# camera: slow orbit + push-in, DOF on the model
tgt = bpy.data.objects.new("tgt", None); sc.collection.objects.link(tgt); tgt.location = (0, 0, -0.05)
cd = bpy.data.cameras.new("c"); cd.lens = 65
hr = 1.5 * 1.0  # normalised horizontal radius (model fits in a 3.0 wide circle)
hfov = 2 * math.atan((36 * W / H) / (2 * 65))
base = hr / math.tan(hfov / 2) * 0.78; cd.dof.use_dof = True; cd.dof.focus_object = tgt; cd.dof.aperture_fstop = 3.2
cam = bpy.data.objects.new("c", cd); sc.collection.objects.link(cam); sc.camera = cam
tc = cam.constraints.new("TRACK_TO"); tc.target = tgt; tc.track_axis = "TRACK_NEGATIVE_Z"; tc.up_axis = "UP_Y"
for f in (1, N):
    t = (f - 1) / (N - 1)
    ang = math.radians(-40 + 80 * t); dist = base * (1.15 - 0.4 * t)
    cam.location = (dist * math.sin(ang), -dist * math.cos(ang), dist * (0.2 - 0.12 * t))
    cam.keyframe_insert("location", frame=f)
pivot.rotation_euler = (0, 0, 0); pivot.keyframe_insert("rotation_euler", frame=1)
pivot.rotation_euler = (0, 0, math.radians(35)); pivot.keyframe_insert("rotation_euler", frame=N)

sc.use_nodes = True
cn = sc.node_tree; cn.nodes.clear()
rl = cn.nodes.new("CompositorNodeRLayers"); gl = cn.nodes.new("CompositorNodeGlare"); gl.glare_type = "FOG_GLOW"; gl.threshold = 0.9; gl.quality = "MEDIUM"
co = cn.nodes.new("CompositorNodeComposite"); cn.links.new(rl.outputs["Image"], gl.inputs["Image"]); cn.links.new(gl.outputs["Image"], co.inputs["Image"])
os.makedirs(out, exist_ok=True)
sc.render.filepath = out + "/f_"
bpy.ops.render.render(animation=True)
