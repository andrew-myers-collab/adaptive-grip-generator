# adaptive-grip-generator

[![ci](https://github.com/andrew-myers-collab/adaptive-grip-generator/actions/workflows/ci.yml/badge.svg)](https://github.com/andrew-myers-collab/adaptive-grip-generator/actions/workflows/ci.yml)

Not a medical device. The size suggestion is a starting point. A person must try the grip and check comfort, skin, and that the tool stays tight in the socket.

## Problem
A weak grasp often needs a thicker or shaped handle on a spoon, fork, toothbrush, or pen, and foam tubes do not fit every hand or handle. This project makes printable grips from a few hand and handle measurements. `grip.py` (standard library only) validates the numbers and suggests a size. `grip.scad` (OpenSCAD 2021.01) makes the grip with a socket for a round or flat tool shank.

## Quick start
```
python grip.py suggest --hand-length 180 --palm-width 80   # starting size and a JSON set
python grip.py check samples/my_grip.json                  # validate a set
python grip.py presets                                     # write presets/grip_presets.json
python grip.py render                                      # needs OpenSCAD; writes out/*.stl, out/*_iso.png
python grip.py mass out/SPOON-CONTOUR.stl --material PETG  # solid-print mass estimate
python -m unittest discover -s tests -t .                  # tests, no OpenSCAD needed
```
To render one set by hand: `openscad -p presets/grip_presets.json -P FORK-BULB -o fork.stl grip.scad`.
Exit codes: 0 OK, 1 validation or render check failed, 2 usage error or missing file. If OpenSCAD is missing, `render` prints how to install it and exits 0.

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

A key for an unused shape (for example `groove_depth` with `bulb`) is an error. Missing optional keys take the defaults.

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

Range checks run first. Cross checks (GRP010 and up) run only when the ranges pass.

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

## Limits
- No bent or angled utensils, weighted grips, strap cuffs, or multi-material prints.
- No claim of clinical benefit. No measured fit to a real person.
- Only OpenSCAD 2021.01 features are used.
- The wall rule uses the minimum outer radius. It does not model the end chamfers.
- The STL check compares the bounding box and volume only. It does not prove the shape is printable.

All data is synthetic. The presets are invented examples.

## License
MIT. See `LICENSE`.
