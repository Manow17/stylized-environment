"""Bring grounds and trees made with older addon versions up to date."""

import bpy

from .. import nodes
from . import build, modifier, names
from .surface import area_scale, world_points


def is_old(group):
    return group.get("stz_name") in names.VERSIONS and group.get("stz_version") != names.VERSIONS[group["stz_name"]]


def needed():
    """True when this file still has something from an older version."""
    return any(group.users and is_old(group) for group in bpy.data.node_groups)


def upgrade(obj):
    """Swap in the current nodes and keep the settings. False when there was nothing to do."""
    is_ground = bool(modifier.ground_modifier(obj))
    found = modifier.ground_modifier(obj) or modifier.tree_modifier(obj)
    if not (found and is_old(found.node_group)):
        return False
    version, kept = found.node_group["stz_version"], modifier.read(found)
    del kept["Materials"]
    if is_ground and version < 2:
        del kept["Grass"]  # The first version had thin, realistic blades.
    if not is_ground and version < 2:  # Fewer, bigger leaves.
        kept["Leaves"]["Density"] *= 0.6
        kept["Leaves"]["Size"] *= 1.25

    found.node_group = nodes.ground_group() if is_ground else nodes.tree_group()
    values = modifier.defaults(found)
    for panel, inputs in kept.items():
        values.setdefault(panel, {}).update(inputs)
    modifier.write(found, values)
    if is_ground:
        build.fit_grass(obj)
    return True


def upgrade_all():
    """Upgrade everything and grow trees that still have their old, fixed size. Returns the count."""
    done = [obj for obj in bpy.data.objects if upgrade(obj)]
    for tree in filter(modifier.tree_modifier, done):
        ground = build.ground_of(tree)
        if ground and 0.5 < tree.scale.z < 2.0:  # Anything else was sized by hand.
            build.resize(tree, tree.scale.z * area_scale(world_points(ground)))
    for group in [g for g in bpy.data.node_groups if is_old(g) and not g.users]:
        bpy.data.node_groups.remove(group)
    return len(done)
