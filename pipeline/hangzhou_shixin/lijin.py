"""Jiangnan Lijin. Two-storey returns, interleaved projecting balconies
and a split rear elevation. See feihong.py for views and height limits.
"""

import numpy as np
from hangzhou_west.geometry import lift, rounded_rect
from shapely.geometry import Polygon

from .profiles import place, strip
from .residence import (
    EAST,
    NORTH,
    SOUTH,
    WEST,
    Face,
    frame,
    ground,
    palette,
    room,
    storey_lines,
    terrace,
)

LOBBY = 4.18
FLOOR = 2.95
HEAD = 2.61
# Spatial labels are used instead of guessing door numbers. The 24-storey
# building in the lee of the southern row is occluded from the railway.
FLOORS = {10: 29, 11: 29, 12: 33, 13: 33, 14: 30, 16: 30, 17: 33}


def height(k):
    return round(LOBBY + FLOOR * (FLOORS[k] - 1) + HEAD, 2)


def side_loggia(f, d, y, w, x=0.0):
    """Individual rectangular balconies with shadow under the lip."""
    f.box('skin', x, y + 0.019, d + 0.614, w, 0.241, 1.531)
    f.box('post', x, y - 0.104, d + 0.589, w - 0.138, 0.062, 1.49)
    f.box('smoke', x, y + 0.63, d + 1.295, w - 0.13, 0.969, 0.069)
    f.box('rail', x, y + 1.144, d + 1.302, w - 0.05, 0.083, 0.118)
    f.box('rail', x, y + 0.645, d + 1.317, 0.047, 1.002, 0.077)
    for s in (-1, 1):
        t = x + s * (w * 0.5 - 0.064)
        f.box('smoke', t, y + 0.643, d + 0.633, 0.069, 0.96, 1.268)
        f.box('rail', t, y + 0.641, d + 1.307, 0.082, 1.073, 0.081)
        f.box('rail', t, y + 1.154, d + 0.649, 0.102, 0.064, 1.219)
        f.box('rib', x + s * w * 0.382, y - 0.172, d + 0.376, 0.12, 0.198, 0.976)


def corner(a, sign, w, d, ys):
    """Curved return at the sunny corner, spanning both elevations."""
    u = w - 1.216
    z = d - 1.163
    angle = np.linspace(0.0, np.pi / 2, 8)
    edge = np.column_stack((np.cos(angle), np.sin(angle)))
    # The plate has a single outer radius. Inside it turns back against
    # two walls, leaving the other half of the room on the normal plane.
    p = np.vstack(
        ([[u - 2.281, z - 1.972], [u + 2.239, z - 1.972]], [u, z] + 2.239 * edge, [[u - 2.281, z + 2.239]])
    )
    if sign < 0:
        p = p[::-1] * [-1.0, 1.0]
    for h in ys:
        a['skin'].slab(p, h - 0.162, h + 0.11)
    for key, rad, lo, hi in (
        ('smoke', 2.154, 0.114, 1.132),
        ('post', 2.165, 1.115, 1.178),
        ('pearl', 2.197, -0.119, 0.062),
    ):
        path = np.vstack(([[u + rad, z - 1.75]], [u, z] + rad * edge, [[u - 2.2, z + rad]])) * [sign, 1.0]
        a[key].surface(
            np.stack([lift(path[None, :, :], ys[:, None] + offset) for offset in (lo, hi)], axis=1),
            reverse=sign > 0,
        )
    bars = [u, z] + 2.161 * edge[[0, 2, 5, 7]]
    a['post'].box(bars[:, 0] * sign, ys[:, None] + 0.632, bars[:, 1], 0.052, 1.088, 0.052)


def ends(a, rng, w, d, y, top):
    for s, n in ((1.0, EAST), (-1.0, WEST)):
        f = Face(a, n)
        first, last = y[0], y[-1]
        levels = y[:-1]
        depth = w - 0.403
        f.box('skin', 0.0, (first + last) * 0.5, depth - 0.276, d * 2 - 0.628, last - first, 0.51)
        # Short elevation. A wide unbroken pier on the north side runs
        # up to the parapet alongside a stack of small corner windows.
        pier = d - 3.219
        f.box('pearl', s * pier, 0.5 * (first + top), depth - 0.094, 1.658, top - first, 0.68)
        f.box('rib', s * pier, 0.5 * (first + last), depth + 0.251, 0.033, last - first, 0.049)
        f.box('rib', s * pier, levels + 1.477, depth + 0.249, 1.649, 0.026, 0.037)
        storey_lines(f, d - 0.194, depth + 0.117, y, True)
        for pos, width in ((d - 1.325, 1.499), (0.379 * d, 2.303), (-0.411 * d, 2.79), (-0.774 * d, 1.952)):
            x = s * pos
            room(
                f,
                x,
                levels,
                depth + 0.082,
                width,
                rng.random(len(levels)),
                lights=2,
                sill=0.534 if pos > 0 else 0.668,
                h=2.003,
            )
        # Alternating central door and two narrow windows. Balcony
        # projection and the adjacent round corner are on opposite floors.
        wide = levels[1::2]
        narrow = levels[::2]
        room(f, 0.0, wide, depth + 0.079, 3.114, rng.random(len(wide)), sill=0.151, h=2.416, vent=False)
        room(
            f,
            np.array([-0.766, 0.766]),
            narrow[:, None],
            depth + 0.078,
            0.798,
            rng.random((len(narrow), 2)),
            lights=1,
            sill=0.864,
            h=1.749,
        )
        side_loggia(f, depth + 0.047, wide, 3.821)
        corner(a, s, w, d, narrow)


def sunny(a, rng, w, d, y, top):
    f = Face(a, SOUTH)
    levels = y[:-1]
    axis = 2 * w - 1.58
    count = 10 if w > 18 else (8 if w > 15 else 7)
    span = axis / count
    cols = np.linspace(-axis * 0.5, axis * 0.5, count + 1)
    centers = (cols[:-1] + cols[1:]) * 0.5
    # Facade is recessed behind the outer aluminium jambs. Selected
    # two-storey stacks have two full-depth open loggias at the corners.
    f.box('skin', 0.0, (top + LOBBY) * 0.5, d - 0.689, axis + 0.917, top - LOBBY, 0.797)
    f.box('pearl', cols, (top + LOBBY) * 0.5, d - 0.318, 0.256, top - LOBBY, 0.563)
    f.box('post', cols[2:-2:2], (top + LOBBY) * 0.5, d - 0.019, 0.081, top - LOBBY, 0.104)
    storey_lines(f, w - 0.497, d - 0.144, y, paired=True)
    households = rng.random((len(levels), (count + 1) // 2)).repeat(2, axis=1)[:, :count]
    room(f, centers, levels[:, None], d - 0.187, span * 0.839, households, sill=0.59, h=2.023)
    for x in centers[[1, -2]]:
        side_loggia(f, d - 0.22, levels[::2], span * 0.884, x)
    f.box('pearl', 0.0, top - 0.166, d - 0.123, 2 * w - 0.242, 0.358, 0.411)


def rear(a, rng, w, d, y, top):
    f = Face(a, NORTH)
    levels = y[:-1]
    h = top - LOBBY
    mid = LOBBY + h * 0.5
    # The lift bank stands forward of the two apartment wings. Split
    # vertical joints and vents only cross the metal service wall.
    core = 2.664
    f.box('skin', 0.0, mid, d - 0.717, 2 * w - 1.27, h, 0.346)
    f.box('pearl', 0.0, mid, d - 0.291, 2 * core, h, 1.993)
    f.box('post', np.array([-1.29, 0.0, 1.29]), mid, d + 0.714, 0.049, h, 0.058)
    f.box('rib', 0.0, y[1::2] - 0.194, d + 0.753, 2 * core + 0.08, 0.132, 0.15)
    f.box('post', 0.0, y[1::2] - 0.263, d + 0.811, 2 * core + 0.128, 0.045, 0.116)
    for s in (-1, 1):
        start = core + 1.583
        stop = w - 0.676
        width = stop - start
        count = 4 if w > 16 else 3
        lines = np.linspace(start, stop, count + 1)
        x = lines[:-1] + width / count * 0.5
        f.box('shade', s * (core + 0.663), mid, d - 0.475, 1.556, h, 0.296)
        f.box('post', s * (core + 0.679), levels + 0.906, d - 0.314, 1.134, 0.083, 0.38)
        f.box('rib', s * (core + 0.63), levels + 0.531, d - 0.307, 0.051, 1.046, 0.116)
        f.box('pearl', s * lines, mid, d - 0.239, 0.284, h, 0.79)
        f.box('skin', s * x.mean(), y - 0.113, d - 0.133, width + 0.257, 0.353, 0.44)
        f.box('rail', s * x.mean(), y - 0.287, d - 0.064, width + 0.239, 0.06, 0.279)
        room(
            f,
            s * x,
            levels[:, None],
            d - 0.269,
            width / count * 0.80,
            rng.random((len(levels), count)),
            lights=3,
            sill=0.638,
            h=1.932,
        )


def skyline_head(a, w, d, deck):
    """The sloping top canopy stands on thin posts above a recessed deck."""
    height = deck + HEAD
    screen = rounded_rect(2.612, 1.914, 0.257, 3, 0.0, -d + 1.309)[:-1]
    terrace(a, w - 0.104, d - 0.174, deck, deck + 0.712, notch=Polygon(screen))
    a['shade'].slab(screen, deck - 0.031, height - 0.241)
    strip(a['pearl'], screen, [deck + 0.31, height - 0.086], [0.074, 0.074])
    a['rib'].slab(Polygon(screen).buffer(0.14, join_style='mitre'), height - 0.115, height)
    for x in np.linspace(-1.983, 1.983, 7):
        a['post'].box(x, deck + 1.394, -d + 3.298, 0.042, 2.241, 0.043)
    a['rib'].box(0.0, deck + 0.423, -d + 3.332, 4.945, 0.113, 0.121)
    for s in (-1, 1):
        face = Face(a, EAST if s > 0 else WEST)
        # Metal parapet by the north service pier. The projection in
        # the photograph is short, not a box covering the full deck.
        pier = s * (d - 3.219)
        r = w - 2.279
        face.box('shade', pier, deck + 0.346, r, 1.916, 0.709, 3.449)
        face.box('post', pier, deck + 1.518, r, 1.756, 1.903, 3.246)
        face.box('pearl', pier, deck + 1.574, r + 1.739, 1.663, 1.792, 0.204)
        face.box('rib', pier, deck + 1.566, r + 1.849, 0.033, 1.756, 0.043)
        face.box('rib', pier, height - 0.085, r, 2.078, 0.17, 3.926)
        for t in (-1.0, 1.0):
            axis = pier + t * 0.943
            face.box('rib', axis, np.linspace(deck + 0.831, height - 0.208, 12), r, 0.09, 0.068, 3.434)
            for start in (-1.712, 0.032, 1.729):
                face.box('skin', axis, deck + 1.558, r + start, 0.119, 1.884, 0.134)
        # Fit each post to the underside. Extending all six to the same
        # elevation would puncture the down-slope end of the roof.
        eaves = [-d + 0.15, -d + 3.245, 0.432]
        offsets = [2.045, 2.074, 0.998]
        tx = np.array([-0.581, -4.67, -d + 2.18])
        rise = np.interp(tx, eaves, offsets) + 0.037
        for x in (1.0, -1.0):
            face.box('post', s * tx, deck + rise / 2, w - 2.462 + x * 1.59, 0.159, rise, 0.204)
        face.box('rib', s * tx, deck + rise - 0.103, w - 2.462, 0.18, 0.177, 3.631)

        def section(t, y, face=face, s=s):
            p = face.point(s * t, w - 2.211)
            tangent = np.array([s, 0.0])
            # Coordinates along the eave are always parallel to the
            # short facade's normal; fill its lower and upper returns.
            return np.array(
                [
                    lift(p + offset * tangent, y + delta)
                    for offset, delta in [
                        (-2.238, 0.0),
                        (2.251, 0.0),
                        (2.251, 0.24),
                        (-2.238, 0.24),
                        (-2.238, 0.0),
                    ]
                ]
            )

        sections = [section(t, deck + offset) for t, offset in zip(eaves, offsets, strict=True)]
        a['skin'].surface(sections, reverse=s > 0)
        a['post'].panels(*sections[0][:-1], reverse=s < 0)
        a['post'].panels(*sections[-1][:-1], reverse=s > 0)
    # Fine guard to the internal terrace only, behind the outer capping.
    spans = np.linspace(-w + 1.0, w - 1.0, 13)
    a['post'].box(spans, deck + 0.99, d - 0.527, 0.061, 0.601, 0.068)
    a['rib'].box(0.0, deck + 1.277, d - 0.527, 2 * w - 1.94, 0.065, 0.074)


def build(q, k):
    center, u, w, d = frame(q)
    rng = np.random.default_rng(581848000 + k)
    floor = FLOORS[k]
    deck = height(k) - HEAD
    y = np.linspace(LOBBY, deck, floor)
    a = palette()
    ground(a, w, d, LOBBY, retail=k in (12, 17))
    a['shade'].box(0.0, (deck + LOBBY) * 0.5, 0.0, 2 * w - 1.317, deck - LOBBY, 2 * d - 1.887)
    ends(a, rng, w, d, y, deck)
    sunny(a, rng, w, d, y, deck)
    rear(a, rng, w, d, y, deck)
    skyline_head(a, w, d, deck)
    return place(a, u, center)
