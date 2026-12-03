"""Rend des images à partir du FICHIER .glb exporté (et non de la scène de construction).

Usage : python -m render.gallery --glb output/hero.glb --out renders --shots all --res 1000 --samples 96
"""
import argparse
import math
import os
import sys
import time

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from render import pose as P  # noqa: E402
from render import studio  # noqa: E402


def import_glb(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    return arm, meshes


def rig_overlay(arm, meshes, ghost=0.16):
    """Squelette lumineux visible à travers un personnage fantôme."""
    import bmesh

    mats = {}
    def emit(name, hexcol, strength=6.0):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        em = nt.nodes.new("ShaderNodeEmission")
        h = hexcol.lstrip("#")
        c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        em.inputs["Color"].default_value = (*c, 1)
        em.inputs["Strength"].default_value = strength
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(em.outputs[0], out.inputs["Surface"])
        return m
    mats["core"] = emit("rig_core", "#31e6d6")
    mats["finger"] = emit("rig_finger", "#f2f7ff", 4.0)
    mats["extra"] = emit("rig_extra", "#ffb23d", 5.0)
    mats["joint"] = emit("rig_joint", "#ffffff", 8.0)
    bm = {k: bmesh.new() for k in mats}
    mw = arm.matrix_world
    for pb in arm.pose.bones:
        h, t = mw @ pb.head, mw @ pb.tail
        n = pb.name
        kind = "finger" if "Hand" in n and n not in ("LeftHand", "RightHand") else "extra" if n.startswith(("Cape_", "Hair_")) else "core"
        d = t - h
        L = d.length
        if L < 1e-5:
            continue
        r = 0.011 if kind == "core" else 0.0045 if kind == "finger" else 0.007
        r = min(r, L * 0.22)
        # losange allongé (octaèdre) de h à t
        ax = d.normalized()
        u = ax.cross(Vector((0, 0, 1)))
        if u.length < 1e-3:
            u = ax.cross(Vector((1, 0, 0)))
        u.normalize()
        v = ax.cross(u)
        mid = h + d * 0.16
        pts = [h, mid + u * r, mid + v * r, mid - u * r, mid - v * r, t]
        vs = [bm[kind].verts.new(p) for p in pts]
        for a, b in ((1, 2), (2, 3), (3, 4), (4, 1)):
            for apex in (0, 5):
                try:
                    bm[kind].faces.new((vs[apex], vs[a], vs[b]) if apex == 0 else (vs[apex], vs[b], vs[a]))
                except ValueError:
                    pass
        # articulation (petite sphère)
        jr = r * 0.9
        j = bmesh.ops.create_uvsphere(bm["joint"], u_segments=8, v_segments=6, radius=jr)
        bmesh.ops.translate(bm["joint"], vec=h, verts=j["verts"])
    for k, b in bm.items():
        me = bpy.data.meshes.new(f"rig_{k}")
        b.to_mesh(me)
        b.free()
        me.materials.append(mats[k])
        ob = bpy.data.objects.new(f"rig_{k}", me)
        bpy.context.scene.collection.objects.link(ob)
    # fantôme : transparence des matériaux du personnage
    for m in meshes:
        for slot in m.material_slots:
            mat = slot.material
            if not mat or not mat.use_nodes:
                continue
            bsdf = mat.node_tree.nodes.get("Principled BSDF")
            if bsdf:
                bsdf.inputs["Alpha"].default_value = ghost
                bsdf.inputs["Roughness"].default_value = 0.9


VIEWS = {
    # nom : (position caméra, cible, focale, ratio (w, h))
    "front": ((0, -4.2, 0.95), (0, 0, 0.92), 62, (3, 4)),
    "back": ((0, 4.2, 0.95), (0, 0, 0.92), 62, (3, 4)),
    "side": ((4.2, 0, 0.95), (0, 0, 0.92), 62, (3, 4)),
    "three": ((2.9, -3.1, 1.20), (0, 0, 0.92), 64, (3, 4)),
    "three_back": ((-2.9, 3.1, 1.30), (0, 0, 0.92), 64, (3, 4)),
    "t_front": ((0, -4.6, 0.95), (0, 0, 0.92), 50, (5, 4)),
    "t_back": ((0, 4.6, 0.95), (0, 0, 0.92), 50, (5, 4)),
    "head": ((0.65, -1.25, 1.70), (0, 0, 1.665), 100, (1, 1)),
    "head_side": ((1.25, -0.7, 1.68), (0, 0.02, 1.64), 100, (1, 1)),
    "torso": ((0.9, -2.0, 1.25), (0, 0, 1.18), 80, (1, 1)),
    "hand": ((0.95, -0.95, 1.62), (0.84, -0.02, 1.45), 90, (1, 1)),
    "boots": ((0.8, -1.6, 0.35), (0, 0, 0.30), 80, (1, 1)),
    "run": ((3.0, -3.3, 0.95), (0, 0.05, 0.85), 60, (3, 4)),
    "legs": ((1.6, -2.2, 0.55), (0, 0, 0.55), 70, (1, 1)),
}


def render_view(out_dir, name, view, res, samples, tag=""):
    loc, tgt, focal, (rw, rh) = VIEWS[view]
    sc = bpy.context.scene
    studio.setup_render(sc, res, int(res * rh / rw), samples)
    cam = studio.add_camera(loc, tgt, focal)
    path = os.path.join(out_dir, f"{name}.png")
    t = time.time()
    studio.render(path)
    print(f"  {name:28s} {time.time() - t:5.1f}s")
    bpy.data.objects.remove(cam)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--glb", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pose", default="rest")
    ap.add_argument("--views", default="front")
    ap.add_argument("--res", type=int, default=800)
    ap.add_argument("--samples", type=int, default=48)
    ap.add_argument("--rig", action="store_true")
    ap.add_argument("--prefix", default="")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)

    arm, meshes = import_glb(a.glb)
    if a.pose != "rest":
        P.POSES[a.pose](arm)
    if a.rig:
        rig_overlay(arm, meshes)
    sc = bpy.context.scene
    studio.setup_render(sc, a.res, a.res, a.samples)
    studio.studio(sc)
    # cale le sol sur le point le plus bas du personnage posé
    dg = bpy.context.evaluated_depsgraph_get()
    zmin = 9.0
    for m in meshes:
        e = m.evaluated_get(dg)
        me = e.to_mesh()
        zmin = min(zmin, min((m.matrix_world @ v.co).z for v in me.vertices))
        e.to_mesh_clear()
    floor = bpy.data.objects.get("Floor")
    if floor:
        floor.location.z = zmin - 0.001
    for v in a.views.split(","):
        render_view(a.out, f"{a.prefix}{v}" if a.prefix else f"{a.pose}_{v}", v, a.res, a.samples)


if __name__ == "__main__":
    main()
