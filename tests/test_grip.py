"""Tests for grip.py. They do not need OpenSCAD."""
import contextlib
import io
import json
import math
import os
import struct
import tempfile
import unittest
from unittest import mock

import grip

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INVALID = os.path.join(ROOT, "samples", "invalid")


def run(argv):
    """Run grip.main and return (exit code, stdout)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = grip.main(argv)
    return code, out.getvalue()


def full(**kw):
    """A valid default set, with overrides."""
    base = {"grip_shape": "contoured", "shank_shape": "flat"}
    base.update(kw)
    errors, _w, filled = grip.validate(base)
    assert not errors, errors
    return filled


def cube_triangles(s=10.0):
    v = [(0, 0, 0), (s, 0, 0), (s, s, 0), (0, s, 0),
         (0, 0, s), (s, 0, s), (s, s, s), (0, s, s)]
    faces = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
             (3, 7, 6), (3, 6, 2), (0, 4, 7), (0, 7, 3), (1, 2, 6), (1, 6, 5)]
    return [tuple(tuple(float(c) for c in v[i]) for i in f) for f in faces]


def write_ascii_stl(path, tris):
    with open(path, "w") as fh:
        fh.write("solid t\n")
        for tri in tris:
            fh.write("facet normal 0 0 0\nouter loop\n")
            for p in tri:
                fh.write("vertex %f %f %f\n" % p)
            fh.write("endloop\nendfacet\n")
        fh.write("endsolid t\n")


def write_binary_stl(path, tris):
    with open(path, "wb") as fh:
        fh.write(b"\0" * 80 + struct.pack("<I", len(tris)))
        for tri in tris:
            fh.write(struct.pack("<12fH", 0, 0, 0, *tri[0], *tri[1], *tri[2], 0))


def errors_of(params):
    return grip.validate(params)[0]


def ids(errors):
    return [e.split(":")[0] for e in errors]


class SuggestTests(unittest.TestCase):
    def test_normal_values(self):
        self.assertEqual(grip.suggest_diameter(180), 32)
        self.assertEqual(grip.suggest_length(80), 100)

    def test_clamps(self):
        self.assertEqual(grip.suggest_diameter(120), 25)   # 21.6 -> clamp up
        self.assertEqual(grip.suggest_diameter(300), 45)   # 54 -> clamp down
        self.assertEqual(grip.suggest_length(40), 70)
        self.assertEqual(grip.suggest_length(150), 130)

    def test_cli_normal(self):
        code, out = run(["suggest", "--hand-length", "180", "--palm-width", "80"])
        self.assertEqual(code, 0)
        self.assertIn("grip_diameter: 32 mm", out)
        self.assertIn("grip_length: 100 mm", out)
        self.assertIn("not a clinical rule", out)

    def test_cli_bad_input_exit_2(self):
        self.assertEqual(run(["suggest", "--hand-length", "100", "--palm-width", "80"])[0], 2)
        self.assertEqual(run(["suggest", "--hand-length", "180", "--palm-width", "120"])[0], 2)
        self.assertEqual(run(["suggest", "--hand-length", "abc", "--palm-width", "80"])[0], 2)
        self.assertEqual(run(["suggest"])[0], 2)

    def test_output_json_is_valid(self):
        for hand, palm in ((120, 55), (180, 80), (230, 110)):
            code, out = run(["suggest", "--hand-length", str(hand), "--palm-width", str(palm)])
            self.assertEqual(code, 0)
            params = json.loads(out[out.index("{"):])
            errors, _w, _f = grip.validate(params)
            self.assertEqual(errors, [], (hand, palm))


class ValidationTests(unittest.TestCase):
    def test_defaults_valid_and_filled(self):
        errors, warnings, filled = grip.validate({})
        self.assertEqual((errors, warnings), ([], []))
        self.assertEqual(filled["grip_diameter"], 32)
        self.assertEqual(filled["finger_groove_count"], 4)
        self.assertEqual(filled["shank_width"], 12)
        self.assertNotIn("bulb_ratio", filled)
        self.assertNotIn("shank_diameter", filled)

    def test_grp001_unknown_key(self):
        self.assertEqual(ids(errors_of({"color": "red"})), ["GRP001"])

    def test_grp001_key_of_other_shape(self):
        errs = errors_of({"grip_shape": "bulb", "groove_depth": 1.5})
        self.assertEqual(ids(errs), ["GRP001"])
        errs = errors_of({"shank_shape": "round", "shank_width": 12})
        self.assertEqual(ids(errs), ["GRP001"])

    def test_grp002_not_a_number_or_whole(self):
        self.assertEqual(ids(errors_of({"grip_diameter": "32"})), ["GRP002"])
        self.assertEqual(ids(errors_of({"finger_groove_count": 2.5})), ["GRP002"])
        self.assertEqual(ids(errors_of({"facets": None})), ["GRP002"])

    def test_bool_rejected(self):
        self.assertEqual(ids(errors_of({"grip_diameter": True})), ["GRP002"])
        self.assertEqual(ids(errors_of({"end_cap": True})), ["GRP004"])

    def test_grp003_out_of_range(self):
        self.assertEqual(ids(errors_of({"grip_diameter": 19})), ["GRP003"])
        self.assertEqual(ids(errors_of({"grip_length": 141})), ["GRP003"])
        self.assertEqual(ids(errors_of({"facets": 31})), ["GRP003"])
        self.assertEqual(ids(errors_of({"shank_clearance": 0.7})), ["GRP003"])

    def test_grp004_bad_choice(self):
        self.assertEqual(ids(errors_of({"grip_shape": "cone"})), ["GRP004"])
        self.assertEqual(ids(errors_of({"end_cap": "half"})), ["GRP004"])

    def test_range_errors_stop_cross_checks(self):
        errs = errors_of({"grip_diameter": 90, "end_cap": "open", "socket_depth": 30})
        self.assertEqual(ids(errs), ["GRP003"])

    def test_invalid_samples_give_exactly_their_id(self):
        names = sorted(os.listdir(INVALID))
        self.assertEqual(len(names), 5)
        for name in names:
            with open(os.path.join(INVALID, name), encoding="utf-8") as fh:
                params = json.load(fh)
            expected = name.split("_")[0].upper()
            self.assertEqual(ids(errors_of(params)), [expected], name)

    def test_grp015_warning_only(self):
        errors, warnings, _f = grip.validate({"socket_depth": 30})
        self.assertEqual(errors, [])
        self.assertEqual(ids(warnings), ["GRP015"])

    def test_grp012_message_text(self):
        errs = errors_of({"end_cap": "open", "socket_depth": 80})
        self.assertIn("set socket_depth to grip_length", errs[0])

    def test_all_presets_valid(self):
        good, bad = grip.preset_sets()
        self.assertEqual(bad, {})
        self.assertEqual(sorted(good), sorted(["SPOON-CONTOUR", "FORK-BULB", "BRUSH-CYL",
                                               "PEN-BULB", "TOOL-LARGE"]))

    def test_check_cli(self):
        code, out = run(["check", os.path.join(ROOT, "samples", "my_grip.json")])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("OK"))
        code, out = run(["check", os.path.join(INVALID, "grp010_thin_wall.json")])
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("GRP010: "))
        self.assertEqual(run(["check", os.path.join(ROOT, "missing.json")])[0], 2)


class GeometryTests(unittest.TestCase):
    def test_socket_size_round(self):
        p = full(shank_shape="round", shank_diameter=8, shank_clearance=0.3)
        self.assertEqual(grip.socket_size(p), (8.6, 8.6))
        self.assertAlmostEqual(grip.socket_half_diagonal(p), 4.3)

    def test_socket_size_flat(self):
        p = full()
        w, t = grip.socket_size(p)
        self.assertAlmostEqual(w, 12.6)
        self.assertAlmostEqual(t, 3.6)
        self.assertAlmostEqual(grip.socket_half_diagonal(p), math.sqrt(12.6 ** 2 + 3.6 ** 2) / 2)

    def test_min_outer_radius_per_shape(self):
        self.assertAlmostEqual(grip.min_outer_radius(full(grip_shape="cylinder")), 16.0)
        self.assertAlmostEqual(grip.min_outer_radius(full()), 14.5)
        self.assertAlmostEqual(grip.min_outer_radius(full(grip_shape="bulb")), 32 / 2.4)

    def test_wall(self):
        p = full()
        self.assertAlmostEqual(grip.min_wall(p), 14.5 - math.sqrt(12.6 ** 2 + 3.6 ** 2) / 2)

    def test_groove_pitch(self):
        self.assertAlmostEqual(grip.groove_pitch(full()), 20.0)
        self.assertAlmostEqual(grip.groove_pitch(full(grip_length=110, finger_groove_count=3)), 30.0)

    def test_bulb_radius_ends_and_middle(self):
        p = full(grip_shape="bulb", grip_diameter=36, bulb_ratio=1.25)
        self.assertAlmostEqual(grip.bulb_radius(p, 0), 18 / 1.25)
        self.assertAlmostEqual(grip.bulb_radius(p, 100), 18 / 1.25)
        self.assertAlmostEqual(grip.bulb_radius(p, 50), 18.0)

    def test_expected_bbox(self):
        lo, hi = grip.expected_bbox(full(grip_diameter=40, grip_length=90))
        self.assertEqual((lo, hi), ((-20.0, -20.0, 0.0), (20.0, 20.0, 90.0)))


class FileTests(unittest.TestCase):
    def test_preset_file_format(self):
        good, _bad = grip.preset_sets()
        data = grip.preset_file_data(good)
        self.assertEqual(data["fileFormatVersion"], "1")
        self.assertEqual(len(data["parameterSets"]), 5)
        self.assertIn("FORK-BULB", data["parameterSets"])

    def test_preset_values_are_strings(self):
        good, _bad = grip.preset_sets()
        for name, values in grip.preset_file_data(good)["parameterSets"].items():
            for key, value in values.items():
                self.assertIsInstance(value, str, (name, key))
        fork = grip.preset_file_data(good)["parameterSets"]["FORK-BULB"]
        self.assertEqual(fork["grip_diameter"], "36")
        self.assertEqual(fork["bulb_ratio"], "1.25")
        self.assertEqual(fork["grip_shape"], "bulb")

    def test_written_preset_file_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "p", "grip_presets.json")
            good, bad = grip.write_presets(path)
            self.assertEqual(bad, {})
            with open(path, encoding="ascii") as fh:
                self.assertEqual(json.load(fh), grip.preset_file_data(good))

    def test_render_command_list_shape(self):
        stl, png = grip.render_commands("openscad", "PEN-BULB", "p.json", "g.scad", "o")
        self.assertEqual(stl[:5], ["openscad", "-p", "p.json", "-P", "PEN-BULB"])
        self.assertEqual(stl[-3:], ["-o", os.path.join("o", "PEN-BULB.stl"), "g.scad"])
        self.assertIn(os.path.join("o", "PEN-BULB_iso.png"), png)
        self.assertEqual(png[-1], "g.scad")

    def test_missing_openscad_message_and_exit_0(self):
        with mock.patch.object(grip, "find_openscad", return_value=None):
            code, out = run(["render", "--only", "PEN-BULB"])
        self.assertEqual(code, 0)
        self.assertIn("OpenSCAD was not found", out)
        self.assertIn("apt-get install openscad", out)

    def test_render_unknown_preset_exit_2(self):
        self.assertEqual(run(["render", "--only", "NOPE"])[0], 2)

    def test_render_with_fake_openscad_checks_files(self):
        # A fake runner writes a cube STL and a small PNG, so the check must fail on both.
        def fake_run(cmd, **_kw):
            out = cmd[cmd.index("-o") + 1]
            if out.endswith(".stl"):
                write_ascii_stl(out, cube_triangles(10))
            else:
                with open(out, "wb") as fh:
                    fh.write(b"\x89PNG\r\n\x1a\n" + b"0" * 10)
            return mock.Mock(returncode=0, stdout="", stderr="")
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(grip, "OUT_DIR", tmp), \
                    mock.patch.object(grip, "PRESET_FILE", os.path.join(tmp, "p.json")), \
                    mock.patch.object(grip, "find_openscad", return_value="fake"), \
                    mock.patch.object(grip.subprocess, "run", side_effect=fake_run):
                code, out = run(["render", "--only", "PEN-BULB"])
        self.assertEqual(code, 1)
        self.assertIn("FAILED", out)
        self.assertIn("bbox", out)
        self.assertIn("PNG is only", out)


class StlTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def path(self, name):
        return os.path.join(self.tmp.name, name)

    def test_read_ascii(self):
        write_ascii_stl(self.path("a.stl"), cube_triangles())
        self.assertEqual(len(grip.read_stl(self.path("a.stl"))), 12)

    def test_read_binary(self):
        write_binary_stl(self.path("b.stl"), cube_triangles())
        tris = grip.read_stl(self.path("b.stl"))
        self.assertEqual(len(tris), 12)
        self.assertEqual(grip.stl_bbox(tris), ((0, 0, 0), (10, 10, 10)))

    def test_bbox_check_pass_and_fail(self):
        tris = cube_triangles(10)
        ok = ((0, 0, 0), (10.3, 10, 10))
        self.assertEqual(grip.check_bbox(tris, ok), [])
        bad = ((0, 0, 0), (12, 10, 10))
        problems = grip.check_bbox(tris, bad)
        self.assertEqual(len(problems), 1)
        self.assertIn("max x", problems[0])
        self.assertEqual(grip.check_bbox([], ok), ["STL has no triangles"])

    def test_volume_of_cube(self):
        self.assertAlmostEqual(grip.stl_volume_mm3(cube_triangles(10)), 1000.0)
        write_binary_stl(self.path("c.stl"), cube_triangles(20))
        self.assertAlmostEqual(grip.stl_volume_mm3(grip.read_stl(self.path("c.stl"))), 8000.0)

    def test_mass_per_material(self):
        write_ascii_stl(self.path("m.stl"), cube_triangles(10))   # 1 cm3
        for material, rho in (("PLA", 1.24), ("PETG", 1.27), ("TPU", 1.21)):
            code, out = run(["mass", self.path("m.stl"), "--material", material])
            self.assertEqual(code, 0)
            self.assertIn(f"({material}, solid)", out)
            self.assertAlmostEqual(grip.mass_g(1000.0, rho), rho)
        code, out = run(["mass", self.path("m.stl"), "--density", "2.0"])
        self.assertIn("mass 2 g", out)
        self.assertEqual(run(["mass", self.path("missing.stl")])[0], 2)

    def test_png_check(self):
        good = self.path("g.png")
        with open(good, "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n" + b"0" * 3000)
        self.assertEqual(grip.check_png(good), [])
        small = self.path("s.png")
        with open(small, "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n")
        self.assertEqual(len(grip.check_png(small)), 1)
        wrong = self.path("w.png")
        with open(wrong, "wb") as fh:
            fh.write(b"x" * 3000)
        self.assertIn("PNG signature is wrong", grip.check_png(wrong))


class DemoTests(unittest.TestCase):
    def test_presets_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(grip, "PRESET_FILE", os.path.join(tmp, "p", "grip_presets.json")):
                code, out = run(["presets"])
        self.assertEqual(code, 0)
        self.assertIn("5 synthetic presets, all valid", out)
        self.assertIn("SPOON-CONTOUR: D 32.0 x L 100.0 mm, socket 12.6 x 3.6 mm", out)

    def test_no_subcommand_exit_2(self):
        self.assertEqual(run([])[0], 2)


if __name__ == "__main__":
    unittest.main()
