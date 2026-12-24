"""Building blocks used by several node trees."""

GOLDEN_ANGLE = 2.399963
TAU = 6.283185


def masks(g, position, grass, path):
    """Painted masks with an organic edge. Runs identically in nodes and shaders."""
    edge = (g.noise(position, 1.7, 3.0)["Factor"] - 0.5) * 0.9
    path = g.smooth(path + edge, 0.4, 0.6)
    grass = g.smooth(grass + edge, 0.35, 0.65) * (1.0 - path)
    return grass, path


def wind_inputs(g):
    with g.panel("Wind"):
        return dict(
            strength=g.float("Strength", 0.25, 0.0, 3.0),
            speed=g.float("Speed", 1.0, 0.0, 10.0),
            time=g.float("Time", 0.0, -100000.0, 100000.0, "Driven by the timeline while wind is animated"),
        )


def own_transform(g):
    """The modified object's own world transform."""
    return g.node("GeometryNodeObjectInfo", g.node("GeometryNodeSelfObject"))


def to_world(g, own, direction):
    return g.node("FunctionNodeRotateVector", direction, own["Rotation"]).out


def blade_strip(g, rows):
    """A flat strip from y = 0 to 1 and x = -1 to 1, ready to be bent into a blade or leaf."""
    strip = g.node("GeometryNodeMeshGrid", size_x=2.0, size_y=1.0, vertices_x=2, vertices_y=rows)["Mesh"]
    return g.node("GeometryNodeTransform", strip, translation=(0.0, 0.5, 0.0)).out


def aim(g, direction, spin):
    """Rotation that points Z along `direction` after spinning around Z."""
    aimed = g.node("FunctionNodeAlignRotationToVector", vector=direction, axis="Z")
    turn = g.node("FunctionNodeAxisAngleToRotation", (0.0, 0.0, 1.0), spin)
    return g.node("FunctionNodeRotateRotation", aimed, turn, rotation_space="LOCAL").out


def wind_push(g, position, wind):
    """A soft, travelling gust as a horizontal offset.

    Time is a plain input. It only gets a driver when wind is animated, because
    a scene time node would recalculate everything on every frame.
    """
    strength, speed, time = wind["strength"], wind["speed"], wind["time"]
    gust = g.noise(position + g.vec(time * speed * -1.6), 0.35, 1.0, w=time * speed * 0.4)["Factor"]
    flutter = g.noise(position, 2.5, 0.0, w=time * speed * 1.5)["Factor"] - 0.5
    return g.vec(1.0, 0.35, 0.0) * ((gust - 0.35) * 1.6 + flutter * 0.5) * strength
