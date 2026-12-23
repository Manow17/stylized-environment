"""Node groups and materials.

Everything is defined in code. The packaged addon ships the result as
`data/nodes.blend`, because appending is instant and building takes seconds.
"""

from pathlib import Path

from ..core import names
from ..core.graph import ensure_group, ensure_material
from . import ground, materials, tree

PREBUILT = Path(__file__).resolve().parent.parent / "data" / "nodes.blend"


def grass_material():
    return ensure_material(names.GRASS_MATERIAL, materials.build_grass, names.GROUP_VERSION)


def ground_material():
    return ensure_material(names.GROUND_MATERIAL, materials.build_ground, names.GROUP_VERSION)


def bark_material():
    return ensure_material(names.BARK_MATERIAL, materials.build_bark, names.GROUP_VERSION)


def leaf_material():
    return ensure_material(names.LEAF_MATERIAL, materials.build_leaves, names.GROUP_VERSION)


def ground_group():
    build = lambda g: ground.build(g, ground_material(), grass_material())
    return ensure_group(names.GROUND_GROUP, build, names.GROUP_VERSION, PREBUILT)


def tree_group():
    build = lambda g: tree.build(g, bark_material(), leaf_material())
    return ensure_group(names.TREE_GROUP, build, names.GROUP_VERSION, PREBUILT)
