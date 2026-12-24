"""Presets: trees, themes for grass and trees, plus the user's own trees."""

import json
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import bpy

DATA = Path(__file__).resolve().parent.parent / "data"
THUMBNAILS = DATA / "thumbnails"
LEAF_SLOTS = ("Leaf Light", "Leaf Dark", "Leaf Accent")
BARK_SLOTS = ("Bark Light", "Bark Dark")
EXTENSION = __package__.rpartition(".")[0]


def to_linear(value):
    """'#rrggbb' to a scene linear RGBA tuple. Anything else passes through."""
    if not (isinstance(value, str) and value.startswith("#")):
        return value
    channels = (int(value[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return (*(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels), 1.0)


def to_hex(color):
    channels = (c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055 for c in color[:3])
    return "#" + "".join(f"{round(max(0.0, min(1.0, c)) * 255):02x}" for c in channels)


def _decode(panels):
    return {panel: {k: to_linear(v) for k, v in inputs.items()} for panel, inputs in panels.items()}


@lru_cache
def _shipped():
    return json.loads((DATA / "trees.json").read_text(encoding="utf-8"))


class Theme(NamedTuple):
    """One look for a whole scene: ground inputs plus matching tree colours."""

    label: str
    swatch: tuple  # Leaf and grass colour as '#rrggbb', for icons.
    ground: dict
    leaves: list  # A few (light, dark, accent) sets, so a forest is not all one colour.
    bark: tuple


@lru_cache
def themes():
    """{id: Theme}"""
    data = json.loads((DATA / "themes.json").read_text(encoding="utf-8"))
    return {
        key: Theme(
            theme["label"],
            (theme["leaves"][0][0], theme["grass"]["Color"]),
            _decode({"Grass Color": theme["grass"], "Ground": theme["ground"]}),
            [tuple(map(to_linear, leaves)) for leaves in theme["leaves"]],
            tuple(map(to_linear, theme["bark"])),
        )
        for key, theme in data.items()
    }


def theme_items():
    return [(key, theme.label, "") for key, theme in themes().items()]


def tree_theme_items():
    return [
        ("ORIGINAL", "Original Colors", "The preset's own colours"),
        ("MATCH", "Match Ground", "Always the same theme as the ground below"),
        *theme_items(),
    ]


def _palette(colors):
    return dict(zip(LEAF_SLOTS + BARK_SLOTS, map(to_linear, colors)))


def user_folder(create=False):
    try:
        return Path(bpy.utils.extension_path_user(EXTENSION, path="trees", create=create))
    except ValueError:  # Not running as an installed extension.
        folder = Path(bpy.utils.user_resource("CONFIG")) / "stylized_environment" / "trees"
        if create:
            folder.mkdir(parents=True, exist_ok=True)
        return folder


@lru_cache
def trees():
    """{id: (label, modifier inputs)} for shipped and saved trees."""
    data, result = _shipped(), {}
    for tree in data["trees"]:
        inputs = {panel: dict(values) for panel, values in data["shapes"][tree["shape"]].items()}
        inputs["General"] = {"Seed": tree["seed"]}
        inputs.setdefault("Colors", {}).update(_palette(data["palettes"][tree["palette"]]))
        result[tree["id"]] = (tree["label"], inputs)
    folder = user_folder()
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else ():
        saved = json.loads(path.read_text(encoding="utf-8"))
        result[path.stem] = (saved["label"], _decode(saved["inputs"]))
    return result


def is_user_tree(tree_id):
    return (user_folder() / f"{tree_id}.json").is_file()


def thumbnail(tree_id):
    shipped = THUMBNAILS / f"{tree_id}.png"
    return shipped if shipped.is_file() else user_folder() / f"{tree_id}.png"


def save_tree(label, inputs):
    """Store modifier inputs as a user preset and return its id."""
    folder = user_folder(create=True)
    tree_id = "user_" + "".join(c if c.isalnum() else "_" for c in label.lower())
    encoded = {
        panel: {k: to_hex(v) if isinstance(v, tuple) else v for k, v in values.items()}
        for panel, values in inputs.items()
    }
    content = json.dumps({"label": label, "inputs": encoded}, indent=2)
    (folder / f"{tree_id}.json").write_text(content, encoding="utf-8")
    trees.cache_clear()
    return tree_id


def delete_tree(tree_id):
    for suffix in (".json", ".png"):
        (user_folder() / f"{tree_id}{suffix}").unlink(missing_ok=True)
    trees.cache_clear()
