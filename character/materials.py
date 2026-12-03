"""Matériaux Principled BSDF (compatibles export glTF : couleurs constantes + 1 texture)."""
from __future__ import annotations

import bpy


def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_to_linear(h: str, alpha: float = 1.0):
    h = h.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return (srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b), alpha)


# nom, couleur sRGB, métal, rugosité, émission (couleur, force)
MATERIALS = [
    ("Skin", "#E8B697", 0.0, 0.55, None),
    ("Face", None, 0.0, 0.55, None),  # texture peinte
    ("Hair", "#C7CEDF", 0.0, 0.40, None),
    ("Tunic", "#12131A", 0.0, 0.72, None),
    ("Pants", "#0E0F14", 0.0, 0.78, None),
    ("Leather", "#1B1614", 0.0, 0.48, None),
    ("Bracer", "#37312E", 0.0, 0.52, None),
    ("Gold", "#E2AE45", 0.65, 0.34, None),
    ("Steel", "#5B6272", 0.75, 0.38, None),
    ("Teal", "#2FE0D2", 0.0, 0.25, ("#2FE0D2", 2.0)),
    ("Cape", "#13141B", 0.0, 0.66, None),
    ("CapeLining", "#0E4B58", 0.0, 0.80, None),
]
MAT_NAMES = [m[0] for m in MATERIALS]
MI = {n: i for i, n in enumerate(MAT_NAMES)}


def make_materials(face_texture: str) -> list[bpy.types.Material]:
    out = []
    for name, col, metal, rough, emis in MATERIALS:
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        bsdf = nt.nodes["Principled BSDF"]
        if col:
            bsdf.inputs["Base Color"].default_value = hex_to_linear(col)
        bsdf.inputs["Metallic"].default_value = metal
        bsdf.inputs["Roughness"].default_value = rough
        if emis:
            bsdf.inputs["Emission Color"].default_value = hex_to_linear(emis[0])
            bsdf.inputs["Emission Strength"].default_value = emis[1]
        if name == "Face":
            img = bpy.data.images.load(face_texture)
            img.colorspace_settings.name = "sRGB"
            img.pack()
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = img
            tex.interpolation = "Linear"
            tex.extension = "EXTEND"
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        out.append(m)
    return out
