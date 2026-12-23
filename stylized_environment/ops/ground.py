"""Operators that create and restyle grounds."""

import bmesh
import bpy
from bpy.props import EnumProperty

from ..core import build, library, modifier
from ..core.surface import Canvas

MAX_VERTICES = 400_000
FILLS = {
    "GRASS": ("Fill Grass", "Cover the whole ground in grass"),
    "BARE": ("Remove Grass", "Clear all grass, then paint it where you want it"),
    "PATH": ("Clear Paths", "Remove every path"),
    "COLOR": ("Clear Color", "Remove all painted colour"),
}


def find_ground(context):
    """The active ground, or the only sensible one in the scene."""
    if modifier.ground_modifier(context.object):
        return context.object
    tree = modifier.tree_modifier(context.object)
    if tree:
        ground = modifier.read(tree, {"Ground Blend"})["Ground Blend"]["Ground"]
        if modifier.ground_modifier(ground):
            return ground
    return next((o for o in context.visible_objects if modifier.ground_modifier(o)), None)


def make_active(context, obj, select=True):
    """Focus one object. Grounds stay unselected, or the outline would cover every blade of grass."""
    for other in context.selected_objects:
        other.select_set(False)
    obj.select_set(select)
    context.view_layer.objects.active = obj


class GroundAdd(bpy.types.Operator):
    """Add a plane that is ready for grass, paths and trees"""

    bl_idname = "stylized.ground_add"
    bl_label = "Add Ground"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        s = context.scene.stylized
        ground = build.new_ground(
            context.collection, s.ground_size, s.detail, s.style, s.grass_everywhere, context.scene.cursor.location
        )
        make_active(context, ground, select=False)
        return {"FINISHED"}


class GroundConvert(bpy.types.Operator):
    """Turn the selected mesh, like a sculpted terrain, into a stylized ground. Adds geometry if it is too coarse to paint on"""

    bl_idname = "stylized.ground_convert"
    bl_label = "Use Selected Mesh"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = context.object
        return (
            obj and obj.type == "MESH" and obj.mode == "OBJECT"
            and not modifier.ground_modifier(obj) and not modifier.tree_modifier(obj)
        )

    def execute(self, context):
        s, obj = context.scene.stylized, context.object
        if not obj.data.polygons:
            self.report({"ERROR"}, "This mesh has no faces to grow grass on")
            return {"CANCELLED"}
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        if not self._refine(obj, s.detail):
            self.report({"WARNING"}, "Paint Detail is very fine for this mesh, so strokes will be softer")
        build.make_ground(obj, s.style, s.grass_everywhere)
        make_active(context, obj, select=False)
        return {"FINISHED"}

    @staticmethod
    def _refine(obj, spacing):
        """Subdivide until edges are short enough to paint on. False when the limit was hit."""
        mesh = bmesh.new()
        mesh.from_mesh(obj.data)
        scale = max(obj.matrix_world.to_scale())
        while True:
            long_edges = [e for e in mesh.edges if e.calc_length() * scale > spacing * 1.5]
            fits = len(mesh.verts) + len(long_edges) * 2 < MAX_VERTICES
            if not long_edges or not fits:
                break
            bmesh.ops.subdivide_edges(mesh, edges=long_edges, cuts=1, use_grid_fill=True)
        mesh.to_mesh(obj.data)
        mesh.free()
        return fits


class GroundFill(bpy.types.Operator):
    """Fill or clear a whole paint layer"""

    bl_idname = "stylized.ground_fill"
    bl_label = "Fill Ground"
    bl_options = {"REGISTER", "UNDO"}

    layer: EnumProperty(items=[(key, label, tip) for key, (label, tip) in FILLS.items()])

    @classmethod
    def poll(cls, context):
        return find_ground(context)

    @classmethod
    def description(cls, _context, properties):
        return FILLS[properties.layer][1]

    def execute(self, context):
        canvas = Canvas(find_ground(context))
        if self.layer in {"GRASS", "BARE"}:
            canvas.grass[:] = self.layer == "GRASS"
        elif self.layer == "PATH":
            canvas.path[:] = 0
        else:
            canvas.tint[:] = 0
        canvas.flush()
        return {"FINISHED"}


class GrassStyle(bpy.types.Operator):
    """Recolour the ground and its grass with the chosen style"""

    bl_idname = "stylized.grass_style"
    bl_label = "Apply Grass Style"
    bl_options = {"REGISTER", "UNDO"}

    style: EnumProperty(items=[(key, label, "") for key, (label, _) in library.grass_styles().items()])

    @classmethod
    def poll(cls, context):
        return find_ground(context)

    def execute(self, context):
        modifier.write(modifier.ground_modifier(find_ground(context)), library.grass_styles()[self.style][1])
        context.scene.stylized.style = self.style
        return {"FINISHED"}


classes = (GroundAdd, GroundConvert, GroundFill, GrassStyle)
