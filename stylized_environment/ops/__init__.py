import bpy

from . import ground, paint, plant, trees

classes = (*ground.classes, *trees.classes, *paint.classes, *plant.classes)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
