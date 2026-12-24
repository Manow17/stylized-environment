"""The "Stylized Tree" modifier.

Trunk, branches and twigs are plain functions of (index, factor). Anything that
grows on them, like twigs or leaf clumps, evaluates the same function to find
its place, so every slider stays in sync.
"""

from dataclasses import dataclass

from ..core import names
from .foliage import build_crown
from .shared import GOLDEN_ANGLE, own_transform, wind_inputs

CROWN_SHAPES = {"Round": 0.0, "Cone": 1.0, "Column": 2.0, "Umbrella": 3.0}
LEAF_SHAPES = {"Oval": 0.0, "Pointed": 1.0, "Round": 2.0, "Willow": 3.0, "Needle": 4.0}
ROOT_DEPTH = 0.12


@dataclass
class Inputs:
    """All modifier inputs, grouped by panel."""

    seed: object
    trunk: dict
    branches: dict
    twigs: dict
    foliage: dict
    leaves: dict
    colors: dict
    blend: dict
    wind: dict
    materials: dict


def build(g, bark_material, leaf_material):
    g.geometry()
    p = _interface(g, bark_material, leaf_material)
    skeleton = Skeleton(g, p)
    own = own_transform(g)
    blend = GroundBlend(g, p.blend, own)

    wood = g.join(skeleton.trunk_mesh(), skeleton.branch_mesh(), skeleton.twig_mesh())
    wood = _finish_bark(g, p, wood, blend)
    crown = build_crown(g, p, skeleton, own, blend)
    crown = g.switch(p.foliage["show"], None, crown)
    result = g.join(wood, crown)
    g.output(g.forget(result, "_*"))


def _interface(g, bark_material, leaf_material):
    with g.panel("General", closed=False):
        seed = g.int("Seed", 0, 0, 100000, "Changes the whole tree")
    with g.panel("Trunk", closed=False):
        trunk = dict(
            height=g.float("Height", 6.0, 0.1, 60.0, subtype="DISTANCE"),
            width=g.float("Width", 0.5, 0.01, 10.0, "Thickness of the log", "DISTANCE"),
            taper=g.float("Taper", 0.3, 0.0, 2.0, "Width at the top compared to the bottom"),
            lean=g.float("Lean", 0.1, -3.0, 3.0),
            crooked=g.float("Disp. Strength", 0.8, 0.0, 10.0, "How crooked the trunk grows"),
            crooked_scale=g.float("Disp. Scale", 1.6, 0.0, 20.0),
            crooked_seed=g.float("Disp. Seed", 0.0, 0.0, 1000.0),
            flare=g.float("Base Scale", 0.9, 0.0, 6.0, "How far the roots flare out"),
            flare_height=g.float("Base Position", 0.5, 0.01, 10.0, "How high the flare reaches", "DISTANCE"),
            rows=g.int("Resolution Height", 20, 3, 128),
            sides=g.int("Resolution Width", 12, 3, 64),
        )
    with g.panel("Branches"):
        branches = dict(
            count=g.int("Density", 9, 0, 300, "Number of branches"),
            start=g.float("Start From", 0.45, 0.0, 1.0, "Where branches begin on the trunk", "FACTOR"),
            length=g.float("Length", 2.0, 0.0, 30.0, subtype="DISTANCE"),
            width=g.float("Width", 0.5, 0.01, 2.0, "Thickness compared to the trunk"),
            angle=g.float("Angle", 0.35, -1.57, 1.57, "Upwards or downwards growth", "ANGLE"),
            upsweep=g.float("Upsweep", 0.6, -1.57, 1.57, "Extra angle towards the top", "ANGLE"),
            curl=g.float("Curl", 0.15, -2.0, 2.0, "Bend the tips up or let them hang"),
            crooked=g.float("Disp. Strength", 0.5, 0.0, 5.0),
            offset=g.float("Angle Offset", 0.0, -6.2832, 6.2832, subtype="ANGLE"),
            tiers=g.int("Tiers", 0, 0, 30, "Gather branches in layers, like a spruce. 0 turns it off"),
            shape=g.menu("Crown Shape", CROWN_SHAPES, "Overall silhouette of the branches"),
            rows=g.int("Resolution Length", 8, 2, 64),
            sides=g.int("Resolution Width", 7, 3, 32),
            seed=g.int("Seed", 0, 0, 100000),
        )
    with g.panel("Secondary Branches"):
        twigs = dict(
            count=g.int("Density", 3, 0, 40, "Twigs on each branch"),
            start=g.float("Start From", 0.35, 0.0, 1.0, subtype="FACTOR"),
            length=g.float("Length", 0.8, 0.0, 15.0, subtype="DISTANCE"),
            angle=g.float("Angle", 0.8, 0.0, 3.1416, subtype="ANGLE"),
        )
    with g.panel("Foliage"):
        foliage = dict(
            show=g.bool("Leaves", True),
            count=g.int("Clumps per Branch", 2, 0, 20),
            start=g.float("Clumps From", 0.55, 0.0, 1.0, "Where clumps begin on a branch", "FACTOR"),
            size=g.float("Clump Size", 0.85, 0.02, 15.0, subtype="DISTANCE"),
            size_random=g.float("Clump Random", 0.4, 0.0, 1.0, subtype="FACTOR"),
            flatten=g.float("Flatness", 0.8, 0.15, 3.0, "Below 1 squashes clumps, above 1 stretches them"),
            melt=g.int("Smoothing", 2, 0, 12, "Melt neighbouring clumps together"),
            bumps=g.float("Bumpiness", 0.35, 0.0, 2.0),
            fill=g.bool("Fill Inside", True, "Dark inner volume that hides gaps between leaves"),
        )
    with g.panel("Leaves"):
        leaves = dict(
            shape=g.menu("Shape", LEAF_SHAPES),
            density=g.float("Density", 34.0, 0.0, 600.0, "Leaf sprigs per square metre of crown"),
            size=g.float("Size", 0.25, 0.01, 5.0, subtype="DISTANCE"),
            size_random=g.float("Size Random", 0.45, 0.0, 1.0, subtype="FACTOR"),
            droop=g.float("Droop", 0.15, -1.0, 2.0, "Let leaves hang down"),
            fluff=g.float("Fluff", 0.35, 0.0, 3.0, "Push some leaves out of the crown for a ragged outline"),
            preview=g.float("Viewport Amount", 1.0, 0.0, 1.0, subtype="FACTOR"),
        )
    with g.panel("Colors", closed=False):
        colors = dict(
            light=g.color("Leaf Light"),
            dark=g.color("Leaf Dark"),
            accent=g.color("Leaf Accent"),
            accent_amount=g.float("Accent Amount", 0.4, 0.0, 1.0, subtype="FACTOR"),
            bark_light=g.color("Bark Light"),
            bark_dark=g.color("Bark Dark"),
            marks=g.float("Bark Marks", 0.0, 0.0, 1.0, "Dark dashes, like on a birch", "FACTOR"),
        )
    with g.panel("Ground Blend", closed=False):
        blend = dict(
            ground=g.object("Ground", "Surface whose colour fades into the bottom of the tree"),
            fallback=g.color("Fallback Color", tip="Used when the surface below is not a stylized ground"),
            height=g.float("Height", 1.3, 0.0, 20.0, "How far the ground colour climbs up", "DISTANCE"),
            strength=g.float("Strength", 0.85, 0.0, 1.0, subtype="FACTOR"),
        )
    wind = wind_inputs(g)
    with g.panel("Materials"):
        materials = dict(
            bark=g.material("Bark Material", bark_material),
            leaf=g.material("Leaf Material", leaf_material),
        )
    return Inputs(seed, trunk, branches, twigs, foliage, leaves, colors, blend, wind, materials)


class Skeleton:
    """Where every bit of wood is, as functions of an index and a 0-1 factor."""

    def __init__(self, g, p):
        self.g = g
        self.p = p
        self.branch_seed = p.seed * 31 + p.branches["seed"]

    # -- Trunk --

    def trunk_at(self, t):
        g, trunk = self.g, self.p.trunk
        phase = self.p.seed * 7.31 + trunk["crooked_seed"]
        wobble = g.noise(g.vec(phase, 0.0, t * trunk["crooked_scale"]), 1.0, 1.0)["Color"]
        still = g.noise(g.vec(phase, 0.0, 0.0), 1.0, 1.0)["Color"]
        sway = (wobble - still) * (1.0, 1.0, 0.0) * trunk["crooked"] * g.smooth(t, 0.0, 0.5) * trunk["height"] * 0.3
        rise = g.vec(trunk["lean"] * t * t * trunk["height"] * 0.3, 0.0, trunk["height"] * t - ROOT_DEPTH)
        return sway + rise

    def trunk_radius(self, t):
        return self.p.trunk["width"] * 0.5 * self.g.mix(1.0, self.p.trunk["taper"], t)

    def trunk_mesh(self):
        g, trunk = self.g, self.p.trunk
        with g.frame("Trunk"):
            line = self._line(trunk["rows"])
            t = g.attr("_u") ** 1.25
            line = g.move(line, position=self.trunk_at(t))
            line = g.store(line, "_along", t * trunk["height"])
            flare = g.math("EXPONENT", t * trunk["height"] / trunk["flare_height"] * -1.0) * trunk["flare"]
            tip = 1.0 - g.smooth(g.attr("_u"), 0.93, 1.0) * 0.8
            mesh = self._tube(line, trunk["sides"], self.trunk_radius(t) * tip)

            # Roots: the flare bulges in a few directions instead of all around.
            around = g.attr("_around")
            lobes = g.sin(around * 5.0 + self.p.seed) * 0.35 + g.sin(around * 3.0 + self.p.seed * 2.0) * 0.25 + 0.6
            normal = g.node("GeometryNodeInputNormal")["Normal"]
            knots = (g.noise(g.position, 1.3, 2.0)["Factor"] - 0.5) * 0.35
            outwards = normal * (1.0, 1.0, 0.2) * trunk["width"] * 0.5
            return g.move(mesh, offset=outwards * (flare * lobes + knots))

    # -- Branches --

    def crown_profile(self, f):
        """Branch length from the lowest (0) to the highest (1) branch."""
        g = self.g
        round_crown = g.sin(f * 1.9 + 0.95)
        column = g.sin(f * 2.2 + 0.63) * 0.5 + 0.5
        return g.pick(
            self.p.branches["shape"], round_crown, (1.0 - f) * 0.9 + 0.1, column, f * 0.75 + 0.25
        )

    def branch_factor(self, i):
        g, b = self.g, self.p.branches
        jitter = g.random(0.15, 0.85, i, self.branch_seed + 1)
        spread = (i + jitter) / g.max(b["count"], 1.0)
        tiers = g.max(b["tiers"], 1.0)
        layered = ((spread * tiers) // 1.0 + 0.35 + jitter * 0.15) / tiers
        return g.switch(b["tiers"] > 0.5, spread, layered, "FLOAT")

    def branch_root(self, i):
        start = self.p.branches["start"]
        return start + (0.97 - start) * self.branch_factor(i)

    def branch_length(self, i):
        size = self.g.random(0.75, 1.15, i, self.branch_seed + 2)
        return self.p.branches["length"] * size * self.crown_profile(self.branch_factor(i))

    def branch_direction(self, i):
        g, b = self.g, self.p.branches
        around = i * GOLDEN_ANGLE + b["offset"] + self.p.seed * 1.7 + g.random(-0.3, 0.3, i, self.branch_seed + 3)
        pitch = b["angle"] + b["upsweep"] * self.branch_factor(i)
        flat = g.cos(pitch)
        return g.vec(g.cos(around) * flat, g.sin(around) * flat, g.sin(pitch))

    def branch_at(self, i, u):
        g, b = self.g, self.p.branches
        reach = self.branch_length(i) * u
        noise = g.noise(g.vec(i * 3.7 + self.branch_seed, u * 1.8, 0.0), 1.0, 1.0)["Color"] - (0.5, 0.5, 0.5)
        bend = g.vec(z=b["curl"] * u) + noise * b["crooked"] * g.smooth(u, 0.0, 0.6)
        return self.trunk_at(self.branch_root(i)) + (self.branch_direction(i) + bend) * reach

    def branch_radius(self, i, u):
        return self.trunk_radius(self.branch_root(i)) * self.p.branches["width"] * (1.0 - u * 0.78)

    def branch_mesh(self):
        g, b = self.g, self.p.branches
        with g.frame("Branches"):
            lines = self._lines(b["count"], b["rows"])
            i, u = g.attr("_id"), g.attr("_u")
            lines = g.move(lines, position=self.branch_at(i, u))
            lines = g.store(lines, "_along", self.branch_length(i) * u + i * 5.0)
            collar = (1.0 - g.smooth(u, 0.0, 0.18)) * 0.5 + 1.0
            return self._tube(lines, b["sides"], self.branch_radius(i, u) * collar)

    # -- Twigs --

    def twig_parent(self, k):
        """(branch index, position on that branch) for twig k."""
        g, t = self.g, self.p.twigs
        count = g.max(t["count"], 1.0)
        jitter = g.random(0.1, 0.9, k, self.branch_seed + 4)
        return k // count, t["start"] + (1.0 - t["start"]) * (k % count + jitter) / count

    def twig_at(self, k, v):
        g, t = self.g, self.p.twigs
        i, u = self.twig_parent(k)
        forward = self.branch_direction(i)
        side = g.normalize(g.cross(forward, (0.0, 0.0, 1.0)))
        flip = (k % 2.0) * 2.0 - 1.0
        lift = g.vec(z=g.random(-0.15, 0.55, k, self.branch_seed + 5))
        heading = forward * g.cos(t["angle"]) + side * g.sin(t["angle"]) * flip + lift
        reach = t["length"] * self.crown_profile(self.branch_factor(i)) * (1.0 - u * 0.4) * v
        hang = g.vec(z=self.p.branches["curl"] * v)
        return self.branch_at(i, u) + (heading + hang) * reach

    def twig_mesh(self):
        g, t = self.g, self.p.twigs
        with g.frame("Twigs"):
            lines = self._lines(self.p.branches["count"] * t["count"], 5)
            k, v = g.attr("_id"), g.attr("_u")
            i, u = self.twig_parent(k)
            lines = g.move(lines, position=self.twig_at(k, v))
            lines = g.store(lines, "_along", v * t["length"] + k * 3.0)
            return self._tube(lines, 5, self.branch_radius(i, u) * 0.6 * (1.0 - v * 0.7))

    # -- Shared --

    def _line(self, rows):
        g = self.g
        line = g.node("GeometryNodeCurvePrimitiveLine", end=(0.0, 0.0, 1.0))
        line = g.node("GeometryNodeResampleCurve", line, mode="Count", count=rows).out
        return g.store(line, "_u", g.node("GeometryNodeSplineParameter")["Factor"])

    def _lines(self, count, rows):
        """`count` separate lines that know their own index."""
        g = self.g
        points = g.store(g.node("GeometryNodePoints", count), "_id", g.index)
        lines = g.node("GeometryNodeInstanceOnPoints", points, instance=self._line(rows))
        return g.node("GeometryNodeRealizeInstances", lines).out

    def _tube(self, lines, sides, radius):
        g = self.g
        ring = g.node("GeometryNodeCurvePrimitiveCircle", mode="RADIUS", resolution=sides, radius=1.0)["Curve"]
        ring = g.store(ring, "_around", g.index / sides * 6.283185)
        return g.node("GeometryNodeCurveToMesh", lines, ring, radius, fill_caps=True).out


class GroundBlend:
    """Samples the surface below, so the tree can pick up its colour."""

    def __init__(self, g, inputs, own):
        self.g = g
        self.inputs = inputs
        ground = g.node("GeometryNodeObjectInfo", inputs["ground"])
        inverse = g.node("FunctionNodeInvertMatrix", ground["Transform"])["Matrix"]
        self.surface = ground["Geometry"]
        self.ground, self.own = ground, own
        self.to_ground = g.node("FunctionNodeMatrixMultiply", inverse, own["Transform"]).out

    def sample(self, position):
        """(ground colour, blend amount) for a point on the tree. No ground means no blending."""
        g = self.g
        point = g.node("FunctionNodeTransformPoint", position, self.to_ground).out
        color = self._nearest(g.attr(names.SURFACE, "FLOAT_COLOR"), "FLOAT_COLOR", point)
        spot = self._nearest(g.position, "FLOAT_VECTOR", point)
        painted = g.node("FunctionNodeSeparateColor", color["Value"])["Alpha"]
        tone = g.mix(self.inputs["fallback"], color["Value"], painted)
        # Measure in the world and divide by the tree's own size, so the fade grows with the tree.
        below = g.node("FunctionNodeTransformPoint", spot["Value"], self.ground["Transform"]).out
        here = g.node("FunctionNodeTransformPoint", position, self.own["Transform"]).out
        height = g.length(here - below) / g.max(g.xyz(self.own["Scale"])[2], 0.000001)
        fade = g.clamp(1.0 - height / g.max(self.inputs["height"], 0.001)) * self.inputs["strength"]
        amount = g.switch(spot["Is Valid"], 0.0, fade, "FLOAT")
        return tone, amount

    def _nearest(self, value, kind, point):
        return self.g.node(
            "GeometryNodeSampleNearestSurface", self.surface, value=value, sample_position=point, data_type=kind
        )


def _finish_bark(g, p, wood, blend):
    with g.frame("Bark"):
        around = g.attr("_around")
        coord = g.vec(g.cos(around), g.sin(around), g.attr("_along"))
        tone, amount = blend.sample(g.position)
        channels = g.node("FunctionNodeSeparateColor", tone)
        blended = g.node("FunctionNodeCombineColor", channels["Red"], channels["Green"], channels["Blue"], amount)
        wood = g.store(wood, names.BARK_COORD, coord, "FLOAT_VECTOR")
        wood = g.store(wood, names.BARK_LIGHT, p.colors["bark_light"], "FLOAT_COLOR")
        wood = g.store(wood, names.BARK_DARK, p.colors["bark_dark"], "FLOAT_COLOR")
        wood = g.store(wood, names.BARK_MARKS, p.colors["marks"])
        wood = g.store(wood, names.BLEND, blended, "FLOAT_COLOR")
        wood = g.node("GeometryNodeSetShadeSmooth", wood, shade_smooth=True)
        return g.node("GeometryNodeSetMaterial", wood, material=p.materials["bark"]).out
