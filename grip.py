"""Adaptive grip generator: validate, suggest, render and check printable tool grips.

Standard library only. The OpenSCAD model is grip.scad (OpenSCAD 2021.01).
All lengths are in mm. The grip axis is +Z and the socket opens at z = 0.
"""
import argparse
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PRESET_FILE = os.path.join(HERE, "presets", "grip_presets.json")
SCAD_FILE = os.path.join(HERE, "grip.scad")
OUT_DIR = os.path.join(HERE, "out")

BANNER = ("Adaptive grip generator. Not a medical device. "
          "Try every grip with the user before regular use.")

MIN_WALL = 2.4        # mm, rule GRP010
MIN_PITCH = 14.0      # mm, rule GRP013
BBOX_TOL = 0.5        # mm, render check (facet error allowed)
RENDER_TIMEOUT = 1800  # seconds per OpenSCAD call
DENSITY = {"PLA": 1.24, "PETG": 1.27, "TPU": 1.21}  # g/cm3

# name, kind, range or choices, default, scope (None = always used)
# kind: "choice", "int" (whole number), "num" (any number)
SPEC = [
    ("grip_shape", "choice", ("cylinder", "bulb", "contoured"), "contoured", None),
    ("grip_diameter", "num", (20, 50), 32, None),
    ("grip_length", "num", (60, 140), 100, None),
    ("finger_groove_count", "int", (0, 4), 4, ("grip_shape", "contoured")),
    ("groove_depth", "num", (0.5, 3.0), 1.5, ("grip_shape", "contoured")),
    ("bulb_ratio", "num", (1.0, 1.4), 1.2, ("grip_shape", "bulb")),
    ("shank_shape", "choice", ("round", "flat"), "flat", None),
    ("shank_diameter", "num", (3, 14), 8, ("shank_shape", "round")),
    ("shank_width", "num", (5, 20), 12, ("shank_shape", "flat")),
    ("shank_thickness", "num", (1.5, 6), 3, ("shank_shape", "flat")),
    ("shank_clearance", "num", (0.1, 0.6), 0.3, None),
    ("socket_depth", "num", (20, 120), 60, None),
    ("end_cap", "choice", ("open", "closed"), "closed", None),
    ("facets", "int", (32, 96), 64, None),
]
SPEC_BY_NAME = {row[0]: row for row in SPEC}

# Synthetic presets. Only the keys that differ from the defaults are listed.
PRESETS = {
    "SPOON-CONTOUR": {},
    "FORK-BULB": {"grip_shape": "bulb", "grip_diameter": 36, "grip_length": 110,
                  "bulb_ratio": 1.25, "shank_shape": "round", "shank_diameter": 7,
                  "shank_clearance": 0.3, "socket_depth": 70, "end_cap": "closed",
                  "facets": 64},
    "BRUSH-CYL": {"grip_shape": "cylinder", "grip_diameter": 28, "shank_shape": "flat",
                  "shank_width": 14, "shank_thickness": 4, "socket_depth": 50},
    "PEN-BULB": {"grip_shape": "bulb", "grip_diameter": 26, "shank_shape": "round",
                 "shank_diameter": 9, "end_cap": "open", "grip_length": 90,
                 "socket_depth": 90},
    "TOOL-LARGE": {"grip_shape": "contoured", "grip_diameter": 45, "grip_length": 130,
                   "finger_groove_count": 3},
}


# ---------------------------------------------------------------- helpers

def fmt(value):
    """Format a number without a useless '.0'."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def clamp(value, low, high):
    return max(low, min(high, value))


def round_half_up(value):
    return int(math.floor(value + 0.5))


# ---------------------------------------------------------------- suggestion

def suggest_diameter(hand_length):
    """Rule 1: starting heuristic of this project, not a clinical rule."""
    return clamp(round_half_up(0.18 * hand_length), 25, 45)


def suggest_length(palm_width):
    """Rule 2."""
    return clamp(palm_width + 20, 70, 130)


def suggest_set(hand_length, palm_width):
    """Return a parameter set: suggested size plus defaults for the rest.

    The default socket depth and groove count are lowered only when a short
    grip would otherwise fail validation (GRP011, GRP013).
    """
    diameter = suggest_diameter(hand_length)
    length = suggest_length(palm_width)
    if float(length).is_integer():
        length = int(length)
    params = {"grip_shape": "contoured", "grip_diameter": diameter,
              "grip_length": length}
    params["finger_groove_count"] = min(4, int((length - 20) // MIN_PITCH))
    params["socket_depth"] = min(60, length - 3)
    for name, _kind, _rng, default, scope in SPEC:
        if name not in params and (scope is None or scope[1] == _default_of(scope[0])):
            params[name] = default
    return params


def _default_of(name):
    return SPEC_BY_NAME[name][3]


# ---------------------------------------------------------------- validation

def _applies(scope, shape, shank):
    """True when a parameter with this scope is used for the given shapes."""
    if scope is None:
        return True
    return (shape if scope[0] == "grip_shape" else shank) == scope[1]


def _check_value(name, kind, rng, value):
    """Return an error line for one value, or None when it is fine."""
    if kind == "choice":
        if not isinstance(value, str) or value not in rng:
            return f"GRP004: {name} must be one of {', '.join(rng)}"
        return None
    is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
    if not is_number or not math.isfinite(value):
        return f"GRP002: {name} must be a number"
    if kind == "int" and float(value) != int(value):
        return f"GRP002: {name} must be a whole number"
    if not rng[0] <= value <= rng[1]:
        return f"GRP003: {name} {fmt(value)} is outside {fmt(rng[0])}..{fmt(rng[1])}"
    return None


def validate(params):
    """Validate a parameter set.

    Returns (errors, warnings, filled). Each message starts with its GRP ID.
    Range checks run first. Cross checks run only when they all pass.
    """
    errors, warnings = [], []
    if not isinstance(params, dict):
        return ["GRP001: the parameter set must be a JSON object"], [], {}
    shape = params.get("grip_shape", _default_of("grip_shape"))
    shank = params.get("shank_shape", _default_of("shank_shape"))
    shape_ok = shape in SPEC_BY_NAME["grip_shape"][2] if isinstance(shape, str) else False
    shank_ok = shank in SPEC_BY_NAME["shank_shape"][2] if isinstance(shank, str) else False

    for name, value in params.items():
        if name not in SPEC_BY_NAME:
            errors.append(f"GRP001: unknown key {name}")
            continue
        _n, kind, rng, _d, scope = SPEC_BY_NAME[name]
        if scope is not None:
            known = shape_ok if scope[0] == "grip_shape" else shank_ok
            if known and not _applies(scope, shape, shank):
                errors.append(f"GRP001: key {name} is only for {scope[0]} {scope[1]}")
                continue
        problem = _check_value(name, kind, rng, value)
        if problem:
            errors.append(problem)
    if errors:
        return errors, warnings, {}

    filled = {}
    for name, _kind, _rng, default, scope in SPEC:
        if _applies(scope, shape, shank):
            filled[name] = params.get(name, default)

    length = filled["grip_length"]
    depth = filled["socket_depth"]
    wall = min_wall(filled)
    if wall < MIN_WALL:
        errors.append(f"GRP010: wall {wall:.2f} mm is under {MIN_WALL} mm "
                      "(reduce the shank or clearance, or increase grip_diameter)")
    if filled["end_cap"] == "closed" and depth > length - 3:
        errors.append(f"GRP011: closed end_cap needs socket_depth {fmt(depth)} "
                      f"<= grip_length - 3 = {fmt(length - 3)}")
    if filled["end_cap"] == "open" and depth != length:
        errors.append(f"GRP012: open end_cap runs the socket the full length; "
                      f"set socket_depth to grip_length ({fmt(length)})")
    if shape == "contoured":
        count = filled["finger_groove_count"]
        if count == 0:
            errors.append("GRP014: finger_groove_count is 0; use grip_shape cylinder instead")
        elif groove_pitch(filled) < MIN_PITCH:
            errors.append(f"GRP013: groove pitch {groove_pitch(filled):.1f} mm is under "
                          f"{MIN_PITCH:.0f} mm (use a longer grip or fewer grooves)")
    if depth < 0.4 * length:
        warnings.append(f"GRP015: warning: socket_depth {fmt(depth)} is under 40 percent of "
                        "grip_length; the socket may be too short to hold the tool")
    return errors, warnings, filled


# ---------------------------------------------------------------- geometry

def socket_size(p):
    """Socket cross-section (width, thickness). A round socket gives (d, d)."""
    c = p["shank_clearance"]
    if p["shank_shape"] == "round":
        d = p["shank_diameter"] + 2 * c
        return d, d
    return p["shank_width"] + 2 * c, p["shank_thickness"] + 2 * c


def socket_half_diagonal(p):
    """Rule 3: the largest radius the socket reaches from the axis."""
    w, t = socket_size(p)
    if p["shank_shape"] == "round":
        return w / 2
    return math.sqrt(w * w + t * t) / 2


def min_outer_radius(p):
    """Rule 4."""
    radius = p["grip_diameter"] / 2
    if p["grip_shape"] == "cylinder":
        return radius
    if p["grip_shape"] == "contoured":
        return radius - p["groove_depth"]
    return p["grip_diameter"] / (2 * p["bulb_ratio"])


def min_wall(p):
    return min_outer_radius(p) - socket_half_diagonal(p)


def groove_pitch(p):
    return (p["grip_length"] - 20) / p["finger_groove_count"]


def bulb_radius(p, z):
    """Rule 5: outer radius of the bulb grip at height z."""
    r_end = p["grip_diameter"] / (2 * p["bulb_ratio"])
    return r_end + (p["grip_diameter"] / 2 - r_end) * math.sin(math.pi * z / p["grip_length"])


def expected_bbox(p):
    """Rule 6: ((xmin, ymin, zmin), (xmax, ymax, zmax))."""
    r = p["grip_diameter"] / 2
    return (-r, -r, 0.0), (r, r, float(p["grip_length"]))


def describe(p):
    """One line of derived values."""
    w, t = socket_size(p)
    sock = f"{w:.1f} x {t:.1f} mm" if p["shank_shape"] == "flat" else f"d {w:.1f} mm"
    return (f"D {float(p['grip_diameter']):.1f} x L {float(p['grip_length']):.1f} mm, "
            f"socket {sock}, min wall {min_wall(p):.1f} mm")


# ---------------------------------------------------------------- presets

def preset_sets():
    """Return {name: filled set} and {name: errors} for all presets."""
    good, bad = {}, {}
    for name, overrides in PRESETS.items():
        errors, _warn, filled = validate(overrides)
        if errors:
            bad[name] = errors
        else:
            good[name] = filled
    return good, bad


def preset_file_data(sets):
    """OpenSCAD parameter set file, format version 1. All values are strings."""
    return {"fileFormatVersion": "1",
            "parameterSets": {name: {k: fmt(v) if not isinstance(v, str) else v
                                     for k, v in s.items()}
                              for name, s in sets.items()}}


def write_presets(path=None):
    path = path or PRESET_FILE
    good, bad = preset_sets()
    if bad:
        return good, bad
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="ascii", newline="\n") as fh:
        json.dump(preset_file_data(good), fh, indent=2)
        fh.write("\n")
    return good, bad


# ---------------------------------------------------------------- STL and PNG

def read_stl(path):
    """Return a list of triangles. Each is three (x, y, z) tuples. ASCII or binary."""
    with open(path, "rb") as fh:
        data = fh.read()
    if len(data) >= 84:
        count = struct.unpack_from("<I", data, 80)[0]
        if len(data) == 84 + 50 * count:
            tris = []
            for i in range(count):
                v = struct.unpack_from("<12f", data, 84 + 50 * i)
                tris.append((v[3:6], v[6:9], v[9:12]))
            return tris
    text = data.decode("ascii", errors="replace")
    pts = [tuple(float(x) for x in m)
           for m in re.findall(r"vertex\s+(\S+)\s+(\S+)\s+(\S+)", text)]
    if len(pts) % 3:
        raise ValueError("STL vertex count is not a multiple of 3")
    return [tuple(pts[i:i + 3]) for i in range(0, len(pts), 3)]


def stl_bbox(tris):
    pts = [v for tri in tris for v in tri]
    return (tuple(min(p[i] for p in pts) for i in range(3)),
            tuple(max(p[i] for p in pts) for i in range(3)))


def stl_volume_mm3(tris):
    """Volume from signed tetrahedra. The sign depends on the winding, so use abs."""
    total = 0.0
    for a, b, c in tris:
        total += (a[0] * (b[1] * c[2] - b[2] * c[1])
                  - a[1] * (b[0] * c[2] - b[2] * c[0])
                  + a[2] * (b[0] * c[1] - b[1] * c[0]))
    return abs(total) / 6.0


def check_bbox(tris, expected, tol=BBOX_TOL):
    """Return a list of problems. An empty list means the bounding box matches."""
    if not tris:
        return ["STL has no triangles"]
    got = stl_bbox(tris)
    problems = []
    for k, label in enumerate(("min", "max")):
        for i, axis in enumerate("xyz"):
            if abs(got[k][i] - expected[k][i]) > tol:
                problems.append(f"bbox {label} {axis} is {got[k][i]:.2f}, "
                                f"expected {expected[k][i]:.2f}")
    return problems


def check_stl(path, params):
    """Rule 6 for the STL: bounding box and volume. Returns (problems, tris)."""
    try:
        tris = read_stl(path)
    except (OSError, ValueError, struct.error) as exc:
        return [f"cannot read STL: {exc}"], []
    problems = check_bbox(tris, expected_bbox(params))
    if tris and stl_volume_mm3(tris) <= 0:
        problems.append("STL volume is not positive")
    return problems, tris


def check_png(path):
    """Rule 6 for the PNG: signature and size above 2000 bytes."""
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError as exc:
        return [f"cannot read PNG: {exc}"]
    problems = []
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        problems.append("PNG signature is wrong")
    if len(data) <= 2000:
        problems.append(f"PNG is only {len(data)} bytes")
    return problems


def mass_g(volume_mm3, density):
    return volume_mm3 / 1000.0 * density


# ---------------------------------------------------------------- render

INSTALL_HELP = ("OpenSCAD was not found. Install it, then run this command again:\n"
                "  Ubuntu/Debian: sudo apt-get install openscad xvfb\n"
                "  Windows/macOS: https://openscad.org/downloads.html\n"
                "Set the OPENSCAD environment variable to use a program that is not on PATH.")


def find_openscad():
    """Return the OpenSCAD program path, or None."""
    env = os.environ.get("OPENSCAD")
    if env and os.path.exists(env):
        return env
    found = shutil.which("openscad")
    if found:
        return found
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if base:
            for exe in ("openscad.com", "openscad.exe"):
                cand = os.path.join(base, "OpenSCAD", exe)
                if os.path.exists(cand):
                    return cand
    return None


def render_commands(exe, name, presets=None, scad=None, out_dir=None):
    """Return [stl_command, png_command] for one preset."""
    presets, scad, out_dir = presets or PRESET_FILE, scad or SCAD_FILE, out_dir or OUT_DIR
    base = [exe, "-p", presets, "-P", name]
    stl = os.path.join(out_dir, f"{name}.stl")
    png = os.path.join(out_dir, f"{name}_iso.png")
    return [base + ["-o", stl, scad],
            base + ["-o", png, "--imgsize=800,800", "--viewall", "--autocenter", scad]]


def cmd_render(only=None):
    good, bad = write_presets()
    if bad:
        for name, errs in bad.items():
            print(f"{name}: " + "; ".join(errs))
        return 1
    names = list(good)
    if only is not None:
        if only not in good:
            print(f"error: unknown preset {only}. Known: {', '.join(good)}", file=sys.stderr)
            return 2
        names = [only]
    print(BANNER)
    exe = find_openscad()
    if exe is None:
        print(INSTALL_HELP)
        return 0
    os.makedirs(OUT_DIR, exist_ok=True)
    print(f"Rendering with {exe}")
    failed = False
    for name in names:
        stl_path = os.path.join(OUT_DIR, f"{name}.stl")
        png_path = os.path.join(OUT_DIR, f"{name}_iso.png")
        for path in (stl_path, png_path):
            if os.path.exists(path):
                os.remove(path)
        problems, tris = [], []
        for cmd in render_commands(exe, name):
            try:
                run = subprocess.run(cmd, capture_output=True, text=True,
                                     timeout=RENDER_TIMEOUT)
            except (OSError, subprocess.TimeoutExpired) as exc:
                problems.append(f"OpenSCAD did not run: {exc}")
                break
            if run.returncode != 0:
                tail = (run.stderr or run.stdout).strip().splitlines()[-3:]
                problems.append(f"OpenSCAD exit {run.returncode}: " + " | ".join(tail))
                break
        if not problems:
            problems, tris = check_stl(stl_path, good[name])
            problems += check_png(png_path)
        if problems:
            failed = True
            print(f"  {name}: FAILED: " + "; ".join(problems))
        else:
            vol = stl_volume_mm3(tris)
            print(f"  {name}: {len(tris)} triangles, checks OK, volume {vol / 1000:.1f} cm3, "
                  f"mass {mass_g(vol, DENSITY['PLA']):.0f} g (PLA)")
    return 1 if failed else 0


# ---------------------------------------------------------------- commands

def cmd_suggest(hand_length, palm_width):
    if not 120 <= hand_length <= 230:
        print("error: --hand-length must be 120..230 mm", file=sys.stderr)
        return 2
    if not 55 <= palm_width <= 110:
        print("error: --palm-width must be 55..110 mm", file=sys.stderr)
        return 2
    params = suggest_set(hand_length, palm_width)
    errors, _warn, _filled = validate(params)
    if errors:  # cannot happen for valid inputs; fail loudly if it does
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(BANNER)
    print(f"grip_diameter: {fmt(params['grip_diameter'])} mm")
    print(f"grip_length: {fmt(params['grip_length'])} mm")
    print("These are a starting point from a project heuristic, not a clinical rule.")
    print(json.dumps(params, indent=2))
    return 0


def cmd_check(path):
    try:
        with open(path, encoding="utf-8") as fh:
            params = json.load(fh)
    except OSError as exc:
        print(f"error: cannot read {path}: {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"error: {path} is not valid JSON: {exc}", file=sys.stderr)
        return 2
    errors, warnings, filled = validate(params)
    if errors:
        print("\n".join(errors))
        return 1
    print("OK")
    print(describe(filled))
    lo, hi = expected_bbox(filled)
    print(f"min outer radius {min_outer_radius(filled):.2f} mm, "
          f"socket half-diagonal {socket_half_diagonal(filled):.2f} mm")
    print("bounding box " + " x ".join(f"{b - a:.1f}" for a, b in zip(lo, hi)) + " mm")
    for line in warnings:
        print(line)
    return 0


def cmd_presets():
    print(BANNER)
    good, bad = write_presets()
    if bad:
        for name, errs in bad.items():
            print(f"  {name}: " + "; ".join(errs))
        return 1
    try:
        rel = os.path.relpath(PRESET_FILE, HERE)
    except ValueError:  # Windows: the file is on a different drive
        rel = PRESET_FILE
    rel = rel.replace(os.sep, "/")
    print(f"Wrote {rel} ({len(good)} synthetic presets, all valid)")
    for name, p in good.items():
        print(f"  {name}: {describe(p)}")
    return 0


def cmd_mass(path, material, density):
    if not os.path.exists(path):
        print(f"error: file not found: {path}", file=sys.stderr)
        return 2
    try:
        tris = read_stl(path)
    except (OSError, ValueError, struct.error) as exc:
        print(f"error: cannot read STL: {exc}", file=sys.stderr)
        return 1
    if not tris:
        print("error: STL has no triangles", file=sys.stderr)
        return 1
    vol = stl_volume_mm3(tris)
    if density is not None:
        rho, label = density, f"density {density:g} g/cm3"
    else:
        rho, label = DENSITY[material], material
    print(f"{len(tris)} triangles, volume {vol / 1000:.1f} cm3, "
          f"mass {mass_g(vol, rho):.0f} g ({label}, solid)")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(prog="grip.py", description=BANNER)
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("suggest", help="suggest a grip size from hand measurements")
    s.add_argument("--hand-length", type=float, required=True, metavar="MM")
    s.add_argument("--palm-width", type=float, required=True, metavar="MM")
    c = sub.add_parser("check", help="validate a parameter JSON file")
    c.add_argument("file")
    sub.add_parser("presets", help="validate presets and write presets/grip_presets.json")
    r = sub.add_parser("render", help="render presets with OpenSCAD and check the STL files")
    r.add_argument("--only", metavar="NAME")
    m = sub.add_parser("mass", help="estimate the mass of a solid STL")
    m.add_argument("stl")
    m.add_argument("--material", choices=sorted(DENSITY), default="PLA")
    m.add_argument("--density", type=float, metavar="G_CM3")
    return parser


def main(argv=None):
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:  # argparse exits with 2 on a usage error
        return exc.code if isinstance(exc.code, int) else 2
    if args.command == "suggest":
        return cmd_suggest(args.hand_length, args.palm_width)
    if args.command == "check":
        return cmd_check(args.file)
    if args.command == "presets":
        return cmd_presets()
    if args.command == "render":
        return cmd_render(args.only)
    if args.density is not None and args.density <= 0:
        print("error: --density must be above 0", file=sys.stderr)
        return 2
    return cmd_mass(args.stl, args.material, args.density)


if __name__ == "__main__":
    sys.exit(main())
