"""Operators that keep the addon and older scenes up to date."""

import bpy

from ..core import update, upgrade, wind
from .ground import find_ground, fit_brush
from .viewport_tool import ViewportTool


class Update(bpy.types.Operator):
    """Get the newest version from GitHub and install it"""

    bl_idname = "stylized.update"
    bl_label = "Update Addon"

    def execute(self, context):
        problem = self._blocked()
        if problem:
            self.report({"ERROR"}, problem)
            return {"CANCELLED"}
        try:
            current, newest = update.installed(), update.latest()
            if not update.is_newer(newest, current):
                self.report({"INFO"}, f"You already have the newest version ({current})")
                return {"FINISHED"}
            package = update.download(newest)
        except update.FAILURES as error:
            self.report({"ERROR"}, f"Could not update: {error}")
            return {"CANCELLED"}

        def install():
            update.install(package)

        # Installing replaces this very operator, so it has to finish first.
        bpy.app.timers.register(install, first_interval=0.1)
        self.report({"INFO"}, f"Installing version {newest}")
        return {"FINISHED"}

    @staticmethod
    def _blocked():
        if ViewportTool.running:
            return "Press Esc in the 3D view to finish painting or planting first"
        if not update.repository():
            return "Only an installed addon can update itself"
        if not bpy.app.online_access:
            return "Turn on Preferences > System > Allow Online Access first"
        return None


class SceneUpgrade(bpy.types.Operator):
    """Bring grass and trees from an older version up to date: faster, and sized to their ground"""

    bl_idname = "stylized.scene_upgrade"
    bl_label = "Upgrade Scene"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        count = upgrade.upgrade_all()
        wind.sync(context.scene)
        if find_ground(context):
            fit_brush(context, find_ground(context))
        self.report({"INFO"}, f"Upgraded {count} objects")
        return {"FINISHED"}


classes = (Update, SceneUpgrade)
