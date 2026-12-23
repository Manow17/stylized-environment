"""Thumbnail icons for the tree presets."""

import bpy.utils.previews

from ..core import library

_icons = None
_items = []  # Blender needs a living reference to dynamic enum strings.


def icon(tree_id):
    """The preview of a tree, or None while it has no thumbnail."""
    global _icons
    if _icons is None:
        _icons = bpy.utils.previews.new()
    if tree_id not in _icons:
        path = library.thumbnail(tree_id)
        if not path.is_file():
            return None
        _icons.load(tree_id, str(path), "IMAGE")
    return _icons[tree_id]


def enum_items(_self, _context):
    _items[:] = [
        (tree_id, label, f"{label} tree", preview.icon_id if (preview := icon(tree_id)) else 0, number)
        for number, (tree_id, (label, _)) in enumerate(library.trees().items())
    ]
    return _items


def forget(tree_id):
    if _icons is not None and tree_id in _icons:
        del _icons[tree_id]


def unregister():
    global _icons
    if _icons is not None:
        bpy.utils.previews.remove(_icons)
        _icons = None
