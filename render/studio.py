"""Studio de rendu Cycles (CPU) : fond dégradé, lumières 3 points, sol récepteur d'ombre."""
from __future__ import annotations

import math

import bpy
from mathutils import Vector


def _hex(h, a=1.0):
    h = h.lstrip("#")
    c = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return (*c, a)


def setup_render(scene, w=900, h=1200, samples=48):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 6
    scene.render.resolution_x = w
    scene.render.resolution_y = h
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    for look in ("AgX - Medium High Contrast", "Medium High Contrast", "AgX - Punchy", "None"):
        try:
            scene.view_settings.look = look
            break
        except TypeError:
            continue
    scene.view_settings.exposure = 0.0
    scene.render.film_transparent = False
    scene.render.threads_mode = "AUTO"


def setup_world(scene, top="#5f93b3", bottom="#e4ece6", ambient="#9fb3c2", strength=0.55):
    """Fond dégradé visible seulement par la caméra ; l'éclairage ambiant reste doux et uniforme."""
    world = bpy.data.worlds.new("Studio")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg_cam = nt.nodes.new("ShaderNodeBackground")
    bg_amb = nt.nodes.new("ShaderNodeBackground")
    bg_amb.inputs["Color"].default_value = _hex(ambient)
    bg_amb.inputs["Strength"].default_value = strength
    bg_cam.inputs["Strength"].default_value = 1.0
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.18
    ramp.color_ramp.elements[0].color = _hex(bottom)
    ramp.color_ramp.elements[1].position = 0.95
    ramp.color_ramp.elements[1].color = _hex(top)
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(tc.outputs["Window"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Y"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg_cam.inputs["Color"])
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(bg_amb.outputs["Background"], mix.inputs[1])
    nt.links.new(bg_cam.outputs["Background"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])


def add_area(name, loc, target, size, power, color="#ffffff"):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = power
    ld.size = size
    ld.color = _hex(color)[:3]
    ob = bpy.data.objects.new(name, ld)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    d = Vector(target) - Vector(loc)
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return ob


def add_floor(radius=8.0, color="#cfd8de", catcher=False):
    bpy.ops.mesh.primitive_plane_add(size=radius * 2, location=(0, 0, 0))
    fl = bpy.context.active_object
    fl.name = "Floor"
    m = bpy.data.materials.new("Floor")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = _hex(color)
    b.inputs["Roughness"].default_value = 0.9
    fl.data.materials.append(m)
    if catcher:
        fl.is_shadow_catcher = True
    return fl


def add_camera(loc, target, focal=70, name="Camera"):
    cd = bpy.data.cameras.new(name)
    cd.lens = focal
    cd.clip_end = 100
    co = bpy.data.objects.new(name, cd)
    bpy.context.scene.collection.objects.link(co)
    co.location = loc
    d = Vector(target) - Vector(loc)
    co.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = co
    return co


def studio(scene, key_power=320, rim_power=320, fill_power=60, theme="day"):
    """Lumières par défaut. Le personnage regarde vers -Y, la caméra est devant (-Y)."""
    if theme == "day":
        setup_world(scene)
        add_floor(14, "#c4cfd6", catcher=True)
    add_area("Key", (-2.4, -2.9, 3.0), (0, 0, 1.0), 2.4, key_power, "#fff1e0")
    add_area("Rim", (2.6, 2.6, 2.4), (0, 0, 1.2), 2.0, rim_power, "#b8ecff")
    add_area("Fill", (2.8, -2.2, 1.2), (0, 0, 1.0), 3.0, fill_power, "#e6dcff")
    add_area("Top", (0, 0.4, 4.2), (0, 0, 1.0), 3.0, 50, "#ffffff")


def render(path):
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path
