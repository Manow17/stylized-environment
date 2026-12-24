"""Operators that add, restyle and save trees."""

import random

import bpy
from bpy.props import EnumProperty, StringProperty

from ..core import build, library, modifier, mood, thumbnail, wind
from ..core.surface import drop, scene_surfaces, surroundings
from ..ui import previews
from .ground import make_active


def fitting_size(context, surfaces, hit):
    """Tree size for a spot: what suits the area around it, times the chosen size."""
    s = context.scene.stylized
    return s.size * (surroundings(surfaces, hit) if s.auto_size and hit else 1.0)


def place_tree(context, surfaces, hit, location=None, variation=1.0):
    """Add the chosen preset standing on a surface hit."""
    s = context.scene.stylized
    tree = build.new_tree(
        context.collection,
        s.tree,
        hit[1] if hit else location,
        hit[0].obj if hit else None,
        seed=random.randrange(1000),
        rotation=random.uniform(0, 6.2832),
        scale=fitting_size(context, surfaces, hit) * variation,
        theme=s.tree_theme,
    )
    tree["stz_variation"] = variation
    wind.sync(context.scene, [tree])
    return tree


class TreeOperator:
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(modifier.selected_trees(context))


class TreeAdd(bpy.types.Operator):
    """Add the chosen tree at the 3D cursor, standing on the surface there"""

    bl_idname = "stylized.tree_add"
    bl_label = "Add Tree"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        cursor = context.scene.cursor.location.copy()
        surfaces = scene_surfaces(context)
        make_active(context, place_tree(context, surfaces, drop(surfaces, cursor), cursor))
        return {"FINISHED"}


class TreePreset(TreeOperator, bpy.types.Operator):
    """Turn the selected trees into the chosen preset. Seeds stay as they are"""

    bl_idname = "stylized.tree_preset"
    bl_label = "Apply to Selected"

    def execute(self, context):
        for tree in modifier.selected_trees(context):
            seed = modifier.read(modifier.tree_modifier(tree), {"General"})["General"]["Seed"]
            build.apply_tree_preset(tree, context.scene.stylized.tree, seed)
        return {"FINISHED"}


class TreeTheme(TreeOperator, bpy.types.Operator):
    """Give the selected trees this theme's colours and keep their shape"""

    bl_idname = "stylized.tree_theme"
    bl_label = "Tree Theme"

    theme: EnumProperty(items=library.tree_theme_items())

    def execute(self, context):
        unknown = [t for t in modifier.selected_trees(context) if not build.theme_tree(t, self.theme)]
        if unknown:
            self.report({"WARNING"}, "Some trees no longer have a preset to take their original colours from")
        return {"FINISHED"}


class TreeAutoSize(TreeOperator, bpy.types.Operator):
    """Size the selected trees to the area they stand on"""

    bl_idname = "stylized.tree_auto_size"
    bl_label = "Auto Size"

    def execute(self, context):
        surfaces, missed = scene_surfaces(context), 0
        for tree in modifier.selected_trees(context):
            hit = drop(surfaces, tree.matrix_world.translation)
            if hit:
                size = context.scene.stylized.size * surroundings(surfaces, hit)
                build.resize(tree, size * tree.get("stz_variation", 1.0))
            else:
                missed += 1
        if missed:
            self.report({"WARNING"}, f"Nothing below {missed} of the trees")
        return {"FINISHED"}


class TreeReseed(TreeOperator, bpy.types.Operator):
    """Grow a new random variation of the selected trees"""

    bl_idname = "stylized.tree_reseed"
    bl_label = "New Variation"

    def execute(self, context):
        for tree in modifier.selected_trees(context):
            modifier.write(modifier.tree_modifier(tree), {"General": {"Seed": random.randrange(1000)}})
        return {"FINISHED"}


class TreeDrop(TreeOperator, bpy.types.Operator):
    """Put the selected trees on the surface below them and blend into its colour"""

    bl_idname = "stylized.tree_drop"
    bl_label = "Drop to Ground"

    def execute(self, context):
        surfaces, missed = scene_surfaces(context), 0
        for tree in modifier.selected_trees(context):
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


classes = (TreeAdd, TreePreset, TreeTheme, TreeAutoSize, TreeReseed, TreeDrop, PresetSave, PresetDelete, Mood)
