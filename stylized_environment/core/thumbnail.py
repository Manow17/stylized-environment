"""Render small preview pictures of trees in a throwaway scene."""

import math

import bpy
from mathutils import Euler

from . import build, mood
from .library import to_linear

VIEW = Euler((math.radians(80), 0, math.radians(28)))


def render(tree_id, path, size=256):
    scene = bpy.data.scenes.new("Stylized Thumbnail")
    before = {kind: set(getattr(bpy.data, kind)) for kind in ("objects", "meshes", "cameras", "lights", "worlds")}
    try:
        tree = build.new_tree(scene.collection, tree_id)
        _light(scene)
        _frame(scene, tree)
        _render_settings(scene, path, size)
        bpy.ops.render.render(write_still=True, scene=scene.name)
    finally:
        bpy.data.scenes.remove(scene)
        for kind, existing in before.items():
            blocks = getattr(bpy.data, kind)
            for block in set(blocks) - existing:
                blocks.remove(block)


def _light(scene):
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy, sun.data.color = 5.0, to_linear(mood.MOODS["day"]["sun"])[:3]
    sun.rotation_euler = (math.radians(50), 0, math.radians(-35))
    scene.collection.objects.link(sun)
    scene.world = bpy.data.worlds.new("Thumbnail")
    scene.world.color = (0.5, 0.55, 0.62)
    for node in scene.world.node_tree.nodes:
        if node.type == "BACKGROUND":
            node.inputs["Color"].default_value = (0.5, 0.55, 0.62, 1.0)


def _frame(scene, tree):
    layer = scene.view_layers[0]
    layer.update()
    box = tree.evaluated_get(layer.depsgraph).bound_box
    low, high = min(v[2] for v in box), max(v[2] for v in box)
    wide = max(abs(c) for v in box for c in v[:2]) * 2
    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = max(high - low, wide) * 1.25
    camera.data.clip_end = 1000
    camera.rotation_euler = VIEW
    offset = VIEW.to_matrix().col[2] * 100
    camera.location = (offset.x, offset.y, (low + high) / 2 + offset.z)
    scene.collection.objects.link(camera)
    scene.camera = camera


def _render_settings(scene, path, size):
    render = scene.render
    render.engine = "BLENDER_EEVEE"
    render.resolution_x = render.resolution_y = size
    render.resolution_percentage = 100
    render.film_transparent = True
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGBA"
    render.filepath = str(path)
    scene.eevee.taa_render_samples = 32
    scene.view_settings.view_transform = "Standard"
