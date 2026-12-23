"""Operators that add, restyle and save trees."""

import random

import bpy
from bpy.props import EnumProperty, StringProperty

from ..core import build, library, modifier, mood, thumbnail
from ..core.surface import drop, scene_surfaces
from ..ui import previews
from .ground import make_active


def selected_trees(context):
    trees = [o for o in context.selected_objects if modifier.tree_modifier(o)]
    if not trees and modifier.tree_modifier(context.object):
        trees = [context.object]
    return trees


def place_tree(context, hit, location, scale=1.0):
    """Add the chosen preset standing on a surface hit."""
    surface = hit[0].obj if hit else None
    return build.new_tree(
        context.collection,
        context.scene.stylized.tree,
        hit[1] if hit else location,
        surface,
        seed=random.randrange(1000),
        rotation=random.uniform(0, 6.2832),
        scale=scale,
    )


class TreeOperator:
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(selected_trees(context))


class TreeAdd(bpy.types.Operator):
    """Add the chosen tree at the 3D cursor, standing on the surface there"""

    bl_idname = "stylized.tree_add"
    bl_label = "Add Tree"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        cursor = context.scene.cursor.location.copy()
        make_active(context, place_tree(context, drop(scene_surfaces(context), cursor), cursor))
        return {"FINISHED"}


class TreePreset(TreeOperator, bpy.types.Operator):
    """Turn the selected trees into the chosen preset. Seeds stay as they are"""

    bl_idname = "stylized.tree_preset"
    bl_label = "Apply to Selected"

    def execute(self, context):
        for tree in selected_trees(context):
            seed = modifier.read(modifier.tree_modifier(tree), {"General"})["General"]["Seed"]
            build.apply_tree_preset(tree, context.scene.stylized.tree, seed)
        return {"FINISHED"}


class TreePalette(TreeOperator, bpy.types.Operator):
    """Swap the leaf and bark colours of the selected trees and keep their shape"""

    bl_idname = "stylized.tree_palette"
    bl_label = "Color Palette"

    palette: EnumProperty(items=[(key, label, "") for key, (label, _) in library.palettes().items()])

    def execute(self, context):
        for tree in selected_trees(context):
            modifier.write(modifier.tree_modifier(tree), library.palettes()[self.palette][1])
        return {"FINISHED"}


class TreeReseed(TreeOperator, bpy.types.Operator):
    """Grow a new random variation of the selected trees"""

    bl_idname = "stylized.tree_reseed"
    bl_label = "New Variation"

    def execute(self, context):
        for tree in selected_trees(context):
            modifier.write(modifier.tree_modifier(tree), {"General": {"Seed": random.randrange(1000)}})
        return {"FINISHED"}


class TreeDrop(TreeOperator, bpy.types.Operator):
    """Put the selected trees on the surface below them and blend into its colour"""

    bl_idname = "stylized.tree_drop"
    bl_label = "Drop to Ground"

    def execute(self, context):
        surfaces, missed = scene_surfaces(context), 0
        for tree in selected_trees(context):
            hit = drop(surfaces, tree.matrix_world.translation)
            if hit:
                matrix = tree.matrix_world.copy()
                matrix.translation = hit[1]
                tree.matrix_world = matrix
                build.link_ground(tree, hit[0].obj)
            else:
                missed += 1
        if missed:
            self.report({"WARNING"}, f"Nothing below {missed} of the trees")
        return {"FINISHED"}


class PresetSave(bpy.types.Operator):
    """Save the active tree as your own preset, with a rendered thumbnail"""

    bl_idname = "stylized.preset_save"
    bl_label = "Save as Preset"

    name: StringProperty(name="Name", default="My Tree")

    @classmethod
    def poll(cls, context):
        return modifier.tree_modifier(context.object)

    def invoke(self, context, _event):
        self.name = context.object.name
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        if not self.name.strip():
            self.report({"ERROR"}, "Give the preset a name")
            return {"CANCELLED"}
        panels = {"General", *build.RESET_PANELS}
        inputs = modifier.read(modifier.tree_modifier(context.object), panels)
        tree_id = library.save_tree(self.name.strip(), inputs)
        thumbnail.render(tree_id, library.thumbnail(tree_id))
        previews.forget(tree_id)
        context.scene.stylized.tree = tree_id
        self.report({"INFO"}, f"Saved {self.name}")
        return {"FINISHED"}


class PresetDelete(bpy.types.Operator):
    """Delete this preset of yours. Trees in the scene are not affected"""

    bl_idname = "stylized.preset_delete"
    bl_label = "Delete Preset"

    @classmethod
    def poll(cls, context):
        return library.is_user_tree(context.scene.stylized.tree)

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        tree_id = context.scene.stylized.tree
        context.scene.stylized.tree = next(iter(library.trees()))
        library.delete_tree(tree_id)
        previews.forget(tree_id)
        return {"FINISHED"}


class Mood(bpy.types.Operator):
    """Set up a sun, a painterly sky and vivid colours. Replaces the scene's world"""

    bl_idname = "stylized.mood"
    bl_label = "Lighting Mood"
    bl_options = {"REGISTER", "UNDO"}

    mood: EnumProperty(items=[(key, m["label"], "") for key, m in mood.MOODS.items()])

    def execute(self, context):
        mood.apply(context, self.mood)
        return {"FINISHED"}


classes = (TreeAdd, TreePreset, TreePalette, TreeReseed, TreeDrop, PresetSave, PresetDelete, Mood)
