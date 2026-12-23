"""One click lighting: a sun and a painterly sky with soft clouds."""

import math

import bpy
from mathutils import Euler, Vector

from .graph import Graph
from .library import to_linear

SUN_NAME = "Stylized Sun"
WORLD_NAME = "Stylized Sky"

MOODS = {
    "day": dict(
        label="Sunny Day", sun="#fff1d6", power=4.6, height=48, turn=-55, ambient=0.55,
        zenith="#2f7fc4", horizon="#a9d6ea", cloud="#fffaf0", shade="#a8bccb", cover=0.5,
    ),
    "golden": dict(
        label="Golden Hour", sun="#ffd09a", power=6.5, height=68, turn=-62, ambient=0.5,
        zenith="#3b84c6", horizon="#c4dce4", cloud="#fff0d2", shade="#b9b4ba", cover=0.46,
    ),
    "misty": dict(
        label="Misty Morning", sun="#f3ecdf", power=2.4, height=55, turn=40, ambient=0.9,
        zenith="#9fbccb", horizon="#e4e9e4", cloud="#f6f5ef", shade="#c0ccd0", cover=0.46,
    ),
}


def apply(context, mood_id):
    mood = MOODS[mood_id]
    scene = context.scene
    sun = _sun(scene)
    sun.data.energy = mood["power"]
    sun.data.color = to_linear(mood["sun"])[:3]
    sun.data.angle = math.radians(1.5)
    sun.rotation_euler = (math.radians(mood["height"]), 0.0, math.radians(mood["turn"]))
    scene.world = _world(mood, sun.rotation_euler)
    scene.view_settings.view_transform = "Standard"


def _sun(scene):
    sun = scene.objects.get(SUN_NAME)
    if sun is None:
        sun = bpy.data.objects.new(SUN_NAME, bpy.data.lights.new(SUN_NAME, "SUN"))
        scene.collection.objects.link(sun)
    return sun


def _world(mood, sun_rotation):
    world = bpy.data.worlds.get(WORLD_NAME) or bpy.data.worlds.new(WORLD_NAME)
    world.node_tree.nodes.clear()
    g = Graph(world.node_tree)
    view = g.node("ShaderNodeTexCoord")["Generated"]
    height = g.xyz(view)[2]
    sky = g.mix(to_linear(mood["horizon"]), to_linear(mood["zenith"]), g.smooth(height, -0.05, 0.45))

    # Clouds are lit by comparing their density with the density one step towards the sun.
    towards_sun = Vector((0, 0, 1))
    towards_sun.rotate(Euler(sun_rotation))
    stretched = view * (1.0, 1.0, 1.7)
    density = g.noise(stretched, 1.9, 6.0, 0.52)["Factor"]
    sunward = g.noise(stretched + tuple(towards_sun * 0.12), 1.9, 6.0, 0.52)["Factor"]
    lit = g.smooth(density - sunward, -0.07, 0.09)
    cloud = g.mix(to_linear(mood["shade"]), to_linear(mood["cloud"]), lit)
    cover = 1.0 - mood["cover"]
    amount = g.smooth(density, cover, cover + 0.045) * g.smooth(height, -0.02, 0.12)
    color = g.mix(sky, cloud, amount)

    # The camera sees the full sky, the scene only gets part of its light.
    camera = g.node("ShaderNodeLightPath")["Is Camera Ray"]
    strength = g.mix(mood["ambient"], 1.0, camera)
    g.node("ShaderNodeOutputWorld", surface=g.node("ShaderNodeBackground", color=color, strength=strength))
    g.arrange()
    return world
