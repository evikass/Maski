# -*- coding: utf-8 -*-
"""
Papercraft fox mask (лиса) — geometry, 3D assembly, renders, A4 PDF.
Blender 5.3 headless:  blender -b --factory-startup -P fox_mask.py
"""
import bpy, bmesh, math, os, sys
from mathutils import Vector, Matrix

OUT = "/home/z/my-project/download/Maski"
os.makedirs(OUT, exist_ok=True)
TAU = math.pi * 2

# ---------------------------------------------------------------- 2D helpers
def parea(p):
    s = 0.0
    for i in range(len(p)):
        x1, y1 = p[i]; x2, y2 = p[(i + 1) % len(p)]
        s += x1 * y2 - x2 * y1
    return 0.5 * s

def ccw(p):
    q = []
    for pt in p:
        if not q or abs(pt[0]-q[-1][0]) > 1e-9 or abs(pt[1]-q[-1][1]) > 1e-9:
            q.append(pt)
    if len(q) > 1 and abs(q[0][0]-q[-1][0]) < 1e-9 and abs(q[0][1]-q[-1][1]) < 1e-9:
        q.pop()
    return q if parea(q) > 0 else q[::-1]

def centroid(p):
    a = 0.0; cx = 0.0; cy = 0.0
    for i in range(len(p)):
        x1, y1 = p[i]; x2, y2 = p[(i + 1) % len(p)]
        cr = x1 * y2 - x2 * y1
        a += cr; cx += (x1 + x2) * cr; cy += (y1 + y2) * cr
    a *= 0.5
    if abs(a) < 1e-9:
        return (sum(q[0] for q in p) / len(p), sum(q[1] for q in p) / len(p))
    return (cx / (6 * a), cy / (6 * a))

def clip_rect(poly, x0, y0, x1, y1):
    def clip(pl, inside, inter):
        out = []
        n = len(pl)
        for i in range(n):
            a, b = pl[i], pl[(i + 1) % n]
            ia, ib = inside(a), inside(b)
            if ia:
                out.append(a)
            if ia != ib:
                out.append(inter(a, b))
        return out
    def ix(pl, xc, keep_ge):
        return clip(pl, (lambda p: p[0] >= xc) if keep_ge else (lambda p: p[0] <= xc),
                    lambda a, b: (xc, a[1] + (b[1] - a[1]) * (xc - a[0]) / (b[0] - a[0])))
    def iy(pl, yc, keep_ge):
        return clip(pl, (lambda p: p[1] >= yc) if keep_ge else (lambda p: p[1] <= yc),
                    lambda a, b: (a[0] + (b[0] - a[0]) * (yc - a[1]) / (b[1] - a[1]), yc))
    p = ix(poly, x0, True)
    if p: p = ix(p, x1, False)
    if p: p = iy(p, y0, True)
    if p: p = iy(p, y1, False)
    return p

def snap(p, nd=3):
    return (round(p[0], nd), round(p[1], nd))

def edge_key(a, b):
    ka = snap(a); kb = snap(b)
    return (ka, kb) if ka <= kb else (kb, ka)

def point_in_poly(pt, poly):
    x, y = pt; inside = False; n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xin = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < xin:
                inside = not inside
    return inside

def hexagon(cx, cy, rx, ry, rot_deg=0.0):
    r = math.radians(rot_deg)
    pts = []
    for k in range(6):
        a = TAU * k / 6.0
        x = math.cos(a) * rx; y = math.sin(a) * ry
        pts.append((cx + x * math.cos(r) - y * math.sin(r),
                    cy + x * math.sin(r) + y * math.cos(r)))
    return pts

def mirror_x(poly):
    return [(-x, y) for (x, y) in poly]

# ---------------------------------------------------------------- folding
VX = {2.0: 20.0, 5.4: 24.0}
HY = {5.0: 16.0, 10.0: 10.0, 15.0: 26.0}
ROOT_HINT = (0.0, 12.5)

def crease_angle(a, b, override=None):
    if override is not None:
        v = override(a, b)
        if v is not None:
            return v
    if abs(a[0] - b[0]) < 1e-7:
        return VX.get(abs(round(a[0], 2)), 0.0)
    if abs(a[1] - b[1]) < 1e-7:
        return HY.get(round(a[1], 2), 0.0)
    return 0.0

def panelize(poly, holes, cols, rows):
    poly = ccw(poly)
    panels = []
    for i in range(len(cols) - 1):
        for j in range(len(rows) - 1):
            x0, x1 = cols[i], cols[i + 1]
            y0, y1 = rows[j], rows[j + 1]
            p = [snap(q) for q in clip_rect(poly, x0, y0, x1, y1)]
            if len(p) < 3 or abs(parea(p)) < 1e-7:
                continue
            hs = []
            for h in holes:
                c = centroid(h)
                if x0 < c[0] < x1 and y0 < c[1] < y1 and point_in_poly(c, p):
                    hs.append(ccw(h))
            panels.append({'poly': p, 'holes': hs, 'cell': (i, j)})
    return panels

def fold(panels, angle_fn, root_hint=ROOT_HINT):
    owner = {}
    for i, pn in enumerate(panels):
        poly = pn['poly']
        for k in range(len(poly)):
            a, b = poly[k], poly[(k + 1) % len(poly)]
            owner.setdefault(edge_key(a, b), []).append((i, k))
    adj = {}
    for key, lst in owner.items():
        if len(lst) == 2:
            (i, ki), (j, kj) = lst
            pi = panels[i]['poly']; pj = panels[j]['poly']
            a_i, b_i = pi[ki], pi[(ki + 1) % len(pi)]
            a_j, b_j = pj[kj], pj[(kj + 1) % len(pj)]
            adj.setdefault(i, []).append((j, a_i, b_i))
            adj.setdefault(j, []).append((i, a_j, b_j))
    # root = panel closest to hint
    root = min(range(len(panels)),
               key=lambda i: (centroid(panels[i]['poly'])[0] - root_hint[0]) ** 2 +
                             (centroid(panels[i]['poly'])[1] - root_hint[1]) ** 2)
    mats = [None] * len(panels)
    for r in [root] + [i for i in range(len(panels)) if i != root]:
        if mats[r] is not None:
            continue
        mats[r] = Matrix.Identity(4)
        queue = [r]
        while queue:
            i = queue.pop(0)
            mi = mats[i]
            n_i = (mi.to_3x3() @ Vector((0, 0, 1))).normalized()
            for (j, a, b) in adj.get(i, []):
                if mats[j] is not None:
                    continue
                pa = mi @ Vector((a[0], a[1], 0.0))
                pb = mi @ Vector((b[0], b[1], 0.0))
                axis = pb - pa
                if axis.length < 1e-9:
                    continue
                axis.normalize()
                ang = math.radians(abs(angle_fn(a, b)))
                c2 = centroid(panels[j]['poly'])
                best = None
                for s in (1.0, -1.0):
                    R = Matrix.Translation(pa) @ Matrix.Rotation(s * ang, 4, axis) @ Matrix.Translation(-pa)
                    M = R @ mi
                    rel = (M @ Vector((c2[0], c2[1], 0.0))) - pa
                    if rel.dot(n_i) < 0:
                        best = M
                        break
                if best is None:
                    best = Matrix.Translation(pa) @ Matrix.Rotation(ang, 4, axis) @ Matrix.Translation(-pa) @ mi
                mats[j] = best
                queue.append(j)
    return mats

def fold_cells(panels, angle_fn, root_hint=ROOT_HINT):
    mats = fold(panels, angle_fn, root_hint)
    out = {}
    for pn, M in zip(panels, mats):
        out.setdefault(pn['cell'], M)
    return out

def triangulate(outer, holes):
    bm = bmesh.new()
    def loop(pts):
        vs = [bm.verts.new((p[0], p[1], 0.0)) for p in pts]
        for i in range(len(vs)):
            bm.edges.new((vs[i], vs[(i + 1) % len(vs)]))
        return vs
    loop(ccw(outer))
    for h in holes:
        loop(list(h)[::-1])
    bmesh.ops.triangle_fill(bm, edges=bm.edges[:], use_beauty=True, use_dissolve=False)
    tris = []
    for f in bm.faces:
        tris.append([(v.co.x, v.co.y) for v in f.verts])
    bm.free()
    return tris

def split_by_segment(poly, p, q):
    def line_side(pt):
        return (q[0] - p[0]) * (pt[1] - p[1]) - (q[1] - p[1]) * (pt[0] - p[0])
    n = len(poly)
    inter = []
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        da, db = line_side(a), line_side(b)
        if abs(da) < 1e-9:
            inter.append(a)
        if da * db < 0:
            t = da / (da - db)
            inter.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    uniq = []
    for pt in inter:
        if not any(abs(pt[0] - u[0]) < 1e-6 and abs(pt[1] - u[1]) < 1e-6 for u in uniq):
            uniq.append(pt)
    if len(uniq) < 2:
        return [{'poly': ccw(poly), 'holes': []}]
    d = (q[0] - p[0], q[1] - p[1])
    uniq.sort(key=lambda t: (t[0] - p[0]) * d[0] + (t[1] - p[1]) * d[1])
    A, B = uniq[0], uniq[-1]
    left = []; right = []
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        sa, sb = line_side(a), line_side(b)
        if sa >= 0: left.append(a)
        if sa <= 0: right.append(a)
        if sa * sb < 0:
            t = sa / (sa - sb)
            ip = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            left.append(ip); right.append(ip)
    for pt in (A, B):
        for lst in (left, right):
            if not any(abs(pt[0] - u[0]) < 1e-6 and abs(pt[1] - u[1]) < 1e-6 for u in lst):
                lst.append(pt)
    def order(pts):
        c = centroid(pts)
        return sorted(pts, key=lambda t: math.atan2(t[1] - c[1], t[0] - c[0]))
    out = []
    for lst in (left, right):
        if len(lst) >= 3:
            out.append({'poly': [snap(q) for q in ccw(order(lst))], 'holes': []})
    return out

# ---------------------------------------------------------------- parts
COLS = [-9.3, -5.4, -2.0, 0.0, 2.0, 5.4, 9.3]
ROWS = [-1.1, 5.0, 10.0, 15.0, 19.5]

BASE_POLY = [
    (2.2, 0.0), (5.6, 3.6), (8.6, 9.0), (9.3, 13.5), (8.6, 17.4), (5.6, 19.5),
    (0.0, 19.0), (-5.6, 19.5), (-8.6, 17.4), (-9.3, 13.5), (-8.6, 9.0),
    (-5.6, 3.6), (-2.2, 0.0), (0.0, -1.1),
]

def ellipse_poly(cx, cy, rx, ry, n=14, rot=0.0):
    r = math.radians(rot)
    out = []
    for i in range(n):
        a = TAU * i / n
        x = math.cos(a) * rx; y = math.sin(a) * ry
        out.append((cx + x * math.cos(r) - y * math.sin(r),
                    cy + x * math.sin(r) + y * math.cos(r)))
    return out

EYE_R = ellipse_poly(3.75, 12.35, 1.25, 0.70, 16, 14.0)
EYE_L = ellipse_poly(-3.75, 12.35, 1.25, 0.70, 16, -14.0)

def fur_patch(cx, cy, rin, rout, a0, a1, spikes, spike, rot=0.0):
    n = spikes * 2
    outer = []
    for i in range(n + 1):
        t = i / n
        a = math.radians(a0 + (a1 - a0) * t)
        r = rout + (spike if (i % 2 == 1 and 0 < i < n) else 0.0)
        outer.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    inner = []
    m = 14
    for i in range(m + 1):
        t = i / m
        a = math.radians(a1 + (a0 - a1) * t)
        inner.append((cx + math.cos(a) * rin, cy + math.sin(a) * rin))
    return outer + inner

FOREHEAD = [
    (0.0, 12.3), (3.0, 13.8), (6.2, 16.1), (8.6, 17.4), (5.6, 19.5),
    (0.0, 19.0), (-5.6, 19.5), (-8.6, 17.4), (-6.2, 16.1), (-3.0, 13.8),
]

EYE_RING_R = (ellipse_poly(3.75, 12.35, 2.30, 1.70, 20, 14.0), EYE_R)
EYE_RING_L = (ellipse_poly(-3.75, 12.35, 2.30, 1.70, 20, -14.0), EYE_L)
EYE_DARK_R = (ellipse_poly(3.75, 12.35, 1.50, 0.90, 20, 14.0), EYE_R)
EYE_DARK_L = (ellipse_poly(-3.75, 12.35, 1.50, 0.90, 20, -14.0), EYE_L)

# white cheek+muzzle patch: outer edge follows the mask silhouette,
# inner edge is a fur line with spikes
def _fur_edge(x0, y0, x1, y1, n, depth, bias=1.0):
    pts = []
    for i in range(n + 1):
        t = i / n
        x = x0 + (x1 - x0) * t
        y = y0 + (y1 - y0) * t
        if 0 < i < n and i % 2 == 1:
            y += depth
            x += 0.06 * bias
        pts.append((round(x, 3), round(y, 3)))
    return pts

WHITE_R = (
    [(2.10, 0.15), (5.50, 3.70), (8.45, 9.10), (9.00, 11.60), (8.90, 13.20)]
    + _fur_edge(8.35, 13.45, 3.05, 12.10, 13, 0.34)
    + [(2.55, 11.35), (2.20, 10.10), (2.00, 8.60), (1.92, 7.00), (1.90, 5.40),
       (1.94, 3.80), (2.00, 2.20), (2.05, 0.90)]
)
WHITE_L = mirror_x(WHITE_R)

CHEEK_R = [
    (2.15, 8.55), (3.35, 9.55), (4.85, 9.35), (6.05, 8.55), (6.85, 7.35),
    (7.10, 6.05), (6.55, 6.45), (6.10, 5.55), (5.55, 6.05), (5.00, 5.15),
    (4.45, 5.70), (3.90, 4.85), (3.35, 5.45), (2.80, 4.75), (2.30, 5.55),
    (1.95, 6.45),
]
JAW_R = fur_patch(2.9, 2.9, 0.8, 1.85, -115, 40, 4, 0.32)

EAR_W = 4.35
EAR_H = 9.5
EAR_POLY = [(0.0, 0.0), (EAR_W, 0.0), (4.02, 2.9), (3.42, 5.6), (2.86, 7.9), (2.42, EAR_H)]
EAR_INNER = [(0.52, 0.62), (EAR_W - 0.52, 0.62), (2.38, 7.85)]
EAR_CREASE = ((EAR_W * 0.5, 0.0), (2.42, EAR_H))
EAR_ANG = 17.0

def ear_angle(a, b):
    if abs(a[0] - b[0]) < 1e-7 or abs(a[1] - b[1]) < 1e-7:
        return 0.0
    return EAR_ANG

MUZ_POLY = [(-2.75, 0.0), (0.0, -1.3), (2.75, 0.0), (1.55, 7.5), (-1.55, 7.5)]
MUZ_ANG = 26.0
MUZ_CREASE = ((0.0, -1.3), (0.0, 7.5))

def muz_angle(a, b):
    if abs(a[0] - b[0]) < 1e-7 and abs(a[0]) < 1e-6:
        return MUZ_ANG
    return 0.0

MUZ_SIDE_R = fur_patch(1.3, 3.2, 0.5, 1.15, -70, 70, 3, 0.28)
MUZ_BOTTOM = [(-2.5, -0.15), (0.0, -1.25), (2.5, -0.15), (1.35, 6.9), (-1.35, 6.9)]
MUZ_NOSE = [(-1.3, 5.45), (1.3, 5.45), (0.98, 7.45), (-0.98, 7.45)]

PARTS = []

def add(num, name, color, poly, holes=(), kind='grid', offset=0.0, mount=None,
        panels=None, angle=None, tabs=True, mirror=False, note=''):
    PARTS.append(dict(num=num, name=name, color=color, poly=poly, holes=list(holes),
                      kind=kind, offset=offset, mount=mount, panels=panels,
                      angle=angle, tabs=tabs, mirror=mirror, note=note))

add('1', 'Основа маски', 'orange', BASE_POLY, [EYE_R, EYE_L])
add('2', 'Лобовая часть', 'orange', FOREHEAD, offset=0.13)
add('3.1', 'Белая часть морды (левая)', 'white', WHITE_L, [EYE_L], offset=0.11)
add('3.2', 'Белая часть морды (правая)', 'white', WHITE_R, [EYE_R], offset=0.11)
add('3.3', 'Щёчная шерсть (левая)', 'white', mirror_x(CHEEK_R), offset=0.26)
add('3.4', 'Щёчная шерсть (правая)', 'white', CHEEK_R, offset=0.26)
add('2.9', 'Шерсть подбородка (левая)', 'white', mirror_x(JAW_R), offset=0.18)
add('2.10', 'Шерсть подбородка (правая)', 'white', JAW_R, offset=0.18)

add('2.1', 'Ухо — передняя часть (левое)', 'orange', EAR_POLY, panels='ear',
    angle=ear_angle, mount=('ear', -1, 0.0), mirror=True)
add('2.2', 'Ухо — передняя часть (правое)', 'orange', EAR_POLY, panels='ear',
    angle=ear_angle, mount=('ear', 1, 0.0))
add('2.3', 'Ухо — внутренняя часть (левое)', 'black', EAR_INNER, panels='ear_inner',
    angle=ear_angle, mount=('ear', -1, 0.11), mirror=True)
add('2.4', 'Ухо — внутренняя часть (правое)', 'black', EAR_INNER, panels='ear_inner',
    angle=ear_angle, mount=('ear', 1, 0.11))
add('2.5', 'Ухо — задняя часть (левое)', 'orange', EAR_POLY, panels='ear',
    angle=ear_angle, mount=('ear', -1, -0.28), mirror=True)
add('2.8', 'Ухо — задняя часть (правое)', 'orange', EAR_POLY, panels='ear',
    angle=ear_angle, mount=('ear', 1, -0.28))

add('3.5', 'Морда — верхняя часть', 'white', MUZ_POLY, panels='muz', angle=muz_angle,
    mount=('muz', 0.0))
add('3.8', 'Морда — нижняя часть', 'white', MUZ_BOTTOM, panels='muz', angle=muz_angle,
    mount=('muz', -1.45))
add('3.9', 'Нос', 'black', MUZ_NOSE, panels='flat', angle=muz_angle,
    mount=('muz', 0.10))
add('3.6', 'Морда — шерсть (левая)', 'white', mirror_x(MUZ_SIDE_R), panels='muz',
    angle=muz_angle, mount=('muz', 0.14))
add('3.7', 'Морда — шерсть (правая)', 'white', MUZ_SIDE_R, panels='muz',
    angle=muz_angle, mount=('muz', 0.14))

# ---------------------------------------------------------------- frames
BASE_M = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0.85), (0, 0, 0, 1)))
BASE_PANELS = panelize(BASE_POLY, [EYE_R, EYE_L], COLS, ROWS)
BASE_MATS = fold(BASE_PANELS, crease_angle)
CELL_MATS = {}
for _pn, _M in zip(BASE_PANELS, BASE_MATS):
    CELL_MATS.setdefault(_pn['cell'], _M)

def base_at(x, y):
    best = None
    for pn, M in zip(BASE_PANELS, BASE_MATS):
        c = centroid(pn['poly'])
        d = (c[0] - x) ** 2 + (c[1] - y) ** 2
        if point_in_poly((x, y), pn['poly']):
            best = (pn, M, d)
            break
        if best is None or d < best[2]:
            best = (pn, M, d)
    pn, M, _ = best
    P = BASE_M @ M @ Vector((x, y, 0.0))
    N = (BASE_M.to_3x3() @ (M.to_3x3() @ Vector((0, 0, 1)))).normalized()
    return P, N

def frame_from(X, Y, Z, P):
    X = X.normalized()
    Y = (Y - X * Y.dot(X)).normalized()
    Z = X.cross(Y).normalized()
    return Matrix(((X.x, Y.x, Z.x, P.x),
                   (X.y, Y.y, Z.y, P.y),
                   (X.z, Y.z, Z.z, P.z),
                   (0, 0, 0, 1)))

def ear_mount(side, dz):
    inner = (5.4 * side, 19.5)
    outer = (8.4 * side, 17.8)
    P, nP = base_at(*inner)
    Q, nQ = base_at(*outer)
    X = (Q - P).normalized()
    if side < 0:
        X = -X
    Z = (nP + nQ).normalized()
    Y = Z.cross(X)
    M = frame_from(X, Y, Z, (P + Q) * 0.5)
    tx = EAR_W * 0.5 if side < 0 else -EAR_W * 0.5
    return M @ Matrix.Translation((tx, 0, dz))

def muzzle_mount(dz):
    P, nP = base_at(0.0, 2.2)
    P = P - nP * 1.75
    Y = Vector((0.0, -0.87, -0.49))
    Z = Vector((0.0, -0.49, 0.87))
    X = Vector((-1.0, 0.0, 0.0))
    M = frame_from(X, Y, Z, P)
    return M @ Matrix.Translation((0, 0, dz))

def muz_panel_matrix(side, theta_deg, dz=0.0):
    A2 = Vector((0.0, -1.1)); B2 = Vector((2.2 * side, 0.0))
    A, nA = base_at(A2.x, A2.y)
    B, nB = base_at(B2.x, B2.y)
    d2 = (B2 - A2).normalized()
    d3 = (B - A).normalized()
    n = (nA + nB).normalized()
    Z = Matrix.Rotation(math.radians(theta_deg), 3, d3) @ n
    Z = (Z - d3 * Z.dot(d3)).normalized()
    if Z.z < 0:
        Z = -Z
    Y3 = Z.cross(d3)
    X2 = d2
    Y2 = Vector((-X2.y, X2.x))
    M3 = Matrix(((d3.x, Y3.x, Z.x, A.x),
                 (d3.y, Y3.y, Z.y, A.y),
                 (d3.z, Y3.z, Z.z, A.z),
                 (0, 0, 0, 1)))
    C = Matrix(((X2.x, Y2.x, 0, -(A2.x * X2.x + A2.y * Y2.x)),
                (X2.y, Y2.y, 0, -(A2.x * X2.y + A2.y * Y2.y)),
                (0, 0, 1, 0),
                (0, 0, 0, 1)))
    return M3 @ C @ Matrix.Translation((0, 0, dz))

# ---------------------------------------------------------------- build
def build_panel_data(part):
    poly = mirror_x(part['poly']) if part['mirror'] else part['poly']
    holes = [mirror_x(h) for h in part['holes']] if part['mirror'] else part['holes']
    if part['panels'] in ('ear', 'ear_inner'):
        pts = sorted(poly, key=lambda q: q[1])
        b0, b1, tip = pts[0], pts[1], pts[-1]
        mid = ((b0[0] + b1[0]) * 0.5, (b0[1] + b1[1]) * 0.5)
        panels = [{'poly': ccw([b0, mid, tip]), 'holes': []},
                  {'poly': ccw([mid, b1, tip]), 'holes': []}]
        mats = fold(panels, ear_angle, (mid[0], 2.0))
        return panels, mats
    if part['panels'] == 'muz':
        bl, bc, br, tr, tl = poly[0], poly[1], poly[2], poly[3], poly[4]
        mid = ((tl[0] + tr[0]) * 0.5, (tl[1] + tr[1]) * 0.5)
        panels = [{'poly': ccw([bc, bl, tl, mid]), 'holes': []},
                  {'poly': ccw([bc, mid, tr, br]), 'holes': []}]
        mats = fold(panels, muz_angle, (0.0, 3.0))
        return panels, mats
    if part['panels'] == 'flat':
        return [{'poly': ccw(poly), 'holes': []}], [Matrix.Identity(4)]
    panels = panelize(poly, holes, COLS, ROWS)
    mats = []
    for pn in panels:
        M = CELL_MATS.get(pn['cell'])
        mats.append(M.copy() if M is not None else Matrix.Identity(4))
    return panels, mats

def build_part_object(part):
    panels, mats = build_panel_data(part)
    if part['mount'] is None:
        W = BASE_M
    else:
        kind = part['mount'][0]
        if kind == 'ear':
            W = ear_mount(part['mount'][1], part['mount'][2])
        elif kind == 'muz':
            W = muzzle_mount(part['mount'][1])
        else:
            W = BASE_M

    off_world = Vector((0, 0, 0))
    if part['offset'] and part['mount'] is None:
        c = centroid(part['poly'])
        _, nc = base_at(c[0], c[1])
        off_world = nc * part['offset']
    elif part['offset']:
        off_world = Vector((0, 0, part['offset']))
    bm = bmesh.new()
    for pn, M in zip(panels, mats):
        WM = Matrix.Translation(off_world) @ W @ M
        tris = triangulate(pn['poly'], pn['holes'])
        for tri in tris:
            try:
                vs = [bm.verts.new(WM @ Vector((p[0], p[1], 0.0))) for p in tri]
                bm.faces.new(vs)
            except ValueError:
                pass
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.10)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new('M_' + part['num'])
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new('P_' + part['num'], me)
    bpy.context.collection.objects.link(ob)
    ob.data.materials.append(make_mat('Fox_' + part['color'], COLORS[part['color']]))
    mod = ob.modifiers.new('Solid', 'SOLIDIFY')
    mod.thickness = 0.045
    mod.offset = 0.0
    for p in me.polygons:
        p.use_smooth = False
    return ob

COLORS = {
    'orange': (0.72, 0.26, 0.045),
    'white': (0.90, 0.87, 0.80),
    'black': (0.012, 0.011, 0.010),
}

def make_mat(name, rgb, rough=0.62):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (rgb[0], rgb[1], rgb[2], 1)
    bsdf.inputs['Roughness'].default_value = rough
    m.diffuse_color = (rgb[0], rgb[1], rgb[2], 1)
    return m

def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = 'METRIC'
    sc.unit_settings.scale_length = 0.01

# ---------------------------------------------------------------- render
def setup_render(res=(1200, 1400), samples=64, bg=(0.055, 0.06, 0.075)):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.render.resolution_x = res[0]
    sc.render.resolution_y = res[1]
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = 'PNG'
    w = bpy.data.worlds.new('W')
    sc.world = w
    w.use_nodes = True
    bg_node = w.node_tree.nodes['Background']
    bg_node.inputs[0].default_value = (bg[0], bg[1], bg[2], 1)
    bg_node.inputs[1].default_value = 1.0

def add_light(name, loc, energy, size, color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, 'AREA')
    ld.energy = energy
    ld.size = size
    ld.color = color
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    bpy.context.collection.objects.link(ob)
    d = (Vector((0, 0, 10)) - Vector(loc)).normalized()
    ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    return ob

def add_camera(loc, look=(0, 0, 10), lens=85):
    cd = bpy.data.cameras.new('Cam')
    cd.lens = lens
    ob = bpy.data.objects.new('Cam', cd)
    ob.location = loc
    bpy.context.collection.objects.link(ob)
    d = (Vector(look) - Vector(loc)).normalized()
    ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    bpy.context.scene.camera = ob
    return ob

def render_to(path):
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)

def main():
    reset_scene()
    objs = {}
    for part in PARTS:
        objs[part['num']] = build_part_object(part)
    band = add_band()
    band.hide_render = True
    print('PARTS BUILT:', len(objs))
    setup_render((1200, 1400), 64)
    add_light('key', (-30, -40, 42), 110000, 28, (1.0, 0.96, 0.90))
    add_light('fill', (36, -28, 12), 30000, 32, (0.85, 0.90, 1.0))
    add_light('rim', (8, 36, 36), 50000, 24, (1.0, 0.85, 0.65))
    cam = add_camera((24, -78, 30), (0, 0, 12.0), 85)
    render_to(os.path.join(OUT, 'fox_mask_preview.png'))
    cam.location = (0, -86, 14)
    d = (Vector((0, 0, 13)) - Vector(cam.location)).normalized()
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    render_to(os.path.join(OUT, 'fox_mask_front.png'))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, 'fox_mask.blend'))

    steps = [os.path.join(OUT, 'step%d.png' % (i + 1)) for i in range(6)]
    render_steps(steps, objs)
    export_parts_json(os.path.join(OUT, 'parts_2d.json'))
    print('JSON exported')
    print('DONE')




# ---------------------------------------------------------------- 2D outline helpers
def part_edges(part):
    panels, mats = build_panel_data(part)
    owner = {}
    for i, pn in enumerate(panels):
        poly = pn['poly']
        for k in range(len(poly)):
            a, b = poly[k], poly[(k + 1) % len(poly)]
            owner.setdefault(edge_key(a, b), []).append((i, a, b))
    boundary = []
    creases = []
    for key, lst in owner.items():
        if len(lst) == 1:
            boundary.append((lst[0][1], lst[0][2]))
        elif len(lst) == 2:
            creases.append((lst[0][1], lst[0][2]))
    holes = []
    for pn in panels:
        for h in pn['holes']:
            holes.append(h)
    return boundary, creases, holes, panels

def loop_polygons(segments):
    segs = [(snap(a), snap(b)) for a, b in segments]
    used = [False] * len(segs)
    loops = []
    for i in range(len(segs)):
        if used[i]:
            continue
        loop = [segs[i][0], segs[i][1]]
        used[i] = True
        changed = True
        while changed:
            changed = False
            for j in range(len(segs)):
                if used[j]:
                    continue
                a, b = segs[j]
                if a == loop[-1]:
                    loop.append(b); used[j] = True; changed = True
                elif b == loop[-1]:
                    loop.append(a); used[j] = True; changed = True
                elif a == loop[0]:
                    loop.insert(0, b); used[j] = True; changed = True
                elif b == loop[0]:
                    loop.insert(0, a); used[j] = True; changed = True
            if loop[0] == loop[-1]:
                break
        if len(loop) > 2:
            loops.append(loop)
    return loops

def part_loops(part):
    boundary, creases, holes, panels = part_edges(part)
    return loop_polygons(boundary), creases, holes, panels

def add_band():
    import bmesh as _bm
    bm = _bm.new()
    n = 26
    prev = None
    for i in range(n + 1):
        a = math.pi * (i / n)
        x = math.cos(a) * 8.45
        y = 3.1 + math.sin(a) * 7.3
        z = 8.9 + math.sin(a) * 0.9
        v0 = bm.verts.new((x, y, z - 0.55))
        v1 = bm.verts.new((x, y, z + 0.55))
        if prev:
            bm.faces.new((prev[0], v0, v1, prev[1]))
        prev = (v0, v1)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new('Band')
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new('Band', me)
    bpy.context.collection.objects.link(ob)
    ob.data.materials.append(make_mat('Fox_black', COLORS['black']))
    m = ob.modifiers.new('Solid', 'SOLIDIFY')
    m.thickness = 0.06
    return ob

def export_parts_json(path):
    import json
    data = []
    for part in PARTS:
        loops, creases, holes, panels = part_loops(part)
        xs = [p[0] for l in loops for p in l]
        ys = [p[1] for l in loops for p in l]
        data.append(dict(num=part['num'], name=part['name'], color=part['color'],
                         loops=[[[round(p[0], 3), round(p[1], 3)] for p in l] for l in loops],
                         creases=[[[round(a[0], 3), round(a[1], 3)], [round(b[0], 3), round(b[1], 3)]] for a, b in creases],
                         holes=[[[round(p[0], 3), round(p[1], 3)] for p in h] for h in holes],
                         bounds=[min(xs), min(ys), max(xs), max(ys)]))
    json.dump(data, open(path, 'w'), ensure_ascii=False, indent=1)

def render_steps(paths, objs):
    setup_render((620, 620), 40, (1.0, 1.0, 1.0))
    bpy.context.scene.render.film_transparent = True
    bpy.context.scene.render.image_settings.color_mode = 'RGBA'
    add_light('key', (-24, -34, 34), 80000, 26)
    add_light('fill', (30, -24, 10), 26000, 30)
    cam = add_camera((20, -62, 24), (0, 0, 11.5), 80)
    stages = [['1'], ['1', '2'],
              ['1', '2', '2.1', '2.2', '2.3', '2.4', '2.5', '2.8'],
              ['1', '2', '2.1', '2.2', '2.3', '2.4', '2.5', '2.8', '3.1', '3.2', '3.3', '3.4', '2.9', '2.10'],
              ['1', '2', '2.1', '2.2', '2.3', '2.4', '2.5', '2.8', '3.1', '3.2', '3.3', '3.4', '2.9', '2.10', '3.5', '3.8', '3.9', '3.6', '3.7'],
              ['1', '2', '2.1', '2.2', '2.3', '2.4', '2.5', '2.8', '3.1', '3.2', '3.3', '3.4', '2.9', '2.10', '3.5', '3.8', '3.9', '3.6', '3.7']]
    for i, stage in enumerate(stages):
        for num, ob in objs.items():
            ob.hide_render = num not in stage
            ob.hide_viewport = num not in stage
        band = bpy.data.objects.get('Band')
        if band:
            band.hide_render = (i != len(stages) - 1)
        render_to(paths[i])
    return objs



if __name__ == '__main__':
    main()
