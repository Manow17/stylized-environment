"""Leaf crowns: melted clumps covered in small leaf sprigs."""

from ..core import names
from .shared import GOLDEN_ANGLE, TAU, aim, blade_strip, to_world, wind_push

SPRIG_LEAVES = 6
SPRIG_VARIANTS = 5


def build_crown(g, p, skeleton, own, blend):
    hull = _hull(g, p, skeleton)
    leaves = _scatter_leaves(g, p, hull, own, blend)
    core = _core(g, p, hull, own, blend)
    return g.join(leaves, g.switch(p.foliage["fill"], None, core))


def _hull(g, p, skeleton):
    """Spheres along the branches, melted into one soft volume."""
    f = p.foliage
    seed = skeleton.branch_seed
    branches, twigs = p.branches["count"], p.twigs["count"]
    with g.frame("Clumps"):
        j = g.index
        count = g.max(f["count"], 1.0)
        i = j // count
        u = f["start"] + (1.0 - f["start"]) * (j % count + 1.0) / count
        fullness = skeleton.crown_profile(skeleton.branch_factor(i)) * 0.6 + 0.4
        on_branches = g.node("GeometryNodePoints", branches * f["count"], skeleton.branch_at(i, u)).out
        thinning = g.pick(p.branches["shape"], 0.35, 0.8, 0.35, 0.35)  # Cones thin out into skirts.
        on_branches = g.store(on_branches, "_size", fullness * (1.15 - u * thinning))

        k = g.index
        parent, _ = skeleton.twig_parent(k)
        fullness = skeleton.crown_profile(skeleton.branch_factor(parent)) * 0.6 + 0.4
        on_twigs = g.node("GeometryNodePoints", branches * twigs, skeleton.twig_at(k, 1.0)).out
        on_twigs = g.store(on_twigs, "_size", fullness * 0.75)

        # The top gets its own clumps. Cones end in a slim tip.
        top_size = g.pick(p.branches["shape"], 0.95, 0.6, 0.65, 0.7)
        step = g.index
        rise = g.vec(z=step * f["size"] * top_size * f["flatten"] * 0.75)
        top = g.node("GeometryNodePoints", 3, skeleton.trunk_at(1.0) + rise).out
        top = g.store(top, "_size", top_size * (1.0 - step * 0.3))

        clumps = g.join(on_branches, on_twigs, top)
        size = g.attr("_size") * f["size"] * (1.0 - f["size_random"] * g.random(0.0, 0.8, g.index, seed + 20))

        # Squash space, melt spheres, then stretch back: that gives flat or tall clumps.
        voxel = g.max(f["size"] * 0.23, 0.03)
        clumps = g.move(clumps, position=g.position / g.vec(1.0, 1.0, f["flatten"]))
        grid = g.node("GeometryNodePointsToSDFGrid", clumps, radius=g.max(size, voxel * 1.6), voxel_size=voxel)
        grid = g.node("GeometryNodeSDFGridMean", grid, width=1, iterations=f["melt"])
        hull = g.node("GeometryNodeGridToMesh", grid).out
        hull = g.move(hull, position=g.position * g.vec(1.0, 1.0, f["flatten"]))
        lumps = g.noise(g.position + g.vec(seed * 3.1), 1.1 / f["size"], 2.0, 0.55)["Factor"] - 0.5
        normal = g.node("GeometryNodeInputNormal")["Normal"]
        hull = g.move(hull, offset=normal * lumps * f["bumps"] * f["size"] * 1.6)
        return g.node("GeometryNodeSetShadeSmooth", hull, shade_smooth=True).out


def _paint(g, p, hull, position, normal, blend):
    """Leaf colour from light, height, soft noise and the ground below."""
    c = p.colors
    box = g.node("GeometryNodeBoundBox", hull)
    low, high = g.xyz(box["Min"])[2], g.xyz(box["Max"])[2]
    height = (g.xyz(position)[2] - low) / g.max(high - low, 0.01)
    dapple = g.noise(position + g.vec(p.seed * 2.3), 1.0 / p.foliage["size"], 2.0)["Factor"]
    light = g.xyz(normal)[2] * 0.32 + 0.3 + height * 0.3 + (dapple - 0.5) * 0.7
    color = g.mix(c["dark"], c["light"], g.smooth(light, 0.12, 0.78))
    patches = g.noise(position + g.vec(p.seed * 5.9, 40.0), 0.8 / p.foliage["size"], 2.0)["Factor"]
    color = g.mix(color, c["accent"], g.smooth(patches, 0.5, 0.64) * c["accent_amount"])
    tone, amount = blend.sample(position)
    return g.mix(color, tone, g.smooth(amount, 0.0, 1.0) * 0.8)


def _scatter_leaves(g, p, hull, own, blend):
    leaf = p.leaves
    seed = p.seed * 13
    with g.frame("Scatter leaves"):
        in_viewport = g.node("GeometryNodeIsViewport").out
        amount = leaf["density"] * g.switch(in_viewport, 1.0, leaf["preview"], "FLOAT")
        scatter = g.node("GeometryNodeDistributePointsOnFaces", hull, density=amount, seed=seed + 1)
        points = g.store(scatter["Points"], "_up", scatter["Normal"], "FLOAT_VECTOR")
        normal = g.attr("_up", "FLOAT_VECTOR")
        points = g.store(points, names.LEAF_COLOR, _paint(g, p, hull, g.position, normal, blend), "FLOAT_COLOR")
        points = g.store(points, names.SHADE_NORMAL, to_world(g, own, normal), "FLOAT_VECTOR")

        index = g.index
        push = g.random(-0.4, 1.0, index, seed + 2) * leaf["fluff"] * leaf["size"]
        points = g.move(points, offset=normal * push)
        messy = g.random((-0.4, -0.4, -0.4), (0.4, 0.4, 0.4), index, seed + 3)
        gust = wind_push(g, g.position, p.wind)
        heading = g.normalize(normal + messy + gust - g.vec(z=leaf["droop"]))
        size = leaf["size"] * (1.0 - leaf["size_random"] * g.random(0.0, 1.0, index, seed + 4))
        leaves = g.node(
            "GeometryNodeInstanceOnPoints",
            points,
            instance=_sprigs(g, p),
            pick_instance=True,
            instance_index=g.random(0.0, SPRIG_VARIANTS - 0.01, index, seed + 5) // 1.0,
            rotation=aim(g, heading, g.random(0.0, TAU, index, seed + 6)),
            scale=size,
        )
        return g.pack(leaves)


def _core(g, p, hull, own, blend):
    """Dark volume just below the leaves. Keeps the crown dense without extra leaves."""
    with g.frame("Inner volume"):
        normal = g.node("GeometryNodeInputNormal")["Normal"]
        color = g.scale_color(_paint(g, p, hull, g.position, normal, blend), 0.6)
        core = g.store(hull, names.LEAF_COLOR, color, "FLOAT_COLOR")
        core = g.store(core, names.SHADE_NORMAL, to_world(g, own, normal), "FLOAT_VECTOR")
        core = g.move(core, offset=normal * p.leaves["size"] * -0.35)
        return g.node("GeometryNodeSetMaterial", core, material=p.materials["leaf"]).out


def _sprigs(g, p):
    """Small fans of leaves, one metre long, as separate instances."""
    with g.frame("Leaf sprigs"):
        shape = p.leaves["shape"]
        slimness = g.pick(shape, 0.27, 0.24, 0.42, 0.11, 0.05)
        belly = g.pick(shape, 0.8, 0.62, 1.0, 0.75, 0.6)
        softness = g.pick(shape, 0.85, 1.25, 0.55, 0.9, 0.6)

        leaves = g.store(g.node("GeometryNodePoints", SPRIG_LEAVES * SPRIG_VARIANTS), "_id", g.index)
        strips = g.node("GeometryNodeInstanceOnPoints", leaves, instance=blade_strip(g, 4))
        strips = g.node("GeometryNodeRealizeInstances", strips).out

        i = g.attr("_id")
        side, along, _ = g.xyz(g.position)
        around = i * GOLDEN_ANGLE + g.random(-0.4, 0.4, i, 21)
        tilt = g.random(0.45, 1.5, i, 22)
        out = g.vec(g.cos(around), g.sin(around))
        heading = out * g.sin(tilt) + g.vec(z=g.cos(tilt))
        across = g.vec(-g.sin(around), g.cos(around))
        outline = g.sin(along ** belly * 3.14159) ** softness * slimness
        reach = g.random(0.65, 1.0, i, 23)
        shape = out * 0.25 + (heading * along + across * side * outline - g.vec(z=along * along * 0.25)) * reach

        strips = g.store(strips, names.ALONG, along)
        strips = g.store(strips, names.VARY, g.random(-1.0, 1.0, i, 24))
        strips = g.node("GeometryNodeMergeByDistance", g.move(strips, position=shape), distance=0.00001).out
        strips = g.node("GeometryNodeSetMaterial", strips, material=p.materials["leaf"]).out
        return g.node("GeometryNodeSplitToInstances", strips, group_id=g.attr("_id") // SPRIG_LEAVES)["Instances"]
