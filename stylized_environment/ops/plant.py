"""Plant trees by clicking, with a bar of presets along the bottom of the view."""

import random

import bpy
import gpu
import numpy as np
from gpu_extras.batch import batch_for_shader

from ..core import library
from ..core.surface import cast, scene_surfaces
from ..ui import previews
from .trees import fitting_size, place_tree
from .viewport_tool import ViewportTool

GREEN = (0.55, 0.9, 0.4)


class PresetBar:
    """A strip of tree thumbnails. Positions are in region pixels."""

    GAP = 6

    def __init__(self):
        self.ids = list(library.trees())
        self.textures = {tree_id: self._texture(tree_id) for tree_id in self.ids}

    @staticmethod
    def _texture(tree_id):
        preview = previews.icon(tree_id)
        if preview is None or not preview.image_size[0]:
            return None
        # Copy in one go: indexing a preview fetches the whole image for every single value.
        pixels = np.empty(preview.image_size[0] * preview.image_size[1] * 4, np.float32)
        preview.image_pixels_float.foreach_get(pixels)
        data = gpu.types.Buffer("FLOAT", len(pixels), pixels)
        return gpu.types.GPUTexture(tuple(preview.image_size), format="RGBA16F", data=data)

    def cells(self, span):
        """List (tree id, x, y, size) for every thumbnail, in even rows that fit the span."""
        scale = bpy.context.preferences.system.ui_scale
        left, right = span
        room = right - left - 40 * scale
        size = min(84 * scale, max(56 * scale, room / len(self.ids) - self.GAP))
        step = size + self.GAP
        rows = -(-len(self.ids) // max(1, int(room // step)))
        columns = -(-len(self.ids) // rows)
        cells = []
        for number, tree_id in enumerate(self.ids):
            row, column = divmod(number, columns)
            in_row = min(columns, len(self.ids) - row * columns)
            start = (left + right - in_row * step + self.GAP) / 2
            cells.append((tree_id, start + column * step, 24 * scale + (rows - 1 - row) * step, size))
        return cells

    def bounds(self, span, margin=10):
        """(left, bottom, right, top) of the whole bar."""
        cells = self.cells(span)
        size = cells[0][3] + margin
        xs, ys = [c[1] for c in cells], [c[2] for c in cells]
        return min(xs) - margin, min(ys) - margin, max(xs) + size, max(ys) + size

    def pick(self, span, mouse):
        """(over the bar, tree id under the mouse)"""
        left, _, right, top = self.bounds(span)
        hovered = next(
            (i for i, x, y, size in self.cells(span) if x <= mouse.x < x + size and y <= mouse.y < y + size), None
        )
        return left <= mouse.x <= right and mouse.y <= top, hovered


class Plant(ViewportTool, bpy.types.Operator):
    """Click or drag in the view to plant trees. Pick them from the bar at the bottom"""

    bl_idname = "stylized.plant"
    bl_label = "Plant Trees"

    def start(self, context):
        self.surfaces = scene_surfaces(context)
        if not self.surfaces:
            self.report({"ERROR"}, "Add a ground first, so trees have something to stand on")
            return False
        self.bar = PresetBar()
        self.planted = []
        self.last = None
        self.over_bar, self.hovered = False, None
        return True

    def handle(self, context, event):
        s = context.scene.stylized
        if event.type == "MOUSEMOVE":
            self.over_bar, self.hovered = self.bar.pick(self.visible_span(), self.mouse)
            self.hit = None if self.over_bar else cast(self.surfaces, *self.mouse_ray())
            if self.last and self.hit and (self.hit[1] - self.last).length >= self._spacing(context):
                self._plant(context)
            return bool(self.last)
        if event.type == "LEFTMOUSE" and not event.alt:
            if event.value == "RELEASE":
                self.last = None
                return True
            self.over_bar, self.hovered = self.bar.pick(self.visible_span(), self.mouse)
            if self.over_bar:
                if self.hovered:
                    s.tree = self.hovered
                return True
            self.hit = cast(self.surfaces, *self.mouse_ray())
            if self.hit:
                self._plant(context)
            return True
        if event.type == "Z" and event.ctrl and event.value == "PRESS":
            if self.planted:
                tree = self.planted.pop()
                mesh = tree.data
                bpy.data.objects.remove(tree)
                bpy.data.meshes.remove(mesh)
            return True
        return False

    def _spacing(self, context):
        """Bigger trees need more room."""
        return context.scene.stylized.spacing * fitting_size(context, self.surfaces, self.hit)

    def _plant(self, context):
        spread = context.scene.stylized.size_random
        variation = random.uniform(1 - spread, 1 + spread)
        self.planted.append(place_tree(context, self.surfaces, self.hit, variation=variation))
        self.last = self.hit[1]

    def draw_view(self, context):
        if self.hit:
            radius = self._spacing(context) / 2
            self.draw_circle(self.hit[1], self.hit[2], radius, GREEN)
            self.draw_circle(self.hit[1], self.hit[2], radius * 0.06, GREEN)

    def draw_screen(self, context):
        chosen = context.scene.stylized.tree
        labels = library.trees()
        span = self.visible_span()
        left, bottom, right, top = self.bar.bounds(span)
        self.draw_box(left, bottom, right - left, top - bottom, (0.05, 0.05, 0.06, 0.8))
        for tree_id, x, y, size in self.bar.cells(span):
            active = tree_id == chosen
            if active:
                self.draw_box(x - 2, y - 2, size + 4, size + 4, (*GREEN, 0.9))
            glow = 0.32 if tree_id == self.hovered else 0.2
            self.draw_box(x, y, size, size, (glow, glow, glow * 1.05, 1.0))
            self._thumbnail(self.bar.textures[tree_id], x, y, size)
        named = self.hovered or chosen
        self.draw_text(labels[named][0], left + 10, top + 8, 14, (1, 1, 1, 1))
        hint = "Click or drag to plant   Pick a tree below   Ctrl+Z: remove last   Esc: done"
        self.draw_hint("Plant Trees", hint, GREEN)

    @staticmethod
    def _thumbnail(texture, x, y, size):
        if texture is None:
            return
        shader = gpu.shader.from_builtin("IMAGE")
        corners = [(x, y), (x + size, y), (x + size, y + size), (x, y + size)]
        batch = batch_for_shader(
            shader, "TRIS", {"pos": corners, "texCoord": [(0, 0), (1, 0), (1, 1), (0, 1)]}, indices=[(0, 1, 2), (0, 2, 3)]
        )
        shader.uniform_sampler("image", texture)
        batch.draw(shader)


classes = (Plant,)
