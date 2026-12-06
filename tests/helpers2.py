"""Shared helpers for the round tests. The old helpers come from test_grip.py."""
import os

from tests.test_grip import (ROOT, cube_triangles, full, ids, run,  # noqa: F401
                             write_ascii_stl, write_binary_stl)

SAMPLES = os.path.join(ROOT, "samples")


def box_triangles(lo, hi):
    """A closed box from corner lo to corner hi, 12 triangles."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    out = []
    for tri in cube_triangles(1.0):
        out.append(tuple((x0 + (x1 - x0) * x, y0 + (y1 - y0) * y, z0 + (z1 - z0) * z)
                         for x, y, z in tri))
    return out


def write_png(path, size=3000):
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + b"0" * size)
