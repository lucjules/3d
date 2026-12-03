"""Squelette humanoïde, pose de repos en T, noms de os compatibles Mixamo / Unity Humanoid.

Les 52 premiers os (Hips … LeftToeBase, doigts compris) suivent exactement la
nomenclature Mixamo (sans le préfixe ``mixamorig:``) : les animations Mixamo,
Unity Humanoid, Unreal (retarget IK), Godot (BoneMap) etc. se rétargetent dessus
sans configuration manuelle.

Os secondaires (physique / animation procédurale, ignorés par les animations
humanoïdes standard) :
    Cape_{L,C,R}_{1..4}   3 colonnes x 4 segments, racine sur Spine2
    Hair_{1..4}           queue-de-cheval, racine sur Head
"""
from __future__ import annotations

from mathutils import Vector

V = Vector

# --------------------------------------------------------------------- définition
# (nom, parent, head, tail, axe_roll)   — côté gauche = +X, devant = -Y
UP = V((0, 0, 1))
FWD = V((0, -1, 0))

_core = [
    ("Hips", None, (0, 0.010, 0.960), (0, 0.000, 1.040), FWD),
    ("Spine", "Hips", (0, 0.000, 1.040), (0, -0.004, 1.180), FWD),
    ("Spine1", "Spine", (0, -0.004, 1.180), (0, -0.008, 1.320), FWD),
    ("Spine2", "Spine1", (0, -0.008, 1.320), (0, -0.004, 1.460), FWD),
    ("Neck", "Spine2", (0, -0.004, 1.460), (0, 0.002, 1.545), FWD),
    ("Head", "Neck", (0, 0.002, 1.545), (0, 0.002, 1.800), FWD),
]

# côté gauche ; le droit est le miroir en X
_left_arm = [
    ("LeftShoulder", "Spine2", (0.020, -0.012, 1.455), (0.190, 0.000, 1.455), UP),
    ("LeftArm", "LeftShoulder", (0.190, 0.000, 1.455), (0.500, 0.000, 1.455), UP),
    ("LeftForeArm", "LeftArm", (0.500, 0.000, 1.455), (0.770, 0.000, 1.455), UP),
    ("LeftHand", "LeftForeArm", (0.770, 0.000, 1.455), (0.855, 0.000, 1.455), UP),
]

# doigts : (nom, [articulations x,y,z ... pointe])
_left_fingers = {
    "Thumb": [(0.790, -0.020, 1.447), (0.815, -0.050, 1.443), (0.832, -0.076, 1.440), (0.852, -0.110, 1.437)],
    "Index": [(0.858, -0.030, 1.452), (0.892, -0.030, 1.452), (0.916, -0.030, 1.452), (0.936, -0.030, 1.452)],
    "Middle": [(0.860, -0.010, 1.452), (0.896, -0.010, 1.452), (0.922, -0.010, 1.452), (0.944, -0.010, 1.452)],
    "Ring": [(0.858, 0.010, 1.452), (0.892, 0.010, 1.452), (0.916, 0.010, 1.452), (0.937, 0.010, 1.452)],
    "Pinky": [(0.852, 0.028, 1.452), (0.880, 0.028, 1.452), (0.897, 0.028, 1.452), (0.912, 0.028, 1.452)],
}

_left_leg = [
    ("LeftUpLeg", "Hips", (0.092, 0.000, 0.925), (0.092, -0.006, 0.505), FWD),
    ("LeftLeg", "LeftUpLeg", (0.092, -0.006, 0.505), (0.092, 0.002, 0.105), FWD),
    ("LeftFoot", "LeftLeg", (0.092, 0.002, 0.105), (0.092, -0.125, 0.040), UP),
    ("LeftToeBase", "LeftFoot", (0.092, -0.125, 0.040), (0.092, -0.215, 0.025), UP),
]

# cape : 5 repères verticaux, 3 colonnes
CAPE_Z = [1.43, 1.17, 0.92, 0.67, 0.42]
CAPE_Y = [0.120, 0.150, 0.200, 0.260, 0.320]
CAPE_X = [0.09, 0.11, 0.14, 0.17, 0.20]  # colonne gauche (+X) ; droite = miroir

HAIR = [(0, 0.078, 1.745), (0, 0.118, 1.690), (0, 0.140, 1.610), (0, 0.150, 1.555), (0, 0.150, 1.500)]


def mirror(p):
    return (-p[0], p[1], p[2])


def side_name(n: str) -> str:
    return n.replace("Left", "Right", 1)


def bone_table():
    """Retourne la liste ordonnée [(name, parent, head, tail, roll_axis)]."""
    out = [(n, p, V(h), V(t), r) for n, p, h, t, r in _core]
    for side in ("Left", "Right"):
        sgn = side == "Right"
        f = (lambda p: mirror(p)) if sgn else (lambda p: p)
        sn = (lambda n: side_name(n)) if sgn else (lambda n: n)
        for n, p, h, t, r in _left_arm + _left_leg:
            out.append((sn(n), sn(p) if p not in ("Spine2", "Hips") else p, V(f(h)), V(f(t)), r))
        for finger, pts in _left_fingers.items():
            parent = f"{side}Hand"
            for i in range(3):
                name = f"{side}Hand{finger}{i + 1}"
                out.append((name, parent, V(f(pts[i])), V(f(pts[i + 1])), UP))
                parent = name
    # cape
    for col, sgn in (("L", 1), ("C", 0), ("R", -1)):
        parent = "Spine2"
        for i in range(4):
            name = f"Cape_{col}_{i + 1}"
            h = V((sgn * CAPE_X[i], CAPE_Y[i], CAPE_Z[i]))
            t = V((sgn * CAPE_X[i + 1], CAPE_Y[i + 1], CAPE_Z[i + 1]))
            out.append((name, parent, h, t, FWD))
            parent = name
    # queue de cheval
    parent = "Head"
    for i in range(4):
        name = f"Hair_{i + 1}"
        out.append((name, parent, V(HAIR[i]), V(HAIR[i + 1]), FWD))
        parent = name
    return out


BONES = bone_table()
BONE_NAMES = [b[0] for b in BONES]
SEGMENTS = {n: (h, t) for n, _, h, t, _ in BONES}

# Correspondance Mixamo -> Unity HumanBodyBones (information, pour la doc)
UNITY_MAP = {
    "Hips": "Hips", "Spine": "Spine", "Spine1": "Chest", "Spine2": "UpperChest", "Neck": "Neck", "Head": "Head",
    "LeftShoulder": "LeftShoulder", "LeftArm": "LeftUpperArm", "LeftForeArm": "LeftLowerArm", "LeftHand": "LeftHand",
    "LeftUpLeg": "LeftUpperLeg", "LeftLeg": "LeftLowerLeg", "LeftFoot": "LeftFoot", "LeftToeBase": "LeftToes",
}


def create_armature(bpy, name="Hero_Armature"):
    """Crée l'armature dans la scène courante et la renvoie."""
    arm = bpy.data.armatures.new(name)
    ob = bpy.data.objects.new(name, arm)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.edit_bones
    for n, parent, head, tail, roll_axis in BONES:
        b = eb.new(n)
        b.head, b.tail = head, tail
        b.align_roll(roll_axis)
    for n, parent, head, tail, _ in BONES:
        if parent:
            b = eb[n]
            b.parent = eb[parent]
            b.use_connect = (b.parent.tail - b.head).length < 1e-5
    bpy.ops.object.mode_set(mode="OBJECT")
    arm.display_type = "OCTAHEDRAL"
    return ob
