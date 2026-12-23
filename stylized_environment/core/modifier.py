"""Read and write geometry nodes modifier inputs as {"Panel": {"Input": value}}."""

from .names import GROUND_GROUP, TREE_GROUP

HIDDEN_TYPES = {"NodeSocketGeometry"}


def find(obj, group_name):
    """The object's modifier running the named group, or None."""
    if obj is None or obj.type != "MESH":
        return None
    for modifier in obj.modifiers:
        if modifier.type == "NODES" and modifier.node_group and modifier.node_group.get("stz_name") == group_name:
            return modifier
    return None


def ground_modifier(obj):
    return find(obj, GROUND_GROUP)


def tree_modifier(obj):
    return find(obj, TREE_GROUP)


def sockets(modifier):
    """Yield (panel name, interface socket) for every user facing input."""
    for item in modifier.node_group.interface.items_tree:
        if item.item_type == "SOCKET" and item.in_out == "INPUT" and item.socket_type not in HIDDEN_TYPES:
            yield item.parent.name, item


def slot(modifier, socket):
    """The RNA struct whose `value` holds an input. Use it with `layout.prop`."""
    return getattr(modifier.properties.inputs, socket.identifier)


def write(modifier, values):
    for panel, socket in sockets(modifier):
        value = values.get(panel, {}).get(socket.name)
        if value is not None:
            slot(modifier, socket).value = value
    modifier.id_data.update_tag()


def read(modifier, panels=None):
    values = {}
    for panel, socket in sockets(modifier):
        if panels is None or panel in panels:
            value = slot(modifier, socket).value
            values.setdefault(panel, {})[socket.name] = tuple(value) if socket.socket_type == "NodeSocketColor" else value
    return values
