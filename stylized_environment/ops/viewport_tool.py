"""Base for the interactive viewport tools: mouse rays, navigation, drawing, clean exit."""

import blf
import bpy
import gpu
from bpy_extras import view3d_utils
from gpu_extras.batch import batch_for_shader
from mathutils import Matrix, Vector

OVERLAY_REGIONS = {"UI", "TOOLS", "HEADER", "TOOL_HEADER", "ASSET_SHELF", "ASSET_SHELF_HEADER"}
LEAVE_KEYS = {"ESC", "RET", "NUMPAD_ENTER", "RIGHTMOUSE"}


class ViewportTool:
    """Mix into a modal operator. Only one viewport tool runs at a time."""

    running = None
    bl_options = {"REGISTER", "UNDO"}

    # -- For subclasses --

    def start(self, context):
        """Prepare. Return False to abort."""
        return True

    def handle(self, context, event):
        """React to an event over the viewport. Return True when it was used."""
        return False

    def stop(self):
        """Clean up. Also called when the tool gets interrupted."""

    def draw_view(self, context):
        """Draw in 3D space."""

    def draw_screen(self, context):
        """Draw in pixels."""

    # -- Modal plumbing --

    @classmethod
    def poll(cls, context):
        return context.area and context.area.type == "VIEW_3D" and context.mode == "OBJECT"

    def invoke(self, context, _event):
        other = ViewportTool.running
        if other:
            other.stopped = True
        self.area = context.area
        self.region = next(r for r in context.area.regions if r.type == "WINDOW")
        self.mouse = Vector((-1, -1))
        self.hit = None
        self.stopped = False
        if not self.start(context):
            return {"CANCELLED"}
        ViewportTool.running = self
        space = bpy.types.SpaceView3D
        self.handlers = [
            space.draw_handler_add(self._draw, (self.draw_view,), "WINDOW", "POST_VIEW"),
            space.draw_handler_add(self._draw, (self.draw_screen,), "WINDOW", "POST_PIXEL"),
        ]
        context.window_manager.modal_handler_add(self)
        self.area.tag_redraw()
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if self.stopped or not self.area.regions or context.mode != "OBJECT":
            return self._finish()
        try:
            self.mouse = Vector((event.mouse_x - self.region.x, event.mouse_y - self.region.y))
            over_view = self._over_view(event)
            if over_view and event.type in LEAVE_KEYS and event.value == "PRESS":
                return self._finish()
            self.area.tag_redraw()
            used = self.handle(context, event) if over_view or event.value == "RELEASE" else False
            return {"RUNNING_MODAL"} if used else {"PASS_THROUGH"}
        except ReferenceError:  # The object we worked on was deleted or undone.
            return self._finish()

    def cancel(self, _context):
        self._finish()

    def _finish(self):
        for handler in self.handlers:
            bpy.types.SpaceView3D.draw_handler_remove(handler, "WINDOW")
        self.handlers = []
        self.stop()
        if ViewportTool.running is self:
            ViewportTool.running = None
        self.area.tag_redraw()
        return {"FINISHED"}

    def _over_view(self, event):
        """True over the 3D view itself, not over panels, toolbars or other editors."""
        def inside(region):
            return (
                region.x <= event.mouse_x < region.x + region.width
                and region.y <= event.mouse_y < region.y + region.height
            )
        covered = any(inside(r) for r in self.area.regions if r.type in OVERLAY_REGIONS and r.width > 1 and r.height > 1)
        return inside(self.region) and not covered

    def visible_span(self):
        """Left and right pixel of the view that toolbar and sidebar leave free."""
        left, right = 0, self.region.width
        for region in self.area.regions:
            if region.width > 1 and region.type == "TOOLS":
                left = max(left, region.x + region.width - self.region.x)
            elif region.width > 1 and region.type == "UI":
                right = min(right, region.x - self.region.x)
        return (left, right) if right - left > 200 else (0, self.region.width)

    def mouse_ray(self):
        view = self.area.spaces.active.region_3d
        origin = view3d_utils.region_2d_to_origin_3d(self.region, view, self.mouse)
        return origin, view3d_utils.region_2d_to_vector_3d(self.region, view, self.mouse)

    # -- Drawing --

    def _draw(self, draw):
        context = bpy.context
        if context.area == self.area and not self.stopped:
            gpu.state.blend_set("ALPHA")
            try:
                draw(context)
            except ReferenceError:
                self.stopped = True
            gpu.state.blend_set("NONE")

    def draw_circle(self, location, normal, radius, color, width=2.5):
        turn = Vector((0, 0, 1)).rotation_difference(normal).to_matrix().to_4x4()
        matrix = Matrix.Translation(location + normal * radius * 0.03) @ turn
        steps = 64
        points = [matrix @ (Matrix.Rotation(6.28319 * i / steps, 4, "Z") @ Vector((radius, 0, 0))) for i in range(steps + 1)]
        shader = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
        shader.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
        shader.uniform_float("lineWidth", width)
        shader.uniform_float("color", (*color, 0.95))
        batch_for_shader(shader, "LINE_STRIP", {"pos": points}).draw(shader)

    @staticmethod
    def draw_box(x, y, width, height, color):
        corners = [(x, y), (x + width, y), (x + width, y + height), (x, y + height)]
        shader = gpu.shader.from_builtin("UNIFORM_COLOR")
        shader.uniform_float("color", color)
        batch_for_shader(shader, "TRIS", {"pos": corners}, indices=[(0, 1, 2), (0, 2, 3)]).draw(shader)

    def draw_hint(self, title, hint, color):
        """Tool name and shortcuts at the top of the view."""
        scale = bpy.context.preferences.system.ui_scale
        blf.size(0, 15 * scale)
        title_width = blf.dimensions(0, title)[0]
        blf.size(0, 12 * scale)
        hint_width = blf.dimensions(0, hint)[0]
        width = title_width + hint_width + 44 * scale
        x = max(8, (sum(self.visible_span()) - width) / 2)
        y = self.region.height - 100 * scale
        self.draw_box(x, y, width, 32 * scale, (0.05, 0.05, 0.06, 0.75))
        self.draw_text(title, x + 14 * scale, y + 10 * scale, 15, (*color, 1.0))
        self.draw_text(hint, x + title_width + 30 * scale, y + 11 * scale, 12, (0.85, 0.85, 0.85, 1.0))

    @staticmethod
    def draw_text(text, x, y, size, color):
        blf.size(0, size * bpy.context.preferences.system.ui_scale)
        blf.color(0, *color)
        blf.position(0, x, y, 0)
        blf.draw(0, text)
