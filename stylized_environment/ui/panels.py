"""The "Stylized" tab in the 3D view sidebar."""

import bpy

from ..core import build, library, modifier, mood, update, upgrade
from ..core.surface import BRUSHES
from ..ops.ground import find_ground, styled_ground
from ..ops.viewport_tool import ViewportTool
from . import previews

VERSION = update.installed()
BRUSH_ICONS = {"GRASS": "OUTLINER_OB_CURVES", "PATH": "MOD_DYNAMICPAINT", "ERASE": "TRASH", "COLOR": "BRUSHES_ALL"}


def draw_inputs(layout, node_modifier, panel):
    """All modifier inputs of one node panel, as live sliders."""
    column = layout.column()
    column.use_property_split = True
    column.use_property_decorate = False
    if panel == "Wind":
        column.prop(bpy.context.scene.stylized, "wind")
    for name, socket in modifier.sockets(node_modifier):
        if name == panel and socket.name != modifier.TIME:
            column.prop(modifier.slot(node_modifier, socket), "value", text=socket.name)


def draw_sections(layout, node_modifier, panels, prefix, opened=()):
    for panel in panels:
        header, body = layout.panel(f"stylized_{prefix}_{panel}", default_closed=panel not in opened)
        header.label(text=panel)
        if body:
            draw_inputs(body, node_modifier, panel)


def draw_themes(layout, operator, prop, items, active):
    """A grid of theme buttons with colour swatches."""
    grid = layout.grid_flow(columns=2, even_columns=True, align=True, row_major=True)
    icons = {"ORIGINAL": {"icon": "LOOP_BACK"}, "MATCH": {"icon": "EYEDROPPER"}}
    for key, label, _ in items:
        picture = icons.get(key) or {"icon_value": previews.theme_icon(key)}
        setattr(grid.operator(operator, text=label, depress=key == active, **picture), prop, key)


class StylizedPanel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Stylized"


class GroundPanel(StylizedPanel, bpy.types.Panel):
    bl_idname = "STYLIZED_PT_ground"
    bl_label = "Ground"

    def draw(self, context):
        layout, s = self.layout, context.scene.stylized
        if upgrade.needed():
            box = layout.box()
            box.label(text="Made with an older version", icon="INFO")
            box.operator("stylized.scene_upgrade", icon="FILE_REFRESH")
        ground = styled_ground(context)
        active = ground.get("stz_theme") if ground else s.style
        draw_themes(layout, "stylized.grass_style", "style", library.theme_items(), active)
        cover = layout.row()
        cover.scale_y = 1.6
        cover.operator("stylized.ground_cover", icon="OUTLINER_OB_CURVES")
        column = layout.column(align=True)
        row = column.row(align=True)
        row.prop(s, "ground_size")
        row.prop(s, "detail", text="Detail")
        column.operator("stylized.ground_add", icon="MESH_PLANE")
        column.prop(s, "grass_everywhere")


class PaintPanel(StylizedPanel, bpy.types.Panel):
    bl_idname = "STYLIZED_PT_paint"
    bl_label = "Paint"

    @classmethod
    def poll(cls, context):
        return find_ground(context)

    def draw(self, context):
        layout, s = self.layout, context.scene.stylized
        tool = ViewportTool.running
        painting = tool is not None and tool.bl_idname == "STYLIZED_OT_paint"
        grid = layout.grid_flow(columns=2, even_columns=True, align=True, row_major=True)
        grid.scale_y = 1.5
        for key, (label, _, _) in BRUSHES.items():
            active = painting and s.brush == key
            grid.operator("stylized.paint", text=label, icon=BRUSH_ICONS[key], depress=active).brush = key
        column = layout.column(align=True)
        column.prop(s, "radius")
        column.prop(s, "strength")
        if s.brush == "COLOR":
            column.prop(s, "color", text="")
        grid = layout.grid_flow(columns=2, even_columns=True, align=True, row_major=True)
        for layer, label in (("GRASS", "Fill Grass"), ("BARE", "Remove Grass"), ("PATH", "Clear Paths"), ("COLOR", "Clear Color")):
            grid.operator("stylized.ground_fill", text=label).layer = layer


class GrassPanel(StylizedPanel, bpy.types.Panel):
    bl_idname = "STYLIZED_PT_grass"
    bl_label = "Grass Settings"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return find_ground(context)

    def draw(self, context):
        layout = self.layout
        ground = modifier.ground_modifier(find_ground(context))
        panels = ("Grass", "Grass Color", "Ground", "Wind")
        draw_sections(layout, ground, panels, "ground", opened=("Grass", "Grass Color"))


class TreePanel(StylizedPanel, bpy.types.Panel):
    bl_idname = "STYLIZED_PT_trees"
    bl_label = "Trees"

    def draw(self, context):
        layout, s = self.layout, context.scene.stylized
        layout.template_icon_view(s, "tree", show_labels=True, scale=7.0, scale_popup=5.0)
        row = layout.row(align=True)
        row.prop(s, "tree", text="")
        if library.is_user_tree(s.tree):
            row.operator("stylized.preset_delete", text="", icon="TRASH")
        column = layout.column(align=True)
        column.scale_y = 1.4
        tool = ViewportTool.running
        planting = tool is not None and tool.bl_idname == "STYLIZED_OT_plant"
        column.operator("stylized.plant", icon="OUTLINER_OB_FORCE_FIELD", depress=planting)
        column.operator("stylized.tree_add", icon="ADD")
        layout.prop(s, "tree_theme")
        column = layout.column(align=True)
        row = column.row(align=True)
        row.prop(s, "auto_size", toggle=True)
        row.prop(s, "size")
        column.prop(s, "spacing")
        column.prop(s, "size_random")


class TreeSettingsPanel(StylizedPanel, bpy.types.Panel):
    bl_idname = "STYLIZED_PT_tree_settings"
    bl_label = "Tree Settings"

    @classmethod
    def poll(cls, context):
        return modifier.tree_modifier(context.object)

    def draw(self, context):
        layout, tree = self.layout, context.object
        row = layout.split(factor=0.62, align=True)
        row.scale_y = 1.4
        row.prop(context.scene.stylized, "selected_size", text="Size XYZ")
        row.operator("stylized.tree_auto_size", icon="FULLSCREEN_ENTER")
        theme = tree.get("stz_theme", build.ORIGINAL)
        draw_themes(layout, "stylized.tree_theme", "theme", library.tree_theme_items(), theme)
        # The outline wraps every leaf, which hides the colours being edited.
        layout.prop(context.space_data.overlay, "show_outline_selected", text="Selection Outline")
        column = layout.column(align=True)
        column.operator("stylized.tree_preset", icon="PRESET")
        row = column.row(align=True)
        row.operator("stylized.tree_reseed", icon="FILE_REFRESH")
        row.operator("stylized.tree_drop", text="Drop", icon="TRIA_DOWN_BAR")
        column.operator("stylized.preset_save", icon="FILE_TICK")
        panels = (
            "General", "Colors", "Trunk", "Branches", "Secondary Branches", "Foliage", "Leaves", "Ground Blend", "Wind"
        )
        draw_sections(layout, modifier.tree_modifier(tree), panels, "tree")


class MoodPanel(StylizedPanel, bpy.types.Panel):
    bl_idname = "STYLIZED_PT_mood"
    bl_label = "Mood and Wind"

    def draw(self, context):
        column = self.layout.column(align=True)
        for key, settings in mood.MOODS.items():
            column.operator("stylized.mood", text=settings["label"]).mood = key
        self.layout.prop(context.scene.stylized, "wind")


class AddonPanel(StylizedPanel, bpy.types.Panel):
    bl_idname = "STYLIZED_PT_addon"
    bl_label = "Addon"

    def draw(self, _context):
        row = self.layout.row()
        row.label(text=f"Version {VERSION}")
        row.operator("stylized.update", icon="IMPORT")


classes = (GroundPanel, PaintPanel, GrassPanel, TreePanel, TreeSettingsPanel, MoodPanel, AddonPanel)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
