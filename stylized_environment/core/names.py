"""Every name shared between Python, geometry nodes and shaders."""

# Raise these when the nodes change, so existing scenes can tell old from new.
GROUND_VERSION = 3
TREE_VERSION = 2

GROUND_GROUP = "Stylized Ground"
TREE_GROUP = "Stylized Tree"
VERSIONS = {GROUND_GROUP: GROUND_VERSION, TREE_GROUP: TREE_VERSION}

GROUND_MATERIAL = "Stylized Ground"
GRASS_MATERIAL = "Stylized Grass"
BARK_MATERIAL = "Stylized Bark"
LEAF_MATERIAL = "Stylized Leaves"

# Painted on the ground mesh by the brushes.
MASK_GRASS = "stz_mask_grass"
MASK_PATH = "stz_mask_path"
TINT = "stz_tint"

# Written by the ground nodes. Trees sample SURFACE to blend into the ground.
SURFACE = "stz_surface"
COORD = "stz_coord"
COL_GRASS = "stz_col_grass"
COL_SOIL = "stz_col_soil"
COL_PATH = "stz_col_path"

# Written on grass tufts, leaves and bark for the shaders.
SHADE_NORMAL = "stz_normal"
ROOT_COLOR = "stz_root"
TIP_COLOR = "stz_tip"
LEAF_COLOR = "stz_leaf"
ALONG = "stz_along"
VARY = "stz_vary"
BARK_LIGHT = "stz_bark_light"
BARK_DARK = "stz_bark_dark"
BARK_COORD = "stz_bark_coord"
BARK_MARKS = "stz_bark_marks"
BLEND = "stz_blend"
