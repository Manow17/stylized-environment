"""Thumbnail icons for the tree presets, and colour swatches for the themes."""

import bpy.utils.previews
import numpy as np

from ..core import library

_icons = None
_items = []  # Blender needs a living reference to dynamic enum strings.


def _collection():
    global _icons
    if _icons is None:
        _icons = bpy.utils.previews.new()
    return _icons


def icon(tree_id):
    """The preview of a tree, or None while it has no thumbnail."""
    icons = _collection()
    if tree_id not in icons:
        path = library.thumbnail(tree_id)
        if not path.is_file():
            return None
        icons.load(tree_id, str(path), "IMAGE")
    return icons[tree_id]


def theme_icon(theme_id, size=32):
    """Icon number of a tiny tree crown over grass, in the theme's colours."""
    icons, name = _collection(), f"theme_{theme_id}"
    if name not in icons:
        leaf, grass = ([int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)] + [1.0] for c in library.themes()[theme_id].swatch)
        y, x = np.mgrid[0:size, 0:size] / (size - 1)
        pixels = np.zeros((size, size, 4), np.float32)
        pixels[y < 0.34] = grass
        pixels[(x - 0.5) ** 2 + (y - 0.62) ** 2 < 0.13] = leaf
        swatch = icons.new(name)
        swatch.icon_size = size, size
        swatch.icon_pixels_float.foreach_set(pixels.ravel())
    return icons[name].icon_id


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
