"""Export : GLB (glTF 2.0), FBX (Unity / Unreal / Mixamo) et .blend."""
from __future__ import annotations

import os

import bpy


def _select(objs, active):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active


def export_all(out_dir: str, arm, body, cape, basename: str = "hero") -> dict:
    os.makedirs(out_dir, exist_ok=True)
    paths = {}
    objs = [arm, body, cape]

    # --- glTF binaire (Y-up, +Z devant), peau + os, sans animation (à ajouter plus tard)
    _select(objs, arm)
    p = os.path.join(out_dir, f"{basename}.glb")
    bpy.ops.export_scene.gltf(
        filepath=p,
        export_format="GLB",
        use_selection=True,
        export_apply=False,
        export_yup=True,
        export_skins=True,
        export_animations=False,
        export_def_bones=False,
        export_rest_position_armature=True,
        export_influence_nb=4,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_texcoords=True,
        export_normals=True,
        export_extras=False,
        export_cameras=False,
        export_lights=False,
    )
    paths["glb"] = p

    # --- FBX (Y-up, +Z devant) : import direct dans Unity / Unreal / Mixamo
    _select(objs, arm)
    p = os.path.join(out_dir, f"{basename}.fbx")
    bpy.ops.export_scene.fbx(
        filepath=p,
        use_selection=True,
        object_types={"ARMATURE", "MESH"},
        add_leaf_bones=False,
        bake_anim=False,
        path_mode="COPY",
        embed_textures=True,
        axis_forward="-Z",
        axis_up="Y",
        apply_unit_scale=True,
        apply_scale_options="FBX_SCALE_ALL",
        use_armature_deform_only=False,
        mesh_smooth_type="FACE",
        primary_bone_axis="Y",
        secondary_bone_axis="X",
    )
    paths["fbx"] = p

    # --- .blend source
    p = os.path.join(out_dir, f"{basename}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=p, compress=True)
    paths["blend"] = p
    return paths
