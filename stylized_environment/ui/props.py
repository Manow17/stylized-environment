"""Scene settings behind the sidebar."""

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, PointerProperty

from ..core import build, library, modifier, wind
from ..core.surface import BRUSHES
from . import previews


def _tree_size(_self):
    trees = modifier.selected_trees(bpy.context)
    active = bpy.context.object
    return (active if active in trees else trees[0]).scale.z if trees else 1.0


def _set_tree_size(self, size):
    """Every selected tree grows by the same factor."""
    factor = size / (_tree_size(self) or size)
    for tree in modifier.selected_trees(bpy.context):
        build.resize(tree, tree.scale.z * factor)


class StylizedSettings(bpy.types.PropertyGroup):
    tree: EnumProperty(name="Tree", description="Tree preset to add or plant", items=previews.enum_items)
    tree_theme: EnumProperty(name="Theme", description="Colours for new trees", items=library.tree_theme_items())
    auto_size: BoolProperty(
        name="Auto Size", description="Size new trees to the area they stand on. Off: real world size", default=True
    )
    size: FloatProperty(name="Size", description="Size of new trees", default=1, min=0.01, soft_max=5, max=1000)
    selected_size: FloatProperty(
        name="Size", description="Scale the selected trees on X, Y and Z together", min=0.001, soft_max=20, max=100000,
        precision=3, get=_tree_size, set=_set_tree_size,
    )
    size_random: FloatProperty(
        name="Size Variation", description="Random size of planted trees", default=0.2, min=0, max=0.9, subtype="FACTOR"
    )
    spacing: FloatProperty(
        name="Spacing", description="Distance between trees while dragging. Grows with the size of the trees",
        default=4, min=0.2, max=100,
        subtype="DISTANCE",
    )

    style: EnumProperty(name="Grass Theme", items=library.theme_items())
    ground_size: FloatProperty(name="Size", default=20, min=0.1, soft_max=500, max=10000, subtype="DISTANCE")
    detail: FloatProperty(
        name="Paint Detail", description="Smaller means finer brush strokes, but more geometry. Grows with the ground",
        default=0.15, min=0.04, max=5,
    )
    grass_everywhere: BoolProperty(
        name="Grass Everywhere", description="Start covered in grass. Turn off to paint all grass by hand", default=True
    )

    wind: BoolProperty(
        name="Animate Wind", description="Let grass and leaves sway during playback. Costs speed while playing",
        default=False, update=lambda self, _context: wind.sync(self.id_data),
    )

    brush: EnumProperty(name="Brush", items=[(key, label, tip) for key, (label, tip, _) in BRUSHES.items()])
    radius: FloatProperty(name="Radius", default=1, min=0.001, soft_max=50, max=10000, subtype="DISTANCE")
    strength: FloatProperty(name="Strength", default=0.5, min=0.01, max=1, subtype="FACTOR")
    color: FloatVectorProperty(
        name="Color", subtype="COLOR", size=3, min=0, max=1, default=library.to_linear("#7ba23a")[:3]
    )


def register():
    bpy.utils.register_class(StylizedSettings)
    bpy.types.Scene.stylized = PointerProperty(type=StylizedSettings)


def unregister():
    del bpy.types.Scene.stylized
    bpy.utils.unregister_class(StylizedSettings)
