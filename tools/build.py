"""Build the installable zip.

    blender -b --factory-startup -P tools/build.py

Bakes the node groups into data/nodes.blend, renders missing preset thumbnails
(all of them with `-- --thumbnails`) and packs everything into dist/.
"""

import subprocess
import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parent.parent
ADDON = ROOT / "stylized_environment"
sys.path.insert(0, str(ROOT))

from stylized_environment import nodes  # noqa: E402
from stylized_environment.core import library, thumbnail  # noqa: E402


def bake_nodes():
    nodes.PREBUILT.unlink(missing_ok=True)
    groups = {nodes.ground_group(), nodes.tree_group()}
    bpy.data.libraries.write(str(nodes.PREBUILT), groups, fake_user=False, compress=True)
    print(f"Baked {nodes.PREBUILT.name}: {nodes.PREBUILT.stat().st_size // 1024} KB")


def render_thumbnails(everything):
    library.THUMBNAILS.mkdir(exist_ok=True)
    for tree_id in library.trees():
        path = library.THUMBNAILS / f"{tree_id}.png"
        if library.is_user_tree(tree_id) or (path.is_file() and not everything):
            continue
        thumbnail.render(tree_id, path)


def pack():
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    command = [bpy.app.binary_path, "--factory-startup", "--command", "extension", "build"]
    subprocess.run([*command, "--source-dir", str(ADDON), "--output-dir", str(dist)], check=True, timeout=60)


bake_nodes()
render_thumbnails("--thumbnails" in sys.argv)
pack()
