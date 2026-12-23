"""The "Stylized" tab in the 3D view sidebar."""

import bpy

from ..core import library, modifier, mood
from ..core.surface import BRUSHES
from ..ops.ground import find_ground
from ..ops.viewport_tool import ViewportTool

BRUSH_ICONS = {"GRASS": "OUTLINER_OB_CURVES", "PATH": "MOD_DYNAMICPAINT", "ERASE": "TRASH", "COLOR": "BRUSHES_ALL"}


def draw_inputs(layout, node_modifier, panel):
    """All modifier inputs of one node panel, as live sliders."""
    column = layout.column()
    column.use_property_split = True
    column.use_property_decorate = False
    for name, socket in modifier.sockets(node_modifier):
        if name == panel:
            column.prop(modifier.slot(node_modifier, socket), "value", text=socket.name)


def draw_sections(layout, node_modifier, panels, prefix, opened=()):
    for panel in panels:
        header, body = layout.panel(f"stylized_{prefix}_{panel}", default_closed=panel not in opened)
        header.label(text=panel)
        if body:
            draw_inputs(body, node_modifier, panel)


class StylizedPanel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Stylized"


class GroundPanel(StylizedPanel, bpy.types.Panel):
    bl_idname = "STYLIZED_PT_ground"
    bl_label = "Ground"

    def draw(self, context):
        layout, s = self.layout, context.scene.stylized
        column = layout.column(align=True)
        column.prop(s, "style", text="")
        row = column.row(align=True)
        row.prop(s, "ground_size")
        row.prop(s, "detail", text="Detail")
        column.prop(s, "grass_everywhere")
        column = layout.column(align=True)
        column.scale_y = 1.3
        column.operator("stylized.ground_add", icon="MESH_PLANE")
        column.operator("stylized.ground_convert", icon="MESH_DATA")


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
        layout.operator_menu_enum("stylized.grass_style", "style", text="Change Style", icon="COLOR")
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
        column = layout.column(align=True)
        column.prop(s, "spacing")
        column.prop(s, "size_random")


class TreeSettingsPanel(StylizedPanel, bpy.types.Panel):
    bl_idname = "STYLIZED_PT_tree_settings"
    bl_label = "Tree Settings"

    @classmethod
    def poll(cls, context):
        return modifier.tree_modifier(context.object)

    def draw(self, context):
        layout = self.layout
        # The outline wraps every leaf, which hides the colours being edited.
        layout.prop(context.space_data.overlay, "show_outline_selected", text="Selection Outline")
        column = layout.column(align=True)
        column.operator_menu_enum("stylized.tree_palette", "palette", icon="COLOR")
        column.operator("stylized.tree_preset", icon="PRESET")
        row = column.row(align=True)
        row.operator("stylized.tree_reseed", icon="FILE_REFRESH")
        row.operator("stylized.tree_drop", text="Drop", icon="TRIA_DOWN_BAR")
        column.operator("stylized.preset_save", icon="FILE_TICK")
        panels = (
            "General", "Colors", "Trunk", "Branches", "Secondary Branches", "Foliage", "Leaves", "Ground Blend", "Wind"
        )
        draw_sections(layout, modifier.tree_modifier(context.object), panels, "tree", opened=("Colors", "Trunk"))


class MoodPanel(StylizedPanel, bpy.types.Panel):
    bl_idname = "STYLIZED_PT_mood"
    bl_label = "Lighting Mood"

    def draw(self, _context):
        column = self.layout.column(align=True)
        for key, settings in mood.MOODS.items():
            column.operator("stylized.mood", text=settings["label"]).mood = key


classes = (GroundPanel, PaintPanel, GrassPanel, TreePanel, TreeSettingsPanel, MoodPanel)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
