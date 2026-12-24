"""Create and change grounds and trees. Used by the operators, tools and tests."""

import bpy
import numpy as np

from .. import nodes
from . import library, modifier, names

RESET_PANELS = ("Trunk", "Branches", "Secondary Branches", "Foliage", "Leaves", "Colors")


def add_modifier(obj, group):
    result = obj.modifiers.new(group.name, "NODES")
    result.node_group = group
    return result


# -- Ground --------------------------------------------------------------------


def style_ground(obj, style):
    """Apply a grass style. Grounds from older versions also get the current grass look."""
    ground = modifier.ground_modifier(obj) or add_modifier(obj, nodes.ground_group())
    if ground.node_group != nodes.ground_group():
        ground.node_group = nodes.ground_group()
        defaults = {}
        for panel, socket in modifier.sockets(ground):
            defaults.setdefault(panel, {})[socket.name] = socket.default_value
        modifier.write(ground, defaults)
    modifier.write(ground, library.grass_styles()[style][1])


def make_ground(obj, style, grass_everywhere):
    """Turn a mesh object into a paintable stylized ground."""
    mesh = obj.data
    for name, kind in ((names.MASK_GRASS, "FLOAT"), (names.MASK_PATH, "FLOAT"), (names.TINT, "FLOAT_COLOR")):
        if name not in mesh.attributes:
            layer = mesh.attributes.new(name, kind, "POINT")
            if kind == "FLOAT_COLOR":  # New colours start out white and opaque.
                layer.data.foreach_set("color", np.zeros(len(mesh.vertices) * 4, np.float32))
    mesh.attributes[names.MASK_GRASS].data.foreach_set(
        "value", np.full(len(mesh.vertices), float(grass_everywhere), np.float32)
    )
    style_ground(obj, style)


def new_ground(collection, size, spacing, style, grass_everywhere, location=(0, 0, 0)):
    cuts = max(2, min(500, round(size / spacing)))
    axis = np.linspace(-size / 2, size / 2, cuts + 1, dtype=np.float32)
    x, y = np.meshgrid(axis, axis)
    points = np.stack((x, y, np.zeros_like(x)), axis=-1).reshape(-1, 3)
    corner = (np.arange(cuts)[:, None] * (cuts + 1) + np.arange(cuts)).ravel()
    faces = np.stack((corner, corner + 1, corner + cuts + 2, corner + cuts + 1), axis=-1)

    mesh = bpy.data.meshes.new("Stylized Ground")
    mesh.from_pydata(points, [], faces)
    obj = bpy.data.objects.new("Stylized Ground", mesh)
    obj.location = location
    collection.objects.link(obj)
    make_ground(obj, style, grass_everywhere)
    return obj


# -- Trees ---------------------------------------------------------------------


def surface_color(obj):
    """Best guess of an ordinary object's colour, for blending trees into it."""
    material = obj.active_material if obj else None
    if material is None:
        return None
    if material.node_tree:
        for node in material.node_tree.nodes:
            if node.type == "BSDF_PRINCIPLED" and not node.inputs["Base Color"].is_linked:
                return tuple(node.inputs["Base Color"].default_value)
    return tuple(material.diffuse_color)


def new_tree(collection, preset, location=(0, 0, 0), ground=None, seed=None, rotation=0.0, scale=1.0):
    label, _ = library.trees()[preset]
    obj = bpy.data.objects.new(label, bpy.data.meshes.new(label))
    obj.location = location
    obj.rotation_euler.z = rotation
    obj.scale = (scale,) * 3
    collection.objects.link(obj)
    add_modifier(obj, nodes.tree_group())
    apply_tree_preset(obj, preset, seed)
    link_ground(obj, ground)
    return obj


def apply_tree_preset(obj, preset, seed=None):
    """Load a preset. Inputs it does not mention go back to their defaults."""
    tree = modifier.tree_modifier(obj)
    values = {}
    for panel, socket in modifier.sockets(tree):
        if panel in RESET_PANELS:
            values.setdefault(panel, {})[socket.name] = socket.default_value
    for panel, inputs in library.trees()[preset][1].items():
        values.setdefault(panel, {}).update(inputs)
    if seed is not None:
        values["General"] = {"Seed": seed}
    modifier.write(tree, values)


def link_ground(obj, ground):
    """Let the tree fade into the surface it stands on."""
    if ground is None:
        return
    values = {"Ground": ground}
    color = None if modifier.ground_modifier(ground) else surface_color(ground)
    if color:
        values["Fallback Color"] = color
    modifier.write(modifier.tree_modifier(obj), {"Ground Blend": values})
