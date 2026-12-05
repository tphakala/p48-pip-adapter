"""
Blender scene for images/board_with_connector.webp: the routed board (GLB)
soldered into a modelled Neutrik NC3MXX-B male XLR (black housing, gold
contacts), showing the sandwich mount:
pins 1 and 2 on the front (component) face, pin 3 on the back.

The connector is modelled here from measurements, so no third-party mesh is
needed.  Dimensions come from Neutrik's own NC3MXX STEP model and assembly
drawing (BDA 158):

  * mating pins      dia 2.38 mm, 12.4 mm proud of the insert face, chamfered
                     with a rounded tip
  * pin pattern      pins 1 and 2 are 8.1 mm apart on the connector's centre
                     line, pin 3 sits 3.95 mm below them
  * insert           black PA disc, about dia 13.5 x 6.2 mm
  * solder cups      dia 2.9 mm troughs, about 4 mm long, plus a flat ground lug
  * housing          dia 19 mm black shell, dia 16.4 mm mating bore, the pins
                     recessed about 2 mm behind its rim, three ribs at the rear

The housing is drawn as a lower half section so the pins, the insert and the
solder joints stay visible.  Run via scripts/render_connector.py (renders on a
transparent film; the caller composites over grey).

    blender -b -P scripts/render_connector_blender.py -- <board.glb> <out.png>

Environment: AZ / EL camera angles (deg), SPP samples, HOUSING=0 to leave the
housing out, BOARD_T board thickness (mm), GOLD_XLR / GOLD_MIC the length of the
bare-gold pad zone at each end of the board (mm).
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

GLB, OUT = sys.argv[-2], sys.argv[-1]


def envf(key, default):
    return float(os.environ.get(key, default))


AZ, EL, SPP = envf("AZ", "50"), envf("EL", "32"), int(envf("SPP", "200"))
HOUSING = os.environ.get("HOUSING", "1") != "0"
BOARD_T = envf("BOARD_T", "0.8")
GOLD_XLR = envf("GOLD_XLR", "8.7")   # bare-gold pad zones, mm in from each board end
GOLD_MIC = envf("GOLD_MIC", "3.3")
MARGIN = envf("MARGIN", "0.10")   # extra camera distance, as a fraction

# --------------------------------------------------------------------------- #
# NC3MXX dimensions (mm).  Connector frame: x right, y up (pin 3 is at -y),    #
# z along the axis, z = 0 at the insert face, mating side at -z.               #
# --------------------------------------------------------------------------- #
PIN_R = 1.19                      # mating pin radius
PIN_TIP_Z = -12.4                 # pin tip
PIN_CYL_Z = -10.89                # end of the cylindrical part of the pin
PIN_CAP_Z = -11.49                # chamfer ends / spherical tip starts here
PIN_CAP_R = 1.08                  # radius where the spherical tip starts
PINS = {"1": (-4.05, 0.0), "2": (4.05, 0.0), "3": (0.0, -3.95)}   # (x, y)

INSERT_Z = 6.2                    # insert thickness (its rear face)
CUP_R, CUP_BORE = 1.45, 0.95      # solder cup outer / inner radius
CUP_Z0, CUP_Z1 = 7.1, 10.2        # open (trough) part of the cup
LUG_Y, LUG_T = 3.0, 0.4           # ground lug: height above the axis, thickness
LUG_HALF_W, LUG_HEAD_Z, LUG_HOLE_R = 1.7, 9.4, 0.85

SHELL_R, BORE_R = 9.5, 8.2        # housing outer radius, mating bore radius
SHELL_FRONT_Z, SHELL_REAR_Z = -14.5, 20.5
BOARD_GAP = 0.3                   # board edge to insert rear face

# --------------------------------------------------------------------------- #
# scene                                                                        #
# --------------------------------------------------------------------------- #
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.samples = SPP
sc.cycles.use_denoising = True
try:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA"):
        devices = prefs.get_devices_for_type(backend)
        if devices:
            prefs.compute_device_type = backend
            for dev in devices:
                dev.use = dev.type != "CPU"
            sc.cycles.device = "GPU"
            break
except Exception as exc:                      # no GPU: Cycles falls back to CPU
    print("gpu", exc)
sc.render.resolution_x, sc.render.resolution_y = 1600, 1050
sc.view_settings.view_transform = "Standard"
sc.render.film_transparent = True

# world: a soft vertical gradient, so the metal parts have something to reflect
world = bpy.data.worlds.new("W")
world.use_nodes = True
nt = world.node_tree
bg = nt.nodes["Background"]
coord = nt.nodes.new("ShaderNodeTexCoord")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.20
ramp.color_ramp.elements[0].color = (0.22, 0.22, 0.23, 1)
ramp.color_ramp.elements[1].position = 0.90
ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1)
remap = nt.nodes.new("ShaderNodeMapRange")
remap.inputs["From Min"].default_value = -1.0
remap.inputs["From Max"].default_value = 1.0
nt.links.new(coord.outputs["Generated"], sep.inputs[0])
nt.links.new(sep.outputs["Z"], remap.inputs["Value"])
nt.links.new(remap.outputs["Result"], ramp.inputs["Fac"])
nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 0.75
sc.world = world


def material(name, colour, metallic, roughness):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*colour, 1)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    return m


PLASTIC = material("insert", (0.025, 0.025, 0.028), 0.0, 0.45)
GOLD = material("contact", (0.83, 0.66, 0.26), 1.0, 0.24)        # gold-plated contacts
SHELL = material("housing", (0.035, 0.035, 0.04), 1.0, 0.38)     # black-plated zinc
ENIG = material("enig", (0.86, 0.71, 0.34), 1.0, 0.34)           # bare ENIG board pads
SECTION = material("section", (0.42, 0.43, 0.45), 1.0, 0.60)     # cut face: bare zinc


def world_bounds(objects):
    pts = [o.matrix_world @ Vector(c) for o in objects for c in o.bound_box]
    return (Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
            Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))))


# --------------------------------------------------------------------------- #
# board                                                                        #
# --------------------------------------------------------------------------- #
before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=GLB)
board = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
for o in board:                                # GLB is in metres
    o.matrix_world = Matrix.Scale(1000.0, 4) @ o.matrix_world
bpy.context.view_layer.update()
lo, hi = world_bounds(board)
shift = Vector((-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z))
for o in board:
    o.matrix_world = Matrix.Translation(shift) @ o.matrix_world
bpy.context.view_layer.update()
# the board is now centred in X/Y with its back face at z = 0 and its front
# face at z = BOARD_T; the XLR edge is its low-Y end
EDGE_Y = world_bounds(board)[0].y
FAR_Y = world_bounds(board)[1].y

# The board is ordered with ENIG finish.  Reflowed SMD pads end up under solder,
# but the hand-soldered XLR and capsule pads are bare gold until they are wired.
for o in board:
    if not o.data.name.endswith("_pad"):       # kicad-cli names the mesh, not the object
        continue
    o.data.materials.append(ENIG)
    gold = len(o.data.materials) - 1
    for poly in o.data.polygons:
        y = (o.matrix_world @ poly.center).y
        if y < EDGE_Y + GOLD_XLR or y > FAR_Y - GOLD_MIC:
            poly.material_index = gold

# The board is seated flush against the cups of pins 1 and 2 (as it is soldered
# in practice), so the connector axis sits one cup radius above the front face.
AXIS_Z = BOARD_T + CUP_R
ORIGIN_Y = EDGE_Y - (INSERT_Z + BOARD_GAP)


def to_world(x, y, z):
    """Connector frame -> scene.  X is mirrored to keep the frame right-handed."""
    return Vector((-x, ORIGIN_Y + z, AXIS_Z + y))


# --------------------------------------------------------------------------- #
# mesh helpers                                                                 #
# --------------------------------------------------------------------------- #
def finish(bm, name, materials, sharp_deg=35.0):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in materials:
        me.materials.append(m)
    for poly in me.polygons:
        poly.use_smooth = True
    me.set_sharp_from_angle(angle=math.radians(sharp_deg))
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def lathe(name, profile, mat, axis=(0.0, 0.0), sweep=(0.0, 360.0), segments=96,
          cap_mat=None):
    """Solid of revolution about an axis parallel to connector z.  `profile` is
    a closed polygon of (radius, z) points; points on the axis (radius 0) are
    shared by every segment.  A partial `sweep` (degrees) is closed with the
    profile itself, which is what draws the section faces of the housing."""
    ax, ay = axis
    t0, t1 = sweep
    full = (t1 - t0) >= 360.0 - 1e-6
    bm = bmesh.new()
    on_axis = {}
    rings = []
    for i in range(segments if full else segments + 1):
        th = math.radians(t0 + (t1 - t0) * i / segments)
        ring = []
        for j, (r, z) in enumerate(profile):
            if r < 1e-9:
                if j not in on_axis:
                    on_axis[j] = bm.verts.new(to_world(ax, ay, z))
                ring.append(on_axis[j])
            else:
                ring.append(bm.verts.new(
                    to_world(ax + r * math.cos(th), ay + r * math.sin(th), z)))
        rings.append(ring)
    n = len(profile)
    for i in range(segments):
        a, b = rings[i], rings[(i + 1) % len(rings)]
        for j in range(n):
            k = (j + 1) % n
            quad = []
            for v in (a[j], a[k], b[k], b[j]):
                if v not in quad:
                    quad.append(v)
            if len(quad) >= 3:
                bm.faces.new(quad)
    if not full:
        for ring in (rings[0], rings[-1]):
            face = bm.faces.new(ring)
            face.material_index = 1 if cap_mat else 0
    return finish(bm, name, [mat] + ([cap_mat] if cap_mat else []))


def plate(name, outline, hole, y0, thickness, mat):
    """Flat plate parallel to the board: `outline` and `hole` are (x, z) loops
    in the connector frame, extruded from y0 upward by `thickness`."""
    bm = bmesh.new()
    edges = []
    for loop in (outline, hole):
        verts = [bm.verts.new(to_world(x, y0, z)) for (x, z) in loop]
        edges += [bm.edges.new((verts[i], verts[(i + 1) % len(verts)]))
                  for i in range(len(verts))]
    bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=True, edges=edges)
    ext = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
    top = [g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, vec=Vector((0, 0, thickness)), verts=top)
    return finish(bm, name, [mat], sharp_deg=60.0)


def arc(cx, cy, r, a0, a1, steps):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / steps)),
             cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / steps)))
            for i in range(steps + 1)]


parts = []

# --------------------------------------------------------------------------- #
# contacts: one turned pin each, a collar behind the insert, then a solder cup #
# --------------------------------------------------------------------------- #
# spherical tip: radius and centre from the cap height and its base radius
_cap_h = PIN_CAP_Z - PIN_TIP_Z
TIP_R = (PIN_CAP_R ** 2 + _cap_h ** 2) / (2.0 * _cap_h)
_tip_c = PIN_TIP_Z + TIP_R
_tip_end = math.degrees(math.asin(min(1.0, PIN_CAP_R / TIP_R)))
pin_profile = [(TIP_R * math.sin(math.radians(a)), _tip_c - TIP_R * math.cos(math.radians(a)))
               for a in [(_tip_end * i / 10.0) for i in range(11)]]
pin_profile[0] = (0.0, PIN_TIP_Z)
pin_profile += [
    (PIN_R, PIN_CYL_Z),                       # chamfer, then the pin proper
    (PIN_R, INSERT_Z + 0.05),
    (CUP_R - 0.1, INSERT_Z + 0.15),           # collar behind the insert
    (CUP_R, INSERT_Z + 0.25),
    (CUP_R, CUP_Z0),
    (0.0, CUP_Z0),                            # floor of the cup
]
cup_profile = [                               # trough wall, chamfered at its end
    (CUP_BORE, CUP_Z0 - 0.05), (CUP_R, CUP_Z0 - 0.05), (CUP_R, CUP_Z1 - 0.25),
    (CUP_R - 0.25, CUP_Z1), (CUP_BORE, CUP_Z1),
]
for num, centre in PINS.items():
    parts.append(lathe("pin" + num, pin_profile, GOLD, axis=centre, segments=48))
    # every cup opens upward (toward the ground-lug side): the round backs of
    # cups 1 and 2 rest on the front pads, cup 3 opens toward the back pad
    parts.append(lathe("cup" + num, cup_profile, GOLD, axis=centre,
                       sweep=(170.0, 370.0), segments=40))

# ground lug: flat tab with a wire hole, above the board between pins 1 and 2
lug_outline = ([(-LUG_HALF_W, INSERT_Z - 0.3)]
               + [(x, z) for (x, z) in arc(0.0, LUG_HEAD_Z, LUG_HALF_W, 180.0, 0.0, 24)]
               + [(LUG_HALF_W, INSERT_Z - 0.3)])
lug_hole = arc(0.0, LUG_HEAD_Z, LUG_HOLE_R, 0.0, 360.0, 28)[:-1]
parts.append(plate("ground_lug", lug_outline, lug_hole, LUG_Y, LUG_T, GOLD))

# --------------------------------------------------------------------------- #
# insert: front flange, locating ring, body                                    #
# --------------------------------------------------------------------------- #
insert_profile = [
    (0.0, 0.0), (6.30, 0.0), (6.45, 0.15), (6.45, 1.0),      # front flange
    (6.72, 1.0), (6.72, 3.2),                                # locating ring
    (6.0, 3.2), (6.0, INSERT_Z - 0.5), (5.5, INSERT_Z),      # body, chamfered
    (0.0, INSERT_Z),
]
parts.append(lathe("insert", insert_profile, PLASTIC))

# --------------------------------------------------------------------------- #
# housing: lower half section of the black shell                               #
# --------------------------------------------------------------------------- #
if HOUSING:
    f, r = SHELL_FRONT_Z, SHELL_REAR_Z
    housing_profile = [
        (9.00, f), (9.25, f + 0.07), (9.43, f + 0.25), (SHELL_R, f + 0.5),   # front rim
        (SHELL_R, 11.4),
        (9.55, 11.6), (9.72, 13.9), (9.60, 14.0), (9.60, 14.2),              # rib 1
        (9.75, 14.3), (9.90, 16.4), (9.78, 16.5), (9.78, 16.7),              # rib 2
        (9.95, 16.8), (10.15, r - 0.5), (10.15, r - 0.2), (9.95, r),         # rib 3
        (8.30, r), (8.00, r - 0.3),                                          # rear mouth
        (8.00, 1.0), (6.60, 1.0), (6.60, 0.0),                               # web holding the insert
        (7.90, 0.0), (8.05, -0.15),                                          # floor of the mating bore
        (BORE_R, f + 0.6), (8.70, f),
    ]
    parts.append(lathe("housing", housing_profile, SHELL, sweep=(180.0, 360.0),
                       segments=96, cap_mat=SECTION))

# --------------------------------------------------------------------------- #
# floor, lights, camera                                                        #
# --------------------------------------------------------------------------- #
subject = board + parts
lo, hi = world_bounds(subject)
bpy.ops.mesh.primitive_plane_add(size=8000, location=(0, 0, lo.z - 0.02))
floor = bpy.context.active_object
floor.is_shadow_catcher = True
floor.visible_glossy = False        # metal mirrors the gradient world, not a blank floor


def sun(direction, energy, angle_deg):
    light = bpy.data.lights.new("sun", "SUN")
    light.energy = energy
    light.angle = math.radians(angle_deg)
    ob = bpy.data.objects.new("sun", light)
    bpy.context.collection.objects.link(ob)
    ob.rotation_euler = Vector(direction).to_track_quat("Z", "Y").to_euler()


sun((0.5, -1, 0.9), 3.0, 7)
sun((-1, -0.3, 0.5), 1.1, 22)
sun((0.2, 0.7, 0.4), 0.7, 22)

centre = (lo + hi) / 2
cam_data = bpy.data.cameras.new("cam")
cam_data.clip_start, cam_data.clip_end = 0.1, 1e6
cam_data.lens = 85                      # long lens: little perspective distortion
cam = bpy.data.objects.new("cam", cam_data)
bpy.context.collection.objects.link(cam)
sc.camera = cam
a, e = math.radians(AZ), math.radians(EL)
view = Vector((math.cos(e) * math.sin(a), -math.cos(e) * math.cos(a), math.sin(e)))
cam.location = centre + view * 500.0
cam.rotation_euler = view.to_track_quat("Z", "Y").to_euler()
bpy.context.view_layer.update()
# frame the subject exactly, then back off a little for a margin
corners = [c for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)
           for c in (x, y, z)]
fit_location, _scale = cam.camera_fit_coords(bpy.context.evaluated_depsgraph_get(), corners)
cam.location = Vector(fit_location) + view * (Vector(fit_location) - centre).length * MARGIN

sc.render.filepath = OUT
bpy.ops.render.render(write_still=True)
print("wrote", OUT)
