"""Round 1 tests: end walls, closed-mesh check, angled socket, weight pocket.

They do not need OpenSCAD.
"""
import json
import math
import os
import tempfile
import unittest
from unittest import mock

import grip
from tests.helpers2 import (ROOT, SAMPLES, box_triangles, cube_triangles, full, ids, run,
                            write_ascii_stl, write_binary_stl, write_png)

SPOON_HALF_DIAG = math.sqrt(12.6 ** 2 + 3.6 ** 2) / 2
GRP016_FILE = os.path.join(SAMPLES, "invalid_ends", "grp016_mouth_wall.json")
MY_GRIP = os.path.join(SAMPLES, "my_grip.json")


def preset(name):
    good, _bad = grip.preset_sets()
    return good[name]


def errors_of(params, ends=False):
    return grip.validate(params, ends)[0]


class EndWallTests(unittest.TestCase):
    def test_spoon_contour_by_hand(self):
        # r0 = D/2 - 1 = 15; the grooves start at z >= 10, so they do not cut here.
        walls = grip.end_wall(preset("SPOON-CONTOUR"))
        self.assertEqual(len(walls), 1)
        self.assertEqual(walls[0][0], 0)
        self.assertAlmostEqual(walls[0][1], 15 - SPOON_HALF_DIAG)
        self.assertAlmostEqual(walls[0][1], 8.4479, places=4)

    def test_bulb_uses_end_radius(self):
        p = preset("FORK-BULB")  # D 36, ratio 1.25, L 110, round 7 + 2 x 0.3
        r_end = 18 / 1.25
        r0 = r_end + (18 - r_end) * math.sin(math.pi * 1 / 110) - 1
        self.assertAlmostEqual(grip.end_wall(p)[0][1], r0 - 3.8)
        self.assertAlmostEqual(grip.end_wall(p)[0][1], 9.7028, places=4)
        self.assertLess(grip.end_wall(p)[0][1], 18 - 1 - 3.8)  # not the center radius

    def test_open_cap_checks_both_ends(self):
        walls = grip.end_wall(preset("PEN-BULB"))
        self.assertEqual([z for z, _w in walls], [0, 90])
        self.assertAlmostEqual(walls[0][1], walls[1][1])  # the bulb curve is symmetric
        self.assertAlmostEqual(walls[0][1], 5.1089, places=4)
        self.assertEqual(len(grip.end_wall(preset("BRUSH-CYL"))), 1)

    def test_planted_file_fires_only_with_flag(self):
        with open(GRP016_FILE, encoding="utf-8") as fh:
            params = json.load(fh)
        self.assertEqual(errors_of(params), [])
        self.assertEqual(ids(errors_of(params, ends=True)), ["GRP016"])
        code, out = run(["check", GRP016_FILE])
        self.assertEqual(code, 0)
        code, out = run(["check", GRP016_FILE, "--ends"])
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("GRP016: end wall at z = 0 is 1.70 mm"))
        # All five presets pass with the flag.
        self.assertEqual(grip.preset_sets(ends=True)[1], {})

    def test_output_without_flag_unchanged(self):
        code, out = run(["check", MY_GRIP])
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), [
            "OK",
            "D 36.0 x L 110.0 mm, socket d 7.6 mm, min wall 10.6 mm",
            "min outer radius 14.40 mm, socket half-diagonal 3.80 mm",
            "bounding box 36.0 x 36.0 x 110.0 mm"])
        code, out = run(["check", MY_GRIP, "--ends"])
        self.assertEqual(code, 0)
        self.assertIn("end wall at z = 0: 9.70 mm", out)
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(grip, "PRESET_FILE", os.path.join(tmp, "p.json")):
                _c, plain = run(["presets"])
                code, ends = run(["presets", "--ends"])
        self.assertNotIn("end wall", plain)
        self.assertEqual(code, 0)
        self.assertIn("SPOON-CONTOUR: D 32.0 x L 100.0 mm, socket 12.6 x 3.6 mm, "
                      "min wall 7.9 mm, end wall 8.4 mm", ends)


class MeshCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def path(self, name):
        return os.path.join(self.tmp.name, name)

    def test_closed_cube_passes(self):
        write_ascii_stl(self.path("c.stl"), cube_triangles())
        code, out = run(["stlcheck", self.path("c.stl")])
        self.assertEqual(code, 0)
        self.assertIn("12 triangles, 0 open edges, 0 degenerate triangles", out)
        self.assertIn("bbox 0.00..10.00, 0.00..10.00, 0.00..10.00 mm", out)
        self.assertTrue(out.rstrip().endswith("CLOSED"))

    def test_cube_minus_one_triangle_fails(self):
        write_ascii_stl(self.path("o.stl"), cube_triangles()[:-1])
        code, out = run(["stlcheck", self.path("o.stl")])
        self.assertEqual(code, 1)
        self.assertIn("11 triangles, 3 open edges", out)
        self.assertIn("NOT CLOSED", out)

    def test_degenerate_triangle_counted(self):
        tris = cube_triangles() + [((0.0, 0.0, 0.0), (5.0, 0.0, 0.0), (10.0, 0.0, 0.0))]
        result = grip.mesh_check(tris)
        self.assertEqual(result["degenerate"], 1)
        self.assertFalse(result["closed"])
        write_ascii_stl(self.path("d.stl"), tris)
        self.assertEqual(run(["stlcheck", self.path("d.stl")])[0], 1)

    def test_ascii_and_binary_same_result(self):
        for name, tris in (("closed", cube_triangles(20)), ("open", cube_triangles(20)[1:])):
            write_ascii_stl(self.path(name + "_a.stl"), tris)
            write_binary_stl(self.path(name + "_b.stl"), tris)
            a = run(["stlcheck", self.path(name + "_a.stl"), "--format", "json"])
            b = run(["stlcheck", self.path(name + "_b.stl"), "--format", "json"])
            self.assertEqual(a, b, name)
        data = json.loads(a[1])
        self.assertEqual(list(data), sorted(data))
        self.assertEqual((data["triangles"], data["open_edges"], data["closed"]), (11, 3, False))

    def test_not_an_stl_exits_2(self):
        with open(self.path("notes.stl"), "w") as fh:
            fh.write("this is a text file, not a mesh\n")
        self.assertEqual(run(["stlcheck", self.path("notes.stl")])[0], 2)
        self.assertEqual(run(["stlcheck", self.path("missing.stl")])[0], 2)

    def _render(self, tris, extra):
        def fake_run(cmd, **_kw):
            out = cmd[cmd.index("-o") + 1]
            if out.endswith(".stl"):
                write_ascii_stl(out, tris)
            else:
                write_png(out)
            return mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch.object(grip, "OUT_DIR", self.tmp.name), \
                mock.patch.object(grip, "PRESET_FILE", self.path("p.json")), \
                mock.patch.object(grip, "find_openscad", return_value="fake"), \
                mock.patch.object(grip.subprocess, "run", side_effect=fake_run):
            return run(["render", "--only", "PEN-BULB"] + extra)

    def test_render_mesh_check(self):
        box = box_triangles((-13, -13, 0), (13, 13, 90))  # PEN-BULB bbox
        code, out = self._render(box, ["--mesh-check"])
        self.assertEqual(code, 0, out)
        self.assertIn("checks OK, mesh closed", out)
        code, out = self._render(box[:-1], ["--mesh-check"])
        self.assertEqual(code, 1)
        self.assertIn("mesh not closed: 3 open edges", out)
        code, out = self._render(box[:-1], [])  # old behavior: no mesh check
        self.assertEqual(code, 0, out)
        self.assertNotIn("mesh", out)


class SocketAngleTests(unittest.TestCase):
    def test_range_and_grp003(self):
        self.assertEqual(ids(errors_of({"socket_angle": 26})), ["GRP003"])
        self.assertEqual(ids(errors_of({"socket_angle": -1})), ["GRP003"])
        self.assertEqual(ids(errors_of({"socket_angle": "5"})), ["GRP002"])
        self.assertEqual(errors_of({"socket_angle": 0}), [])
        self.assertEqual(grip.SPEC_BY_NAME["socket_angle"][2:4], ((0, 25), 0))

    def test_default_gives_old_wall(self):
        p = full()
        self.assertEqual(p["socket_angle"], 0)
        self.assertEqual(grip.socket_offset(p), 0)
        self.assertAlmostEqual(grip.min_wall(p), 14.5 - SPOON_HALF_DIAG)
        self.assertEqual(grip.expected_bbox(full(socket_angle=10, socket_depth=20)),
                         grip.expected_bbox(p))

    def test_grp017_by_hand_at_15_degrees(self):
        wall = 14.5 - SPOON_HALF_DIAG                      # 7.9479
        ok = full(socket_angle=15, socket_depth=20)          # off 20 x tan 15 = 5.3590
        self.assertAlmostEqual(grip.socket_offset(ok), 20 * math.tan(math.radians(15)))
        self.assertGreaterEqual(wall - grip.socket_offset(ok), 2.4)
        errs = errors_of({"socket_angle": 15, "socket_depth": 21})  # off 5.6269
        self.assertEqual(ids(errs), ["GRP017"])
        self.assertIn("2.32 mm", errs[0])
        code, out = run(["check", os.path.join(SAMPLES, "angled_weighted.json")])
        self.assertEqual(code, 0)
        self.assertIn("socket angle 10 deg, axis offset 10.58 mm, wall at socket bottom 3.87 mm",
                      out)

    def test_grp018_open_end_cap(self):
        params = {"grip_shape": "bulb", "grip_diameter": 26, "shank_shape": "round",
                  "shank_diameter": 9, "end_cap": "open", "grip_length": 90,
                  "socket_depth": 90, "socket_angle": 1}
        self.assertEqual(ids(errors_of(params)), ["GRP018"])

    def test_presets_file_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "grip_presets.json")
            grip.write_presets(path)
            with open(path, encoding="ascii") as fh:
                new = fh.read()
        with open(os.path.join(ROOT, "presets", "grip_presets.json"), encoding="ascii") as fh:
            committed = fh.read().replace("\r\n", "\n")
        self.assertEqual(new, committed)
        for key in grip.NEW_KEYS:
            self.assertNotIn(key, new)
        # A set with a new key that is not the default keeps it in the file.
        data = grip.preset_file_data({"X": full(socket_angle=5, socket_depth=20)})
        self.assertEqual(data["parameterSets"]["X"]["socket_angle"], "5")


class WeightPocketTests(unittest.TestCase):
    def test_grp019_open_end_cap(self):
        params = {"grip_shape": "bulb", "grip_diameter": 26, "shank_shape": "round",
                  "shank_diameter": 9, "end_cap": "open", "grip_length": 90,
                  "socket_depth": 90, "weight_pocket_diameter": 8, "weight_pocket_depth": 10}
        self.assertEqual(ids(errors_of(params)), ["GRP019"])

    def test_grp020_no_floor(self):
        # L 100 - socket 60 - pocket 38 = 2 mm floor.
        errs = errors_of({"weight_pocket_diameter": 10, "weight_pocket_depth": 38})
        self.assertEqual(ids(errs), ["GRP020"])
        self.assertIn("2 mm", errs[0])
        self.assertEqual(errors_of({"weight_pocket_diameter": 10, "weight_pocket_depth": 37}), [])

    def test_grp021_thin_pocket_wall(self):
        base = {"grip_shape": "cylinder", "grip_diameter": 20, "weight_pocket_depth": 20}
        errs = errors_of(dict(base, weight_pocket_diameter=16))   # 10 - 8 = 2.0
        self.assertEqual(ids(errs), ["GRP021"])
        self.assertIn("2.00 mm", errs[0])
        self.assertEqual(errors_of(dict(base, weight_pocket_diameter=15)), [])  # 2.5
        # 0 means no pocket; 1..7.99 is a range error.
        errs = errors_of({"weight_pocket_diameter": 5})
        self.assertEqual(ids(errs), ["GRP003"])
        self.assertIn("(or 0 for none)", errs[0])
        self.assertEqual(ids(errors_of({"weight_pocket_depth": 41})), ["GRP003"])

    def test_volume_by_hand(self):
        p = full(grip_diameter=45, grip_length=130, finger_groove_count=3,
                 weight_pocket_diameter=12, weight_pocket_depth=30)
        self.assertAlmostEqual(grip.pocket_volume_cm3(p), math.pi * 6 ** 2 * 30 / 1000)
        self.assertAlmostEqual(grip.pocket_volume_cm3(p), 3.3929, places=4)
        code, out = run(["check", os.path.join(SAMPLES, "angled_weighted.json")])
        self.assertEqual(code, 0)
        self.assertIn("weight pocket volume 3.39 cm3", out)

    def test_defaults_unchanged(self):
        p = full()
        self.assertEqual((p["weight_pocket_diameter"], p["weight_pocket_depth"]), (0, 0))
        self.assertFalse(grip.has_pocket(p))
        self.assertEqual(grip.pocket_volume_cm3(p), 0.0)
        self.assertFalse(grip.has_pocket(full(weight_pocket_diameter=10)))  # depth 0
        self.assertNotIn("pocket", run(["check", MY_GRIP])[1])
        code, out = run(["suggest", "--hand-length", "180", "--palm-width", "80"])
        for key in grip.NEW_KEYS:
            self.assertNotIn(key, out)


if __name__ == "__main__":
    unittest.main()
