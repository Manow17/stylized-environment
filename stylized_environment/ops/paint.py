"""Paint grass, paths and colour straight onto the ground."""

import bpy
from bpy.props import EnumProperty

from ..core.build import FrozenGround
from ..core.surface import BRUSHES, Canvas
from .ground import find_ground
from .viewport_tool import ViewportTool

NUMBER_KEYS = dict(zip(("ONE", "TWO", "THREE", "FOUR"), BRUSHES))


class Paint(ViewportTool, bpy.types.Operator):
    bl_idname = "stylized.paint"
    bl_label = "Paint Ground"

    brush: EnumProperty(items=[(key, label, tip) for key, (label, tip, _) in BRUSHES.items()])

    @classmethod
    def poll(cls, context):
        return super().poll(context) and find_ground(context)

    @classmethod
    def description(cls, _context, properties):
        return BRUSHES[properties.brush][1]

    def invoke(self, context, event):
        context.scene.stylized.brush = self.brush
        if isinstance(ViewportTool.running, Paint):
            return {"FINISHED"}  # Already painting, so this only switched the brush.
        return super().invoke(context, event)

    def start(self, context):
        ground = find_ground(context)
        ground.select_set(False)
        self.canvas = Canvas(ground)
        self.last = self.frozen = None
        return True

    def stop(self):
        """End the current stroke."""
        self.last = None
        if self.frozen:
            self.frozen.release()
            self.frozen = None

    def handle(self, context, event):
        s = context.scene.stylized
        if event.type == "MOUSEMOVE":
            self.hit = self.canvas.ray(*self.mouse_ray())
            if self.last and self.hit:
                self._stroke(s, event)
            return bool(self.last)
        if event.type == "LEFTMOUSE" and not event.alt:
            self.stop()
            if event.value == "RELEASE":
                return True
            self.hit = self.canvas.ray(*self.mouse_ray())
            if self.hit:
                self.canvas.remember()
                self.frozen = FrozenGround(self.canvas.obj)
                self.last = self.hit[0]
                self._stroke(s, event)
            return True
        if event.value != "PRESS":
            return False
        if event.type == "Z" and event.ctrl:
            self.canvas.undo()
        elif event.type in {"LEFT_BRACKET", "RIGHT_BRACKET"}:
            s.radius *= 1.15 if event.type == "RIGHT_BRACKET" else 1 / 1.15
        elif event.type in {"WHEELUPMOUSE", "WHEELDOWNMOUSE"} and event.shift:
            s.radius *= 1.1 if event.type == "WHEELUPMOUSE" else 1 / 1.1
        elif event.type in NUMBER_KEYS:
            s.brush = NUMBER_KEYS[event.type]
        else:
            return False
        return True

    def _stroke(self, s, event):
        self.canvas.stroke(s.brush, self.last, self.hit[0], s.radius, s.strength, s.color, event.ctrl)
        self.canvas.flush()
        self.last = self.hit[0]

    def draw_view(self, context):
        if self.hit:
            s = context.scene.stylized
            color = tuple(s.color) if s.brush == "COLOR" else BRUSHES[s.brush][2]
            self.draw_circle(self.hit[0], self.hit[1], s.radius, color)

    def draw_screen(self, context):
        label, _, color = BRUSHES[context.scene.stylized.brush]
        hint = "Drag to paint   Ctrl: invert   Shift+Wheel or [ ]: size   1-4: brush   Ctrl+Z: undo   Esc: done"
        self.draw_hint(f"{label} Brush", hint, color)


classes = (Paint,)
