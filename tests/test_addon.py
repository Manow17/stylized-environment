"""Headless tests.

    blender -b --factory-startup --python-exit-code 1 -P tests/test_addon.py
"""

import sys
import tempfile
import unittest
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import stylized_environment as addon  # noqa: E402
from stylized_environment.core import build, library, modifier, mood, names, surface  # noqa: E402

SAVED = tempfile.TemporaryDirectory()
library.user_folder = lambda create=False: Path(SAVED.name)


def evaluated(obj):
    return obj.evaluated_get(bpy.context.evaluated_depsgraph_get())


def tufts(obj):
    """World positions of every instance the object spawns."""
    graph = bpy.context.evaluated_depsgraph_get()
    return np.array([i.matrix_world.translation[:] for i in graph.object_instances if i.is_instance and i.parent.original == obj])


def colors(obj, name):
    data = evaluated(obj).data.attributes[name].data
    values = np.empty(len(data) * 4, np.float32)
    data.foreach_get("color", values)
    return values.reshape(-1, 4)


class AddonTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        addon.register()

    @classmethod
    def tearDownClass(cls):
        addon.unregister()

    def setUp(self):
        for obj in list(bpy.data.objects):
            bpy.data.objects.remove(obj)
        self.settings = bpy.context.scene.stylized
        self.settings.ground_size = 10
        self.settings.style = "golden"
        self.settings.grass_everywhere = True

    def ground(self):
        bpy.ops.stylized.ground_add()
        return bpy.context.object

    def tree(self, preset="golden_giant"):
        self.settings.tree = preset
        bpy.ops.stylized.tree_add()
        return bpy.context.object

    # -- Ground and grass --

    def test_grass_everywhere_or_bare(self):
        self.assertGreater(len(tufts(self.ground())), 2500)
        self.settings.grass_everywhere = False
        bare = self.ground()
        self.assertEqual(len(tufts(bare)), 0)

    def test_density_length_and_seed(self):
        ground = self.ground()
        mod = modifier.ground_modifier(ground)
        before = tufts(ground)
        modifier.write(mod, {"Grass": {"Density": 10.0}})
        self.assertLess(len(tufts(ground)), len(before) / 2)
        modifier.write(mod, {"Grass": {"Density": 34.0, "Seed": 9}})
        self.assertFalse(np.array_equal(tufts(ground)[:50], before[:50]))

        def tallest():
            graph = bpy.context.evaluated_depsgraph_get()
            return max(i.matrix_world.to_scale().z for i in graph.object_instances if i.is_instance)
        short = tallest()
        modifier.write(mod, {"Grass": {"Length": 0.46 * 3}})
        self.assertAlmostEqual(tallest() / short, 3.0, delta=0.05)

    def test_painting(self):
        self.settings.grass_everywhere = False
        ground = self.ground()
        canvas = surface.Canvas(ground)
        for _ in range(4):
            canvas.dab("GRASS", (2, 2, 0), 1.5, 1.0)
        canvas.flush()
        grown = tufts(ground)
        self.assertGreater(len(grown), 60)
        self.assertLess(np.linalg.norm(grown[:, :2] - 2, axis=1).max(), 1.7)
        canvas.remember()
        canvas.dab("ERASE", (2, 2, 0), 5, 1.0)
        canvas.dab("ERASE", (2, 2, 0), 5, 1.0)
        canvas.flush()
        self.assertEqual(len(tufts(ground)), 0)
        canvas.undo()
        self.assertEqual(len(tufts(ground)), len(grown))

    def test_path_removes_grass_and_sinks(self):
        ground = self.ground()
        canvas = surface.Canvas(ground)
        for _ in range(3):
            canvas.stroke("PATH", (-5, 0, 0), (5, 0, 0), 1.0, 0.8)
        canvas.flush()
        self.assertGreater(np.abs(tufts(ground)[:, 1]).min(), 0.1)
        self.assertLess(min(v.co.z for v in evaluated(ground).data.vertices), -0.05)
        canvas.stroke("PATH", (-5, 0, 0), (5, 0, 0), 2.0, 1.0, invert=True)
        canvas.stroke("PATH", (-5, 0, 0), (5, 0, 0), 2.0, 1.0, invert=True)
        canvas.flush()
        self.assertLess(np.abs(tufts(ground)[:, 1]).min(), 0.1)

    def test_ground_follows_grass_color(self):
        ground = self.ground()
        before = colors(ground, names.COL_GRASS).mean(axis=0)
        bpy.ops.stylized.grass_style(style="teal")
        after = colors(ground, names.COL_GRASS).mean(axis=0)
        self.assertGreater(before[0], before[2])
        self.assertGreater(after[2], after[0])

    def test_cover_plain_plane(self):
        bpy.ops.mesh.primitive_plane_add(size=6)
        self.settings.detail = 0.3
        self.assertEqual(bpy.ops.stylized.ground_cover(), {"FINISHED"})
        self.settings.detail = 0.15
        mesh = bpy.context.object.data
        longest = max((mesh.vertices[a].co - mesh.vertices[b].co).length for a, b in (e.vertices for e in mesh.edges))
        self.assertLessEqual(longest, 0.3 * 1.5)
        spots = tufts(bpy.context.object)
        self.assertGreater(len(spots), 800)
        for corner in ((-3, -3), (-3, 3), (3, -3), (3, 3)):  # Grass reaches every corner.
            self.assertLess(np.linalg.norm(spots[:, :2] - corner, axis=1).min(), 0.4)

    def test_cover_fills_painted_ground(self):
        self.settings.grass_everywhere = False
        ground = self.ground()
        self.assertEqual(len(tufts(ground)), 0)
        bpy.ops.stylized.ground_cover()
        self.assertGreater(len(tufts(ground)), 2500)

    def test_old_grounds_get_the_new_grass(self):
        ground = self.ground()
        mod = modifier.ground_modifier(ground)
        current = mod.node_group
        old = current.copy()
        old["stz_version"] = 1
        mod.node_group = old
        modifier.write(mod, {"Grass": {"Width": 0.022}})
        bpy.ops.stylized.grass_style(style="meadow")
        self.assertEqual(mod.node_group, current)
        self.assertAlmostEqual(modifier.read(mod)["Grass"]["Width"], 0.12)

    # -- Trees --

    def test_every_preset_grows(self):
        ground = self.ground()
        for tree_id in library.trees():
            with self.subTest(tree=tree_id):
                tree = build.new_tree(bpy.context.collection, tree_id, ground=ground)
                self.assertGreater(len(evaluated(tree).data.vertices), 300)
                leaves = len(tufts(tree))
                self.assertEqual(leaves == 0, tree_id == "bare")
                self.assertLess(leaves, 20000)
                bpy.data.objects.remove(tree)

    def test_tree_shape_sliders(self):
        tree = self.tree("oak_summer")
        mod = modifier.tree_modifier(tree)
        def measure():
            return len(evaluated(tree).data.vertices), len(tufts(tree)), tuple(tree.dimensions)
        for panel, values in (
            ("Trunk", {"Height": 9.0}), ("Trunk", {"Width": 1.4}), ("Branches", {"Length": 4.0}),
            ("Branches", {"Crown Shape": "Cone"}), ("Leaves", {"Density": 10.0}), ("General", {"Seed": 77}),
        ):
            before = measure()
            modifier.write(mod, {panel: values})
            self.assertNotEqual(before, measure(), values)

    def test_trunk_takes_on_ground_color(self):
        ground = self.ground()
        tree = self.tree()
        self.assertEqual(modifier.read(modifier.tree_modifier(tree))["Ground Blend"]["Ground"], ground)

        def bottom_and_top():
            blend = colors(tree, names.BLEND)
            heights = np.array([v.co.z for v in evaluated(tree).data.vertices])
            wood = blend[:, :3].sum(axis=1) > 0
            return blend[wood & (heights < 0.1)].mean(axis=0), blend[heights > 3].max(axis=0)
        golden, top = bottom_and_top()
        self.assertGreater(golden[3], 0.6)
        self.assertEqual(top[3], 0)
        self.assertGreater(golden[0], golden[2] * 2)

        bpy.ops.stylized.grass_style(style="teal")
        teal, _ = bottom_and_top()
        self.assertGreater(teal[2], teal[0])

    def test_blends_into_ordinary_object(self):
        bpy.ops.mesh.primitive_plane_add(size=10)
        material = bpy.data.materials.new("Red")
        material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.8, 0.0, 0.0, 1)
        bpy.context.object.data.materials.append(material)
        blend = colors(self.tree(), names.BLEND)
        self.assertAlmostEqual(blend[blend[:, 3] > 0.5][:, 0].mean(), 0.8, delta=0.02)

    def test_no_ground_means_no_blend(self):
        self.assertEqual(colors(self.tree(), names.BLEND)[:, 3].max(), 0)

    def test_palette_keeps_shape(self):
        tree = self.tree("oak_summer")
        before = modifier.read(modifier.tree_modifier(tree))
        bpy.ops.stylized.tree_palette(palette="crimson")
        after = modifier.read(modifier.tree_modifier(tree))
        self.assertEqual(before["Branches"], after["Branches"])
        self.assertNotEqual(before["Colors"]["Leaf Light"], after["Colors"]["Leaf Light"])

    def test_drop_to_ground(self):
        ground = self.ground()
        ground.location.z = 2
        bpy.context.view_layer.update()
        bpy.context.scene.cursor.location = (1, 1, 6)
        tree = self.tree("bush")
        self.assertAlmostEqual(tree.location.z, 2, places=3)
        tree.location.z = 9
        bpy.context.view_layer.update()
        bpy.ops.stylized.tree_drop()
        self.assertAlmostEqual(tree.location.z, 2, places=3)
        bpy.context.scene.cursor.location = (0, 0, 0)

    def test_save_and_delete_preset(self):
        tree = self.tree("spruce")
        modifier.write(modifier.tree_modifier(tree), {"Trunk": {"Height": 5.25}, "Branches": {"Crown Shape": "Column"}})
        bpy.ops.stylized.preset_save(name="My Spruce")
        self.assertEqual(self.settings.tree, "user_my_spruce")
        self.assertTrue(library.thumbnail("user_my_spruce").is_file())
        copy = modifier.read(modifier.tree_modifier(self.tree("user_my_spruce")))
        self.assertAlmostEqual(copy["Trunk"]["Height"], 5.25)
        self.assertEqual(copy["Branches"]["Crown Shape"], "Column")
        bpy.ops.stylized.preset_delete()
        self.assertNotIn("user_my_spruce", library.trees())

    # -- Scene --

    def test_wind_moves_grass_and_leaves(self):
        def rotations(obj):
            graph = bpy.context.evaluated_depsgraph_get()
            found = [i.matrix_world.to_quaternion()[:] for i in graph.object_instances if i.is_instance and i.parent.original == obj]
            return np.array(found[:200])
        for obj in (self.ground(), self.tree()):
            bpy.context.scene.frame_set(1)
            before = rotations(obj)
            bpy.context.scene.frame_set(30)
            self.assertFalse(np.allclose(before, rotations(obj)))
        bpy.context.scene.frame_set(1)

    def test_moods(self):
        for mood_id in mood.MOODS:
            bpy.ops.stylized.mood(mood=mood_id)
        self.assertEqual(len([o for o in bpy.data.objects if o.type == "LIGHT"]), 1)
        self.assertEqual(bpy.context.scene.world.name, mood.WORLD_NAME)

    def test_ray_hits_ground_not_tree(self):
        ground = self.ground()
        self.tree()
        hit = surface.cast(surface.scene_surfaces(bpy.context), Vector((0, 0, 30)), Vector((0, 0, -1)))
        self.assertEqual(hit[0].obj, ground)
        self.assertAlmostEqual(hit[1].z, 0, places=4)


result = unittest.main(argv=["test_addon"], exit=False, verbosity=1).result
sys.exit(not result.wasSuccessful())
