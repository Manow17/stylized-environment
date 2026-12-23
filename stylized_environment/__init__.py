"""Stylized Environment: paint grass and paths, plant painterly trees."""

from . import ops
from .ui import panels, previews, props

modules = (props, ops, panels)


def register():
    for module in modules:
        module.register()


def unregister():
    for module in reversed(modules):
        module.unregister()
    previews.unregister()
