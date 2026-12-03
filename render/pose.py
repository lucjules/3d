"""Poses de test appliquées sur l'armature importée depuis le .glb.

Rotations exprimées en axes MONDE (Blender : Z haut, le personnage regarde -Y, sa gauche = +X),
autour de la tête de l'os : indépendant de l'orientation locale des os.
"""
import math

import bpy
from mathutils import Matrix, Vector


def rot(arm, bone, axis, deg):
    pb = arm.pose.bones[bone]
    mw = arm.matrix_world
    head = mw @ pb.head
    R = Matrix.Rotation(math.radians(deg), 4, Vector(axis))
    T = Matrix.Translation(head)
    pb.matrix = mw.inverted() @ (T @ R @ T.inverted() @ (mw @ pb.matrix))
    bpy.context.view_layer.update()


def move_root(arm, bone, delta):
    pb = arm.pose.bones[bone]
    mw = arm.matrix_world
    m = mw @ pb.matrix
    m.translation += Vector(delta)
    pb.matrix = mw.inverted() @ m
    bpy.context.view_layer.update()


X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)


def reset(arm):
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
        pb.scale = (1, 1, 1)
    bpy.context.view_layer.update()


def curl_fingers(arm, side, deg=35, thumb=20):
    s = 1 if side == "Left" else -1
    for f in ("Index", "Middle", "Ring", "Pinky"):
        for i in (1, 2, 3):
            # les doigts pointent vers ±X : on les replie en les faisant tourner autour de l'axe Y monde
            rot(arm, f"{side}Hand{f}{i}", Y, s * deg * (1.0 if i > 1 else 0.6))
    for i in (1, 2, 3):
        rot(arm, f"{side}HandThumb{i}", Y, s * thumb)


def pose_idle(arm):
    """Position de repos naturelle (A-pose détendue, léger contrapposto)."""
    reset(arm)
    rot(arm, "Hips", Z, 4)
    rot(arm, "Spine", X, 2)
    rot(arm, "Spine2", Z, -4)
    rot(arm, "Head", Z, -8)
    rot(arm, "Head", X, 3)
    # bras
    rot(arm, "LeftShoulder", Y, 4)
    rot(arm, "RightShoulder", Y, -4)
    rot(arm, "LeftArm", Y, 62)
    rot(arm, "RightArm", Y, -66)
    rot(arm, "LeftForeArm", X, -22)
    rot(arm, "RightForeArm", X, -30)
    rot(arm, "RightArm", X, 6)
    curl_fingers(arm, "Left", 25, 12)
    curl_fingers(arm, "Right", 30, 14)
    # jambes
    rot(arm, "LeftUpLeg", Y, -5)
    rot(arm, "RightUpLeg", Y, 4)
    rot(arm, "RightUpLeg", X, -5)
    rot(arm, "RightLeg", X, 8)
    # la cape suit doucement
    for col, a in (("L", 3), ("C", 5), ("R", 3)):
        for i, d in enumerate((2, 5, 8, 10), start=1):
            rot(arm, f"Cape_{col}_{i}", X, d * a / 4)
    for i, d in enumerate((2, 4, 5, 4), start=1):
        rot(arm, f"Hair_{i}", X, d)


def pose_walk(arm):
    """Foulée de marche (jambe gauche devant)."""
    reset(arm)
    rot(arm, "Hips", Z, -6)
    rot(arm, "Spine1", Z, 8)
    rot(arm, "Spine2", Z, 6)
    rot(arm, "Head", Z, -6)
    rot(arm, "LeftUpLeg", X, -30)
    rot(arm, "LeftLeg", X, 8)
    rot(arm, "LeftFoot", X, -6)
    rot(arm, "RightUpLeg", X, 22)
    rot(arm, "RightLeg", X, 34)
    rot(arm, "RightFoot", X, 18)
    rot(arm, "RightToeBase", X, -25)
    rot(arm, "LeftArm", Y, 68)
    rot(arm, "RightArm", Y, -68)
    rot(arm, "LeftArm", X, 28)
    rot(arm, "RightArm", X, -26)
    rot(arm, "LeftForeArm", X, -35)
    rot(arm, "RightForeArm", X, -50)
    curl_fingers(arm, "Left", 28, 10)
    curl_fingers(arm, "Right", 28, 10)
    for col in "LCR":
        for i, d in enumerate((4, 7, 9, 10), start=1):
            rot(arm, f"Cape_{col}_{i}", X, d)
    for i, d in enumerate((4, 8, 10, 12), start=1):
        rot(arm, f"Hair_{i}", X, d)


def pose_run(arm):
    """Course : buste penché, bras fléchis, cape et queue-de-cheval qui flottent."""
    reset(arm)
    move_root(arm, "Hips", (0, 0, -0.06))
    rot(arm, "Hips", Z, -10)
    rot(arm, "Spine", X, -7)
    rot(arm, "Spine1", Z, 14)
    rot(arm, "Spine2", Z, 10)
    rot(arm, "Head", X, 8)
    rot(arm, "Head", Z, -10)
    # jambe gauche en avant, jambe droite en arrière
    rot(arm, "LeftUpLeg", X, -52)
    rot(arm, "LeftLeg", X, 28)
    rot(arm, "LeftFoot", X, -10)
    rot(arm, "RightUpLeg", X, 34)
    rot(arm, "RightLeg", X, 78)
    rot(arm, "RightFoot", X, 28)
    rot(arm, "RightToeBase", X, -22)
    # bras
    rot(arm, "LeftArm", Y, 72)
    rot(arm, "LeftArm", X, 42)
    rot(arm, "LeftForeArm", X, -85)
    rot(arm, "RightArm", Y, -72)
    rot(arm, "RightArm", X, -48)
    rot(arm, "RightForeArm", X, -90)
    curl_fingers(arm, "Left", 55, 25)
    curl_fingers(arm, "Right", 55, 25)
    for col, a in (("L", 1.0), ("C", 1.1), ("R", 1.0)):
        for i, d in enumerate((8, 12, 14, 14), start=1):
            rot(arm, f"Cape_{col}_{i}", X, d * a)
            rot(arm, f"Cape_{col}_{i}", Z, (8 if col == "L" else -8 if col == "R" else 0) * i / 4)
    for i, d in enumerate((10, 12, 14, 14), start=1):
        rot(arm, f"Hair_{i}", X, d)


POSES = {"idle": pose_idle, "walk": pose_walk, "run": pose_run}
