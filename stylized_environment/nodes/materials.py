"""Shaders. Colours arrive as attributes, so one material serves every ground and tree."""

from ..core import names
from .shared import masks


def _attr(g, name, output="Color"):
    """Read an attribute that may live on the mesh or on the instance."""
    mesh = g.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=name)[output]
    instance = g.node("ShaderNodeAttribute", attribute_type="INSTANCER", attribute_name=name)[output]
    if output == "Color":
        return g.node("ShaderNodeMix", 1.0, mesh, instance, data_type="RGBA", blend_type="ADD").out
    return mesh + instance


def _mesh(g, name, output="Color"):
    return g.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=name)[output]


def _foliage(g, color, translucency, casts_shadow=True):
    """Soft, thin surface lit by the big shape's normal instead of its own.

    Grass casts no shadow: blades shading each other turn flat colour into noise.
    """
    normal = g.normalize(_attr(g, names.SHADE_NORMAL, "Vector"))
    front = g.node("ShaderNodeBsdfDiffuse", color=color, normal=normal)
    back = g.node("ShaderNodeBsdfTranslucent", color=color, normal=normal)
    shader = g.node("ShaderNodeMixShader", translucency, front, back)
    if not casts_shadow:
        is_shadow = g.node("ShaderNodeLightPath")["Is Shadow Ray"]
        shader = g.node("ShaderNodeMixShader", is_shadow, shader, g.node("ShaderNodeBsdfTransparent"))
    g.node("ShaderNodeOutputMaterial", surface=shader)


def build_grass(g):
    along = _mesh(g, names.ALONG, "Factor")
    root = _attr(g, names.ROOT_COLOR)
    color = g.mix(g.scale_color(root, 0.6), root, g.smooth(along, 0.0, 0.45))
    color = g.mix(color, _attr(g, names.TIP_COLOR), g.smooth(along, 0.3, 1.0) * 0.75)
    color = g.scale_color(color, 1.0 + _mesh(g, names.VARY, "Factor") * 0.07)
    _foliage(g, color, 0.3, casts_shadow=False)


def build_leaves(g):
    along = _mesh(g, names.ALONG, "Factor")
    vary = _mesh(g, names.VARY, "Factor")
    color = g.scale_color(_attr(g, names.LEAF_COLOR), 0.8 + along * 0.2 + vary * 0.25)
    _foliage(g, color, 0.25)


def build_ground(g):
    position = g.node("ShaderNodeTexCoord")["Object"]
    grass, path = masks(
        g, position, _mesh(g, names.MASK_GRASS, "Factor"), _mesh(g, names.MASK_PATH, "Factor")
    )
    strokes = g.noise(position * (1.0, 2.2, 1.0), 2.2, 4.0, 0.6)["Factor"]
    streaks = g.noise(position, 0.8, 3.0, 0.55)["Factor"]

    turf = g.scale_color(_mesh(g, names.COL_GRASS), 0.55 + strokes * 0.45)
    soil = g.scale_color(_mesh(g, names.COL_SOIL), 0.75 + strokes * 0.5)
    mud = g.scale_color(_mesh(g, names.COL_PATH), 0.55 + g.smooth(streaks, 0.35, 0.65) * 0.5 + strokes * 0.25)
    color = g.mix(g.mix(soil, turf, grass), mud, path)

    wet = path * g.smooth(streaks, 0.58, 0.42)
    bump = g.node("ShaderNodeBump", strength=0.35, distance=0.08, height=streaks * path + strokes * 0.4)
    shader = g.node(
        "ShaderNodeBsdfPrincipled",
        base_color=color,
        roughness=0.95 - wet * 0.5,
        specular_ior_level=wet * 0.5,
        normal=bump,
    )
    g.node("ShaderNodeOutputMaterial", surface=shader)


def build_bark(g):
    around_x, around_y, height = g.xyz(_mesh(g, names.BARK_COORD, "Vector"))
    ridges = g.noise(g.vec(around_x * 2.2, around_y * 2.2, height * 0.7), 1.0, 3.0, 0.6)["Factor"]
    dabs = g.noise(g.vec(around_x, around_y, height * 2.0), 1.6, 1.0)["Factor"]
    tone = g.smooth(ridges * 0.7 + dabs * 0.4, 0.38, 0.72)
    color = g.mix(_mesh(g, names.BARK_DARK), _mesh(g, names.BARK_LIGHT), tone)

    # Birch style dashes: thin along the trunk, wide around it.
    dashes = g.noise(g.vec(around_x * 0.9, around_y * 0.9, height * 7.0), 1.0, 2.0, 0.6)["Factor"]
    marks = g.smooth(dashes, 0.57, 0.63) * _mesh(g, names.BARK_MARKS, "Factor")
    color = g.mix(color, g.scale_color(_mesh(g, names.BARK_DARK), 0.6), marks)

    # Brushy transition into whatever the tree stands on.
    ground = g.scale_color(_mesh(g, names.BLEND), 0.55 + tone * 0.35)
    amount = _mesh(g, names.BLEND, "Alpha")
    amount = g.smooth(amount + (ridges - 0.5) * 0.9 * g.smooth(amount, 0.0, 0.3), 0.1, 0.85)
    color = g.mix(color, ground, amount)

    bump = g.node("ShaderNodeBump", strength=0.5, distance=0.05, height=ridges)
    shader = g.node(
        "ShaderNodeBsdfPrincipled", base_color=color, roughness=0.9, specular_ior_level=0.15, normal=bump
    )
    g.node("ShaderNodeOutputMaterial", surface=shader)
