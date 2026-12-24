"""The "Stylized Ground" modifier: surface colour, sunken paths and scattered grass."""

from ..core import names
from .shared import GOLDEN_ANGLE, TAU, aim, blade_strip, masks, own_transform, to_world, wind_push

BLADES = 6
VARIANTS = 6


def build(g, ground_material, grass_material):
    source = g.geometry()
    with g.panel("Grass", closed=False):
        density = g.float("Density", 34.0, 0.0, 1000.0, "Tufts per square metre")
        length = g.float("Length", 0.46, 0.01, 10.0, "Blade length", "DISTANCE")
        length_random = g.float("Length Random", 0.35, 0.0, 1.0, subtype="FACTOR")
        width = g.float("Width", 0.12, 0.001, 0.5, "Blade width", "DISTANCE")
        spread = g.float("Tuft Spread", 0.2, 0.0, 2.0, "How far blades sit from the tuft centre", "DISTANCE")
        bend = g.float("Bend", 0.4, 0.0, 2.0, "How much each blade curls over")
        flow = g.float("Flow", 0.35, 0.0, 2.0, "How much the whole field leans in swirling directions")
        seed = g.int("Seed", 0, 0, 100000)
        preview = g.float("Viewport Amount", 1.0, 0.0, 1.0, "Share of the grass shown in the viewport", "FACTOR")
    with g.panel("Grass Color", closed=False):
        root = g.color("Color", tip="Main grass colour. The ground below takes it on too")
        tip = g.color("Tip Color")
        patch = g.color("Patch Color", tip="Second grass colour that shows up in soft patches")
        patch_amount = g.float("Patch Amount", 0.5, 0.0, 1.0, subtype="FACTOR")
        patch_scale = g.float("Patch Scale", 0.18, 0.0, 10.0)
    with g.panel("Ground"):
        soil = g.color("Soil Color", tip="Ground colour where no grass grows")
        mud = g.color("Path Color")
        depth = g.float("Path Depth", 0.06, 0.0, 2.0, "How deep paths sink in", "DISTANCE")
    with g.panel("Wind"):
        wind = g.float("Strength", 0.25, 0.0, 3.0)
        speed = g.float("Speed", 1.0, 0.0, 10.0)
    with g.panel("Materials"):
        ground_mat = g.material("Ground Material", ground_material)
        grass_mat = g.material("Grass Material", grass_material)

    own = own_transform(g)

    with g.frame("Surface colour"):
        position = g.position
        tint = g.node("GeometryNodeInputNamedAttribute", names.TINT, data_type="FLOAT_COLOR").out
        tint_amount = g.node("FunctionNodeSeparateColor", tint)["Alpha"]
        patches = g.smooth(g.noise(position, patch_scale, 2.0)["Factor"], 0.42, 0.62) * patch_amount
        grass_color = g.mix(g.mix(root, patch, patches), tint, tint_amount)
        grass, path = masks(g, position, g.attr(names.MASK_GRASS), g.attr(names.MASK_PATH))
        # What trees blend into: the grass as the eye sees it, roots and tips together.
        turf = g.scale_color(g.mix(grass_color, tip, (1.0 - tint_amount) * 0.4), 0.8)
        surface = g.mix(g.mix(soil, turf, grass), mud, path)

        mesh = g.store(source, names.COL_GRASS, grass_color, "FLOAT_COLOR")
        mesh = g.store(mesh, names.COL_SOIL, soil, "FLOAT_COLOR")
        mesh = g.store(mesh, names.COL_PATH, mud, "FLOAT_COLOR")
        mesh = g.store(mesh, names.SURFACE, surface, "FLOAT_COLOR")

    with g.frame("Sink paths"):
        normal = g.node("GeometryNodeInputNormal")["Normal"]
        sunken = g.move(mesh, offset=normal * depth * path * -1.0)
        sunken = g.node("GeometryNodeSetShadeSmooth", sunken, shade_smooth=True).out
        sunken = g.node("GeometryNodeSetMaterial", sunken, material=ground_mat).out

    with g.frame("Scatter grass"):
        in_viewport = g.node("GeometryNodeIsViewport").out
        amount = density * g.switch(in_viewport, 1.0, preview, "FLOAT")
        scatter = g.node(
            "GeometryNodeDistributePointsOnFaces",
            mesh,
            selection=g.attr(names.MASK_GRASS) > 0.02,
            density=amount,
            seed=seed,
        )
        points = g.store(scatter["Points"], names.SHADE_NORMAL, to_world(g, own, scatter["Normal"]), "FLOAT_VECTOR")
        points = g.store(points, "_up", scatter["Normal"], "FLOAT_VECTOR")

        # Masks are evaluated again per tuft, so edges are finer than the mesh.
        spot = g.position
        cover, _ = masks(g, spot, g.attr(names.MASK_GRASS), g.attr(names.MASK_PATH))
        index = g.index
        points = g.node(
            "GeometryNodeDeleteGeometry", points, g.random(0.02, 1.0, index, seed + 1) > cover, domain="POINT"
        ).out

    with g.frame("Colour and place tufts"):
        painted = g.node("GeometryNodeInputNamedAttribute", names.COL_GRASS, data_type="FLOAT_COLOR").out
        lit = g.mix(g.scale_color(painted, 1.6), (1.0, 0.95, 0.6, 1.0), 0.1)
        recolored = g.max(
            g.smooth(g.noise(spot, patch_scale, 2.0)["Factor"], 0.42, 0.62) * patch_amount,
            g.node("FunctionNodeSeparateColor", g.node(
                "GeometryNodeInputNamedAttribute", names.TINT, data_type="FLOAT_COLOR"
            ))["Alpha"],
        )
        # Broad light and dark areas, like big brush washes under the blades.
        wash = g.smooth(g.noise(spot, 0.45, 1.0)["Factor"], 0.3, 0.7) * 0.35 + 0.8
        points = g.store(points, names.ROOT_COLOR, g.scale_color(painted, wash), "FLOAT_COLOR")
        tips = g.scale_color(g.mix(tip, lit, recolored), wash)
        points = g.store(points, names.TIP_COLOR, tips, "FLOAT_COLOR")

        swirl = g.noise(spot, 0.12, 1.0)["Factor"] * TAU * 1.5
        gust = wind_push(g, spot, wind, speed)
        lean = g.vec(g.cos(swirl), g.sin(swirl)) * flow + gust
        direction = g.normalize(g.attr("_up", "FLOAT_VECTOR") + lean)
        spin = swirl + g.random(-1.1, 1.1, index, seed + 2)
        clumps = g.smooth(g.noise(spot, 0.9, 2.0)["Factor"], 0.3, 0.7) * 0.5 + 0.7
        size = length * clumps * (1.0 - length_random * g.random(0.0, 1.0, index, seed + 3)) * (cover * 0.55 + 0.45)
        field = g.node(
            "GeometryNodeInstanceOnPoints",
            points,
            instance=_tufts(g, width / length, spread / length, bend, grass_mat),
            pick_instance=True,
            instance_index=g.random(0.0, VARIANTS - 0.01, index, seed + 4) // 1.0,
            rotation=aim(g, direction, spin),
            scale=size,
        ).out

    g.output(g.join(sunken, field))


def _tufts(g, width, spread, bend, material):
    """A few tuft shapes, one metre tall, as separate instances. Blades mostly bend towards +X."""
    with g.frame("Tuft shapes"):
        blades = g.node("GeometryNodePoints", BLADES * VARIANTS).out
        blades = g.store(blades, "_id", g.index)
        strips = g.node("GeometryNodeInstanceOnPoints", blades, instance=blade_strip(g, 5)).out
        strips = g.node("GeometryNodeRealizeInstances", strips).out

        i = g.attr("_id")
        side, along, _ = g.xyz(g.position)
        angle = i * GOLDEN_ANGLE
        foot = g.vec(g.cos(angle), g.sin(angle)) * spread * g.random(0.1, 1.0, i, 11)
        heading = g.random(-1.2, 1.2, i, 12)
        forward = g.vec(g.cos(heading), g.sin(heading))
        across = g.vec(-g.sin(heading), g.cos(heading))
        height = g.random(0.55, 1.0, i, 13)
        curl = bend * g.random(0.4, 1.3, i, 14) * along * along
        half = width * 0.5 * (1.0 - along ** 1.7)  # Broad like a brush dab, with a clear point.
        shape = foot + forward * height * curl + across * side * half + g.vec(z=height * along * (1.0 - curl * 0.35))

        strips = g.store(strips, names.ALONG, along)
        strips = g.store(strips, names.VARY, g.random(-1.0, 1.0, i, 15))
        strips = g.move(strips, position=shape)
        strips = g.node("GeometryNodeSetMaterial", strips, material=material).out
        return g.node("GeometryNodeSplitToInstances", strips, group_id=g.attr("_id") // BLADES)["Instances"]
