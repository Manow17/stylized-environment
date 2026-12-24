"""Wind only costs time while it is animated: the timeline then drives every ground and tree."""

import bpy

from . import modifier


def sync(scene, objects=None):
    """Make objects (default: all of them) follow the scene's wind switch."""
    seconds = f"frame / {scene.render.fps / scene.render.fps_base:g}"
    for obj in objects or bpy.data.objects:
        slot = _time(obj)
        if slot is None:
            continue
        path = slot.path_from_id("value")
        driven = obj.animation_data and any(d.data_path == path for d in obj.animation_data.drivers)
        if scene.stylized.wind and not driven:
            slot.driver_add("value").driver.expression = seconds
        elif driven and not scene.stylized.wind:
            slot.driver_remove("value")
            slot.value = 0.0
            obj.update_tag()


def _time(obj):
    found = modifier.ground_modifier(obj) or modifier.tree_modifier(obj)
    if not found:
        return None
    sockets = (s for panel, s in modifier.sockets(found) if panel == "Wind" and s.name == modifier.TIME)
    return next((modifier.slot(found, s) for s in sockets), None)
