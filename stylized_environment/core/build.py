"""Create and change grounds and trees. Used by the operators, tools and tests."""

import bpy
import numpy as np
from mathutils import Matrix

from .. import nodes
from . import library, modifier, names
from .surface import REFERENCE_SIZE, area_scale, world_points

RESET_PANELS = ("Trunk", "Branches", "Secondary Branches", "Foliage", "Leaves", "Colors")
ORIGINAL, MATCH = "ORIGINAL", "MATCH"  # Tree themes that are not a fixed set of colours.


def add_modifier(obj, group):
    result = obj.modifiers.new(group.name, "NODES")
    result.node_group = group
    return result


# -- Ground --------------------------------------------------------------------


def new_ground(collection, size, detail, style, grass_everywhere, location=(0, 0, 0)):
    cuts = max(2, min(500, round(REFERENCE_SIZE / detail)))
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
    if not modifier.ground_modifier(obj):
        add_modifier(obj, nodes.ground_group())
    fit_grass(obj)
    style_ground(obj, style)


def apply_scale(obj):
    """Bake the object scale into the mesh. A scaled object would stretch its grass."""
    bpy.context.view_layer.update()
    scale = obj.scale.copy()
    if all(abs(s - 1) < 1e-4 for s in scale) or not all(scale):
        return
    matrix = Matrix.Diagonal(scale).to_4x4()
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    obj.data.transform(matrix, shape_keys=True)
    if matrix.determinant() < 0:
        obj.data.flip_normals()
    for child in obj.children:
        child.matrix_parent_inverse = matrix @ child.matrix_parent_inverse
    obj.scale = (1, 1, 1)
    bpy.context.view_layer.update()


def fit_grass(obj):
    """Size the grass to its ground: big fields get big blades, not millions of them."""
    apply_scale(obj)
    scale = area_scale(world_points(obj)) / obj.matrix_world.median_scale
    modifier.write(modifier.ground_modifier(obj), {"Grass": {"Scale": scale}})


def style_ground(obj, theme):
    """Colour a ground, and the trees on it that are set to match."""
    modifier.write(modifier.ground_modifier(obj), library.themes()[theme].ground)
    obj["stz_theme"] = theme
    for tree in trees_on(obj):
        if tree.get("stz_theme") == MATCH:
            theme_tree(tree, MATCH)


# -- Trees ---------------------------------------------------------------------


def new_tree(collection, preset, location=(0, 0, 0), ground=None, seed=None, rotation=0.0, scale=1.0, theme=ORIGINAL):
    label, _ = library.trees()[preset]
    obj = bpy.data.objects.new(label, bpy.data.meshes.new(label))
    obj.location = location
    obj.rotation_euler.z = rotation
    obj.scale = (scale,) * 3
    collection.objects.link(obj)
    add_modifier(obj, nodes.tree_group())
    link_ground(obj, ground)
    obj["stz_theme"] = theme
    apply_tree_preset(obj, preset, seed)
    return obj


def apply_tree_preset(obj, preset, seed=None):
    """Load a preset. Inputs it does not mention go back to their defaults, the theme stays."""
    tree = modifier.tree_modifier(obj)
    values = {panel: inputs for panel, inputs in modifier.defaults(tree).items() if panel in RESET_PANELS}
    for panel, inputs in library.trees()[preset][1].items():
        values.setdefault(panel, {}).update(inputs)
    if seed is not None:
        values["General"] = {"Seed": seed}
    modifier.write(tree, values)
    obj["stz_preset"] = preset
    if obj.get("stz_theme", ORIGINAL) != ORIGINAL:
        theme_tree(obj, obj["stz_theme"])


def theme_tree(obj, theme):
    """Recolour a tree and keep its shape. False when its original colours are unknown."""
    obj["stz_theme"] = theme
    if theme == MATCH:
        ground = ground_of(obj)
        theme = ground.get("stz_theme", ORIGINAL) if ground else ORIGINAL
    tree = modifier.tree_modifier(obj)
    if theme == ORIGINAL:
        colors = _preset_colors(obj)
    else:
        look, now = library.themes()[theme], modifier.read(tree, {"General", "Colors"})
        colors = dict(zip(library.LEAF_SLOTS, look.leaves[now["General"]["Seed"] % len(look.leaves)]))
        if now["Colors"]["Bark Marks"] < 0.5:  # Birches stay white.
            colors.update(zip(library.BARK_SLOTS, look.bark))
    modifier.write(tree, {"Colors": colors or {}})
    return colors is not None


def _preset_colors(obj):
    presets = library.trees()
    by_label = {label: key for key, (label, _) in presets.items()}
    preset = obj.get("stz_preset", by_label.get(obj.data.name.split(".")[0]))
    return presets[preset][1]["Colors"] if preset in presets else None


def resize(obj, size):
    """Scale X, Y and Z together, so that Z ends up at `size`."""
    obj.scale = obj.scale * (size / obj.scale.z) if obj.scale.z else (size,) * 3


def trees_on(ground):
    """Every tree that takes its colour from this ground."""
    return [obj for obj in bpy.data.objects if ground_of(obj) == ground]


def ground_of(tree):
    found = modifier.tree_modifier(tree)
    return modifier.read(found, {"Ground Blend"})["Ground Blend"]["Ground"] if found else None


def link_ground(obj, ground):
    """Let the tree fade into the surface it stands on."""
    if ground is None:
        return
    values = {"Ground": ground}
    color = None if modifier.ground_modifier(ground) else surface_color(ground)
    if color:
        values["Fallback Color"] = color
    modifier.write(modifier.tree_modifier(obj), {"Ground Blend": values})


class FrozenGround:
    """While this is held, trees look at a still copy of their ground, so painting does not recalculate them."""

    def __init__(self, ground):
        self.ground, self.trees = ground, trees_on(ground)
        if self.trees:
            evaluated = ground.evaluated_get(bpy.context.evaluated_depsgraph_get())
            self.copy = bpy.data.objects.new("Ground Copy", bpy.data.meshes.new_from_object(evaluated))
            self.copy.matrix_world = ground.matrix_world
            self._show(self.copy)

    def release(self):
        if self.trees:
            self._show(self.ground)
            bpy.data.meshes.remove(self.copy.data)  # Takes the object with it.
            self.trees = []

    def _show(self, ground):
        for tree in self.trees:
            modifier.write(modifier.tree_modifier(tree), {"Ground Blend": {"Ground": ground}})


def surface_color(obj):
    """Best guess of an ordinary object's colour, for blending trees into it."""
    material = obj.active_material
    if material is None:
        return None
    if material.node_tree:
        for node in material.node_tree.nodes:
            if node.type == "BSDF_PRINCIPLED" and not node.inputs["Base Color"].is_linked:
                return tuple(node.inputs["Base Color"].default_value)
    return tuple(material.diffuse_color)
