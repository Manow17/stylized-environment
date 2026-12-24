"""A tiny DSL for writing node trees as readable Python maths.

    g = Graph(tree)
    height = g.float("Height", 4.0, 0.0, 20.0)
    top = g.vec(0, 0, height * 0.5)

Works for geometry node groups and for shader trees alike.
"""

from contextlib import contextmanager

import bpy

VECTOR_TYPES = {"VECTOR", "RGBA", "ROTATION"}
_BASE_PROPS = set(bpy.types.Node.bl_rna.properties.keys())


class Sock:
    """An output socket that supports arithmetic."""

    __slots__ = ("g", "socket")

    def __init__(self, g, socket):
        self.g = g
        self.socket = socket

    @property
    def is_vector(self):
        return self.socket.type in VECTOR_TYPES

    def __add__(self, other):
        return self.g.math("ADD", self, other)

    def __radd__(self, other):
        return self.g.math("ADD", other, self)

    def __sub__(self, other):
        return self.g.math("SUBTRACT", self, other)

    def __rsub__(self, other):
        return self.g.math("SUBTRACT", other, self)

    def __mul__(self, other):
        return self.g.math("MULTIPLY", self, other)

    def __rmul__(self, other):
        return self.g.math("MULTIPLY", other, self)

    def __truediv__(self, other):
        return self.g.math("DIVIDE", self, other)

    def __rtruediv__(self, other):
        return self.g.math("DIVIDE", other, self)

    def __pow__(self, other):
        return self.g.math("POWER", self, other)

    def __mod__(self, other):
        return self.g.math("FLOORED_MODULO", self, other)

    def __floordiv__(self, other):
        return self.g.math("FLOOR", self.g.math("DIVIDE", self, other))

    def __neg__(self):
        return self * -1.0

    def __gt__(self, other):
        return self.g.math("GREATER_THAN", self, other)

    def __lt__(self, other):
        return self.g.math("LESS_THAN", self, other)


class NodeRef:
    """A created node. `ref["Name"]` picks an output, `ref.out` the first one."""

    __slots__ = ("g", "node")

    def __init__(self, g, node):
        self.g = g
        self.node = node

    def __getitem__(self, name):
        for socket in self.node.outputs:
            if socket.enabled and socket.name == name:
                return Sock(self.g, socket)
        raise KeyError(f"{self.node.bl_idname} has no output {name!r}")

    @property
    def out(self):
        return Sock(self.g, next(s for s in self.node.outputs if s.enabled))


def _is_vector(value):
    if isinstance(value, Sock):
        return value.is_vector
    return isinstance(value, (tuple, list))


def _key(value):
    """Hashable identity of a node input: the linked socket or the constant."""
    if isinstance(value, NodeRef):
        value = value.out
    if isinstance(value, Sock):
        return value.socket.node.name, value.socket.identifier
    return repr(value)


class Graph:
    def __init__(self, tree):
        self.tree = tree
        self._panel = None
        self._frame = None
        self._group_input = None
        self._made = {}

    # -- Interface ---------------------------------------------------------

    @contextmanager
    def panel(self, name, closed=True):
        self._panel = self.tree.interface.new_panel(name, default_closed=closed)
        yield
        self._panel = None

    @contextmanager
    def frame(self, label):
        """Groups the nodes created inside, so the tree stays readable."""
        previous, self._frame = self._frame, self.tree.nodes.new("NodeFrame")
        self._frame.label = label
        yield
        self._frame = previous

    def _input(self, name, kind, default=None, low=None, high=None, tip="", subtype=None):
        socket = self.tree.interface.new_socket(
            name, in_out="INPUT", socket_type=f"NodeSocket{kind}", parent=self._panel, description=tip
        )
        if subtype:
            socket.subtype = subtype
        if low is not None:
            socket.min_value = low
        if high is not None:
            socket.max_value = high
        if default is not None:
            socket.default_value = default
        if self._group_input is None:
            self._group_input = self.tree.nodes.new("NodeGroupInput")
        outputs = self._group_input.outputs
        return Sock(self, next(s for s in outputs if s.identifier == socket.identifier))

    def geometry(self, name="Geometry"):
        return self._input(name, "Geometry")

    def float(self, name, default, low=0.0, high=100.0, tip="", subtype=None):
        return self._input(name, "Float", default, low, high, tip, subtype)

    def int(self, name, default, low=0, high=1000, tip=""):
        return self._input(name, "Int", default, low, high, tip)

    def bool(self, name, default, tip=""):
        return self._input(name, "Bool", default, tip=tip)

    def color(self, name, default=(1, 1, 1, 1), tip=""):
        return self._input(name, "Color", default, tip=tip)

    def object(self, name, tip=""):
        return self._input(name, "Object", tip=tip)

    def material(self, name, default):
        return self._input(name, "Material", default)

    def menu(self, name, options, tip=""):
        """A dropdown input. `options` maps each label to a float; returns the picked one."""
        menu = self._input(name, "Menu", tip=tip)
        switch = self.tree.nodes.new("GeometryNodeMenuSwitch")
        switch.data_type = "FLOAT"
        switch.enum_items.clear()
        for label in options:
            switch.enum_items.new(label)
        self.tree.links.new(menu.socket, switch.inputs[0])
        for socket, value in zip(switch.inputs[1:], options.values()):
            socket.default_value = value
        self._panel_socket(name).default_value = next(iter(options))
        return NodeRef(self, switch).out

    def _panel_socket(self, name):
        items = self.tree.interface.items_tree
        return next(i for i in items if i.name == name and i.item_type == "SOCKET" and i.parent == self._panel)

    def output(self, geometry):
        self.tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        self._connect(geometry, self.tree.nodes.new("NodeGroupOutput").inputs[0])

    # -- Nodes -------------------------------------------------------------

    def node(self, kind, *args, **kwargs):
        """Create a node. Keywords set node properties or input sockets by snake_case name.

        Asking twice for the same node with the same inputs returns the first one.
        """
        key = (kind, *map(_key, args), *((k, _key(v)) for k, v in sorted(kwargs.items())))
        if key not in self._made:
            self._made[key] = self._create(kind, args, kwargs)
        return self._made[key]

    def _create(self, kind, args, kwargs):
        node = self.tree.nodes.new(kind)
        node.parent = self._frame
        sockets = {}
        for key, value in kwargs.items():
            if key in node.bl_rna.properties and key not in _BASE_PROPS:
                if getattr(node, key) != value:  # Every change re-evaluates the whole tree.
                    setattr(node, key, value)
            else:
                sockets[key] = value
        enabled = [s for s in node.inputs if s.enabled]
        for socket, value in zip(enabled, args):
            if value is not None:
                self._connect(value, socket)
        for key, value in sockets.items():
            label = key.replace("_", " ").lower()
            target = next((s for s in enabled if s.name.lower() == label), None)
            if target is None:
                raise KeyError(f"{kind} has no input {key!r}: {[s.name for s in enabled]}")
            self._connect(value, target)
        return NodeRef(self, node)

    def _connect(self, value, socket):
        if isinstance(value, NodeRef):
            value = value.out
        if isinstance(value, Sock):
            self.tree.links.new(value.socket, socket)
        elif socket.type == "RGBA":
            socket.default_value = (*value, 1.0)[:4]
        elif socket.type == "VECTOR" and not isinstance(value, (tuple, list)):
            socket.default_value = (value,) * len(socket.default_value)
        else:
            socket.default_value = value

    # -- Maths -------------------------------------------------------------

    def math(self, op, *args):
        if any(_is_vector(a) for a in args):
            if op == "MULTIPLY" and not all(_is_vector(a) for a in args):
                vector, scale = args if _is_vector(args[0]) else args[::-1]
                return self.node("ShaderNodeVectorMath", vector, scale, operation="SCALE").out
            return self.node("ShaderNodeVectorMath", *args, operation=op).out
        return self.node("ShaderNodeMath", *args, operation=op).out

    def sin(self, x):
        return self.math("SINE", x)

    def cos(self, x):
        return self.math("COSINE", x)

    def min(self, a, b):
        return self.math("MINIMUM", a, b)

    def max(self, a, b):
        return self.math("MAXIMUM", a, b)

    def clamp(self, x):
        return self.node("ShaderNodeClamp", x).out

    def smooth(self, x, low, high):
        """Smoothstep from 0 to 1 while x goes from low to high."""
        return self.node(
            "ShaderNodeMapRange", interpolation_type="SMOOTHSTEP", value=x, from_min=low, from_max=high
        ).out

    def vec(self, x=0.0, y=0.0, z=0.0):
        return self.node("ShaderNodeCombineXYZ", x, y, z).out

    def xyz(self, v):
        node = self.node("ShaderNodeSeparateXYZ", v)
        return node["X"], node["Y"], node["Z"]

    def length(self, v):
        return self.node("ShaderNodeVectorMath", v, operation="LENGTH")["Value"]

    def dot(self, a, b):
        return self.node("ShaderNodeVectorMath", a, b, operation="DOT_PRODUCT")["Value"]

    def cross(self, a, b):
        return self.math("CROSS_PRODUCT", a, b)

    def normalize(self, v):
        return self.node("ShaderNodeVectorMath", v, operation="NORMALIZE").out

    def mix(self, a, b, factor):
        """Blend a to b. Follows the type of the inputs: float, vector or colour."""
        kinds = {v.socket.type for v in (a, b) if isinstance(v, Sock)}
        if "RGBA" in kinds or any(isinstance(v, tuple) and len(v) == 4 for v in (a, b)):
            kind = "RGBA"
        elif _is_vector(a) or _is_vector(b):
            kind = "VECTOR"
        else:
            kind = "FLOAT"
        return self.node("ShaderNodeMix", factor, a, b, data_type=kind).out

    def scale_color(self, color, factor):
        """Darken or brighten a colour, keeping it a colour."""
        family = "Function" if self.tree.type == "GEOMETRY" else "Shader"
        grey = self.node(f"{family}NodeCombineColor", factor, factor, factor).out
        return self.node("ShaderNodeMix", 1.0, color, grey, data_type="RGBA", blend_type="MULTIPLY").out

    def pick(self, index, *values):
        """Pick one float by index."""
        node = self.tree.nodes.new("GeometryNodeIndexSwitch")
        node.parent = self._frame
        node.data_type = "FLOAT"
        while len(node.index_switch_items) < len(values):
            node.index_switch_items.new()
        for socket, value in zip(node.inputs, (index, *values)):
            self._connect(value, socket)
        return NodeRef(self, node).out

    def noise(self, position, scale=1.0, detail=2.0, roughness=0.5, w=None):
        kwargs = {"noise_dimensions": "4D", "w": w} if w is not None else {}
        return self.node(
            "ShaderNodeTexNoise", vector=position, scale=scale, detail=detail, roughness=roughness, **kwargs
        )

    # -- Geometry helpers --------------------------------------------------

    @property
    def index(self):
        return self.node("GeometryNodeInputIndex").out

    @property
    def position(self):
        return self.node("GeometryNodeInputPosition").out

    def random(self, low, high, index, seed):
        kind = "FLOAT_VECTOR" if isinstance(low, tuple) else "FLOAT"
        return self.node("FunctionNodeRandomValue", data_type=kind, min=low, max=high, id=index, seed=seed).out

    def attr(self, name, kind="FLOAT"):
        return self.node("GeometryNodeInputNamedAttribute", name, data_type=kind).out

    def store(self, geometry, name, value, kind="FLOAT", domain="POINT"):
        return self.node(
            "GeometryNodeStoreNamedAttribute", geometry, data_type=kind, domain=domain, name=name, value=value
        ).out

    def move(self, geometry, position=None, offset=None):
        kwargs = {k: v for k, v in (("position", position), ("offset", offset)) if v is not None}
        return self.node("GeometryNodeSetPosition", geometry, **kwargs).out

    def join(self, *geometries):
        node = self.tree.nodes.new("GeometryNodeJoinGeometry")
        node.parent = self._frame
        for geometry in reversed(geometries):
            self._connect(geometry, node.inputs[0])
        return NodeRef(self, node).out

    def forget(self, geometry, *patterns):
        """Drop attributes by wildcard."""
        for pattern in patterns:
            geometry = self.node("GeometryNodeRemoveAttribute", geometry, pattern_mode="Wildcard", name=pattern).out
        return geometry

    def pack(self, instances, *patterns):
        """Merge thousands of instances into one mesh, held by a single instance.

        Blender walks over every instance on every redraw, so this is what keeps
        the viewport fast. Staying an instance keeps it out of the object's own
        mesh, which trees and brushes look up.
        """
        merged = self.node("GeometryNodeRealizeInstances", self.forget(instances, "_*", *patterns))
        return self.node("GeometryNodeGeometryToInstance", merged).out

    def switch(self, condition, off, on, kind="GEOMETRY"):
        return self.node("GeometryNodeSwitch", condition, off, on, input_type=kind).out

    # -- Layout ------------------------------------------------------------

    def arrange(self):
        """Lay nodes out left to right by their distance to the output."""
        sources, pending = {}, {}
        for source, target in {(l.from_node.name, l.to_node.name) for l in self.tree.links}:
            sources.setdefault(target, []).append(source)
            pending[source] = pending.get(source, 0) + 1

        depth = {n.name: 0 for n in self.tree.nodes}
        ready = [name for name in depth if name not in pending]
        while ready:
            name = ready.pop()
            for source in sources.get(name, ()):
                depth[source] = max(depth[source], depth[name] + 1)
                pending[source] -= 1
                if not pending[source]:
                    ready.append(source)

        rows, places = {}, []
        for node in self.tree.nodes:
            column = depth[node.name]
            places += (-220.0 * column, -200.0 * rows.get(column, 0))
            rows[column] = rows.get(column, 0) + 1
        self.tree.nodes.foreach_set("location", places)


def _stamped(blocks, name, version):
    """The datablock this addon made under `name`, if it is still up to date."""
    return next((b for b in blocks if b.get("stz_name") == name and b.get("stz_version") == version), None)


def ensure_group(name, build, version, prebuilt=None):
    """Return a geometry node group from this file, the prebuilt library, or freshly built."""
    groups = bpy.data.node_groups
    group = _stamped(groups, name, version)
    if group is None and prebuilt and prebuilt.is_file():
        with bpy.data.libraries.load(str(prebuilt)) as (source, target):
            target.node_groups = [n for n in source.node_groups if n == name]
        group = _stamped(groups, name, version)
    if group is None:
        group = groups.new(name, "GeometryNodeTree")
        group["stz_name"], group["stz_version"] = name, version
        group.is_modifier = True
        graph = Graph(group)
        build(graph)
        graph.arrange()
    return group


def ensure_material(name, build, version):
    material = _stamped(bpy.data.materials, name, version)
    if material is None:
        material = bpy.data.materials.new(name)
        material["stz_name"], material["stz_version"] = name, version
        material.node_tree.nodes.clear()
        graph = Graph(material.node_tree)
        build(graph)
        graph.arrange()
    return material
