# 1번 방(이해하기) 실사화: 블렌더에서 모델링 → 조명 굽기 → GLB 내보내기
# 좌표는 three.js 기준(x, y위, z앞)으로 적고 T()에서 블렌더 좌표(x, -z, y)로 바꾼다.
import bpy, bmesh, math, random, sys
import numpy as np
from mathutils import Vector, Matrix
import addon_utils

ROOM = sys.argv[1]
RES = int(sys.argv[2]) if len(sys.argv) > 2 else 1024
SPP = int(sys.argv[3]) if len(sys.argv) > 3 else 24
OUT = os.path.dirname(os.path.abspath(__file__)) + '/'
os.makedirs(OUT + 'out', exist_ok=True)
random.seed(3 + ord(ROOM))

bpy.ops.wm.read_factory_settings(use_empty=True)
for a in ('cycles', 'io_scene_gltf2'):
    try: addon_utils.enable(a)
    except Exception as e: print('addon', a, e)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
P = math.pi
T = lambda x, y, z: Vector((x, -z, y))
EXPORT, HELPERS = [], []
BASE = Matrix.Identity(4)

# ───────── 재질 ─────────
def sock(coll, ident):
    for s in coll:
        if s.identifier == ident or s.name == ident: return s
    raise KeyError(ident + ' in ' + str([s.identifier for s in coll]))

def new_mat(name):
    m = bpy.data.materials.new(name)
    try: m.use_nodes = True
    except Exception: pass
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial'); bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    return m, nt, bsdf

def coords(nt, scale=(1, 1, 1)):
    tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping')
    nt.links.new(tc.outputs['Object'], mp.inputs[0]); mp.inputs['Scale'].default_value = scale
    return mp.outputs[0]

def vary(nt, bsdf, color, scale=(6, 6, 6), amount=.12, detail=3):
    """색에 은은한 얼룩을 섞는다."""
    nz = nt.nodes.new('ShaderNodeTexNoise'); nt.links.new(coords(nt, scale), nz.inputs['Vector'])
    nz.inputs['Scale'].default_value = 1; nz.inputs['Detail'].default_value = detail
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    lo = tuple(max(0, c * (1 - amount)) for c in color[:3]) + (1,); hi = tuple(min(1, c * (1 + amount * .6)) for c in color[:3]) + (1,)
    ramp.color_ramp.elements[0].position = .3; ramp.color_ramp.elements[0].color = lo
    ramp.color_ramp.elements[1].position = .7; ramp.color_ramp.elements[1].color = hi
    nt.links.new(nz.outputs[0], ramp.inputs[0]); nt.links.new(ramp.outputs[0], bsdf.inputs['Base Color'])

REMAP = {0x7087EC: 0x7667F2, 0x8497F0: 0xE6DCF9, 0x9BD4AE: 0xE6DCF9, 0xF9BCC8: 0xE6DCF9, 0xFFDB85: 0xE6DCF9, 0xC7B9F4: 0xE6DCF9,
         0xFFD164: 0xF8BE45, 0xF7A8B8: 0xF272A6, 0x8CCBA0: 0x55CDBE, 0xB9A8F0: 0xA98BF5, 0xD8B88A: 0xEDBE9B, 0x8A6240: 0xC98F74, 0xCDAA7A: 0xE3B08C,
         0xD9B98C: 0xF0C7A8, 0xC49F6E: 0xE8B694, 0x8A6A45: 0xC98F74, 0xE6EAF4: 0xB7AEE6, 0xDCE1EE: 0xADA3DE, 0xC6CCDC: 0x968CCB,
         0xB9D6A4: 0x3A2F78, 0xF2EBDD: 0xD9D0F2, 0xEAE1CF: 0xCFC5EC, 0xD3C8B3: 0xB5AADB, 0xFBF6EC: 0xEDE6FB, 0xF4EEE1: 0xE4DCF7, 0xDDD3C0: 0xC6BBE8, 0xE1D4BC: 0xB5AADB,
         0xEBE3D2: 0xCFC5EC, 0xD6CCB8: 0xB5AADB, 0xF4EFE7: 0xB7AEE6, 0xEDE6DB: 0xADA3DE, 0xD9D0C2: 0x968CCB, 0x6F86E0: 0x7667F2, 0xEE9CAF: 0xF272A6, 0xA98B5E: 0x55CDBE}
def srgb(h):
    import colorsys
    h = REMAP.get(h, h); c = [((h >> s) & 255) / 255 for s in (16, 8, 0)]
    hh, ss, vv = colorsys.rgb_to_hsv(*c)
    if ss < .14 and vv > .78: c = [c[0] * .955, c[1] * .93, min(1, c[2] * 1.0)]              # 흰색 계열은 연보라 기운
    elif vv < .32: c = [c[0] * .85 + .03, c[1] * .75 + .02, min(1, c[2] * 1.25 + .06)]        # 어두운 색은 남보라 기운
    else: c = list(colorsys.hsv_to_rgb(hh, min(1, ss * 1.12), vv))
    return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c) + (1,)

_cache = {}
def plain(h, rough=.6):
    k = ('p', h, rough)
    if k not in _cache:
        m, nt, b = new_mat('plain%06x' % h); b.inputs['Base Color'].default_value = srgb(h); b.inputs['Roughness'].default_value = rough; _cache[k] = m
    return _cache[k]
def paint(h, amount=.07):
    k = ('paint', h)
    if k not in _cache:
        m, nt, b = new_mat('paint%06x' % h); vary(nt, b, srgb(h), (1.2, 1.2, 1.2), amount * .5, 4); b.inputs['Roughness'].default_value = .85; _cache[k] = m
    return _cache[k]
def fabric(h):
    k = ('fab', h)
    if k not in _cache:
        m, nt, b = new_mat('fabric%06x' % h); vary(nt, b, srgb(h), (90, 90, 90), .07, 2); b.inputs['Roughness'].default_value = .95; _cache[k] = m
    return _cache[k]
def wood(h, k2=0):
    k = ('wood', h, k2)
    if k not in _cache:
        m, nt, b = new_mat('wood%06x' % h); vary(nt, b, srgb(h), (3, 45, 45) if k2 == 0 else (45, 3, 45), .08, 5); b.inputs['Roughness'].default_value = .55; _cache[k] = m
    return _cache[k]
def emit(h, strength=1.5):
    m, nt, b = new_mat('emit'); b.inputs['Base Color'].default_value = srgb(h)
    b.inputs['Emission Color'].default_value = srgb(h); b.inputs['Emission Strength'].default_value = strength
    return m
def floor_mat():
    m, nt, b = new_mat('floor')
    br = nt.nodes.new('ShaderNodeTexBrick'); nt.links.new(coords(nt), br.inputs['Vector'])
    br.inputs['Color1'].default_value = srgb(0xD9B98C); br.inputs['Color2'].default_value = srgb(0xC49F6E); br.inputs['Mortar'].default_value = srgb(0x8A6A45)
    br.inputs['Scale'].default_value = 1; br.inputs['Mortar Size'].default_value = .004; br.inputs['Brick Width'].default_value = 1.4; br.inputs['Row Height'].default_value = .16
    nz = nt.nodes.new('ShaderNodeTexNoise'); nt.links.new(coords(nt, (2.5, 55, 55)), nz.inputs['Vector']); nz.inputs['Scale'].default_value = 1; nz.inputs['Detail'].default_value = 6
    ramp = nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].position = .25; ramp.color_ramp.elements[0].color = (.88, .88, .88, 1)
    ramp.color_ramp.elements[1].position = .75; ramp.color_ramp.elements[1].color = (1.04, 1.04, 1.04, 1); nt.links.new(nz.outputs[0], ramp.inputs[0])
    mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'; sock(mix.inputs, 'Factor_Float').default_value = 1
    nt.links.new(br.outputs['Color'], sock(mix.inputs, 'A_Color')); nt.links.new(ramp.outputs[0], sock(mix.inputs, 'B_Color'))
    nt.links.new(sock(mix.outputs, 'Result_Color'), b.inputs['Base Color']); b.inputs['Roughness'].default_value = .45
    return m
def art_mat(c1, c2, c3):
    m, nt, b = new_mat('art'); nz = nt.nodes.new('ShaderNodeTexNoise'); nt.links.new(coords(nt, (3, 3, 3)), nz.inputs['Vector'])
    nz.inputs['Scale'].default_value = 1.6; nz.inputs['Detail'].default_value = 1.5
    ramp = nt.nodes.new('ShaderNodeValToRGB'); e = ramp.color_ramp.elements; e[0].position = .35; e[0].color = srgb(c1); e[1].position = .62; e[1].color = srgb(c3)
    mid = e.new(.5); mid.color = srgb(c2); nt.links.new(nz.outputs[0], ramp.inputs[0]); nt.links.new(ramp.outputs[0], b.inputs['Base Color'])
    return m

# ───────── 도형 ─────────
def G(x=0, y=0, z=0, ry=0, s=1):
    return Matrix.Translation(T(x, y, z)) @ Matrix.Rotation(ry, 4, 'Z') @ Matrix.Scale(s, 4)
I = Matrix.Identity(4)

def emit_obj(bm, mat, M, bevel=0, segs=2, smooth=False, helper=False):
    if bevel > 0:
        es = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(50)]
        if es: bmesh.ops.bevel(bm, geom=es, offset=bevel, segments=segs, profile=.5, affect='EDGES', clamp_overlap=True)
    bm.transform(BASE @ M); bm.normal_update()
    me = bpy.data.meshes.new('m'); bm.to_mesh(me); bm.free()
    if smooth:
        for p in me.polygons: p.use_smooth = True
        try: me.set_sharp_from_angle(angle=math.radians(40))
        except Exception as e: pass
    ob = bpy.data.objects.new('o', me); scene.collection.objects.link(ob); me.materials.append(mat)
    (HELPERS if helper else EXPORT).append(ob); return ob

def box(w, h, d, mat, x, y, z, g=I, ry=0, rx=0, rz=0, bevel=.012, segs=2, helper=False):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1); bmesh.ops.scale(bm, vec=(w, d, h), verts=bm.verts)
    M = g @ Matrix.Translation(T(x, y, z)) @ Matrix.Rotation(ry, 4, 'Z') @ Matrix.Rotation(rx, 4, 'X') @ Matrix.Rotation(-rz, 4, 'Y')
    return emit_obj(bm, mat, M, min(bevel, min(w, h, d) * .45), segs, False, helper)

def cyl(rt, rb, h, mat, x, y, z, g=I, seg=40, bevel=.008, helper=False):
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=rb, radius2=rt, depth=h)
    return emit_obj(bm, mat, g @ Matrix.Translation(T(x, y, z)), min(bevel, h * .45), 2, True, helper)

def rod(p1, p2, r, mat, g=I, seg=16, r2=None):
    a, b = T(*p1), T(*p2); d = b - a
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=d.length)
    M = g @ Matrix.Translation((a + b) / 2) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
    return emit_obj(bm, mat, M, 0, 2, True)

def ball(r, mat, x, y, z, g=I, sc=(1, 1, 1), rot=None):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=8, radius=r); bmesh.ops.scale(bm, vec=sc, verts=bm.verts)
    M = g @ Matrix.Translation(T(x, y, z))
    if rot is not None: M = M @ rot
    return emit_obj(bm, mat, M, 0, 2, True)

# ───────── 색 ─────────
BLUE, YELLOW, PINK, MINT, WHITE, INK = 0x7087EC, 0xFFD164, 0xF7A8B8, 0x8CCBA0, 0xF6F4EF, 0x2A3045
OAK, WALNUT = 0xD8B88A, 0x8A6240
metal = plain(0x3A3F4B, .4); alu = plain(0xC9CCD3, .4); white = plain(WHITE, .5)

# ───────── 공통 가구 ─────────
def chair(x, z, ry, seat_c=OAK, s=1.3):                      # 도톰하고 폭신한 의자
    g = G(x, .06, z, ry, s); f = fabric({OAK: 0xF8BE45, WALNUT: 0xF272A6}.get(seat_c, seat_c)); leg = wood(OAK)
    box(.52, .15, .52, f, 0, .48, 0, g, bevel=.07, segs=5); box(.52, .5, .16, f, 0, .83, -.21, g, rx=.12, bevel=.075, segs=5)
    box(.4, .05, .4, leg, 0, .385, 0, g, bevel=.02, segs=3)
    for sx in (-.16, .16):
        for sz in (-.16, .16): rod((sx, .37, sz), (sx * 1.3, 0, sz * 1.3), .036, leg, g, r2=.024)
def armchair(x, z, ry, c, pc, s=1.3):
    g = G(x, .06, z, ry, s); f = fabric(c)
    box(.94, .26, .88, f, 0, .3, 0, g, bevel=.09, segs=5); box(.62, .2, .64, f, 0, .5, .08, g, bevel=.085, segs=5); box(.94, .68, .26, f, 0, .66, -.33, g, rx=.1, bevel=.11, segs=5)
    for sx in (-.38, .38): box(.22, .4, .86, f, sx, .58, 0, g, bevel=.1, segs=5)
    for sx in (-.34, .34):
        for sz in (-.31, .31): rod((sx, .2, sz), (sx * 1.05, 0, sz * 1.05), .034, wood(OAK), g, r2=.022)
    box(.38, .34, .14, fabric(pc), .03, .74, -.17, g, rx=.3, rz=.12, bevel=.065, segs=5)
def plant(x, z, s, pot_c, y=.06):
    g = G(x, y, z, random.uniform(0, 6))
    cyl(.3 * s, .21 * s, .5 * s, plain(pot_c, .55), 0, .25 * s, 0, g, bevel=.012); cyl(.27 * s, .27 * s, .02, plain(0x4A3A2C, .95), 0, .5 * s, 0, g, bevel=0)
    for k in range(5):
        a = k * 1.26; rod((math.cos(a) * .06 * s, .5 * s, math.sin(a) * .06 * s), (math.cos(a) * .2 * s, (1.0 + .12 * (k % 3)) * s, math.sin(a) * .2 * s), .012 * s, plain(0x6B5A3C, .8), g)
    for k in range(40):
        a = random.uniform(0, 2 * P); r = random.uniform(.05, .46) * s; yy = random.uniform(.75, 1.6) * s
        rot = Matrix.Rotation(a, 4, 'Z') @ Matrix.Rotation(random.uniform(-.9, .4), 4, 'Y') @ Matrix.Rotation(random.uniform(-.5, .5), 4, 'X')
        ball(.2 * s, plain(random.choice((0x4F9A68, 0x63AD7A, 0x3F8558, 0x7CC08F)), .5), math.cos(a) * r, yy, math.sin(a) * r, g, sc=(1, .46, .07), rot=rot)
def stool(x, z, c, s=1.3, y=.06):
    g = G(x, y, z, 0, s); cyl(.23, .23, .16, fabric(c), 0, .44, 0, g, bevel=.07)
    for k in range(3):
        a = k * 2 * P / 3; rod((math.cos(a) * .12, .38, math.sin(a) * .12), (math.cos(a) * .2, 0, math.sin(a) * .2), .032, wood(OAK), g, r2=.022)
def rtable(x, z, r, h=.95, top=0xFBFAF7):
    cyl(r, r, .035, plain(top, .35), x, h + .005, z, seg=64, bevel=.006); cyl(r - .02, r - .02, .03, wood(OAK), x, h - .028, z, seg=64, bevel=0)
    cyl(.06, .06, h - .05, metal, x, (h - .05) / 2 + .06, z, bevel=0); cyl(.12, r * .45, .04, metal, x, .08, z, seg=48, bevel=.006)
def board_back(x, w, h, c=None):
    box(w + .2, h + .2, .08, alu if c is None else plain(c, .6), x, 1.72, -3.96, bevel=.01); box(min(1.4, w * .5), .03, .09, alu, x, 1.72 - h / 2 - .13, -3.9, bevel=.006)
def tripod(x, z, ry, s=1.2, y=.06):
    tg = G(x, y, z, ry, s)
    for k in range(3):
        a = k * 2 * P / 3 + P / 6; rod((0, 1.05, 0), (math.cos(a) * .45, 0, math.sin(a) * .45), .016, metal, tg)
    rod((0, 1.0, 0), (0, 1.48, 0), .02, metal, tg); box(.1, .07, .1, metal, 0, 1.5, 0, tg, bevel=.01)
    box(.3, .2, .16, plain(0x23262E, .45), 0, 1.64, 0, tg, bevel=.02, segs=3); rod((0, 1.64, .08), (0, 1.64, .26), .07, plain(0x23262E, .4), tg, seg=32)
    rod((0, 1.64, .255), (0, 1.64, .265), .055, plain(0x3B4A6B, .2), tg, seg=32); ball(.012, emit(0xFF3B30, 6), .11, 1.71, .082, tg)
def notes(x, y, z, n, cols=3, s=.1):
    for k in range(n): box(s, .004, s, plain((0xFFD164, 0xF7A8B8, 0xBFE1F5, 0xB8E3C2)[k % 4], .8), x + (k % cols) * s * 1.4 + random.uniform(-.02, .02), y, z + (k // cols) * s * 1.5, ry=random.uniform(-.3, .3), bevel=0)
def papers(x, y, z, n=3, s=1):
    for k in range(n): box(.21 * s, .003, .297 * s, plain((0xFFFFFF, 0xFFF3D1, 0xDCE3FA)[k % 3], .7), x + k * .05, y + k * .003, z, ry=.2 + k * .25, bevel=0)
def mug(x, y, z, c): cyl(.042, .036, .09, plain(c, .3), x, y + .045, z, bevel=.004)
def house(x, y, z, s=1):
    box(.7 * s, .5 * s, .6 * s, plain(0xC9A77A, .9), x, y + .25 * s, z, bevel=.006)
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=4, radius1=.6 * s, radius2=.001, depth=.4 * s)
    emit_obj(bm, plain(0xB5895A, .9), Matrix.Translation(T(x, y + .7 * s, z)) @ Matrix.Rotation(P / 4, 4, 'Z'))
def phone(x, y, z, ry=0):
    g = G(x, y, z, ry); box(.3, .012, .52, plain(0xFFFFFF, .7), 0, 0, 0, g, bevel=.004); box(.26, .003, .1, plain(0x7087EC, .7), 0, .008, -.18, g, bevel=0); box(.26, .003, .14, plain(0xDCE3FA, .7), 0, .008, .02, g, bevel=0)
def window(x, y=2.1):
    box(2.0, 1.2, .1, white, x, y, -3.97, bevel=.01); box(1.8, 1.0, .02, emit(0xCFE8FF, .9), x, y, -3.925, bevel=0); box(.05, 1.0, .03, white, x, y, -3.905, bevel=.004); box(2.1, .04, .16, white, x, y - .62, -3.92, bevel=.008)
def rug(x, z, r, c1, c2): cyl(r, r, .02, fabric(c1), x, .07, z, seg=72, bevel=.006); cyl(r * .8, r * .8, .006, fabric(c2), x, .083, z, seg=72, bevel=0)
def shell(wall, side, floor, door=True):
    curb = plain(0xF4F4F6, .6)
    box(8.7, .4, 8.7, plain(0xF1F1F3, .7), 0, -.2, 0, bevel=.015); box(8, .06, 8, floor, 0, .03, 0, bevel=0)
    box(8.3, 4.2, .3, paint(wall), -.15, 2.1, -4.15, bevel=.01); box(8.36, .05, .36, white, -.15, 4.225, -4.15, bevel=.01); box(8, .12, .03, white, 0, .12, -3.985, bevel=.006)
    if door:
        for sz in (-2.5, 2.5): box(.3, 1.2, 3.0, paint(side), -4.15, .6, sz, bevel=.02); box(.36, .04, 3.06, white, -4.15, 1.22, sz, bevel=.01)
    else:
        box(.3, 4.2, 8, paint(side), -4.15, 2.1, 0, bevel=.01); box(.36, .05, 8.0, white, -4.15, 4.225, .15, bevel=.01); box(.03, .12, 8, white, -3.985, .12, 0, bevel=.006)
    box(3.1, .3, .25, curb, -2.6, .15, 4.12, bevel=.02); box(3.04, .3, .25, curb, 2.47, .15, 4.12, bevel=.02)
    for sz in (-2.62, 2.62): box(.25, .3, 3.25, curb, 4.12, .15, sz, bevel=.02)
    box(1.5, .035, .85, fabric(0xA98B5E), 0, .0875, 3.45, bevel=.008)
def ground(): box(200, .1, 200, plain(0xB9D6A4, .9), 0, -.45, 0, bevel=0, helper=True)
def tile(c1, c2, m, w=.6):
    f = floor_mat(); br = [n for n in f.node_tree.nodes if n.bl_idname == 'ShaderNodeTexBrick'][0]
    br.inputs['Color1'].default_value = srgb(c1); br.inputs['Color2'].default_value = srgb(c2); br.inputs['Mortar'].default_value = srgb(m)
    br.inputs['Brick Width'].default_value = w; br.inputs['Row Height'].default_value = w; br.offset = 0; br.inputs['Mortar Size'].default_value = .006
    return f
PURPLE = 0xB9A8F0

def r2():
    ground(); curb = plain(0xF4F4F6, .6)
    box(8.7, .4, 8.7, plain(0xF1F1F3, .7), 4, -.2, 0, bevel=.015)
    for sz in (-2.5, 2.5): box(.3, 1.2, 3.0, paint(0xE6DCF9), -.15, .6, sz, bevel=.02); box(.36, .04, 3.06, white, -.15, 1.22, sz, bevel=.01)
    box(3.35, .3, .25, curb, 1.525, .15, 4.12, bevel=.02); box(3.2, .3, .25, curb, 6.4, .15, 4.12, bevel=.02)
    for sz in (-2.62, 2.62): box(.25, .3, 3.25, curb, 8.12, .15, sz, bevel=.02)
    box(8, .06, 8, tile(0xE6EAF4, 0xDCE1EE, 0xC6CCDC), 4, .03, 0, bevel=0)
    box(8.3, 4.2, .3, paint(YELLOW), 3.85, 2.1, -4.15, bevel=.01); box(8.36, .05, .36, white, 3.85, 4.225, -4.15, bevel=.01); box(8, .12, .03, white, 4, .12, -3.985, bevel=.006)
    window(1.9)
    box(2.7, .05, 1.0, plain(0xFBFAF7, .4), 1.9, .95, -3.2, bevel=.012)
    for x in (.62, 3.18): box(.05, .92, .9, metal, x, .49, -3.2, bevel=.008)
    box(2.5, .4, .03, plain(0xE1E4EC), 1.9, .7, -3.65, bevel=.006)
    for k, x in enumerate((1.35, 2.45)):
        cyl(.03, .03, .3, metal, x, 1.12, -3.5, bevel=0); cyl(.12, .14, .02, metal, x, .985, -3.5, bevel=.004)
        box(.74, .46, .04, plain(0x23262E, .4), x, 1.45, -3.5, bevel=.012); box(.68, .4, .005, emit((0xDCE6FF, 0xFFF3D1)[k], 1.0), x, 1.45, -3.478, bevel=0)
        for b in range(3): box(.1, .08 + b * .07, .004, emit((0x7087EC, 0xE0A100)[k], .8), x - .16 + b * .16, 1.33 + b * .035, -3.474, bevel=0)
        box(.42, .02, .14, plain(0xE6E8EE, .5), x, .985, -3.0, bevel=.006); box(.06, .025, .1, plain(0xE6E8EE, .5), x + .32, .985, -3.0, bevel=.01)
        chair(x, -2.3, P, (BLUE, PINK)[k])
    for k, c in enumerate((BLUE, YELLOW, MINT)): box(.34 - k * .03, .05, .24, plain(c, .7), 1.9, 1.0 + k * .05, -3.45, ry=k * .2, bevel=.004, segs=1)
    cyl(.09, .1, .02, metal, 2.98, .985, -3.5, bevel=.004); rod((2.98, .99, -3.5), (2.9, 1.4, -3.45), .012, metal); rod((2.9, 1.4, -3.45), (2.7, 1.5, -3.2), .012, metal); cyl(.05, .11, .12, emit(0xFFF1D0, 1.5), 2.68, 1.46, -3.17, bevel=0)
    board_back(5.7, 3.64, 1.84)
    rug(3.9, 1.2, 1.9, 0xF0D6B4, 0xF7E8D2); rtable(3.9, 1.2, 1.0); papers(3.6, .975, 1.0, 3, 1.4); notes(4.0, .976, 1.4, 5)
    box(.3, .2, .2, plain(0x23262E, .45), 4.4, 1.08, .9, ry=.4, bevel=.02); rod((4.47, 1.08, 1.0), (4.53, 1.08, 1.12), .06, plain(0x23262E, .4), seg=24)
    for a, c in ((.7, BLUE), (2.7, YELLOW), (4.5, MINT)): stool(3.9 + math.sin(a) * 1.6, 1.2 + math.cos(a) * 1.6, c)
    plant(7.3, -2.7, 1.2, 0xF2EEE6); plant(7.3, 3.4, 1.0, 0xD9A27E); plant(.7, 3.4, 1.0, 0xF2EEE6)
    # 현장 관찰(건물 밖)
    pav = tile(0xF2EBDD, 0xEBE3D2, 0xD6CCB8, .9)
    box(8.5, 1.6, 5.2, pav, 6.6, -1.14, 9.0, bevel=.02); box(1.6, 1.6, 2.6, pav, 4, -1.14, 5.5, bevel=0)
    box(2.6, 1.0, 1.0, plain(0xFBFAF7, .5), 8.0, .12, 8.0, bevel=.02); box(2.8, .08, 1.2, wood(OAK), 8.0, .66, 8.0, bevel=.012); box(2.6, .3, .04, plain(PINK, .6), 8.0, .3, 8.52, bevel=.006)
    for x in (6.8, 9.2): rod((x, -.34, 7.2), (x, 2.78, 7.2), .04, metal); rod((x, -.34, 8.9), (x, 2.5, 8.9), .04, metal)
    box(3.2, .08, 2.4, fabric(0xF29CB0), 8.0, 2.66, 8.0, rx=.14, bevel=.01)
    for k in range(3): box(.5, .085, 2.42, fabric(0xFFFFFF), 7.0 + k, 2.663, 8.0, rx=.14, bevel=0)
    mug(7.5, .7, 8.1, 0xFFFFFF); mug(8.3, .7, 8.2, BLUE); box(.34, .42, .32, plain(0x23262E, .4), 8.9, .91, 7.85, bevel=.02); cyl(.16, .16, .14, plain(0xE9E3D6, .5), 7.1, .77, 7.8)
    for sgn in (-1, 1): box(.6, .95, .03, plain(0x2A3045, .7), 6.1, .08, 9.4 + sgn * .14, rx=sgn * .28, bevel=.006)
    stool(7.4, 9.5, PINK, 1.3, -.34); stool(8.6, 9.7, YELLOW, 1.3, -.34); tripod(4.6, 10.4, P / 2, 1.2, -.34); plant(10.2, 7.3, 1.0, 0xD9A27E, -.34)

def r3():
    ground(); shell(MINT, 0x9BD4AE, floor_mat())
    board_back(-2.2, 2.9, 1.9); board_back(1.75, 3.5, 1.9)
    rug(-.4, 1.3, 2.3, 0xCFE6D6, 0xE8F3EA); rtable(-.4, 1.3, 1.25)
    cyl(.95, .95, .004, plain(0xFFF3D1, .7), -.4, .978, 1.3, seg=48, bevel=0); box(1.8, .003, .02, plain(INK), -.4, .982, 1.3, bevel=0); box(.02, .003, 1.8, plain(INK), -.4, .982, 1.3, bevel=0)
    for k, (x, z) in enumerate(((-.8, .9), (0, .95), (-.75, 1.7), (.05, 1.75), (-.2, 1.2), (-1.0, 1.35))): box(.13, .004, .13, plain((0xFFD164, 0xF7A8B8, 0xBFE1F5, 0xB8E3C2)[k % 4], .8), x, .986, z, ry=random.uniform(-.3, .3), bevel=0)
    for a, c in ((-P / 2, PURPLE), (P, BLUE), (P / 2, MINT), (0, OAK)): chair(-.4 + math.sin(a) * 1.85, 1.3 + math.cos(a) * 1.85, a + P, c)
    mug(.3, .975, .7, 0xFFFFFF); rod((-.1, .985, 2.0), (.05, .985, 2.05), .007, plain(0xD9534F, .4))
    eg = G(3.1, .06, -1.2, -.5)                                     # 플립차트
    for sx in (-.3, .3): rod((sx, 0, .25), (0, 1.9, 0), .016, wood(OAK), eg)
    rod((0, 0, -.45), (0, 1.9, 0), .016, wood(OAK), eg); box(.75, 1.0, .03, plain(0xFFFFFF, .6), 0, 1.25, .1, eg, rx=-.13, bevel=.006)
    for k in range(4): box(.4 - k * .06, .03, .005, plain((0x7087EC, 0x3FA37A, 0xE0A100, 0xE0607A)[k], .6), -.1, 1.55 - k * .14, .13 - k * .017, eg, rx=-.13, bevel=0)
    plant(3.3, 3.3, 1.2, 0xF2EEE6); plant(-3.3, 3.3, 1.0, 0xD9A27E)

def r4():
    ground(); shell(PINK, 0xF9BCC8, tile(0xF4EFE7, 0xEDE6DB, 0xD9D0C2, .8))
    box(4.3, 2.1, .08, plain(0xFFFFFF, .6), -1.65, 1.72, -3.96, bevel=.01)
    for r in range(4):
        for k in range(8):
            if (r * 3 + k) % 7 == 5: continue
            box(.4, .36, .008, plain((0xFFD164, 0xF7A8B8, 0xBFE1F5, 0xB8E3C2)[(r + k * 3) % 4], .8), -3.4 + k * .5, 2.45 - r * .48, -3.912, rz=((r + k) % 3 - 1) * .07, rx=.03, bevel=0)
    board_back(2.35, 2.7, 1.9)
    rug(-.7, 1.4, 2.4, 0xF6C9D3, 0xFBE3E8); rtable(-.7, 1.3, .7, .5); papers(-.9, .525, 1.2, 3, 1.2); cyl(.07, .07, .2, plain(INK, .5), -.4, .62, 1.05)
    for k in range(4): rod((-.4 + (k - 1.5) * .02, .7, 1.05), (-.4 + (k - 1.5) * .05, .86, 1.05 + (k % 2) * .03), .008, plain((0xD9534F, 0x3F6FD9, 0x3FA37A, 0xE0A100)[k], .4))
    for x, z, c in ((-2.0, 1.1, 0x6F86E0), (-.5, 2.7, 0xFFCF5C), (.7, .8, 0xA9D8F0)):
        ball(.66, fabric(c), x, .4, z, sc=(1, 1, .62)); ball(.4, fabric(c), x, .66, z, sc=(1, 1, .5))
    cyl(.5, .6, .1, metal, 3.0, .11, 2.6, bevel=.01); rod((3.0, .16, 2.6), (3.0, 1.1, 2.6), .08, metal); cyl(.3, .24, .4, plain(0xC9CCD3, .4), 3.0, 1.25, 2.6)
    ball(.7, emit(0xFFD98A, 2.2), 3.0, 2.05, 2.6)
    plant(-3.3, 3.3, 1.1, 0xF2EEE6); plant(3.4, -1.2, .9, 0xD9A27E)

def r5():
    ground(); shell(BLUE, 0x8497F0, floor_mat())
    box(3.0, 2.0, .08, plain(0xE9E3D6, .8), -2.2, 1.72, -3.96, bevel=.01)
    for x in range(14):
        for y in range(8): cyl(.012, .012, .004, plain(0xBFB7A6), 0, 0, 0, Matrix.Translation(T(-3.5 + x * .2, .95 + y * .2, -3.918)) @ Matrix.Rotation(P / 2, 4, 'X'), seg=8, bevel=0)
    for x, y, c, w, h in ((-3.3, 2.2, INK, .1, .8), (-3.0, 2.2, 0xE0607A, .1, .6), (-2.7, 2.3, YELLOW, .1, .5)): box(w, h, .04, plain(c, .5), x, y, -3.9, bevel=.01)
    for x, c in ((-2.1, YELLOW), (-1.6, BLUE), (-1.1, PINK)):
        rod((x, 2.3, -3.92), (x, 2.3, -3.86), .17, plain(c, .5), seg=32); rod((x, 2.3, -3.862), (x, 2.3, -3.855), .09, plain(0xE9E3D6, .8), seg=24)
    box(2.6, .05, .3, wood(OAK), -2.2, 1.35, -3.8, bevel=.008)
    for k, c in enumerate((BLUE, YELLOW, MINT, PINK, 0xFFFFFF)): box(.36, .3, .26, plain(c, .6), -3.2 + k * .5, 1.53, -3.8, bevel=.02)
    board_back(1.9, 3.2, 1.9)
    box(3.6, .08, 1.5, wood(OAK), -.2, .95, 1.0, bevel=.015)
    for x, z in ((-1.85, .4), (1.45, .4), (-1.85, 1.6), (1.45, 1.6)): box(.1, .9, .1, wood(WALNUT), x, .47, z, bevel=.01)
    box(3.2, .06, .06, wood(WALNUT), -.2, .3, .4, bevel=.006); box(3.2, .06, .06, wood(WALNUT), -.2, .3, 1.6, bevel=.006)
    box(1.1, .008, .7, plain(0x3F8558, .8), -.2, .994, 1.05, bevel=0); house(-.2, 1.0, 1.0, 1.1); phone(.85, 1.0, 1.3, .3); phone(1.2, 1.0, .75, -.2); phone(-1.25, 1.0, 1.4, .1)
    for x, z, c in ((-1.3, .7, BLUE), (-1.05, .75, YELLOW), (-1.2, .5, PINK)): box(.2, .2, .2, plain(c, .6), x, 1.09, z, ry=random.uniform(0, 1), bevel=.012)
    cyl(.13, .13, .05, plain(YELLOW, .5), .6, 1.015, .55, seg=32); cyl(.1, .1, .22, plain(0xFFFFFF, .4), 1.5, 1.1, 1.45)
    for k in range(4): rod((1.5 + (k - 1.5) * .025, 1.15, 1.45), (1.5 + (k - 1.5) * .06, 1.36, 1.45 + (k % 2) * .04), .009, plain((0xD9534F, 0x3F6FD9, 0x3FA37A, 0x2A3045)[k], .4))
    box(.5, .004, .04, plain(0xC9CCD3, .3), .3, .995, 1.55, ry=.2, bevel=0)
    stool(-1.0, -.1, MINT); stool(.9, -.1, YELLOW); stool(2.2, 1.1, PURPLE)
    box(.9, .7, .9, plain(0xC9A77A, .9), 3.2, .41, 3.0, ry=.2, bevel=.012); box(.6, .5, .6, plain(0xB5895A, .9), 3.15, 1.01, 3.0, ry=-.2, bevel=.012); box(.5, .4, .5, plain(0xC9A77A, .9), 2.5, .26, 3.3, ry=.5, bevel=.012)
    box(.55, 2.0, 2.2, wood(OAK, 1), -3.7, 1.06, 2.2, bevel=.008)
    for s_ in range(3):
        for k in range(4): box(.4, .4, .42, plain((PINK, 0xFFFFFF, YELLOW, 0xFFFFFF, MINT, 0xFFFFFF, BLUE)[(s_ * 2 + k) % 7], .6), -3.6, .45 + s_ * .62, 1.4 + k * .52, bevel=.02)

def r6():
    ground(); shell(YELLOW, 0xFFDB85, tile(0xE6EAF4, 0xDCE1EE, 0xC6CCDC))
    board_back(-1.7, 3.7, 1.9); window(2.6, 2.0)
    rug(.6, 1.3, 2.3, 0xC9D3F7, 0xE4E9F9)
    box(2.3, .06, 1.2, plain(0xFBFAF7, .4), .6, .95, 1.3, bevel=.012)
    for x, z in ((-.4, .8), (1.6, .8), (-.4, 1.8), (1.6, 1.8)): rod((x, .93, z), (x * 1.0 + (.03 if x > .6 else -.03), .06, z + (.03 if z > 1.3 else -.03)), .025, metal)
    house(.2, .98, 1.3, .8); phone(1.0, .99, 1.3, .2); mug(1.4, .98, .95, PINK); papers(-.1, .985, 1.65, 2)
    chair(.6, .25, 0, BLUE); chair(-1.7, 1.7, P / 2, OAK); chair(2.4, 1.5, -P / 2, MINT)
    cyl(.32, .32, .03, wood(WALNUT), -2.1, .72, .6, seg=40, bevel=.007); rod((-2.1, .7, .6), (-2.1, .08, .6), .02, metal); cyl(.05, .22, .03, metal, -2.1, .075, .6, bevel=.006)
    box(.15, .012, .21, plain(0xFFFFFF, .6), -2.12, .742, .62, ry=.3, bevel=.003); rod((-2.0, .745, .5), (-1.9, .745, .58), .006, plain(0x2A3045, .4))
    tripod(.6, 3.3, P); plant(3.3, -3.1, 1.25, 0xF2EEE6); plant(-3.3, 3.3, 1.0, 0xD9A27E)

def r7():
    ground(); shell(PURPLE, 0xC7B9F4, floor_mat(), door=False)
    board_back(.2, 4.6, 1.9); box(.06, 1.4, 4.0, alu, -3.99, 1.9, .6, bevel=.01)
    rug(.3, 1.1, 2.6, 0xD6CCF4, 0xEFEAFB)
    for k, (a, c) in enumerate(((0, 0x6F86E0), (P * .4, 0xEE9CAF), (P * .8, 0x7CC6A0), (-P * .8, 0xFFCF5C), (-P * .4, 0xA9D8F0))):
        x = .3 + math.sin(a) * 1.75; z = 1.1 + math.cos(a) * 1.75; cyl(.42, .44, .42, fabric(c), x, .28, z, seg=40, bevel=.06)
    cyl(.55, .55, .04, wood(OAK), .3, .47, 1.1, seg=48, bevel=.008)
    for k in range(3):
        a = k * 2 * P / 3; rod((.3 + math.cos(a) * .3, .46, 1.1 + math.sin(a) * .3), (.3 + math.cos(a) * .42, .07, 1.1 + math.sin(a) * .42), .018, wood(WALNUT))
    cyl(.1, .08, .12, plain(0xF2EEE6, .5), .3, .55, 1.1)
    for k in range(10):
        a = k * .63; ball(.09, plain(0x4F9A68 if k % 2 else 0x7CC08F, .5), .3 + math.cos(a) * .06, .67 + (k % 3) * .04, 1.1 + math.sin(a) * .06, sc=(1, .5, .12), rot=Matrix.Rotation(a, 4, 'Z') @ Matrix.Rotation(.7, 4, 'Y'))
    mug(.55, .49, .9, 0xFFFFFF); mug(.05, .49, 1.3, PURPLE); notes(.4, .492, 1.25, 3)
    box(1.6, .7, .45, wood(WALNUT), -3.72, .43, -2.6, ry=P / 2, bevel=.012)
    for k in range(3): cyl(.06, .05, .1, plain((0xFFFFFF, PINK, YELLOW)[k], .4), -3.72, .83, -3.0 + k * .25)
    cyl(.14, .16, .22, plain(0xE9E3D6, .4), -3.72, .89, -2.1); rod((-3.72, 1.0, -2.1), (-3.72, 1.3, -2.1), .1, plain(0xE9E3D6, .4), r2=.03)
    plant(3.3, -3.2, 1.25, 0xF2EEE6); plant(3.3, 3.3, 1.05, 0xD9A27E)

def arc(r1, r2, a0, a1, y, mat, n=24):
    bm = bmesh.new(); vs = []
    for k in range(n + 1):
        a = a0 + (a1 - a0) * k / n; vs.append((bm.verts.new(T(math.cos(a) * r1, y, -math.sin(a) * r1)), bm.verts.new(T(math.cos(a) * r2, y, -math.sin(a) * r2))))
    for k in range(n): bm.faces.new((vs[k][0], vs[k][1], vs[k + 1][1], vs[k + 1][0]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        if f.normal.z < 0: f.normal_flip()
    emit_obj(bm, mat, I)

TEAMS = ((7.2, -1.2, BLUE), (6.6, 3.4, YELLOW), (3.0, 7.0, PINK), (-2.6, 7.2, MINT), (-6.4, 4.0, PURPLE), (4.2, -3.8, 0xF58FB5))
def rp():   # 입구 광장: 좌표는 광장 중심 기준, 바닥은 y=0.06. 입구 문은 왼쪽(-x)에 있다.
    ground(); stone = tile(0xF2EBDD, 0xEAE1CF, 0xD3C8B3, .8); stone2 = tile(0xFBF6EC, 0xF4EEE1, 0xDDD3C0, .5)
    cyl(10.5, 10.5, .08, plain(0xE1D4BC, .8), 0, .075, 0, seg=128, bevel=.02); cyl(10.1, 10.1, .02, stone, 0, .125, 0, seg=128, bevel=0); cyl(7.0, 7.0, .012, stone2, 0, .14, 0, seg=96, bevel=0)
    STEPC = (BLUE, YELLOW, MINT, PINK, BLUE, YELLOW, PURPLE)
    for i, c in enumerate(STEPC): arc(7.05, 7.6, i * 2 * P / 7 + .03, (i + 1) * 2 * P / 7 - .03, .15, plain(c, .7), 32)
    cyl(2.0, 2.1, .5, plain(0xF4F1EA, .6), 0, .31, 0, seg=64, bevel=.04); cyl(1.8, 1.8, .06, plain(0x8FCBEA, .2), 0, .56, 0, seg=64, bevel=0)
    cyl(.32, .45, 1.2, plain(0xF4F1EA, .6), 0, 1.1, 0, bevel=.02); cyl(.95, .5, .25, plain(0xF4F1EA, .6), 0, 1.75, 0, seg=48, bevel=.02); cyl(.85, .85, .05, plain(0x8FCBEA, .2), 0, 1.88, 0, seg=48, bevel=0); ball(.26, plain(YELLOW, .4), 0, 2.12, 0)
    for i, c in enumerate(STEPC):
        a = P - i * 2 * P / 7 - .45; cyl(.58, .64, .3, plain(c, .6), math.sin(a) * 4.0, .21, math.cos(a) * 4.0, seg=40, bevel=.03)
    # 입구 문(왼쪽)과 카펫
    for sz in (-2.7, 2.7):
        cyl(.24, .24, 4.4, plain(0xFBFAF7, .5), -9.5, 2.26, sz, seg=32, bevel=.02); cyl(.34, .34, .2, plain(0xE1D4BC, .7), -9.5, .16, sz, seg=32, bevel=.03)
        for k, c in enumerate(((PINK, YELLOW, 0xBFE1F5), (YELLOW, BLUE, PINK))[sz > 0]):
            ball(.34, plain(c, .25), -9.5, 5.3 + (k % 2) * .5, sz + (k - 1) * .42, sc=(1.15, 1, 1)); rod((-9.5, 5.0 + (k % 2) * .5, sz + (k - 1) * .42), (-9.5, 4.5, sz), .008, plain(INK))
    box(.32, 1.2, 6.2, paint(BLUE), -9.5, 4.3, 0, bevel=.02); box(.4, .14, 6.4, plain(YELLOW, .5), -9.5, 3.65, 0, bevel=.02); box(.4, .14, 6.4, plain(YELLOW, .5), -9.5, 4.95, 0, bevel=.02)
    box(5.4, .02, 2.4, fabric(0x7087EC), -7.6, .16, 0, bevel=.006)
    for sz in (-1.14, 1.14): box(5.4, .022, .12, fabric(0xFFD164), -7.6, .163, sz, bevel=0)
    # 주제 선정 무대
    box(9.4, .3, 2.8, wood(OAK), 0, .29, -7.6, bevel=.02); box(9.4, .12, .5, wood(OAK), 0, .2, -6.05, bevel=.015); box(8.6, 3.6, .3, paint(BLUE), 0, 2.18, -9.0, bevel=.02); box(8.8, .2, .36, plain(YELLOW, .5), 0, 4.08, -9.0, bevel=.02)
    box(6.4, 2.8, .016, plain(0xFFFFFF, .6), 0, 2.0, -8.842, bevel=0)
    rod((-3.4, .44, -7.0), (-3.4, 1.4, -7.0), .04, metal); box(.55, .06, .4, wood(WALNUT), -3.4, 1.45, -7.0, rx=.25, bevel=.01); cyl(.2, .24, .04, metal, -3.4, .46, -7.0, bevel=.008)
    for k in range(6): stool(-2.5 + k * 1.0, -4.9 + (k % 2) * .5, (BLUE, YELLOW, MINT, PINK, PURPLE, 0xF58FB5)[k], 1.3, .12)
    # 팀 구성: 깃발 테이블
    for x, z, c in TEAMS:
        cyl(.7, .7, .035, plain(0xFBFAF7, .35), x, 1.11, z, seg=48, bevel=.006); cyl(.05, .05, 1.0, metal, x, .62, z, bevel=0); cyl(.1, .38, .04, metal, x, .17, z, seg=40, bevel=.006)
        rod((x, 1.12, z), (x, 3.06, z), .03, metal); box(.9, .56, .03, fabric(c), x + .48, 2.7, z, bevel=.004)
        for k in range(3): box(.18, .012, .13, plain(0xFFFFFF, .7), x - .28 + k * .24, 1.135, z + .15, ry=random.uniform(-.3, .3), bevel=0)
        box(.3, .012, .4, plain((0xFFD164, 0xF7A8B8, 0xBFE1F5, 0xB8E3C2)[int(abs(x * 3)) % 4], .7), x + .1, 1.135, z - .25, ry=.4, bevel=0); mug(x - .35, 1.13, z - .2, 0xFFFFFF)
    # 안내 데스크, 안내도
    dx, dz = -6.6, -4.4
    box(2.6, 1.0, .9, plain(0xFBFAF7, .5), dx, .62, dz, bevel=.02); box(2.8, .08, 1.1, wood(OAK), dx, 1.16, dz, bevel=.012); box(2.6, .3, .04, plain(YELLOW, .6), dx, .81, dz + .47, bevel=.006)
    for x in (dx - 1.2, dx + 1.2): rod((x, .12, dz - .7), (x, 3.2, dz - .7), .04, metal); rod((x, .12, dz + .7), (x, 2.9, dz + .7), .04, metal)
    box(3.2, .08, 2.2, fabric(0xFFCF5C), dx, 3.1, dz, rx=.14, bevel=.01)
    for k in range(3): box(.5, .085, 2.22, fabric(0xFFFFFF), dx - 1.0 + k, 3.103, dz, rx=.14, bevel=0)
    for k in range(5): box(.2, .012, .14, plain((0xFFFFFF, PINK, 0xBFE1F5, 0xFFFFFF, YELLOW)[k], .7), dx - .9 + k * .42, 1.21, dz + .2, ry=random.uniform(-.2, .2), bevel=0)
    box(3.3, 2.0, .14, alu, 6.6, 1.9, -5.7, bevel=.012)
    for x in (5.3, 7.9): rod((x, .12, -5.7), (x, 1.0, -5.7), .05, metal); box(.5, .05, .5, metal, x, .145, -5.7, bevel=.01)
    # 둘레: 가로등, 깃발 줄, 화단, 벤치
    posts = [f * P for f in (.1, .3, .5, .7, .9, 1.1, 1.3, 1.42, 1.58, 1.7, 1.9)]; FL = (BLUE, YELLOW, PINK, MINT, PURPLE); n = len(posts)
    for i, a in enumerate(posts):
        x, z = math.sin(a) * 9.7, math.cos(a) * 9.7; rod((x, .12, z), (x, 3.35, z), .06, metal, r2=.045); cyl(.12, .16, .1, metal, x, .17, z, bevel=.01); ball(.26, emit(0xFFF1C2, 2.0), x, 3.51, z)
        if i in (4, 7, n - 1): continue                              # 무대 뒤, 입구 문 위, 아래쪽 출구에는 깃발 줄을 걸지 않는다
        b = posts[(i + 1) % n]; x2, z2 = math.sin(b) * 9.7, math.cos(b) * 9.7
        for k in range(1, 9):
            t = k / 9; bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=3, radius1=.001, radius2=.17, depth=.34)
            emit_obj(bm, fabric(FL[(i + k) % 5]), Matrix.Translation(T(x + (x2 - x) * t, 3.16 - math.sin(P * t) * .45, z + (z2 - z) * t)) @ Matrix.Scale(.25, 4, (z2 - z, x2 - x, 0)))
    for i, f in enumerate((.2, .4, .6, .8, 1.2, 1.36, 1.64, 1.8)):
        a = f * P; x, z = math.sin(a) * 9.4, math.cos(a) * 9.4; cyl(.55, .45, .5, plain(0xEDE6D8, .7), x, .37, z, seg=40, bevel=.03); cyl(.5, .5, .02, plain(0x4A3A2C, .95), x, .61, z, bevel=0)
        for k in range(26):
            aa = random.uniform(0, 2 * P); r = random.uniform(0, .42); ball(.16, plain(random.choice((0x4F9A68, 0x63AD7A, 0x7CC08F)), .5), x + math.cos(aa) * r, .68 + random.uniform(0, .32), z + math.sin(aa) * r, sc=(1, .55, .12), rot=Matrix.Rotation(aa, 4, 'Z') @ Matrix.Rotation(random.uniform(-.8, .3), 4, 'Y'))
        for k in range(6):
            aa = k * 1.05 + i; ball(.08, plain((PINK, YELLOW, 0xFFFFFF)[(i + k) % 3], .5), x + math.cos(aa) * .3, 1.02 + (k % 2) * .08, z + math.sin(aa) * .3)
    for sx in (-1.6, 1.6):
        g = G(sx, .12, 9.0, P)
        for k in range(4): box(1.9, .09, .13, wood(OAK), 0, .5, -.2 + k * .14, g, bevel=.03)
        for k in range(3): box(1.9, .12, .06, wood(OAK), 0, .68 + k * .15, -.3, g, rx=.12, bevel=.025)
        for ex in (-.8, .8): box(.08, .5, .5, metal, ex, .25, 0, g, bevel=.02); box(.08, .5, .06, metal, ex, .74, -.3, g, rx=.12, bevel=.01)

ROOMS = {'2': r2, '3': r3, '4': r4, '5': r5, '6': r6, '7': r7, 'p': rp}

if ROOM == '1':
    BASE = Matrix.Translation(T(4, 0, 0))
    # ───────── 주변(굽기에만 쓰고 내보내지 않음) ─────────
    box(200, .1, 200, plain(0xB9D6A4, .9), 0, -.45, 0, bevel=0, helper=True)
    curb = plain(0xF4F4F6, .6)
    box(8.7, .4, 8.7, plain(0xF1F1F3, .7), -4, -.2, 0, bevel=.015)
    box(1.95, .3, .25, curb, -7.175, .15, 4.12, bevel=.02); box(4.6, .3, .25, curb, -2.3, .15, 4.12, bevel=.02)
    for sz in (-2.62, 2.62): box(.25, .3, 3.25, curb, .12, .15, sz, bevel=.02)

    # ───────── 바닥과 벽 ─────────
    box(8, .06, 8, floor_mat(), -4, .03, 0, bevel=0)
    box(8.3, 4.2, .3, paint(BLUE), -4.15, 2.1, -4.15, bevel=.01)
    box(.3, 4.2, 8.3, paint(0x8497F0), -8.15, 2.1, 0, bevel=.01)
    box(8, .12, .03, white, -4, .12, -3.985, bevel=.006); box(.03, .12, 8, white, -7.985, .12, 0, bevel=.006)
    box(8.36, .05, .36, white, -4.15, 4.225, -4.15, bevel=.01); box(.36, .05, 8.3, white, -8.15, 4.225, 0, bevel=.01)

    # 간판 받침, 화이트보드 틀과 받침대
    box(3.56, 1.86, .05, alu, -5.0, 1.75, -3.975, bevel=.01)
    box(1.5, .03, .09, alu, -5.0, .84, -3.93, bevel=.006)
    for k, c in enumerate((0xD9534F, 0x3F6FD9, 0x2A3045)):
        rod((-5.35 + k * .2, .87, -3.93), (-5.22 + k * .2, .87, -3.93), .012, plain(c, .4))
    box(.13, .035, .055, plain(0x4A5063), -4.55, .873, -3.93, bevel=.008)

    # 왼쪽 벽 액자
    for z, y, w, h, cs in ((-2.7, 2.25, .5, .7, (0xF7A8B8, 0xFFE9B8, 0x7087EC)), (-1.85, 2.4, .55, .45, (0x8CCBA0, 0xF6F4EF, 0xFFD164)), (-1.85, 1.8, .55, .45, (0x7087EC, 0xDCE3FA, 0xF7A8B8))):
        box(.03, h, w, plain(0xFFFFFF, .4), -7.985, y, z, bevel=.006); box(.012, h - .12, w - .12, art_mat(*cs), -7.966, y, z, bevel=0)

    # 뒷벽 시계와 선반
    rod((-2.0, 2.55, -3.995), (-2.0, 2.55, -3.955), .24, plain(0x2A3045, .4), seg=48); rod((-2.0, 2.55, -3.96), (-2.0, 2.55, -3.945), .215, plain(0xFDFCF8, .5), seg=48)
    box(.012, .15, .006, plain(0x2A3045), -2.0, 2.62, -3.94, bevel=0); box(.012, .11, .006, plain(0x2A3045), -1.96, 2.57, -3.94, rz=-1.1, bevel=0)
    box(1.5, .035, .22, wood(OAK), -2.0, 1.75, -3.89, bevel=.006)
    x = -2.68
    for k in range(7):
        w = random.uniform(.035, .06); h = random.uniform(.2, .28)
        box(w, h, .16, plain(random.choice((0x7087EC, 0xFFD164, 0xF7A8B8, 0xF6F4EF, 0x8CCBA0, 0x3A4158)), .7), x + w / 2, 1.77 + h / 2, -3.9, bevel=.003, segs=1); x += w + .004
    cyl(.07, .055, .11, plain(0xE9E3D6, .6), -1.55, 1.823, -3.89)
    for k in range(9):
        a = k * .7; ball(.07, plain(0x5FA878 if k % 2 else 0x7CC08F, .6), -1.55 + math.cos(a) * .05, 1.93 + (k % 3) * .035, -3.89 + math.sin(a) * .05, sc=(1, .55, .25), rot=Matrix.Rotation(a, 4, 'Z') @ Matrix.Rotation(.6, 4, 'Y'))

    # 낮은 수납장
    box(1.7, .62, .46, wood(WALNUT), -2.0, .45, -3.74, bevel=.012); box(1.74, .03, .5, wood(OAK), -2.0, .775, -3.74, bevel=.008)
    for sx in (-.42, .42): box(.8, .52, .012, wood(0x7A5636), -2.0 + sx, .45, -3.505, bevel=.004); rod((-2.0 + sx * .1, .5, -3.497), (-2.0 + sx * .1, .62, -3.497), .008, alu)
    for sx in (-.75, .75):
        for sz in (-3.9, -3.58): rod((-2.0 + sx, .14, sz), (-2.0 + sx, .06, sz), .02, metal)
    for k in range(4): box(.24, .012, .31, plain((0xF6F4EF, 0x7087EC, 0xFFD164, 0xF7A8B8)[k], .6), -2.45, .797 + k * .013, -3.74, ry=k * .12 - .1, bevel=.002, segs=1)
    cyl(.09, .07, .16, plain(0xF2EEE6, .5), -1.5, .87, -3.74)
    for k in range(12):
        a = k * .55; ball(.1, plain(0x4F9A68 if k % 2 else 0x7CC08F, .5), -1.5 + math.cos(a) * .07, 1.02 + (k % 4) * .05, -3.74 + math.sin(a) * .07, sc=(1, .5, .12), rot=Matrix.Rotation(a, 4, 'Z') @ Matrix.Rotation(.7, 4, 'Y'))

    # 책장
    bx = -7.72; shelf = wood(OAK, 1)
    box(.02, 2.86, 2.64, wood(0xCDAA7A, 1), -7.96, 1.49, 2.2, bevel=0)
    for z in (.9, 3.5): box(.5, 2.86, .04, shelf, bx, 1.49, z, bevel=.006)
    box(.5, .04, 2.64, shelf, bx, 2.9, 2.2, bevel=.006)
    LEVELS = (.1, .66, 1.22, 1.78, 2.34)
    for y in LEVELS: box(.48, .035, 2.56, shelf, bx, y, 2.2, bevel=.004)
    BOOKS = (0x7087EC, 0xFFD164, 0xF7A8B8, 0xF6F4EF, 0x8CCBA0, 0x3A4158, 0xE08A5B, 0xB9A8F0, 0xDCE3FA)
    for li, y in enumerate(LEVELS):
        z = .95
        while z < 3.42:
            r = random.random()
            if r < .12: z += random.uniform(.08, .2); continue
            if r < .2 and z < 3.0:                                  # 눕혀 쌓은 책
                for s in range(random.randint(2, 4)):
                    box(.2, .04, .28, plain(random.choice(BOOKS), .7), bx + .08, y + .04 + s * .042, z + .16, ry=random.uniform(-.1, .1), bevel=.003, segs=1)
                z += .34; continue
            if r < .27 and z < 3.05:                                 # 수납 상자
                box(.3, .22, .3, fabric(random.choice((0xE9E3D6, 0xC9D3F7, 0xF3D6B5))), bx + .05, y + .13, z + .17, bevel=.012); z += .36; continue
            w = random.uniform(.03, .06); h = random.uniform(.22, .34); d = random.uniform(.19, .25)
            box(d, h, w, plain(random.choice(BOOKS), .7), bx + .23 - d / 2 - .03, y + .0175 + h / 2, z + w / 2, rx=random.choice((0, 0, 0, .0)), bevel=.003, segs=1); z += w + .003

    # 준비 테이블과 의자
    tx, tz = -5.6, -.4
    cyl(1.15, 1.15, .035, plain(0xFBFAF7, .35), tx, .955, tz, seg=64, bevel=.006); cyl(1.13, 1.13, .03, wood(OAK), tx, .922, tz, seg=64, bevel=0)
    cyl(.06, .06, .9, metal, tx, .46, tz, bevel=0); cyl(.12, .52, .04, metal, tx, .08, tz, seg=48, bevel=.006)
    for k in range(6):
        box(.1, .004, .1, plain((0xFFD164, 0xF7A8B8, 0xBFE1F5, 0xB8E3C2)[k % 4], .8), tx - .45 + (k % 3) * .14 + random.uniform(-.02, .02), .976, tz - .25 + (k // 3) * .16, ry=random.uniform(-.3, .3), bevel=0)
    for k in range(3): box(.21, .003, .297, plain(0xFFFFFF, .7), tx + .05 + k * .03, .975 + k * .003, tz + .42, ry=.2 + k * .15, bevel=0)
    lg = G(tx + .42, .973, tz - .1, -.6)
    box(.32, .014, .22, plain(0x8E929C, .4), 0, .007, 0, lg, bevel=.005); box(.32, .21, .008, plain(0x8E929C, .4), 0, .115, -.135, lg, rx=-.3, bevel=.003)
    box(.29, .18, .003, emit(0xBFD4FF, 1.2), 0, .116, -.129, lg, rx=-.3, bevel=0); box(.27, .003, .1, plain(0x4A5063, .5), 0, .0155, .02, lg, bevel=0)
    cyl(.042, .036, .09, plain(0xFFFFFF, .3), tx - .5, 1.02, tz + .3, bevel=.004); cyl(.042, .036, .09, plain(BLUE, .3), tx + .1, 1.02, tz - .55, bevel=.004)
    rod((tx - .1, .98, tz + .1), (tx + .03, .98, tz + .16), .006, plain(0x2A3045, .4)); rod((tx - .2, .98, tz - .45), (tx - .07, .98, tz - .5), .006, plain(0xD9534F, .4))

    for a, c in ((0, OAK), (P / 2, 0x8CCBA0), (P, OAK), (-P / 2, 0x7087EC)): chair(tx + math.sin(a) * 1.72, tz + math.cos(a) * 1.72, a + P, c)

    # 인터뷰 자리
    cyl(2.2, 2.2, .02, fabric(0xBFCBEF), -2.4, .07, 1.7, seg=72, bevel=.006); cyl(1.75, 1.75, .006, fabric(0xE4E9F9), -2.4, .083, 1.7, seg=72, bevel=0)
    armchair(-3.75, 1.7, P / 2, 0x6F86E0, 0xFFD98A); armchair(-1.05, 1.7, -P / 2, 0xEE9CAF, 0xF6F4EF)
    sg = G(-2.4, .06, 1.7, 0, 1.3)
    cyl(.36, .36, .03, wood(WALNUT), 0, .55, 0, sg, seg=48, bevel=.007)
    for k in range(3):
        a = k * 2 * P / 3 + .4; rod((math.cos(a) * .2, .54, math.sin(a) * .2), (math.cos(a) * .3, 0, math.sin(a) * .3), .014, metal, sg)
    cyl(.04, .034, .085, plain(PINK, .3), -.12, .608, -.08, sg, bevel=.004); box(.05, .02, .11, plain(0x2A3045, .4), .1, .576, .12, sg, ry=.4, bevel=.005)
    box(.15, .012, .21, plain(0xFFD164, .6), -.02, .572, .18, sg, ry=-.3, bevel=.003)

    # 삼각대와 카메라
    tg = G(-2.4, .06, 3.55, P, 1.2)
    for k in range(3):
        a = k * 2 * P / 3 + P / 6; rod((0, 1.05, 0), (math.cos(a) * .45, 0, math.sin(a) * .45), .016, metal, tg)
    rod((0, 1.0, 0), (0, 1.48, 0), .02, metal, tg); box(.1, .07, .1, metal, 0, 1.5, 0, tg, bevel=.01)
    box(.3, .2, .16, plain(0x23262E, .45), 0, 1.64, 0, tg, bevel=.02, segs=3); rod((0, 1.64, .08), (0, 1.64, .26), .07, plain(0x23262E, .4), tg, seg=32)
    rod((0, 1.64, .255), (0, 1.64, .265), .055, plain(0x3B4A6B, .2), tg, seg=32); box(.07, .05, .07, plain(0x23262E, .45), -.06, 1.765, -.02, tg, bevel=.008)
    ball(.012, emit(0xFF3B30, 6), .11, 1.71, .082, tg)

    # 스탠드 조명
    cyl(.17, .18, .025, metal, -.6, .073, -1.7, bevel=.006); rod((-.6, .08, -1.7), (-.6, 1.95, -1.7), .014, metal)
    cyl(.2, .3, .36, emit(0xFFF1D0, .9), -.6, 2.1, -1.7, seg=40, bevel=0)

    # 화분
    plant(-.7, -3.2, 1.25, 0xF2EEE6); plant(-.75, 3.3, 1.05, 0xD9A27E); plant(-7.4, -3.4, 1.1, 0xD9A27E)

    # 현관 매트
    box(1.5, .035, .85, fabric(0xA98B5E), -5.4, .0875, 3.45, bevel=.008)

else:
    if ROOM == 'p': BASE = Matrix.Translation(T(0, -.46, 0))
    if ROOM == '2': BASE = Matrix.Translation(T(-4, 0, 0))
    ROOMS[ROOM]()

# ───────── 조명 ─────────
world = bpy.data.worlds.new('w'); scene.world = world
try: world.use_nodes = True
except Exception: pass
bg = world.node_tree.nodes.get('Background') or world.node_tree.nodes.new('ShaderNodeBackground')
if not bg.outputs[0].is_linked:
    wo = world.node_tree.nodes.get('World Output') or world.node_tree.nodes.new('ShaderNodeOutputWorld'); world.node_tree.links.new(bg.outputs[0], wo.inputs[0])
bg.inputs[0].default_value = (.42, .34, 1.0, 1); bg.inputs[1].default_value = 1.25
sun = bpy.data.lights.new('sun', 'SUN'); sun.energy = 3.3; sun.angle = math.radians(11); sun.color = (1, .9, .84)
so = bpy.data.objects.new('sun', sun); scene.collection.objects.link(so)
so.rotation_euler = (-T(9, 34, 30)).to_track_quat('-Z', 'Y').to_euler()

# ───────── 합치기, UV, 굽기 ─────────
vl = bpy.context.view_layer
for o in bpy.data.objects: o.select_set(False)
for o in EXPORT: o.select_set(True)
vl.objects.active = EXPORT[0]; bpy.ops.object.join(); room = vl.objects.active; room.name = 'room' + ROOM
print('faces', len(room.data.polygons), 'materials', len(room.data.materials))
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(62), island_margin=.0012); bpy.ops.object.mode_set(mode='OBJECT')

img = bpy.data.images.new('bake', RES, RES, alpha=False, float_buffer=True)
for m in room.data.materials:
    n = m.node_tree.nodes.new('ShaderNodeTexImage'); n.image = img
    for x in m.node_tree.nodes: x.select = False
    n.select = True; m.node_tree.nodes.active = n
c = scene.cycles; c.samples = SPP; c.device = 'CPU'
for k, v in (('use_denoising', True), ('max_bounces', 5), ('diffuse_bounces', 3), ('use_adaptive_sampling', False)):
    try: setattr(c, k, v)
    except Exception as e: print('cycles', k, e)
b = scene.render.bake
b.use_pass_direct = b.use_pass_indirect = b.use_pass_color = b.use_pass_diffuse = b.use_pass_emit = True
b.use_pass_glossy = b.use_pass_transmission = False; b.margin = 8; b.use_clear = True
import time; t0 = time.time(); print('baking', RES, SPP); bpy.ops.object.bake(type='COMBINED'); print('baked in', round(time.time() - t0), 's')

# ───────── 톤 보정 후 저장 ─────────
px = np.empty(RES * RES * 4, dtype=np.float32); img.pixels.foreach_get(px); px = px.reshape(RES, RES, 4)
rgb = np.clip(px[..., :3], 0, None); lum = rgb.max(axis=2); p = np.percentile(lum[lum > 1e-4], 98.5)
rgb = rgb * (.9 / p); print('exposure p98.5', float(p))
knee = .75; hi = rgb > knee; rgb[hi] = knee + (1 - knee) * np.tanh((rgb[hi] - knee) / (1 - knee))      # 밝은 부분 부드럽게 눌러 주기
enc = np.where(rgb <= .0031308, rgb * 12.92, 1.055 * np.power(np.maximum(rgb, 1e-8), 1 / 2.4) - .055)
from PIL import Image
Image.fromarray((np.clip(enc, 0, 1)[::-1] * 255 + .5).astype(np.uint8)).save(OUT + 'out/room%s.jpg' % ROOM, quality=88)   # glTF는 위아래가 반대라 뒤집어 저장
room.data.materials.clear()
for o in bpy.data.objects: o.select_set(o is room)
bpy.ops.export_scene.gltf(filepath=OUT + 'out/room%s.glb' % ROOM, export_format='GLB', use_selection=True, export_apply=True, export_normals=False, export_materials='NONE')
import gzip, base64, json, os
raw = open(OUT + 'out/room%s.glb' % ROOM, 'rb').read()
json.dump({'format': 'glb-gzip-base64', 'glbgz': base64.b64encode(gzip.compress(raw, 9)).decode()}, open(OUT + 'out/room%s.json' % ROOM, 'w'))
print('exported', ROOM, len(raw), os.path.getsize(OUT + 'out/room%s.json' % ROOM), os.path.getsize(OUT + 'out/room%s.jpg' % ROOM))
