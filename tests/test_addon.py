"""Headless tests.

    blender -b --factory-startup --python-exit-code 1 -P tests/test_addon.py

Add `-- GroundTest`, `-- TreeTest` or `-- SceneTest` to run one group, for example all three at once.
"""

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import stylized_environment as addon  # noqa: E402
from stylized_environment.core import build, library, modifier, mood, names, surface, update, upgrade  # noqa: E402
from stylized_environment.nodes.ground import BLADES  # noqa: E402

SAVED = tempfile.TemporaryDirectory()
library.user_folder = lambda create=False: Path(SAVED.name)


def evaluated(obj):
    return obj.evaluated_get(bpy.context.evaluated_depsgraph_get())


def foliage(obj):
    """World positions of all grass or leaf vertices of an object."""
    found = [np.empty((0, 3))]
    for instance in bpy.context.evaluated_depsgraph_get().object_instances:
        if instance.is_instance and instance.parent.original == obj:
            points = np.empty(len(instance.object.data.vertices) * 3, np.float32)
            instance.object.data.vertices.foreach_get("co", points)
            matrix = np.array(instance.matrix_world)
            found.append(points.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3])
    return np.concatenate(found)


def tufts(obj):
    """Centre of every tuft of grass."""
    return foliage(obj).reshape(-1, 7 * BLADES, 3).mean(axis=1)


def colors(obj, name):
    data = evaluated(obj).data.attributes[name].data
    values = np.empty(len(data) * 4, np.float32)
    data.foreach_get("color", values)
    return values.reshape(-1, 4)


class AddonTest:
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
        self.settings.detail = 0.3
        self.settings.auto_size, self.settings.size, self.settings.tree_theme = True, 1.0, "ORIGINAL"
        bpy.context.scene.cursor.location = (0, 0, 0)

    def ground(self):
        bpy.ops.stylized.ground_add()
        return bpy.context.object

    def tree(self, preset="golden_giant"):
        self.settings.tree = preset
        bpy.ops.stylized.tree_add()
        return bpy.context.object


class GroundTest(AddonTest, unittest.TestCase):
    def plane(self, size, scale=1.0):
        bpy.ops.mesh.primitive_plane_add(size=size, scale=(1, 1, 1))
        bpy.context.object.scale = (scale,) * 3
        self.assertEqual(bpy.ops.stylized.ground_cover(), {"FINISHED"})
        return bpy.context.object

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
        short = foliage(ground)[:, 2].max()
        modifier.write(mod, {"Grass": {"Length": 0.46 * 3}})
        self.assertAlmostEqual(foliage(ground)[:, 2].max() / short, 3.0, delta=0.6)

    def test_every_size_costs_and_looks_the_same(self):
        """A big or scaled plane gets bigger blades, not more or stretched ones."""
        small, big, scaled, stretched = self.plane(20), self.plane(200), self.plane(2, 100), self.plane(2)
        stretched.scale = (30, 10, 1)
        bpy.ops.stylized.ground_cover()
        for ground, scale in ((small, 1), (big, 10), (scaled, 10), (stretched, 300 ** 0.5 / 10)):
            with self.subTest(ground=ground.name):
                self.assertEqual(tuple(ground.scale), (1, 1, 1))
                self.assertAlmostEqual(len(tufts(ground)) / len(tufts(small)), 1, delta=0.1)
                self.assertLess(len(ground.data.vertices), 40000)
                self.assertAlmostEqual(foliage(ground)[:, 2].max() / foliage(small)[:, 2].max(), scale, delta=scale * 0.15)
        self.assertAlmostEqual(self.settings.radius, 300 ** 0.5 / 10, places=3)

    def test_viewport_limit(self):
        ground = self.ground()
        modifier.write(modifier.ground_modifier(ground), {"Grass": {"Viewport Limit": 1000}})
        self.assertAlmostEqual(len(tufts(ground)), 1000, delta=150)

    def test_painting(self):
        self.settings.grass_everywhere = False
        ground = self.ground()
        canvas = surface.Canvas(ground)
        for _ in range(4):
            canvas.dab("GRASS", (2, 2, 0), 1.5, 1.0)
        canvas.flush()
        grown = tufts(ground)
        self.assertGreater(len(grown), 60)
        self.assertLess(np.linalg.norm(grown[:, :2] - 2, axis=1).max(), 1.8)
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
        self.assertAlmostEqual(min(v.co.z for v in evaluated(ground).data.vertices), -0.06 * 10 / 20, places=3)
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
        ground = self.plane(6)
        mesh, points = ground.data, foliage(ground)
        longest = max((mesh.vertices[a].co - mesh.vertices[b].co).length for a, b in (e.vertices for e in mesh.edges))
        self.assertLessEqual(longest, 0.3 * 6 / 20 * 1.5)
        for corner in ((-3, -3), (-3, 3), (3, -3), (3, 3)):  # Grass reaches every corner.
            self.assertLess(np.linalg.norm(points[:, :2] - corner, axis=1).min(), 0.2)

    def test_cover_fills_painted_ground(self):
        self.settings.grass_everywhere = False
        ground = self.ground()
        self.assertEqual(len(tufts(ground)), 0)
        bpy.ops.stylized.ground_cover()
        self.assertGreater(len(tufts(ground)), 2500)

    def test_style_leaves_other_ground_alone_while_a_plane_waits(self):
        ground = self.ground()
        bpy.ops.mesh.primitive_plane_add(size=5)
        bpy.ops.stylized.grass_style(style="teal")
        self.assertEqual((ground["stz_theme"], self.settings.style), ("golden", "teal"))


class TreeTest(AddonTest, unittest.TestCase):
    def test_every_preset_grows(self):
        ground = self.ground()
        for tree_id in library.trees():
            with self.subTest(tree=tree_id):
                tree = build.new_tree(bpy.context.collection, tree_id, ground=ground)
                self.assertGreater(len(evaluated(tree).data.vertices), 300)
                leaves = len(foliage(tree))
                self.assertEqual(leaves == 0, tree_id == "bare")
                self.assertLess(leaves, 200000)
                bpy.data.objects.remove(tree)

    def test_tree_shape_sliders(self):
        tree = self.tree("oak_summer")
        mod = modifier.tree_modifier(tree)
        def measure():
            return len(evaluated(tree).data.vertices), len(foliage(tree)), tuple(tree.dimensions)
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

    def test_trees_wait_for_the_end_of_a_stroke(self):
        ground, tree = self.ground(), self.tree()
        objects, meshes = len(bpy.data.objects), len(bpy.data.meshes)

        def bottom():
            blend = colors(tree, names.BLEND)
            return blend[blend[:, 3] > 0.6].mean(axis=0)
        before, frozen, canvas = bottom(), build.FrozenGround(ground), surface.Canvas(ground)
        self.assertTrue(np.allclose(bottom(), before))
        for _ in range(3):
            canvas.dab("PATH", (0, 0, 0), 3, 1.0)
        canvas.flush()
        self.assertTrue(np.allclose(bottom(), before))
        frozen.release()
        self.assertFalse(np.allclose(bottom(), before, atol=0.02))
        self.assertEqual(build.ground_of(tree), ground)
        self.assertEqual((len(bpy.data.objects), len(bpy.data.meshes)), (objects, meshes))

    def test_blends_into_ordinary_object(self):
        bpy.ops.mesh.primitive_plane_add(size=10)
        material = bpy.data.materials.new("Red")
        material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.8, 0.0, 0.0, 1)
        bpy.context.object.data.materials.append(material)
        blend = colors(self.tree(), names.BLEND)
        self.assertEqual(bpy.context.object.scale.z, 0.5)
        self.assertAlmostEqual(blend[blend[:, 3] > 0.5][:, 0].mean(), 0.8, delta=0.02)

    def test_no_ground_means_no_blend(self):
        self.assertEqual(colors(self.tree(), names.BLEND)[:, 3].max(), 0)

    def test_trees_fit_the_area(self):
        for size in (5, 20, 300):
            self.settings.ground_size = size
            self.ground()
            self.assertAlmostEqual(self.tree("oak_summer").scale.z, size / 20, places=4)
            self.setUp()
        self.settings.auto_size, self.settings.size = False, 1.5
        self.ground()
        self.assertAlmostEqual(self.tree().scale.z, 1.5)

    def test_rock_on_a_field_gets_a_field_sized_tree(self):
        bpy.ops.mesh.primitive_plane_add(size=100)
        bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 1))
        bpy.ops.mesh.primitive_uv_sphere_add(radius=900)  # A sky dome is not a field.
        bpy.context.scene.cursor.location = (0, 0, 2.2)
        tree = self.tree()
        self.assertAlmostEqual(tree.scale.z, 5, places=4)
        self.assertAlmostEqual(tree.location.z, 2, places=4)

    def test_size_slider_and_auto_size(self):
        self.ground()
        first, second = self.tree("oak_summer"), self.tree("birch")
        second.scale = (1, 1, 2)
        for tree in (first, second):
            tree.select_set(True)
        self.settings.selected_size = 6  # The active one was 2, so everything triples.
        self.assertEqual(tuple(second.scale), (3, 3, 6))
        self.assertEqual(tuple(first.scale), (1.5, 1.5, 1.5))
        self.assertEqual(self.settings.selected_size, 6)
        bpy.ops.stylized.tree_auto_size()
        self.assertAlmostEqual(first.scale.z, 0.5)

    def test_themes_keep_shape(self):
        self.ground()
        tree = self.tree("oak_summer")
        mod = modifier.tree_modifier(tree)
        before = modifier.read(mod)
        for theme in library.themes():
            bpy.ops.stylized.tree_theme(theme=theme)
            now = modifier.read(mod)
            self.assertEqual({**before, "Colors": 0}, {**now, "Colors": 0})
            self.assertIn(now["Colors"]["Leaf Light"], [
                tuple(np.float32(leaves[0]).tolist()) for leaves in library.themes()[theme].leaves
            ])
        bpy.ops.stylized.tree_theme(theme="ORIGINAL")
        self.assertEqual(before, modifier.read(mod))

    def test_match_ground_follows_the_grass(self):
        self.ground()
        self.settings.tree_theme = "MATCH"
        tree = self.tree("oak_summer")
        def leaf():
            return modifier.read(modifier.tree_modifier(tree))["Colors"]["Leaf Light"]
        self.assertGreater(leaf()[0], leaf()[2])
        bpy.ops.stylized.grass_style(style="teal")
        self.assertGreater(leaf()[2], leaf()[0])

    def test_birch_bark_stays_white(self):
        self.ground()
        tree = self.tree("birch")
        bpy.ops.stylized.tree_theme(theme="violet")
        self.assertGreater(min(modifier.read(modifier.tree_modifier(tree))["Colors"]["Bark Light"][:3]), 0.6)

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


class SceneTest(AddonTest, unittest.TestCase):
    def test_wind_only_runs_when_switched_on(self):
        ground, tree = self.ground(), self.tree()

        def moves(obj):
            bpy.context.scene.frame_set(1)
            before = foliage(obj)
            bpy.context.scene.frame_set(30)
            return not np.allclose(before, foliage(obj), atol=1e-4)
        self.assertFalse(moves(ground) or moves(tree))
        self.settings.wind = True
        self.assertTrue(moves(ground) and moves(tree) and moves(self.tree("birch")))
        self.settings.wind = False
        self.assertFalse(moves(ground) or moves(tree))
        bpy.context.scene.frame_set(1)

    def test_upgrade_old_scene(self):
        ground, tree = self.ground(), self.tree()
        tree.scale = (1, 1, 1)
        self.assertFalse(upgrade.needed())
        for mod in (modifier.ground_modifier(ground), modifier.tree_modifier(tree)):
            mod.node_group = mod.node_group.copy()
            mod.node_group["stz_version"] = 1
        modifier.write(modifier.ground_modifier(ground), {"Grass": {"Width": 0.022}, "Ground": {"Path Depth": 0.5}})
        modifier.write(modifier.tree_modifier(tree), {"Trunk": {"Height": 9.0}})
        self.assertTrue(upgrade.needed())
        bpy.ops.stylized.scene_upgrade()
        self.assertFalse(upgrade.needed())
        values = modifier.read(modifier.ground_modifier(ground))
        self.assertAlmostEqual(values["Grass"]["Width"], 0.12)
        self.assertAlmostEqual(values["Ground"]["Path Depth"], 0.5)
        self.assertAlmostEqual(modifier.read(modifier.tree_modifier(tree))["Trunk"]["Height"], 9.0)
        self.assertAlmostEqual(tree.scale.z, 0.5)

    def test_update_download(self):
        self.assertTrue(update.is_newer("1.10.0", "1.9.3"))
        self.assertFalse(update.is_newer("1.2.0", "1.2.0"))
        self.assertIsNone(update.repository())  # Tests run from the source folder.
        with tempfile.TemporaryDirectory() as folder:
            for path, version in (("stylized_environment", "9.0.0"), ("dist", "9.0.0"), ("dist", "9.1.0")):
                manifest = 'id = "stylized_environment"\nversion = "9.0.0"\n'
                (Path(folder) / path).mkdir(exist_ok=True)
                if path == "dist":
                    with zipfile.ZipFile(Path(folder, path, f"stylized_environment-{version}.zip"), "w") as package:
                        package.writestr(update.MANIFEST, manifest)
                else:
                    Path(folder, path, update.MANIFEST).write_text(manifest)
            with mock.patch.object(update, "SOURCE", Path(folder).as_uri()):
                self.assertEqual(update.latest(), "9.0.0")
                self.assertTrue(update.download("9.0.0").is_file())
                for wrong in ("9.1.0", "9.2.0"):  # Mislabelled and missing.
                    with self.assertRaises(update.FAILURES):
                        update.download(wrong)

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


groups = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
result = unittest.main(argv=["test_addon", *groups], exit=False, verbosity=1).result
sys.exit(not result.wasSuccessful())
