# Stylized Environment

A Blender 5.3+ addon for painterly worlds: paint grass and paths, plant stylized trees, and watch every tree pick up the colour of the ground it stands on.

![A golden field with a painted path](docs/hero.png)

## Install

Drag `dist/stylized_environment-1.1.0.zip` into Blender. Then open the **Stylized** tab in the 3D view sidebar (press `N`).

## Use

1. **Ground:** pick a grass style, select your plane or terrain and press *Cover Selected With Grass*. No plane yet? Press *Add New Ground*.
2. **Paint:** choose Grass, Path, Erase or Color and drag over the ground.
3. **Trees:** press *Plant Trees*, pick a tree from the bar at the bottom and click or drag.
4. **Lighting Mood:** one click for sun and sky. Use Material Preview or Rendered shading to see colours.

| While painting | |
|---|---|
| `Ctrl` + drag | Invert the brush |
| `Shift` + wheel, `[` `]` | Brush size |
| `1` to `4` | Switch brush |
| `Ctrl` + `Z` | Undo stroke, or remove the last planted tree |
| `Esc` | Done |

Select a tree to edit its trunk, branches, foliage, leaves and colours. *Color Palette* recolours it, *New Variation* regrows it, and *Save as Preset* adds it to your own bar. The same sliders are in the modifier tab.

## Good to know

- Big fields too heavy? Lower *Viewport Amount* in Grass Settings. Renders keep the full density.
- Turn off *Selection Outline* in Tree Settings to see leaf colours while editing.
- After moving a tree to another surface, press *Drop*.

## Develop

```
stylized_environment/   the addon
  core/                 node DSL, presets, painting, lighting
  nodes/                ground, tree and foliage node groups, materials
  ops/                  operators and viewport tools
  ui/                   sidebar, settings, thumbnails
  data/                 presets (JSON), thumbnails, prebuilt nodes
tests/                  headless tests
tools/build.py          bakes nodes, renders thumbnails, packs dist/
```

```
blender -b --factory-startup --python-exit-code 1 -P tests/test_addon.py
blender -b --factory-startup -P tools/build.py
```

Run the build after changing anything in `nodes/`, because the addon loads the prebuilt `data/nodes.blend`.

## License

[MIT](LICENSE)
