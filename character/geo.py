"""Briques géométriques procédurales (Blender / bmesh).

Tout est construit à partir de deux primitives :
  * ``sweep``  : balaye une section (ellipse / super-ellipse) le long d'un chemin,
                 avec un rayon variable -> membres, cheveux, sangles, ceintures…
  * ``Body``   : accumule des « parties » dans un seul maillage, avec matériaux et
                 poids de peau (skin weights) calculés par proximité aux os.

Repère Blender : Z vers le haut, le personnage regarde vers -Y, sa gauche est +X.
(À l'export glTF, Blender convertit en Y-up / +Z devant : convention standard.)
"""
from __future__ import annotations

import math
from typing import Callable, Iterable, Sequence

import bpy  # noqa: F401  (doit être importé avant bmesh / mathutils)
import bmesh
from mathutils import Vector

V = Vector
PRUNE = 0.035  # les influences plus faibles sont ignorées (peau plus propre)


# --------------------------------------------------------------------------- maths
def smoothstep(a: float, b: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - a) / (b - a) if b != a else 0.0))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def mirror_x(v: Vector) -> Vector:
    return Vector((-v.x, v.y, v.z))


def dist_to_segment(p: Vector, a: Vector, b: Vector) -> float:
    ab = b - a
    l2 = ab.length_squared
    if l2 < 1e-12:
        return (p - a).length
    t = max(0.0, min(1.0, (p - a).dot(ab) / l2))
    return (p - (a + ab * t)).length


def catmull(points: Sequence[Vector], samples_per_seg: int = 4) -> list[Vector]:
    """Interpolation Catmull-Rom (passe par tous les points)."""
    pts = [Vector(p) for p in points]
    if len(pts) < 3:
        return pts
    ext = [pts[0] * 2 - pts[1]] + pts + [pts[-1] * 2 - pts[-2]]
    out: list[Vector] = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for s in range(samples_per_seg):
            t = s / samples_per_seg
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(pts[-1])
    return out


def resample_radii(radii: Sequence, n: int) -> list:
    """Rééchantillonne une liste de rayons (scalaires ou tuples) sur n points."""
    if len(radii) == n:
        return list(radii)
    out = []
    for i in range(n):
        f = i / (n - 1) * (len(radii) - 1)
        i0 = min(int(f), len(radii) - 2)
        t = f - i0
        a, b = radii[i0], radii[i0 + 1]
        if isinstance(a, (tuple, list)):
            out.append(tuple(lerp(x, y, t) for x, y in zip(a, b)))
        else:
            out.append(lerp(a, b, t))
    return out


# ----------------------------------------------------------------------- sweep
def _super_pts(n: int, p: float) -> list[tuple[float, float]]:
    e = 2.0 / p
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        c, s = math.cos(t), math.sin(t)
        pts.append((math.copysign(abs(c) ** e, c), math.copysign(abs(s) ** e, s)))
    return pts


def _ortho(v: Vector, t: Vector, fallback: Vector) -> Vector:
    r = v - t * v.dot(t)
    if r.length < 1e-5:
        r = fallback - t * fallback.dot(t)
    return r.normalized()


def sweep(
    bm: bmesh.types.BMesh,
    path: Sequence[Vector],
    radii: Sequence,
    sides: int = 8,
    hint: Vector = V((1, 0, 0)),
    power: float = 2.0,
    closed: bool = False,
    caps: tuple[bool, bool] = (True, True),
    transport: bool = True,
    mat: int = 0,
    smooth: bool = True,
    offset: Callable[[int, float, float], tuple[float, float]] | None = None,
):
    """Balaye une section le long de ``path``.

    radii[i] = r | (a, b) | (a, b, power)   a le long de l'axe ``hint`` (projeté),
    b le long du 2ᵉ axe (tangent × axe 1).
    Retourne (verts, anneaux).
    """
    path = [Vector(p) for p in path]
    n = len(path)
    radii = resample_radii(radii, n) if len(radii) != n else list(radii)
    # tangentes
    tans = []
    for i in range(n):
        if closed:
            d = path[(i + 1) % n] - path[(i - 1) % n]
        else:
            d = path[min(i + 1, n - 1)] - path[max(i - 1, 0)]
        tans.append(d.normalized())
    hint = Vector(hint)
    fallback = Vector((0, 0, 1)) if abs(hint.z) < 0.9 else Vector((1, 0, 0))
    rings: list[list] = []
    e1 = None
    for i in range(n):
        t = tans[i]
        if transport and e1 is not None:
            e1 = _ortho(e1, t, fallback)
        else:
            e1 = _ortho(hint, t, fallback)
        e2 = t.cross(e1).normalized()
        r = radii[i]
        if isinstance(r, (int, float)):
            a = b = float(r)
            pw = power
        elif len(r) == 2:
            a, b = r
            pw = power
        else:
            a, b, pw = r
        ring = []
        for (cu, cv) in _super_pts(sides, pw):
            ring.append(bm.verts.new(path[i] + e1 * (a * cu) + e2 * (b * cv)))
        rings.append(ring)

    faces = []
    rng = range(n) if closed else range(n - 1)
    for i in rng:
        r0, r1 = rings[i], rings[(i + 1) % n]
        for j in range(sides):
            k = (j + 1) % sides
            try:
                f = bm.faces.new((r0[j], r0[k], r1[k], r1[j]))
                f.material_index = mat
                f.smooth = smooth
                faces.append(f)
            except ValueError:
                pass
    if not closed:
        for idx, (enable, ring, flip) in enumerate(((caps[0], rings[0], True), (caps[1], rings[-1], False))):
            if not enable:
                continue
            c = sum((v.co for v in ring), Vector()) / len(ring)
            cv = bm.verts.new(c)
            for j in range(sides):
                k = (j + 1) % sides
                tri = (cv, ring[k], ring[j]) if flip else (cv, ring[j], ring[k])
                try:
                    f = bm.faces.new(tri)
                    f.material_index = mat
                    f.smooth = smooth
                except ValueError:
                    pass
    allv = [v for ring in rings for v in ring]
    return allv, rings


def lock(bm, pts, w0, w1, t0, t1, sides=6, mat=0, hint=V((0, 1, 0)), samples=3, bulge=0.0):
    """Mèche de cheveux : chemin lissé, largeur w0->w1, épaisseur t0->t1."""
    path = catmull(pts, samples)
    n = len(path)
    radii = []
    for i in range(n):
        s = i / (n - 1)
        # léger renflement au milieu, pointe effilée à la fin
        bl = 1.0 + bulge * math.sin(math.pi * s)
        radii.append((lerp(w0, w1, s ** 1.2) * bl, lerp(t0, t1, s)))
    return sweep(bm, path, radii, sides=sides, hint=hint, mat=mat, caps=(True, True))


def uv_sphere(bm, center, radii, seg=16, rings=10, mat=0, smooth=True):
    verts = []
    c = Vector(center)
    top = bm.verts.new(c + Vector((0, 0, radii[2])))
    ringv = []
    for i in range(1, rings):
        th = math.pi * i / rings
        row = []
        for j in range(seg):
            ph = 2 * math.pi * j / seg
            row.append(bm.verts.new(c + Vector((radii[0] * math.sin(th) * math.cos(ph), radii[1] * math.sin(th) * math.sin(ph), radii[2] * math.cos(th)))))
        ringv.append(row)
    bot = bm.verts.new(c - Vector((0, 0, radii[2])))
    verts = [top, bot] + [v for r in ringv for v in r]

    def mk(*vs):
        try:
            f = bm.faces.new(vs)
            f.material_index = mat
            f.smooth = smooth
        except ValueError:
            pass

    for j in range(seg):
        k = (j + 1) % seg
        mk(top, ringv[0][k], ringv[0][j])
        mk(bot, ringv[-1][j], ringv[-1][k])
    for i in range(len(ringv) - 1):
        for j in range(seg):
            k = (j + 1) % seg
            mk(ringv[i][j], ringv[i][k], ringv[i + 1][k], ringv[i + 1][j])
    return verts


def box(bm, center, size, mat=0, bevel=0.0, smooth=False):
    c = Vector(center)
    sx, sy, sz = (s / 2 for s in size)
    vs = [bm.verts.new(c + Vector((x * sx, y * sy, z * sz))) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    idx = lambda x, y, z: (x > 0) * 4 + (y > 0) * 2 + (z > 0)
    quads = [
        ((-1, -1, -1), (-1, 1, -1), (-1, 1, 1), (-1, -1, 1)),
        ((1, -1, -1), (1, -1, 1), (1, 1, 1), (1, 1, -1)),
        ((-1, -1, -1), (-1, -1, 1), (1, -1, 1), (1, -1, -1)),
        ((-1, 1, -1), (1, 1, -1), (1, 1, 1), (-1, 1, 1)),
        ((-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1)),
        ((-1, -1, 1), (-1, 1, 1), (1, 1, 1), (1, -1, 1)),
    ]
    for q in quads:
        f = bm.faces.new([vs[idx(*p)] for p in q])
        f.material_index = mat
        f.smooth = smooth
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=[e for e in bm.edges if all(v in vs for v in e.verts)], offset=bevel, segments=2, affect="EDGES")
    return vs


# ------------------------------------------------------------------ partie / corps
def _subsurf(bm: bmesh.types.BMesh, levels: int) -> bmesh.types.BMesh:
    """Applique un Subsurf (via modificateur) et renvoie un nouveau bmesh."""
    me = bpy.data.meshes.new("_tmp")
    bm.to_mesh(me)
    ob = bpy.data.objects.new("_tmp", me)
    bpy.context.scene.collection.objects.link(ob)
    md = ob.modifiers.new("s", "SUBSURF")
    md.levels = levels
    md.render_levels = levels
    md.subdivision_type = "CATMULL_CLARK"
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me2 = bpy.data.meshes.new_from_object(ev)
    out = bmesh.new()
    out.from_mesh(me2)
    bpy.data.objects.remove(ob)
    bpy.data.meshes.remove(me)
    bpy.data.meshes.remove(me2)
    return out


class Body:
    """Accumule des parties dans un seul bmesh + poids de peau par proximité."""

    def __init__(self, bone_segments: dict[str, tuple[Vector, Vector]], group_names: list[str], mat_names: list[str]):
        self.bm = bmesh.new()
        self.segs = bone_segments
        self.groups = {n: i for i, n in enumerate(group_names)}
        self.mat_names = mat_names
        self.deform = self.bm.verts.layers.deform.verify()
        self.uv = self.bm.loops.layers.uv.verify()
        self.stats: dict[str, int] = {}

    # -- poids
    def weights_at(self, co: Vector, cands: dict[str, float], p: float) -> dict[str, float]:
        ws = {}
        for name, scale in cands.items():
            a, b = self.segs[name]
            d = dist_to_segment(co, a, b)
            ws[name] = scale / (d * d + 1e-4) ** (p / 2)
        tot = sum(ws.values())
        top = [(n, w) for n, w in sorted(ws.items(), key=lambda kv: -kv[1])[:4] if w / tot > PRUNE]
        s = sum(w for _, w in top)
        return {n: w / s for n, w in top}

    def new_part(self) -> bmesh.types.BMesh:
        return bmesh.new()

    def commit(
        self,
        part: bmesh.types.BMesh,
        bones: Iterable[str] | dict[str, float],
        p: float = 3.0,
        subsurf: int = 0,
        displace: Callable[[Vector], Vector] | None = None,
        uv: Callable[[Vector], tuple[float, float]] | None = None,
        name: str = "",
        weight_fn: Callable[[Vector], dict[str, float]] | None = None,
        post: Callable[[bmesh.types.BMesh], None] | None = None,
    ):
        if subsurf:
            part = _subsurf(part, subsurf)
        if displace is not None:
            for v in part.verts:
                v.co = displace(v.co.copy())
        if post:
            post(part)
        part.verts.index_update()
        part.verts.ensure_lookup_table()
        cands = {b: 1.0 for b in bones} if not isinstance(bones, dict) else dict(bones)
        vmap = {}
        for v in part.verts:
            nv = self.bm.verts.new(v.co)
            vmap[v.index] = nv
            ws = weight_fn(v.co) if weight_fn else self.weights_at(v.co, cands, p)
            for n, w in ws.items():
                nv[self.deform][self.groups[n]] = w
        part.faces.ensure_lookup_table()
        nf = 0
        for f in part.faces:
            try:
                f2 = self.bm.faces.new([vmap[v.index] for v in f.verts])
            except ValueError:
                continue
            f2.material_index = f.material_index
            f2.smooth = f.smooth
            if uv is not None:
                for lp in f2.loops:
                    lp[self.uv].uv = uv(lp.vert.co)
            nf += 1
        self.stats[name or f"part{len(self.stats)}"] = nf
        part.free()

    def smooth_weights(self, iterations: int = 2, strength: float = 0.5):
        """Lissage laplacien des poids (adoucit les transitions)."""
        bm = self.bm
        bm.verts.index_update()
        bm.verts.ensure_lookup_table()
        for _ in range(iterations):
            new = {}
            for v in bm.verts:
                nb = [e.other_vert(v) for e in v.link_edges]
                if not nb:
                    continue
                acc: dict[int, float] = {}
                for u in nb:
                    for g, w in u[self.deform].items():
                        acc[g] = acc.get(g, 0.0) + w / len(nb)
                own = dict(v[self.deform].items())
                mix = {}
                for g in set(acc) | set(own):
                    mix[g] = own.get(g, 0.0) * (1 - strength) + acc.get(g, 0.0) * strength
                top = [(g, w) for g, w in sorted(mix.items(), key=lambda kv: -kv[1])[:4] if w > PRUNE]
                s = sum(w for _, w in top) or 1.0
                new[v.index] = {g: w / s for g, w in top}
            for v in bm.verts:
                if v.index in new:
                    d = v[self.deform]
                    d.clear()
                    for g, w in new[v.index].items():
                        d[g] = w

    def to_object(self, name: str, mats: list[bpy.types.Material], collection=None) -> bpy.types.Object:
        me = bpy.data.meshes.new(name)
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        self.bm.to_mesh(me)
        for m in mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(name, me)
        (collection or bpy.context.scene.collection).objects.link(ob)
        for n, i in sorted(self.groups.items(), key=lambda kv: kv[1]):
            ob.vertex_groups.new(name=n)
        return ob
