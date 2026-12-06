# adaptive-grip-generator

[![ci](https://github.com/andrew-myers-collab/adaptive-grip-generator/actions/workflows/ci.yml/badge.svg)](https://github.com/andrew-myers-collab/adaptive-grip-generator/actions/workflows/ci.yml)

Not a medical device. The size suggestion is a starting point. A person must try the grip and check comfort, skin, and that the tool stays tight in the socket.

## Problem
A weak grasp often needs a thicker or shaped handle on a spoon, fork, toothbrush, or pen, and foam tubes do not fit every hand or handle. This project makes printable grips from a few hand and handle measurements. `grip.py` (standard library only) validates the numbers and suggests a size. `grip.scad` (OpenSCAD 2021.01) makes the grip with a socket for a round or flat tool shank.

## Quick start
```
python grip.py suggest --hand-length 180 --palm-width 80   # starting size and a JSON set
python grip.py check samples/my_grip.json                  # validate a set
python grip.py check samples/angled_weighted.json --ends   # angled socket, weight pocket, end walls
python grip.py presets                                     # write presets/grip_presets.json
python grip.py render                                      # needs OpenSCAD; writes out/*.stl, out/*_iso.png
python grip.py render --mesh-check                         # also check that each mesh is closed
python grip.py stlcheck out/SPOON-CONTOUR.stl              # closed-mesh check of one STL
python grip.py mass out/SPOON-CONTOUR.stl --material PETG  # solid-print mass estimate
python -m unittest discover -s tests -t .                  # tests, no OpenSCAD needed
```
To render one set by hand: `openscad -p presets/grip_presets.json -P FORK-BULB -o fork.stl grip.scad`.
Exit codes: 0 OK, 1 validation or render check failed, 2 usage error or missing file. If OpenSCAD is missing, `render` prints how to install it and exits 0. `stlcheck`: 0 closed, 1 open edges or degenerate triangles, 2 unreadable file.

## Sample output
Real output of `python grip.py presets` (run on a development machine):
```
Adaptive grip generator. Not a medical device. Try every grip with the user before regular use.
Wrote presets/grip_presets.json (5 synthetic presets, all valid)
  SPOON-CONTOUR: D 32.0 x L 100.0 mm, socket 12.6 x 3.6 mm, min wall 7.9 mm
  FORK-BULB: D 36.0 x L 110.0 mm, socket d 7.6 mm, min wall 10.6 mm
  BRUSH-CYL: D 28.0 x L 100.0 mm, socket 14.6 x 4.6 mm, min wall 6.3 mm
  PEN-BULB: D 26.0 x L 90.0 mm, socket d 9.6 mm, min wall 6.0 mm
  TOOL-LARGE: D 45.0 x L 130.0 mm, socket 12.6 x 3.6 mm, min wall 14.4 mm
```
Real output of `python grip.py suggest --hand-length 180 --palm-width 80`: `grip_diameter: 32 mm`, `grip_length: 100 mm`, then a JSON set.

## Sample renders from CI
These images and this log come from the `render` job of the GitHub Actions workflow (real OpenSCAD output).

![BRUSH-CYL_iso](docs/renders/BRUSH-CYL_iso.png)
![FORK-BULB_iso](docs/renders/FORK-BULB_iso.png)
![PEN-BULB_iso](docs/renders/PEN-BULB_iso.png)
![SPOON-CONTOUR_iso](docs/renders/SPOON-CONTOUR_iso.png)
![TOOL-LARGE_iso](docs/renders/TOOL-LARGE_iso.png)

```text
Adaptive grip generator. Not a medical device. Try every grip with the user before regular use.
Rendering with /usr/bin/openscad
  SPOON-CONTOUR: 3412 triangles, checks OK, volume 75.9 cm3, mass 94 g (PLA)
  FORK-BULB: 5628 triangles, checks OK, volume 93.3 cm3, mass 116 g (PLA)
  BRUSH-CYL: 524 triangles, checks OK, volume 58.0 cm3, mass 72 g (PLA)
  PEN-BULB: 5632 triangles, checks OK, volume 35.7 cm3, mass 44 g (PLA)
  TOOL-LARGE: 2698 triangles, checks OK, volume 201.9 cm3, mass 250 g (PLA)
```

## Parameters
All lengths in mm. The grip axis is +Z. The socket opens at z = 0.

| Parameter | Range | Default | Meaning |
|---|---|---|---|
| grip_shape | cylinder, bulb, contoured | contoured | contoured = finger grooves |
| grip_diameter | 20..50 | 32 | outer diameter at the widest point |
| grip_length | 60..140 | 100 | overall length |
| finger_groove_count | 0..4 integer | 4 | contoured only |
| groove_depth | 0.5..3.0 | 1.5 | contoured only |
| bulb_ratio | 1.0..1.4 | 1.2 | bulb only: center diameter / end diameter |
| shank_shape | round, flat | flat | tool handle cross-section |
| shank_diameter | 3..14 | 8 | round only |
| shank_width | 5..20 | 12 | flat only |
| shank_thickness | 1.5..6 | 3 | flat only |
| shank_clearance | 0.1..0.6 | 0.3 | added to each side of the socket |
| socket_depth | 20..120 | 60 | socket length from z = 0 |
| end_cap | open, closed | closed | closed keeps 3 mm of solid at the top |
| facets | 32..96 integer | 64 | `$fn` |
| socket_angle | 0..25 | 0 | socket tilt about Y in degrees, pivot at the mouth (z = 0) |
| weight_pocket_diameter | 0 or 8..20 | 0 | 0 = no pocket |
| weight_pocket_depth | 0..40 | 0 | pocket depth from the top (z = L) |

A key for an unused shape (for example `groove_depth` with `bulb`) is an error. Missing optional keys take the defaults.
The last three keys are left out of `presets/grip_presets.json` and the `suggest` output when they have their default, so those files did not change. The defaults give the old shape and the old bounding box.

## Rules
| ID | Rule |
|---|---|
| GRP001 | Unknown key, or a key of another shape or shank |
| GRP002 | Value is not a number, or not whole where a whole number is needed |
| GRP003 | Value is out of range |
| GRP004 | Choice is not allowed |
| GRP010 | Wall (minimum outer radius minus socket half-diagonal) is under 2.4 mm |
| GRP011 | Closed end cap and socket_depth > grip_length - 3 |
| GRP012 | Open end cap and socket_depth != grip_length |
| GRP013 | Contoured: groove pitch (length - 20) / count is under 14 mm |
| GRP014 | Contoured with finger_groove_count 0 (use cylinder) |
| GRP015 | Warning only: socket_depth is under 40 percent of grip_length |
| GRP016 | Only with `--ends`: wall at a chamfered end is under 2.4 mm |
| GRP017 | socket_angle > 0 and the wall at the socket bottom (min wall - socket_depth x tan(angle)) is under 2.4 mm |
| GRP018 | socket_angle > 0 and end_cap open |
| GRP019 | Weight pocket and end_cap open |
| GRP020 | Weight pocket and grip_length - weight_pocket_depth - socket_depth < 3 (no floor) |
| GRP021 | Weight pocket and minimum outer radius - weight_pocket_diameter / 2 < 2.4 |

Range checks run first. Cross checks (GRP010 and up) run only when the ranges pass. GRP017 does not repeat a GRP010 error.

### End walls (`--ends`)
`check FILE --ends` and `presets --ends` also check the wall at the socket mouth (z = 0) and, for an open end cap, at the top (z = L). The 1 mm chamfer makes the outer radius at the end `outer_r(1) - 1`, where `outer_r` is the bulb curve for a bulb and D/2 for the other shapes. The grooves start at z >= 10, so they do not cut the end. End wall = that radius - socket half-diagonal. Below 2.4 mm gives GRP016. Without `--ends` the output and exit code do not change. Planted example: `samples/invalid_ends/grp016_mouth_wall.json` (it is not in `samples/invalid/`, because it is valid without the flag).

### Closed-mesh check (`stlcheck`, `render --mesh-check`)
`python grip.py stlcheck FILE.stl [--format text|json]` reads an ASCII or binary STL. Each vertex is keyed by its coordinates rounded to 4 decimals. The mesh is closed when every undirected edge occurs exactly twice and no triangle has an area under 1e-9 mm2. It prints the triangle count, open-edge count, degenerate count, and bounding box. `render --mesh-check` adds this check to each rendered STL. A closed mesh is still not proof of printability.

### Angled socket (`socket_angle`)
For a bent utensil the socket can tilt up to 25 degrees about Y, with the pivot at the socket mouth. The side offset of the socket axis at the socket bottom is `socket_depth x tan(angle)`. The wall that is left must be 2.4 mm or more (GRP017). An open end cap with an angle is an error (GRP018). The outer shape and bounding box do not change. `check` prints the offset and the wall at the socket bottom when the angle is above 0. The `.scad` render of this feature is verified only in GitHub Actions.

### Weight pocket (`weight_pocket_diameter`, `weight_pocket_depth`)
A cylinder pocket opens at the top (z = L) on the grip axis. The pocket is made only when both values are above 0. `check` prints its volume, `pi x (d/2)^2 x depth / 1000` cm3. It needs a closed end cap (GRP019), a floor of 3 mm or more between the socket and the pocket (GRP020), and a wall of 2.4 mm or more around it (GRP021). The user fills and seals the pocket. This tool does not say which fill material is safe or how much weight is right. The `.scad` render of this feature is verified only in GitHub Actions.

Size suggestion (this project's own heuristic, not a clinical rule or a standard):
- grip_diameter = round(0.18 x hand length), clamped to 25..45.
- grip_length = palm width + 20, clamped to 70..130.
- Inputs: hand length 120..230, palm width 55..110, else exit 2.
- With the allowed inputs the upper clamps never trigger. They stay as a guard.

## How to measure
- Hand length: wrist crease to the tip of the middle finger.
- Palm width: across the knuckles.

## Print notes
These are suggestions, not tested settings.
- PETG or TPU. TPU gives a softer grip. PLA is stiffer and can crack at a thin wall.
- Use 100 percent infill near the socket.
- Print with the grip axis vertical. Test the socket with the real tool before regular use.
- `grip.py mass` gives a solid-print upper bound. Infill lowers the real mass.

## Design notes
- `grip.py` is the single source of truth for the presets and the rules. `grip.scad` repeats the geometry rules, and `render` checks that the STL matches the expected bounding box.
- Chamfers (1 mm, 45 degrees) are part of the `rotate_extrude` profile. The model does not use `minkowski()`.
- The bulb profile is `r(z) = r_end + (D/2 - r_end) * sin(pi * z / L)` sampled at 40 points.
- Finger grooves are tori cut on the +X side only, so one side of the grip stays round.
- A short grip from `suggest` lowers the groove count and socket depth when the defaults would fail GRP011 or GRP013.
- The suggestion rounds halves up.
- Tests use `unittest` and do not need OpenSCAD. Only the CI `render` job runs OpenSCAD.
- The socket in `grip.scad` starts 20 mm below z = 0, so a tilted socket still opens fully at the mouth. With angle 0 the cut is the same as before.

## Limits
- No strap cuffs or multi-material prints.
- The angled socket tilts in one plane only (about Y). GRP017 uses `tan(angle)`, which is a little more strict than the real offset.
- The weight pocket is a plain cylinder at the top. The tool does not model the fill or its seal.
- No claim of clinical benefit. No measured fit to a real person.
- Only OpenSCAD 2021.01 features are used.
- The wall rule (GRP010) uses the minimum outer radius. The end chamfers are checked only with `--ends`.
- `render` checks the bounding box and volume; `--mesh-check` and `stlcheck` add a closed-mesh check. None of these prove the shape is printable.

All data is synthetic. The presets are invented examples.

## License
MIT. See `LICENSE`.
