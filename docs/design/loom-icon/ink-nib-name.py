"""Draws the name "Loom" with a broad pen and prints its outline as one SVG path.

uv run --no-project --with shapely python ink-nib-name.py
"""

import math

from shapely.geometry import Polygon
from shapely.ops import unary_union

NIB_WIDTH, NIB_ANGLE, SOFTNESS = 1.75, 32, 0.55


def bez(p0, p1, p2, p3, n=40):
    return [
        tuple(
            (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t * t * c + t**3 * d
            for a, b, c, d in zip(p0, p1, p2, p3)
        )
        for t in [i / n for i in range(n + 1)]
    ]


def path(d):
    """The points along a path of absolute M, L and C."""
    out = []
    cur = []
    tok = d.replace(",", " ").split()
    i = 0
    while i < len(tok):
        c = tok[i]
        i += 1
        if c == "M":
            cur = [(float(tok[i]), float(tok[i + 1]))]
            out.append(cur)
            i += 2
        elif c == "L":
            p = (float(tok[i]), float(tok[i + 1]))
            a = cur[-1]
            cur += [(a[0] + (p[0] - a[0]) * k / 12, a[1] + (p[1] - a[1]) * k / 12) for k in range(1, 13)]
            i += 2
        elif c == "C":
            v = list(map(float, tok[i : i + 6]))
            i += 6
            cur += bez(cur[-1], v[:2], v[2:4], v[4:])[1:]
    return out


def o(cx, rx=5, ry=5.2, cy=-5):
    k = 0.5523
    return f"M {cx} {cy - ry} C {cx - rx * k} {cy - ry} {cx - rx} {cy - ry * k} {cx - rx} {cy} C {cx - rx} {cy + ry * k} {cx - rx * k} {cy + ry} {cx} {cy + ry} C {cx + rx * k} {cy + ry} {cx + rx} {cy + ry * k} {cx + rx} {cy} C {cx + rx} {cy - ry * k} {cx + rx * k} {cy - ry} {cx} {cy - ry} "


STROKES = (
    "M 0.2 -14.6 C 1.4 -15.6 2.6 -15.4 2.7 -13.6 C 2.8 -9 2.4 -4 1.6 -0.4 C 4.5 -1.1 7 0.5 10.4 -1.2 "
    + o(15.9, 4.6)
    + o(27.7, 4.6)
    + "M 34.6 -8.6 C 35.8 -10 36.8 -10 36.8 -8 L 36.8 0 M 36.8 -6.4 C 38.4 -9.4 43 -11.8 43.2 -7 L 43.2 0 M 43.2 -6.4 C 44.8 -9.4 49.4 -11.8 49.6 -7 L 49.6 -2.4 C 49.6 -0.2 50.8 0 52.2 -1"
)
dx = NIB_WIDTH / 2 * math.cos(math.radians(NIB_ANGLE))
dy = -NIB_WIDTH / 2 * math.sin(math.radians(NIB_ANGLE))
ink = unary_union(
    [
        Polygon([(x0 - dx, y0 - dy), (x0 + dx, y0 + dy), (x1 + dx, y1 + dy), (x1 - dx, y1 - dy)]).buffer(
            SOFTNESS / 2, 8
        )
        for line in path(STROKES)
        for (x0, y0), (x1, y1) in zip(line, line[1:])
        if (x0, y0) != (x1, y1)
    ]
).simplify(0.012)
rings = [ring for part in getattr(ink, "geoms", [ink]) for ring in (part.exterior, *part.interiors)]
print("".join("M" + "L".join(f"{x:.2f} {y:.2f}" for x, y in list(ring.coords)[:-1]) + "Z" for ring in rings))
