"""Scene settings behind the sidebar."""

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, PointerProperty

from ..core import library
from ..core.surface import BRUSHES
from . import previews


class StylizedSettings(bpy.types.PropertyGroup):
    tree: EnumProperty(name="Tree", description="Tree preset to add or plant", items=previews.enum_items)
    size_random: FloatProperty(
        name="Size Variation", description="Random size of planted trees", default=0.2, min=0, max=0.9, subtype="FACTOR"
    )
    spacing: FloatProperty(
        name="Spacing", description="Distance between trees while dragging", default=4, min=0.2, max=100,
        subtype="DISTANCE",
    )

    style: EnumProperty(
        name="Grass Style", items=[(key, label, "") for key, (label, _) in library.grass_styles().items()]
    )
    ground_size: FloatProperty(name="Size", default=20, min=1, max=500, subtype="DISTANCE")
    detail: FloatProperty(
        name="Paint Detail", description="Mesh spacing. Smaller means finer brush strokes, but more geometry",
        default=0.15, min=0.02, max=5, subtype="DISTANCE",
    )
    grass_everywhere: BoolProperty(
        name="Grass Everywhere", description="Start covered in grass. Turn off to paint all grass by hand", default=True
    )

    brush: EnumProperty(name="Brush", items=[(key, label, tip) for key, (label, tip, _) in BRUSHES.items()])
    radius: FloatProperty(name="Radius", default=1, min=0.05, max=50, subtype="DISTANCE")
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
