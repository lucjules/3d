"""Construit le personnage « Revenant de l'Ombre » (style Zelda : Tears of the Kingdom).

Usage :  python -m character.build [dossier_sortie]
Produit :  hero.glb (+ hero.fbx, hero.blend) avec armature humanoïde et poids de peau.
"""
from __future__ import annotations

import math
import os
import random
import sys
import time

import bpy  # noqa: F401  (doit être importé avant bmesh / mathutils)
import bmesh
from mathutils import Matrix, Vector

from . import face as F
from . import skeleton as S
from .geo import Body, V, catmull, lerp, lock, mirror_x, smoothstep, sweep, uv_sphere, box
from .materials import MI, make_materials

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ============================================================== torse : anneaux
# (z, a=demi-largeur X, b=demi-profondeur Y, yc, p)
TORSO = [
    (0.880, 0.168, 0.118, 0.012, 2.5),
    (0.980, 0.170, 0.119, 0.012, 2.5),
    (1.060, 0.139, 0.099, 0.008, 2.6),
    (1.180, 0.147, 0.103, 0.004, 2.6),
    (1.300, 0.165, 0.111, -0.002, 2.7),
    (1.380, 0.175, 0.108, -0.004, 2.7),
    (1.440, 0.166, 0.098, 0.000, 2.6),
    (1.480, 0.118, 0.080, 0.004, 2.3),
    (1.505, 0.063, 0.062, 0.004, 2.1),
    (1.540, 0.056, 0.056, 0.004, 2.0),
    (1.572, 0.058, 0.058, 0.004, 2.0),
]


def torso_params(z: float):
    zs = [t[0] for t in TORSO]
    if z <= zs[0]:
        return TORSO[0][1:]
    if z >= zs[-1]:
        return TORSO[-1][1:]
    for i in range(len(zs) - 1):
        if zs[i] <= z <= zs[i + 1]:
            t = (z - zs[i]) / (zs[i + 1] - zs[i])
            return tuple(lerp(TORSO[i][k], TORSO[i + 1][k], t) for k in (1, 2, 3, 4))


def torso_y(x: float, z: float, front: bool = True, off: float = 0.0) -> float:
    a, b, yc, p = torso_params(z)
    r = min(abs(x) / a, 0.999)
    dy = (b + off) * (1 - r**p) ** (1 / p)
    return yc - dy if front else yc + dy


def torso_loop(z: float, n: int = 32, off: float = 0.0):
    a, b, yc, p = torso_params(z)
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        c, s = math.cos(t), math.sin(t)
        e = 2.0 / p
        pts.append(V(((a + off) * math.copysign(abs(c) ** e, c), yc + (b + off) * math.copysign(abs(s) ** e, s), z)))
    return pts


# ======================================================================= utilitaires
def part(B: Body):
    return B.new_part()


def ring_path(center: Vector, radius_x: float, radius_y: float, n: int = 20):
    return [V((center.x + radius_x * math.cos(2 * math.pi * i / n), center.y + radius_y * math.sin(2 * math.pi * i / n), center.z)) for i in range(n)]


def thicken(bm: bmesh.types.BMesh, thickness: float, mat_inner: int, mat_rim: int | None = None):
    """Donne de l'épaisseur à une nappe : coque intérieure (normales inversées) + tranche."""
    bm.verts.index_update()
    bm.verts.ensure_lookup_table()
    bm.normal_update()
    faces = list(bm.faces)
    inner = {v.index: bm.verts.new(v.co - v.normal * thickness) for v in list(bm.verts)}
    for f in faces:
        vs = [inner[v.index] for v in f.verts][::-1]
        try:
            nf = bm.faces.new(vs)
            nf.material_index = mat_inner
            nf.smooth = f.smooth
        except ValueError:
            pass
    rim = mat_rim if mat_rim is not None else mat_inner
    for e in list(bm.edges):
        if len(e.link_faces) == 1 and e.verts[0].index in inner and e.verts[1].index in inner:
            a, b = e.verts
            try:
                f = bm.faces.new((a, b, inner[b.index], inner[a.index]))
                if e.link_faces[0].verts[0] is not None:
                    pass
                f.material_index = rim
                f.smooth = False
            except ValueError:
                try:
                    f = bm.faces.new((b, a, inner[a.index], inner[b.index]))
                    f.material_index = rim
                except ValueError:
                    pass


def lerp3(a, b, t):
    return a + (b - a) * t


# ======================================================================= construction
def build_body(B: Body, side_log: list):
    L = lambda n, s: ("Left" if s > 0 else "Right") + n  # noqa: E731

    # ---------------- cou
    bm = part(B)
    sweep(bm, [V((0, 0.0, z)) for z in (1.455, 1.50, 1.545, 1.590)], [(0.048, 0.050), (0.045, 0.047), (0.043, 0.045), (0.040, 0.044)], sides=16, mat=MI["Skin"])
    B.commit(bm, {"Spine2": 0.6, "Neck": 1.0, "Head": 0.8}, p=3, subsurf=1, name="neck")

    # ---------------- tête
    bm = part(B)
    path = [V((0, yc, z)) for z, a, b, yc in F.HEAD_RINGS]
    radii = [(a, b, F.HEAD_P) for z, a, b, yc in F.HEAD_RINGS]
    sweep(bm, path, radii, sides=28, hint=V((1, 0, 0)), mat=MI["Face"])
    B.commit(bm, {"Head": 1.0, "Neck": 0.12}, p=3, subsurf=1, displace=F.face_displace, uv=F.face_uv, name="head")

    # ---------------- oreilles pointues (Hylien)
    for s in (1, -1):
        bm = part(B)
        pts = [V((s * 0.068, 0.012, 1.662)), V((s * 0.100, 0.022, 1.676)), V((s * 0.136, 0.034, 1.692)), V((s * 0.176, 0.048, 1.712))]
        path = catmull(pts, 4)
        radii = [(0.0235, 0.0080), (0.0185, 0.0055), (0.0105, 0.0032), (0.0014, 0.0011)]
        sweep(bm, path, radii, sides=10, hint=V((0, 0, 1)), mat=MI["Skin"], power=2.6)
        B.commit(bm, {"Head": 1.0}, p=3, subsurf=1, name=L("Ear", s))

    # ---------------- tunique (torse)
    bm = part(B)
    zs = [t[0] for t in TORSO]
    path = [V((0, t[3], t[0])) for t in TORSO]
    radii = [(t[1], t[2], t[4]) for t in TORSO]
    sweep(bm, path, radii, sides=32, hint=V((1, 0, 0)), mat=MI["Tunic"], caps=(True, True))
    B.commit(bm, {"Hips": 1.0, "Spine": 1.0, "Spine1": 1.0, "Spine2": 1.0, "Neck": 0.5, "LeftShoulder": 0.35, "RightShoulder": 0.35}, p=3, subsurf=1, name="tunic")

    # ---------------- jupe de tunique fendue (devant / derrière)
    bm = part(B)
    sk = [(0.905, 0.172, 0.122, 0.012, 2.5), (0.840, 0.196, 0.136, 0.012, 2.4), (0.760, 0.224, 0.152, 0.012, 2.3), (0.690, 0.248, 0.166, 0.012, 2.3)]
    n_around = 40
    rings = []
    for z, a, b, yc, p in sk:
        ring = []
        for i in range(n_around):
            t = 2 * math.pi * i / n_around
            c, s_ = math.cos(t), math.sin(t)
            e = 2.0 / p
            ring.append(bm.verts.new(V((a * math.copysign(abs(c) ** e, c), yc + b * math.copysign(abs(s_) ** e, s_), z))))
        rings.append(ring)
    for i in range(len(rings) - 1):
        for j in range(n_around):
            k = (j + 1) % n_around
            # angle du centre de la facette ; devant = -Y ( j = 3n/4 )
            ang = 2 * math.pi * (j + 0.5) / n_around
            front = abs(ang - 1.5 * math.pi) < math.radians(13)
            back = abs(ang - 0.5 * math.pi) < math.radians(13)
            if (front or back):
                continue
            f = bm.faces.new((rings[i][j], rings[i + 1][j], rings[i + 1][k], rings[i][k]))
            f.material_index = MI["Tunic"]
            f.smooth = True
    thicken(bm, 0.006, MI["Tunic"])
    B.commit(bm, {"Hips": 0.7, "Spine": 0.25, "LeftUpLeg": 1.0, "RightUpLeg": 1.0}, p=3.5, name="skirt")
    # galon doré en bas de la jupe
    bm = part(B)
    z_h, a_h, b_h, yc_h, p_h = sk[-1]
    for lo, hi in ((math.radians(-82), math.radians(82)), (math.radians(98), math.radians(262))):
        pts = []
        for i in range(0, 30):
            ang = lo + (hi - lo) * i / 29
            ang_w = ang + math.pi / 2  # 0 = derrière (+Y) -> convertit en angle standard
            c, s_ = math.cos(ang_w), math.sin(ang_w)
            e = 2.0 / p_h
            pts.append(V(((a_h + 0.004) * math.copysign(abs(c) ** e, c), yc_h + (b_h + 0.004) * math.copysign(abs(s_) ** e, s_), z_h + 0.002)))
        sweep(bm, pts, [(0.0075, 0.0028, 3.0)] * len(pts), sides=8, hint=V((0, 0, 1)), mat=MI["Gold"], transport=False)
    B.commit(bm, {"Hips": 0.7, "LeftUpLeg": 1.0, "RightUpLeg": 1.0}, p=3.5, name="skirt_trim")

    # ---------------- pantalon + bottes + gants
    for s in (1, -1):
        cx = s * 0.092
        sd = "Left" if s > 0 else "Right"
        bones_leg = {"Hips": 0.5, f"{sd}UpLeg": 1.0, f"{sd}Leg": 1.0, f"{sd}Foot": 0.5}
        # pantalon
        zs_ = [0.935, 0.80, 0.65, 0.52, 0.38, 0.24, 0.12]
        rr = [(0.088, 0.090), (0.080, 0.084), (0.067, 0.070), (0.058, 0.060), (0.053, 0.058), (0.046, 0.050), (0.041, 0.043)]
        bm = part(B)
        sweep(bm, [V((cx, 0.004 if 0.3 < z < 0.5 else 0.0, z)) for z in zs_], rr, sides=18, hint=V((1, 0, 0)), mat=MI["Pants"])
        B.commit(bm, bones_leg, p=3.2, subsurf=1, name=f"pants_{sd}")

        # botte : tige (se resserre vers la cheville et plonge dans le pied)
        bm = part(B)
        zs_ = [0.470, 0.440, 0.400, 0.300, 0.200, 0.130, 0.095]
        rr = [(0.066, 0.069), (0.060, 0.064), (0.058, 0.062), (0.053, 0.059), (0.048, 0.055), (0.046, 0.053), (0.046, 0.053)]
        sweep(bm, [V((cx, 0.004 if z < 0.45 else 0.0, z)) for z in zs_], rr, sides=18, hint=V((1, 0, 0)), mat=MI["Leather"])
        B.commit(bm, {f"{sd}UpLeg": 0.25, f"{sd}Leg": 1.0, f"{sd}Foot": 0.8}, p=3.2, subsurf=1, name=f"boot_shaft_{sd}")
        # botte : pied (talon et cou-de-pied hauts pour se raccorder à la tige)
        bm = part(B)
        path = [V((cx, y, z)) for (y, z) in [(0.076, 0.057), (0.048, 0.060), (0.000, 0.058), (-0.055, 0.050), (-0.110, 0.039), (-0.165, 0.031), (-0.220, 0.024)]]
        radii = [(0.036, 0.057, 3.0), (0.043, 0.060, 3.0), (0.047, 0.058, 2.8), (0.049, 0.050, 2.8), (0.050, 0.039, 2.8), (0.045, 0.031, 2.8), (0.030, 0.024, 2.6)]
        sweep(bm, path, radii, sides=16, hint=V((1, 0, 0)), mat=MI["Leather"])
        B.commit(bm, {f"{sd}Foot": 1.0, f"{sd}ToeBase": 1.0, f"{sd}Leg": 0.5}, p=3.5, subsurf=1, name=f"boot_foot_{sd}")
        # bout de pied renforcé (embout) et talon
        bm = part(B)
        path = [V((cx, y, z)) for (y, z) in [(-0.150, 0.030), (-0.185, 0.028), (-0.222, 0.024)]]
        sweep(bm, path, [(0.0478, 0.0345, 2.8), (0.0460, 0.0322, 2.8), (0.0310, 0.0255, 2.6)], sides=14, hint=V((1, 0, 0)), mat=MI["Bracer"])
        B.commit(bm, {f"{sd}ToeBase": 1.0, f"{sd}Foot": 0.4}, p=4, subsurf=1, name=f"toecap_{sd}")
        # semelle sombre
        bm = part(B)
        path = [V((cx, y, 0.0075)) for y in (0.078, 0.040, 0.0, -0.060, -0.120, -0.180, -0.224)]
        radii = [(0.0365, 0.0085, 3.2), (0.0425, 0.0085, 3.2), (0.048, 0.0085, 3.2), (0.0515, 0.0085, 3.2), (0.0525, 0.0085, 3.2), (0.0470, 0.0085, 3.2), (0.031, 0.0085, 3.0)]
        sweep(bm, path, radii, sides=14, hint=V((1, 0, 0)), mat=MI["Pants"])
        B.commit(bm, {f"{sd}Foot": 1.0, f"{sd}ToeBase": 1.0}, p=3.5, subsurf=1, name=f"sole_{sd}")
        # revers doré + sangles de botte
        for z, r_a, r_b, th in ((0.468, 0.0665, 0.0695, 0.0035), (0.392, 0.0585, 0.0625, 0.0030), (0.268, 0.0525, 0.0585, 0.0030)):
            bm = part(B)
            n = 24
            pts = [V((cx + r_a * math.cos(2 * math.pi * i / n), 0.004 * (z < 0.45) + r_b * math.sin(2 * math.pi * i / n), z)) for i in range(n)]
            mt = MI["Gold"] if z > 0.45 else MI["Leather"]
            wd = 0.0055 if z > 0.45 else 0.011
            sweep(bm, pts, [(wd, th, 3.0)] * n, sides=8, hint=V((0, 0, 1)), closed=True, mat=mt, transport=False)
            B.commit(bm, {f"{sd}Leg": 1.0, f"{sd}UpLeg": 0.15}, p=3.5, name=f"boot_band_{sd}")
        # boucles dorées devant les sangles
        for z in (0.392, 0.268):
            bm = part(B)
            r_b = 0.0625 if z > 0.3 else 0.0585
            box(bm, (cx, 0.004 - r_b - 0.0035, z), (0.020, 0.005, 0.016), mat=MI["Gold"])
            B.commit(bm, {f"{sd}Leg": 1.0}, p=4, name=f"boot_buckle_{sd}")

        # manche
        bm = part(B)
        xs = [0.120, 0.190, 0.300, 0.400, 0.500, 0.600, 0.700, 0.775]
        rr = [(0.056, 0.054), (0.057, 0.056), (0.051, 0.050), (0.047, 0.046), (0.0455, 0.0445), (0.043, 0.042), (0.038, 0.037), (0.034, 0.033)]
        sweep(bm, [V((s * x, 0.0, 1.455)) for x in xs], rr, sides=16, hint=V((0, 1, 0)), mat=MI["Tunic"])
        B.commit(bm, {"Spine2": 0.5, f"{sd}Shoulder": 0.9, f"{sd}Arm": 1.0, f"{sd}ForeArm": 1.0, f"{sd}Hand": 0.8}, p=3.2, subsurf=1, name=f"sleeve_{sd}")
        # épaule arrondie (deltoïde)
        bm = part(B)
        uv_sphere(bm, V((s * 0.178, 0.0, 1.452)), (0.058, 0.060, 0.058), seg=16, rings=10, mat=MI["Tunic"])
        B.commit(bm, {"Spine2": 0.5, f"{sd}Shoulder": 1.0, f"{sd}Arm": 1.0}, p=3, name=f"deltoid_{sd}")
        # protège-avant-bras
        bm = part(B)
        xs = [0.590, 0.640, 0.700, 0.768]
        rr = [(0.0475, 0.0465), (0.0455, 0.0445), (0.0420, 0.0410), (0.0385, 0.0375)]
        sweep(bm, [V((s * x, 0.0, 1.455)) for x in xs], rr, sides=18, hint=V((0, 1, 0)), mat=MI["Bracer"])
        B.commit(bm, {f"{sd}ForeArm": 1.0, f"{sd}Hand": 0.5}, p=4, subsurf=1, name=f"bracer_{sd}")
        for x, r_ in ((0.590, 0.0480), (0.766, 0.0395)):
            bm = part(B)
            n = 20
            pts = [V((s * x, r_ * math.cos(2 * math.pi * i / n), 1.455 + r_ * math.sin(2 * math.pi * i / n) * 0.985)) for i in range(n)]
            sweep(bm, pts, [(0.0042, 0.0026, 3.0)] * n, sides=8, hint=V((1, 0, 0)), closed=True, mat=MI["Gold"], transport=False)
            B.commit(bm, {f"{sd}ForeArm": 1.0, f"{sd}Hand": 0.4}, p=4, name=f"cuff_ring_{sd}")

        # gant : paume + doigts
        bm = part(B)
        xs = [0.765, 0.805, 0.840, 0.867]
        rr = [(0.0310, 0.0150, 2.6), (0.0335, 0.0165, 2.6), (0.0345, 0.0160, 2.6), (0.0325, 0.0145, 2.6)]
        sweep(bm, [V((s * x, 0.0, 1.452)) for x in xs], rr, sides=14, hint=V((0, 1, 0)), mat=MI["Leather"])
        B.commit(bm, {f"{sd}Hand": 1.0, f"{sd}ForeArm": 0.25}, p=3.5, subsurf=1, name=f"palm_{sd}")
        for fname, joints in S._left_fingers.items():
            pts = [V((s * j[0], j[1], j[2])) for j in joints]
            if fname == "Thumb":
                base_r, tip_r = 0.0120, 0.0078
            elif fname == "Pinky":
                base_r, tip_r = 0.0088, 0.0062
            else:
                base_r, tip_r = 0.0100, 0.0072
            # étend la base dans la paume
            d = (pts[0] - pts[1]).normalized() * 0.012
            pts2 = [pts[0] + d] + pts
            path = catmull(pts2, 2)
            n = len(path)
            radii = [(lerp(base_r, tip_r, i / (n - 1)),) * 2 for i in range(n)]
            radii = [(r[0], r[1]) for r in radii]
            bm = part(B)
            sweep(bm, path, radii, sides=8, hint=V((0, 0, 1)), mat=MI["Leather"])
            bn = {f"{sd}Hand": 0.35}
            for i in range(3):
                bn[f"{sd}Hand{fname}{i + 1}"] = 1.0
            B.commit(bm, bn, p=4.5, name=f"finger_{fname}_{sd}")

    # ---------------- épaulière asymétrique (épaule gauche : +X)
    for i, (x, R, w) in enumerate([(0.140, 0.071, 0.024), (0.186, 0.078, 0.030), (0.236, 0.074, 0.028), (0.282, 0.066, 0.022)]):
        bm = part(B)
        pts = []
        for k in range(13):
            al = math.radians(-78 + 156 * k / 12)
            pts.append(V((x, R * math.sin(al), 1.455 + R * math.cos(al) - 0.002)))
        sweep(bm, pts, [(w, 0.0048, 4.0)] * len(pts), sides=10, hint=V((1, 0, 0)), mat=MI["Steel"], transport=False, caps=(True, True))
        B.commit(bm, {"LeftArm": 1.0, "LeftShoulder": 0.6, "Spine2": 0.2}, p=5, subsurf=0, name=f"pauldron_plate{i}")
        # bord doré de la plaque
        bm = part(B)
        pts2 = []
        for k in range(13):
            al = math.radians(-78 + 156 * k / 12)
            pts2.append(V((x + w * 0.88, (R + 0.0015) * math.sin(al), 1.455 + (R + 0.0015) * math.cos(al) - 0.002)))
        sweep(bm, pts2, [(0.0032, 0.0034, 3.0)] * len(pts2), sides=6, hint=V((1, 0, 0)), mat=MI["Gold"], transport=False)
        B.commit(bm, {"LeftArm": 1.0, "LeftShoulder": 0.6, "Spine2": 0.2}, p=5, name=f"pauldron_edge{i}")
    # rivets dorés sur le dessus
    for x in (0.140, 0.188, 0.238):
        bm = part(B)
        uv_sphere(bm, V((x, 0.0, 1.455 + 0.0765 + (0.003 if x > 0.18 else -0.002))), (0.0065, 0.0065, 0.0045), seg=10, rings=6, mat=MI["Gold"])
        B.commit(bm, {"LeftArm": 1.0, "LeftShoulder": 0.6}, p=5, name="pauldron_rivet")

    # ---------------- ceinture, boucle, bourse, baudrier
    bm = part(B)
    pts = torso_loop(1.045, 40, off=0.006)
    sweep(bm, pts, [(0.0185, 0.0052, 4.0)] * len(pts), sides=10, hint=V((0, 0, 1)), closed=True, mat=MI["Leather"], transport=False)
    B.commit(bm, {"Hips": 1.0, "Spine": 0.9}, p=3, name="belt")
    bm = part(B)
    yb = torso_y(0, 1.045, True, 0.006) - 0.0125
    box(bm, (0, yb, 1.045), (0.048, 0.010, 0.040), mat=MI["Gold"], bevel=0.0035)
    box(bm, (0, yb - 0.0058, 1.045), (0.026, 0.004, 0.026), mat=MI["Teal"], bevel=0.002)
    B.commit(bm, {"Hips": 1.0, "Spine": 0.9}, p=4, name="buckle")
    # bourse à droite du porteur (-X)
    bm = part(B)
    px_, py_, pz_ = -0.172, 0.012, 0.985
    box(bm, (px_, py_, pz_), (0.062, 0.078, 0.082), mat=MI["Leather"], bevel=0.008, smooth=True)
    box(bm, (px_ - 0.001, py_, pz_ + 0.030), (0.068, 0.084, 0.024), mat=MI["Bracer"], bevel=0.005, smooth=True)
    box(bm, (px_ - 0.036, py_ - 0.014, pz_ + 0.018), (0.006, 0.016, 0.020), mat=MI["Gold"], bevel=0.0015)
    B.commit(bm, {"Hips": 1.0, "RightUpLeg": 0.35}, p=4, name="pouch")
    # baudrier : de l'épaule droite (-X) vers la hanche gauche (+X)
    bm = part(B)
    pts = []
    for i in range(14):
        t = i / 13
        x = lerp(-0.105, 0.150, t)
        z = lerp(1.485, 1.020, t)
        pts.append(V((x, torso_y(x, z, True, 0.0075), z)))
    # la sangle passe sur l'épaule : segment dessus
    top = [V((-0.095, torso_y(-0.095, 1.488, True, 0.0075) + 0.03, 1.512)), V((-0.098, 0.03, 1.512)), V((-0.098, 0.075, 1.495))]
    path = catmull(pts, 3)
    n = len(path)
    sweep(bm, path, [(0.0125, 0.0042, 4.0)] * n, sides=8, hint=V((0.7, 0.4, 0.0)), mat=MI["Leather"])
    B.commit(bm, {"Spine": 0.8, "Spine1": 1.0, "Spine2": 1.0, "Hips": 0.5}, p=3.5, name="baldric")
    # petites boucles dorées sur le baudrier
    for t in (0.25, 0.62):
        bm = part(B)
        x = lerp(-0.105, 0.150, t)
        z = lerp(1.485, 1.020, t)
        box(bm, (x, torso_y(x, z, True, 0.011), z), (0.026, 0.004, 0.018), mat=MI["Gold"], bevel=0.0012)
        B.commit(bm, {"Spine1": 1.0, "Spine2": 0.6}, p=4, name="baldric_buckle")

    # ---------------- galons dorés du torse
    bm = part(B)
    pts = [V((0, torso_y(0, z, True, 0.0045), z)) for z in [1.510 - i * 0.0357 for i in range(15)]]
    sweep(bm, pts, [(0.0065, 0.0020, 3.0)] * len(pts), sides=8, hint=V((1, 0, 0)), mat=MI["Gold"])
    B.commit(bm, {"Spine": 0.8, "Spine1": 1.0, "Spine2": 1.0, "Neck": 0.2}, p=3.5, name="front_trim")
    bm = part(B)
    pts = torso_loop(1.570, 28, off=0.0028)
    sweep(bm, pts, [(0.0050, 0.0030, 3.0)] * len(pts), sides=8, hint=V((0, 0, 1)), closed=True, mat=MI["Gold"], transport=False)
    B.commit(bm, {"Neck": 1.0, "Spine2": 0.6}, p=3, name="collar_trim")
    # gemme turquoise (centre de la poitrine)
    bm = part(B)
    uv_sphere(bm, V((0, torso_y(0, 1.395, True, 0.0035) - 0.0015, 1.395)), (0.0085, 0.0035, 0.0105), seg=10, rings=6, mat=MI["Teal"])
    B.commit(bm, {"Spine1": 1.0, "Spine2": 1.0}, p=4, name="chest_gem")
    bm = part(B)
    uv_sphere(bm, V((0, torso_y(0, 1.395, True, 0.0035) - 0.0015, 1.395)), (0.0135, 0.0030, 0.0155), seg=10, rings=6, mat=MI["Gold"])
    B.commit(bm, {"Spine1": 1.0, "Spine2": 1.0}, p=4, name="chest_gem_bezel")


# ------------------------------------------------------------------------ cheveux
HC = V((0, 0.003, 1.690))  # centre « sphérique » du crâne
HA, HB, HH = 0.080, 0.103, 0.112


def scalp(theta_deg: float, phi_deg: float, off: float = 0.0) -> Vector:
    th, ph = math.radians(theta_deg), math.radians(phi_deg)
    sp = math.sin(ph)
    return V((
        (HA + off) * sp * math.sin(th),
        HC.y - (HB + off) * sp * math.cos(th),
        HC.z + (HH + off) * math.cos(ph),
    ))


def build_hair(B: Body):
    rnd = random.Random(11)
    HEAD = {"Head": 1.0}
    X = V((1, 0, 0))
    Y = V((0, 1, 0))

    def hair_cap():
        bm = part(B)
        n_t, n_s = 44, 9

        def phimax(th):
            t = abs(((th + 180) % 360) - 180)  # 0 = devant ... 180 = derrière
            if t < 60:
                return lerp(62, 70, smoothstep(0, 60, t))
            if t < 110:
                return lerp(70, 90, smoothstep(60, 110, t))
            return lerp(90, 128, smoothstep(110, 180, t))

        rings = [[None] * n_t for _ in range(n_s)]
        for i in range(n_s):
            s = i / (n_s - 1)
            for j in range(n_t):
                th = -180 + 360 * j / n_t
                ph = phimax(th) * s
                off = 0.0095 + 0.004 * math.sin(math.pi * s)
                rings[i][j] = bm.verts.new(scalp(th, max(ph, 0.01), off))
        for i in range(n_s - 1):
            for j in range(n_t):
                k = (j + 1) % n_t
                f = bm.faces.new((rings[i][j], rings[i][k], rings[i + 1][k], rings[i + 1][j]))
                f.material_index = MI["Hair"]
                f.smooth = True
        c = bm.verts.new(scalp(0, 0.0, 0.014))
        for j in range(n_t):
            k = (j + 1) % n_t
            f = bm.faces.new((c, rings[0][k], rings[0][j]))
            f.material_index = MI["Hair"]
            f.smooth = True
        B.commit(bm, HEAD, p=3, name="hair_cap")

    hair_cap()

    def add_lock(pts, w0, w1, t0, t1, bones=HEAD, p=3, hint=X, **kw):
        bm = part(B)
        lock(bm, pts, w0, w1, t0, t1, sides=8, mat=MI["Hair"], hint=hint, **kw)
        B.commit(bm, bones, p=p, name="lock")

    # --- frange : grosses mèches du sommet qui retombent au-dessus des sourcils (z > 1.71)
    bangs = []
    for i in range(12):
        u = i / 11
        th0 = lerp(-66, 68, u)
        sweep_ = -22 * math.sin(math.pi * (0.15 + 0.7 * u) ) if 0.1 < u < 0.9 else -4
        th1 = th0 + sweep_ + rnd.uniform(-4, 4)
        ph1 = lerp(72, 77, math.sin(math.pi * u)) + rnd.uniform(-2.5, 2.5)
        edge = abs(u - 0.5) * 2
        bangs.append((th0, th1, lerp(10, 26, edge), min(ph1, 78 - 8 * edge), lerp(0.036, 0.024, edge), lerp(0.028, 0.022, edge)))
    for th0, th1, ph0, ph1, off1, w in bangs:
        pts = [
            scalp(th0, ph0, 0.016),
            scalp(lerp(th0, th1, 0.30), lerp(ph0, ph1, 0.42), 0.024 + (off1 - 0.024) * 0.3),
            scalp(lerp(th0, th1, 0.68), lerp(ph0, ph1, 0.80), off1),
            scalp(th1, ph1 + 4, off1 * 0.85),
        ]
        pts[-1].y -= 0.010
        pts[-1].z -= 0.002
        add_lock(pts, w, 0.004, 0.0105, 0.0035, bulge=0.15, samples=3)

    # --- mèches latérales, devant les oreilles
    for s in (1, -1):
        for k, (th, ph0, w) in enumerate([(72, 52, 0.018), (82, 62, 0.015)]):
            thh = s * th
            p1 = scalp(thh, ph0, 0.020)
            p2 = V((s * (0.092 + 0.003 * k), -0.012 + 0.010 * k, 1.672 - 0.004 * k))
            p3 = V((s * (0.090 + 0.003 * k), -0.036 + 0.010 * k, 1.628 - 0.008 * k))
            p4 = V((s * (0.086 + 0.006 * k), -0.050 + 0.010 * k, 1.588 - 0.018 * k))
            add_lock([p1, p2, p3, p4], w, 0.0035, 0.0105, 0.0035, bulge=0.1, hint=Y)

    # --- mèches du dessus, vers l'arrière (volume)
    for th0, th1 in [(-40, -80), (-15, -150), (15, 170), (40, 70), (0, 180), (-70, -110)]:
        pts = [scalp(th0, 8, 0.018), scalp(lerp(th0, th1, 0.4), 38, 0.030), scalp(lerp(th0, th1, 0.8), 66, 0.030), scalp(th1, 84, 0.022)]
        add_lock(pts, 0.024, 0.004, 0.011, 0.004, bulge=0.1, samples=3)

    # --- queue de cheval : 4 grosses mèches (os Hair_1..4)
    tie = V((0, 0.100, 1.742))
    tail_bones = {"Head": 0.4, "Hair_1": 1.0, "Hair_2": 1.0, "Hair_3": 1.0, "Hair_4": 1.0}
    for i in range(5):
        spread = lerp(-1, 1, i / 4)
        sx = spread * 0.022
        flick = (1 if spread >= 0 else -1) * (0.010 + 0.004 * abs(spread))
        pts = [
            tie + V((sx * 0.1, 0.002, -0.004)),
            V((sx * 0.4, 0.128, 1.698)),
            V((sx * 0.85, 0.150, 1.628)),
            V((sx * 1.15, 0.160, 1.560)),
            V((sx * 1.35 + flick, 0.164, 1.500 + 0.010 * (abs(spread) < 0.6))),
            V((sx * 1.6 + flick * 2.4, 0.168, 1.452 + 0.026 * abs(spread))),
        ]
        add_lock(pts, 0.034 - abs(spread) * 0.006, 0.0025, 0.0175, 0.0035, bones=tail_bones, p=2.5, bulge=0.20, samples=3)
    # attache dorée de la queue
    bm = part(B)
    ax = (V((0, 0.128, 1.698)) - tie).normalized()
    n = 18
    u_ = V((1, 0, 0))
    v_ = ax.cross(u_).normalized()
    cen = tie + ax * 0.034
    ring = [cen + u_ * (0.0215 * math.cos(2 * math.pi * i / n)) + v_ * (0.0215 * math.sin(2 * math.pi * i / n)) for i in range(n)]
    sweep(bm, ring, [(0.0050, 0.0042, 3.0)] * n, sides=8, hint=ax, closed=True, mat=MI["Gold"], transport=False)
    B.commit(bm, {"Head": 0.4, "Hair_1": 1.0}, p=3, name="hair_tie")


# ------------------------------------------------------------------------------ cape
CAPE_KEYS = [
    # z,    rx,    ry,    yc,    Φ(°)
    (1.505, 0.080, 0.074, 0.004, 168),
    (1.470, 0.150, 0.098, 0.006, 138),
    (1.430, 0.205, 0.120, 0.010, 100),
    (1.380, 0.222, 0.128, 0.013, 78),
    (1.300, 0.230, 0.136, 0.016, 66),
    (1.100, 0.250, 0.152, 0.030, 63),
    (0.850, 0.285, 0.172, 0.046, 59),
    (0.600, 0.325, 0.192, 0.062, 57),
    (0.400, 0.365, 0.205, 0.076, 55),
]


def cape_params(z):
    zs = [k[0] for k in CAPE_KEYS]
    for i in range(len(zs) - 1):
        if zs[i + 1] <= z <= zs[i]:
            t = (zs[i] - z) / (zs[i] - zs[i + 1])
            # interpolation douce
            t = t * t * (3 - 2 * t) * 0.5 + t * 0.5
            return tuple(lerp(CAPE_KEYS[i][k], CAPE_KEYS[i + 1][k], t) for k in range(1, 5))
    return CAPE_KEYS[-1][1:] if z < zs[-1] else CAPE_KEYS[0][1:]


def build_cape(B: Body):
    nu, nv = 48, 28
    bm = part(B)
    grid = []
    z_top, z_hem = 1.505, 0.400
    for j in range(nv):
        s = j / (nv - 1)
        row = []
        for i in range(nu):
            w = lerp(-1, 1, i / (nu - 1))
            # hauteur : léger ondulé en bas
            z = lerp(z_top, z_hem, s)
            z += 0.050 * (s**3.5) * (math.sin(math.pi * w * 2.3 + 0.8) + 0.55 * math.sin(math.pi * w * 5.1))
            rx, ry, yc, Phi = cape_params(z)
            # angle de la colonne
            Phi_r = math.radians(Phi_at(z))
            phi = w * Phi_r
            amp = 0.21 * smoothstep(1.42, 0.50, z)
            fold = amp * (math.sin(w * math.pi * 3.3 + 0.4) * 0.8 + 0.45 * math.sin(w * math.pi * 7.4 + 1.3))
            rs = 1.0 + fold
            # le bord libre se soulève légèrement vers l'extérieur
            x = rx * rs * math.sin(phi)
            y = yc + ry * rs * math.cos(phi)
            row.append(bm.verts.new(V((x, y, z))))
        grid.append(row)
    for j in range(nv - 1):
        for i in range(nu - 1):
            f = bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
            f.material_index = MI["Cape"]
            f.smooth = True
    thicken(bm, 0.0065, MI["CapeLining"], MI["Gold"])

    cands = {}
    for col in "LCR":
        for i in range(1, 5):
            cands[f"Cape_{col}_{i}"] = 1.0
    cands.update({"Spine2": 1.2, "Neck": 0.5, "LeftShoulder": 0.7, "RightShoulder": 0.7})
    B.commit(bm, cands, p=3.0, name="cape")

    return


def Phi_at(z):
    zs = [k[0] for k in CAPE_KEYS]
    for i in range(len(zs) - 1):
        if zs[i + 1] <= z <= zs[i]:
            t = (zs[i] - z) / (zs[i] - zs[i + 1])
            t = t * t * (3 - 2 * t) * 0.5 + t * 0.5
            return lerp(CAPE_KEYS[i][4], CAPE_KEYS[i + 1][4], t)
    return CAPE_KEYS[-1][4] if z < zs[-1] else CAPE_KEYS[0][4]


# ------------------------------------------------------------------------- tablier
SKIRT_FRONT = [(0.905, -0.110), (0.840, -0.124), (0.760, -0.140), (0.690, -0.154)]


def surf_front(z: float) -> float:
    """Ordonnée de la surface avant (torse puis jupe) à la hauteur z."""
    if z >= 0.96:
        return torso_y(0, z, True, 0.0)
    if z >= 0.905:
        t = (z - 0.905) / (0.96 - 0.905)
        return lerp(SKIRT_FRONT[0][1], torso_y(0, 0.96, True, 0.0), t)
    for (z0, y0), (z1, y1) in zip(SKIRT_FRONT, SKIRT_FRONT[1:]):
        if z1 <= z <= z0:
            return lerp(y0, y1, (z0 - z) / (z0 - z1))
    return SKIRT_FRONT[-1][1] - (0.690 - z) * 0.05


def build_tabard(B: Body):
    nu, nv = 11, 18
    z_top, z_bot = 1.032, 0.560
    bm = part(B)
    grid = []
    edge_l, edge_r, edge_b = [], [], []
    for j in range(nv):
        s = j / (nv - 1)
        z = lerp(z_top, z_bot, s)
        base = lerp(0.074, 0.092, smoothstep(0, 0.6, s))
        half = base * (1.0 - 0.96 * smoothstep(0.80, 1.0, s) ** 1.3)
        y0 = surf_front(z) - 0.011
        row = []
        for i in range(nu):
            w = lerp(-1, 1, i / (nu - 1))
            x = w * half
            y = y0 - 0.0035 * math.sin(s * 5.0 + w * 2.0) * smoothstep(0.1, 0.9, s) + 0.020 * w * w * smoothstep(0.0, 0.5, s)
            row.append(bm.verts.new(V((x, y, z))))
        grid.append(row)
    for j in range(nv - 1):
        for i in range(nu - 1):
            f = bm.faces.new((grid[j][i + 1], grid[j][i], grid[j + 1][i], grid[j + 1][i + 1]))
            f.material_index = MI["Tunic"]
            f.smooth = True
    left = [row[0].co.copy() for row in grid]
    right = [row[-1].co.copy() for row in grid]
    thicken(bm, 0.0055, MI["Tunic"], MI["Gold"])
    cands = {"Hips": 0.8, "Spine": 0.3, "LeftUpLeg": 1.0, "RightUpLeg": 1.0}
    B.commit(bm, cands, p=3.5, name="tabard")
    # galon doré tout autour (gauche, pointe, droite)
    outline = [p + V((0, -0.0045, 0)) for p in left] + [p + V((0, -0.0045, 0)) for p in right[::-1]]
    bm = part(B)
    sweep(bm, outline, [(0.0042, 0.0032, 3.0)] * len(outline), sides=8, hint=V((0, 1, 0)), mat=MI["Gold"], caps=(True, True))
    B.commit(bm, cands, p=3.5, name="tabard_trim")
    # emblème : anneau doré + losange turquoise lumineux
    zc = 0.835
    yc_ = surf_front(zc) - 0.011 - 0.0075
    bm = part(B)
    n = 28
    ring = [V((0.030 * math.cos(2 * math.pi * i / n), yc_ - 0.0006, zc + 0.030 * math.sin(2 * math.pi * i / n))) for i in range(n)]
    sweep(bm, ring, [(0.0030, 0.0030, 2.0)] * n, sides=8, hint=V((0, 1, 0)), closed=True, mat=MI["Gold"], transport=False)
    B.commit(bm, cands, p=3.5, name="emblem_ring")
    bm = part(B)
    dm = [V((0, yc_ - 0.0012, zc + 0.022)), V((0.0135, yc_ - 0.0012, zc)), V((0, yc_ - 0.0012, zc - 0.022)), V((-0.0135, yc_ - 0.0012, zc))]
    sweep(bm, dm, [(0.0030, 0.0030, 2.0)] * 4, sides=6, hint=V((0, 1, 0)), closed=True, mat=MI["Teal"], transport=False)
    for dz in (0.0, ):
        uv_sphere(bm, V((0, yc_ - 0.0010, zc)), (0.0050, 0.0026, 0.0050), seg=10, rings=6, mat=MI["Teal"])
    B.commit(bm, cands, p=3.5, name="emblem_diamond")


# --------------------------------------------------------------------------- fermoir
def build_clasp(B: Body):
    for s in (1, -1):
        bm = part(B)
        uv_sphere(bm, V((s * 0.029, -0.079, 1.497)), (0.0135, 0.0045, 0.0135), seg=14, rings=8, mat=MI["Gold"])
        B.commit(bm, {"Neck": 1.0, "Spine2": 0.8}, p=3, name="clasp_disc")
        bm = part(B)
        uv_sphere(bm, V((s * 0.029, -0.0835, 1.497)), (0.0062, 0.0030, 0.0062), seg=10, rings=6, mat=MI["Teal"])
        B.commit(bm, {"Neck": 1.0, "Spine2": 0.8}, p=3, name="clasp_gem")
    bm = part(B)
    path = catmull([V((-0.029, -0.080, 1.493)), V((-0.012, -0.086, 1.478)), V((0.0, -0.088, 1.474)), V((0.012, -0.086, 1.478)), V((0.029, -0.080, 1.493))], 3)
    sweep(bm, path, [(0.0024, 0.0024)] * len(path), sides=6, hint=V((0, 0, 1)), mat=MI["Gold"])
    B.commit(bm, {"Neck": 1.0, "Spine2": 0.8}, p=3, name="clasp_chain")
    bm = part(B)
    uv_sphere(bm, V((0, -0.0905, 1.462)), (0.0075, 0.0040, 0.0105), seg=10, rings=6, mat=MI["Teal"])
    B.commit(bm, {"Spine2": 1.0, "Neck": 0.6}, p=3, name="clasp_drop")


# ------------------------------------------------------------------------- assemblage
def clean_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0


def finalize_object(ob: bpy.types.Object, arm: bpy.types.Object, smooth_iters: int = 2):
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    ob.parent = arm


def build(out_dir: str, quick: bool = False):
    t0 = time.time()
    os.makedirs(out_dir, exist_ok=True)
    tex_path = os.path.join(out_dir, "textures", "face.png")
    os.makedirs(os.path.dirname(tex_path), exist_ok=True)
    if not (quick and os.path.exists(tex_path)):
        F.paint_face(tex_path, 2048)
    print(f"[{time.time() - t0:5.1f}s] texture du visage prête")

    clean_scene()
    arm = S.create_armature(bpy, "Hero_Armature")
    mats = make_materials(tex_path)

    # corps
    B = Body(S.SEGMENTS, S.BONE_NAMES, [m.name for m in mats])
    build_body(B, [])
    build_hair(B)
    build_clasp(B)
    build_tabard(B)
    print(f"[{time.time() - t0:5.1f}s] corps : {len(B.bm.verts)} sommets, {len(B.bm.faces)} faces")
    B.smooth_weights(2, 0.5)
    body = B.to_object("Hero_Body", mats)
    finalize_object(body, arm)

    # cape
    C = Body(S.SEGMENTS, S.BONE_NAMES, [m.name for m in mats])
    build_cape(C)
    C.smooth_weights(2, 0.5)
    cape = C.to_object("Hero_Cape", mats)
    finalize_object(cape, arm)
    print(f"[{time.time() - t0:5.1f}s] cape : {len(C.bm.verts)} sommets, {len(C.bm.faces)} faces")

    for ob in (body, cape):
        ob.data.validate()
    return arm, body, cape


if __name__ == "__main__":
    from .export import export_all

    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "output")
    arm, body, cape = build(out)
    for k, v in export_all(out, arm, body, cape).items():
        print(f"{k:6s} {v}  ({os.path.getsize(v) / 1e6:.2f} Mo)")
