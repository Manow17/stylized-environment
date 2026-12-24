"""Ray casting against scene surfaces, and painting on stylized grounds."""

import numpy as np
from mathutils import Color, Vector
from mathutils.bvhtree import BVHTree

from . import modifier, names

BRUSHES = {
    "GRASS": ("Grass", "Paint grass. Also grows back over paths", (0.45, 0.85, 0.3)),
    "PATH": ("Path", "Paint a clean mud path. Grass moves out of the way", (1.0, 0.72, 0.45)),
    "ERASE": ("Erase", "Back to bare soil", (0.95, 0.35, 0.3)),
    "COLOR": ("Color", "Tint grass and ground with the brush colour", (0.95, 0.8, 0.3)),
}


REFERENCE_SIZE = 20.0  # Grass and trees have their natural size on a ground this wide, in metres.


def world_points(obj, mesh=None):
    mesh = mesh or obj.data
    points = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", points)
    matrix = np.array(obj.matrix_world)
    return points.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]


def area_scale(points):
    """How big things should be on this surface, compared to the reference ground."""
    width, depth = np.ptp(points[:, 0]), np.ptp(points[:, 1])
    return float(np.sqrt(width * depth)) / REFERENCE_SIZE or 1.0


class Surface:
    """A mesh object in world space that rays can hit."""

    def __init__(self, obj, mesh=None):
        self.obj = obj
        mesh = mesh or obj.data
        self.points = world_points(obj, mesh)
        self.scale = area_scale(self.points)
        width, depth, height = np.ptp(self.points, axis=0)
        self.is_flat = height < min(width, depth) / 2  # A field or hills, not a building or a sky dome.
        self.bvh = BVHTree.FromPolygons(self.points.tolist(), [tuple(p.vertices) for p in mesh.polygons])

    def ray(self, origin, direction):
        """(location, normal, distance), or None when the ray misses."""
        location, normal, _, distance = self.bvh.ray_cast(origin, direction)
        if location is None:
            return None
        return location, -normal if normal.dot(direction) > 0 else normal, distance


def scene_surfaces(context):
    """Everything trees can stand on: visible meshes that are not trees themselves."""
    depsgraph = context.evaluated_depsgraph_get()
    surfaces = []
    for obj in context.visible_objects:
        if obj.type != "MESH" or modifier.tree_modifier(obj):
            continue
        mesh = None if modifier.ground_modifier(obj) else obj.evaluated_get(depsgraph).data
        if len((mesh or obj.data).polygons):
            surfaces.append(Surface(obj, mesh))
    return surfaces


def surroundings(surfaces, hit):
    """How big things should be at a hit: judged by its ground, or by the widest field below it."""
    surface, location, _ = hit
    if modifier.ground_modifier(surface.obj):
        return surface.scale
    down = Vector((0, 0, -1))
    fields = [s.scale for s in surfaces if s.is_flat and (s is surface or s.ray(location, down))]
    return max(fields, default=surface.scale)


def cast(surfaces, origin, direction):
    """Closest hit as (surface, location, normal), or None."""
    hits = [(surface, surface.ray(origin, direction)) for surface in surfaces]
    hits = [(surface, *hit) for surface, hit in hits if hit]
    return min(hits, key=lambda h: h[3])[:3] if hits else None


def drop(surfaces, location):
    """Closest surface straight below or above a location."""
    point = Vector(location)
    down = cast(surfaces, point + Vector((0, 0, 0.5)), Vector((0, 0, -1)))
    return down or cast(surfaces, point, Vector((0, 0, 1)))


class Canvas(Surface):
    """Paints the grass, path and colour layers of a stylized ground."""

    def __init__(self, obj):
        super().__init__(obj)
        self.grass = self._read(names.MASK_GRASS, "value", 1)
        self.path = self._read(names.MASK_PATH, "value", 1)
        self.tint = self._read(names.TINT, "color", 4)
        self.history = []

    def _read(self, name, field, size):
        data = np.empty(len(self.obj.data.vertices) * size, np.float32)
        self.obj.data.attributes[name].data.foreach_get(field, data)
        return data.reshape(-1, size) if size > 1 else data

    def flush(self):
        """Send the layers to the mesh, which updates the grass live."""
        attributes = self.obj.data.attributes
        attributes[names.MASK_GRASS].data.foreach_set("value", self.grass)
        attributes[names.MASK_PATH].data.foreach_set("value", self.path)
        attributes[names.TINT].data.foreach_set("color", self.tint.ravel())
        self.obj.data.update_tag()

    def remember(self):
        self.history = [*self.history[-29:], (self.grass.copy(), self.path.copy(), self.tint.copy())]

    def undo(self):
        if self.history:
            self.grass, self.path, self.tint = self.history.pop()
            self.flush()

    def stroke(self, brush, start, end, radius, strength, color=(1, 1, 1), invert=False):
        """Paint a continuous line of dabs between two world positions."""
        start, end = np.array(start), np.array(end)
        steps = max(1, int(np.linalg.norm(end - start) / (radius * 0.3)))
        for step in range(1, steps + 1):
            self.dab(brush, start + (end - start) * step / steps, radius, strength, color, invert)

    def dab(self, brush, center, radius, strength, color=(1, 1, 1), invert=False):
        distance = np.linalg.norm(self.points - center, axis=1) / radius
        near = np.flatnonzero(distance < 1.0)
        amount = ((1.0 - distance[near] ** 2) ** 2 * strength).astype(np.float32)
        grass, path = self.grass[near], self.path[near]
        if brush == "GRASS":
            grass += -amount if invert else amount
            path -= 0 if invert else amount
        elif brush == "PATH":
            path += -amount if invert else amount
        elif brush == "ERASE":
            grass -= amount
            path -= amount
        elif brush == "COLOR":
            self._tint(near, amount, color, invert)
        self.grass[near], self.path[near] = grass.clip(0, 1), path.clip(0, 1)

    def _tint(self, near, amount, color, invert):
        tint = self.tint[near]
        if invert:
            tint[:, 3] -= amount
        else:
            # Fresh spots take the colour at once, painted spots blend towards it.
            blend = np.where(tint[:, 3] < 0.01, 1.0, amount)[:, None]
            tint[:, :3] += (np.array(Color(color), np.float32) - tint[:, :3]) * blend
            tint[:, 3] += amount
        self.tint[near] = tint.clip(0, 1)
