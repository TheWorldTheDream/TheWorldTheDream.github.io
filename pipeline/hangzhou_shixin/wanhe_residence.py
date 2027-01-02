"""Residential towers south of the Haoyue Road office pair.

The camera facing the end of the row shows a convex balcony returning onto
the short wall, a band of projecting windows and a very narrow window slot.
The flat, lettered elevation has an entirely different window rhythm.
"""

import numpy as np
from shapely.geometry import Polygon

from .profiles import blades, close, finish, lift, miters, place, right, strip, unit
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
)
from .signs import channel_letters

FLOORS = {76: 32, 77: 33, 78: 33}
STREET = 4.11
STEP = 2.96
ATTIC = 4.63
END = 16.48
BACK = 7.80
RADIUS = 4.26


def height(k):
    return round(STREET + STEP * (FLOORS[k] - 1) + ATTIC, 2)


def arc(sign, steps=10):
    # North tangent of the round balcony, through the swept outer edge
    # to the south-facing glass. Return points in building-perimeter order.
    a = np.linspace(0.0, np.pi / 2, steps + 1)
    q = np.stack((sign * (END + 0.22 - RADIUS + np.cos(a) * RADIUS), 3.24 + np.sin(a) * RADIUS), -1)
    return q if sign == 1 else q[::-1]


def plan(simple=False):
    side = arc(1, 3 if simple else 10)
    t = np.linspace(1.0, -1.0, 5 if simple else 21)
    bow = np.stack([t * side[-1, 0], 7.5 + 0.746 * (1.0 - t * t)], 1)
    return np.vstack(
        (
            [
                [-END, -BACK],
                [-2.76, -BACK],
                [-2.76, -8.446],
                [2.76, -8.446],
                [2.76, -BACK],
                [END, -BACK],
                [END, 3.24],
            ],
            side,
            bow[1:-1],
            arc(-1, len(side) - 1),
            [[-END, 3.24]],
        )
    )


def proxy(m, q, k):
    c, u, _, _ = frame(q, 1)
    m.orient(c, u)
    deck = height(k) - ATTIC
    m.tint((0.334, 0.284, 0.248)).slab(plan(True), -2.61, deck + 1.08, False)
    m.tint((0.47, 0.368, 0.278)).slab(
        np.array([[-3.27, -8.48], [3.27, -8.48], [3.27, 0.515], [-3.27, 0.515]]),
        deck + 1.08,
        height(k),
        False,
    )


def walls(a, deck):
    # The ribbon at the south is bowed between two quarter-circle
    # balconies. Actual walls return behind the walkable corner bays.
    t = np.linspace(1.0, -1.0, 17)
    bow = np.stack([t * 11.12, 6.986 + 0.728 * (1.0 - t * t)], 1)
    shell = np.vstack(
        (
            [
                [-END, -BACK],
                [-2.76, -BACK],
                [-2.76, -8.446],
                [2.76, -8.446],
                [2.76, -BACK],
                [END, -BACK],
                [END, 3.24],
                [11.12, 3.24],
            ],
            bow,
            [[-11.12, 3.24], [-END, 3.24]],
        )
    )
    a['travertine'].surface([lift(close(shell), STREET - 0.038), lift(close(shell), deck)], reverse=True)
    return bow


def loggia(a, sign, rng, y):
    """Polished curved balcony edging, guard rails, floor returns and doors."""
    n = np.array([sign, 0.0])
    f = Face(a, SOUTH)
    f_end = Face(a, n)
    masks = rng.random(len(y))
    room(f, sign * 13.407, y, 3.296, 3.988, masks, sill=0.172, h=2.499, lights=4, vent=False)
    room(f_end, -5.234 * sign, y, 11.183, 2.858, masks, sill=0.344, h=2.285, lights=3, vent=False)
    f.box('skin', sign * 15.87, y + 1.396, 3.313, 0.246, 2.821, 0.291)
    path = arc(sign)
    # Stop on the wall, retaining straight runs at both tangents.
    if sign > 0:
        path = np.vstack((path, [11.081, 7.5]))
    else:
        path = np.vstack(([-11.081, 7.5], path))
    normal = right(unit(np.diff(path, axis=0)))
    inside = normal[:-1] + normal[1:]
    direction = np.vstack((normal[0], unit(inside), normal[-1]))

    def roll(key, section):
        rows = [lift(path + direction * d, y[:, None] + delta) for delta, d in section]
        a[key].surface(np.stack(rows, axis=1), reverse=True)

    # Warm slab, shadow joint under the lip, narrow stainless handrail.
    roll('skin', [(-0.323, -0.387), (-0.267, 0.019), (0.164, 0.022), (0.166, -0.249)])
    roll('rib', [(-0.257, -0.049), (-0.226, 0.037), (-0.193, 0.052), (-0.181, -0.04)])
    roll('post', [(1.136, -0.143), (1.136, -0.017), (1.206, -0.013), (1.206, -0.142)])
    roll('glass', [(0.227, -0.103), (0.914, -0.103)])
    roll('post', [(0.893, -0.136), (0.893, -0.047), (0.964, -0.047), (0.964, -0.136)])
    roll('rail', [(0.195, -0.152), (0.195, -0.068), (0.254, -0.068), (0.254, -0.124)])
    # Radius and support count follow the arc instead of a grid of boxes.
    idx = np.arange(0, len(path), 2)
    pts = path[idx] - 0.097 * direction[idx]
    blades(a['post'], pts, direction[idx], 0.073, 0.104, y[:, None, None] + 0.143, y[:, None, None] + 1.181)
    # A short straight return completes each railing at the window.
    tip = path[-1] if sign > 0 else path[0]
    blades(
        a['post'],
        tip - 0.205 * np.array(SOUTH),
        np.array(SOUTH),
        0.081,
        0.465,
        y[:, None] + 1.117,
        y[:, None] + 1.224,
    )
    centre = np.array([12.44 * sign, 3.24])
    fan = np.vstack(
        ([11.093 * sign, 3.192], [END * sign + 0.201, 3.192], arc(sign)[::sign], [11.093 * sign, 7.51])
    )
    # Shared topology for all slabs. Avoid a rectangular balcony extending
    # past the curved guard. Triangulate each floor once with a fan.
    centre += [-0.62 * sign, 0.913]
    ring = close(fan)
    axis = np.broadcast_to(centre, ring[:-1].shape)
    for key, offset in (('paving', 0.126), ('shade', -0.211)):
        triangles = np.stack([axis, ring[:-1], ring[1:]], axis=1)
        x = lift(triangles, y[:, None, None] + offset)
        indices = np.arange(x.size // 3).reshape(-1, 3)
        a[key].add_mesh(x.reshape(-1, 3), indices[:, ::-1] if sign * offset > 0 else indices)


def south(a, bow, rng, y):
    """A bowed stone sill, staggered window widths and operable casements."""
    n = right(unit(np.diff(bow, axis=0)))
    widths = np.linalg.norm(bow[1:] - bow[:-1], axis=1)
    normal = np.vstack((n[0], unit(n[:-1] + n[1:]), n[-1]))
    distribution = rng.random((len(y), 4)).repeat(4, axis=1)
    variant = rng.random((len(y), len(n)))
    for j, v in enumerate(n):
        # Seen from the garden, the large lights come in pairs between
        # pale returns. The offset casement hangs on real hinges, not
        # an extra rectangle superimposed on a closed window.
        k = j if j < 8 else 15 - j
        narrow = k in (2, 5)
        t = -right(v)
        origin = bow[j]
        start, end = (0.245, 0.208) if narrow else (0.057, 0.049)
        if k in (3, 6):
            if j < 8:
                start = 0.223
            else:
                end = 0.223
        if k == 7:
            if j < 8:
                end = 0.196
            else:
                start = 0.196
        l, r = start, widths[j] - end
        mid = origin + 0.5 * (l + r) * t
        low = 0.751 if narrow else 0.611
        upper = 2.391 if narrow else 2.453
        hinge_left = j >= 8
        opens = (variant[:, j] < 0.173) & (k in (1, 2, 4, 5, 6))
        lights = np.where(
            distribution[:, j] < 0.153, 'office', np.where(variant[:, j] < 0.451, 'smoke', 'glass')
        )
        for key in np.unique(lights):
            ix = np.where(lights == key)[0]
            out = v * (opens[ix, None] * 0.321)
            p = origin + t * l + v * 0.071 + (0 if hinge_left else out)
            q = origin + t * r + v * 0.071 + (out if hinge_left else 0)
            a[key].panels(
                lift(p, y[ix] + low),
                lift(q, y[ix] + low),
                lift(q, y[ix] + upper),
                lift(p, y[ix] + upper),
                reverse=True,
            )
        for offset in (l, r):
            blades(
                a['post'],
                origin + t * offset + 0.061 * v,
                v,
                0.072,
                0.134,
                y[:, None] + low - 0.021,
                y[:, None] + upper + 0.026,
                cap=False,
            )
        for h in (low, upper):
            blades(
                a['post'],
                mid + 0.086 * v,
                v,
                r - l + 0.026,
                0.114,
                y[:, None] + h - 0.048,
                y[:, None] + h + 0.037,
                cap=False,
            )
        if opens.any():
            ys = y[opens]
            d = 0.321 * v
            p = origin + t * l + v * 0.089 + (0 if hinge_left else d)
            q = origin + t * r + v * 0.089 + (d if hinge_left else 0)
            s = unit(q - p)
            blades(
                a['rail'],
                q if hinge_left else p,
                right(s),
                0.071,
                0.103,
                ys[:, None] + low - 0.032,
                ys[:, None] + upper + 0.015,
            )
            for h in (low, upper):
                blades(
                    a['post'],
                    (p + q) * 0.5,
                    right(s),
                    np.linalg.norm(q - p),
                    0.122,
                    ys[:, None] + h - 0.041,
                    ys[:, None] + h + 0.043,
                )
    for j in (2, 3, 6, 8, 10, 13, 14):
        width = 0.481 if j in (3, 8, 13) else 0.147
        blades(
            a['travertine'],
            bow[j] + normal[j] * 0.073,
            normal[j],
            width,
            0.212,
            y[:, None] + 0.299,
            y[:, None] + 2.716,
        )
    for key, section in [
        ('paving', [(-0.508, -0.019), (-0.396, 0.396), (-0.242, 0.396), (-0.237, -0.012)]),
        ('pearl', [(-0.278, -0.041), (-0.273, 0.427), (0.161, 0.428), (0.184, -0.013)]),
        ('skin', [(0.157, -0.015), (0.163, 0.171), (0.494, 0.162), (0.497, -0.015)]),
        ('post', [(-0.412, 0.256), (-0.39, 0.435), (-0.326, 0.434), (-0.314, 0.35)]),
        ('rib', [(0.5, 0.104), (0.531, 0.278), (0.616, 0.277), (0.626, 0.017)]),
    ]:
        a[key].surface(
            np.stack([lift(bow + normal * d, y[:, None] + offset) for offset, d in section], axis=1),
            reverse=True,
        )


def flank(a, sign, rng, y):
    f = Face(a, (sign, 0.0))
    deck = y[-1] + STEP
    # The wide return toward the loggia is shaded by a window hood.
    # In the middle of the party wall a narrow row of small lights
    # separates these windows from the flush stone surface.
    x = sign * 6.853
    room(f, x, y, END + 0.046, 1.075, rng.random(len(y)), sill=0.733, h=1.913, lights=2)
    room(
        f,
        sign * 2.384,
        y,
        END + 0.043,
        0.763,
        rng.random(len(y)),
        sill=1.016,
        h=1.621,
        lights=2,
        vent=False,
    )
    bay = -0.726 * sign
    room(f, bay, y, END + 0.253, 3.712, rng.random(len(y)), sill=0.486, h=2.201, lights=4, vent=False)
    for h, span, depth, rise in ((0.309, 3.964, 0.49, 0.328), (2.792, 3.924, 0.524, 0.272)):
        f.box('paving', bay, y + h, END + 0.163, span, rise, depth)
    f.box('post', bay, y + 2.608, END + 0.289, 3.79, 0.095, 0.21)
    for v in (-1, 1):
        f.box('skin', bay + v * 1.914, 0.5 * (STREET + deck), END + 0.114, 0.201, deck - STREET, 0.41)
    f.box('pearl', -sign * 3.04, 0.5 * (STREET + deck), END + 0.023, 0.267, deck - STREET, 0.175)
    f.box('paving', sign * 4.879, y - 0.125, END + 0.062, 5.679, 0.045, 0.152)
    f.box('paving', 0.03, y[::8] - 0.108, END + 0.209, 6.42, 0.104, 0.512)


def north(a, rng, y, lettered):
    f = Face(a, NORTH)
    deck = y[-1] + STEP
    height = deck - STREET
    # Four main window axes and a slim service slit on each side of the
    # stairwell. Projecting stone jambs cast real shadows onto the glazing.
    for sign in (-1.0, 1.0):
        x = sign * np.array([3.474, 5.978, 8.881, 11.854, 14.858])
        values = rng.random((len(y), 3)).repeat(2, axis=1)[:, :5]
        for j, (p, width) in enumerate(zip(x, [0.931, 1.915, 1.549, 1.889, 1.968])):
            room(
                f,
                p,
                y,
                BACK + 0.058,
                width,
                values[:, j],
                sill=0.701,
                h=1.871,
                lights=1 if j == 0 else 2,
                vent=False,
            )
            f.box('rib', p, y + 0.643, BACK + 0.098, width + 0.253, 0.104, 0.255)
            f.box('paving', p, y + 2.643, BACK + 0.077, width + 0.221, 0.154, 0.193)
        f.box('pearl', sign * 4.35, STREET + height * 0.5, BACK + 0.156, 0.305, height, 0.373)
        f.box('skin', sign * 9.57, y[::4] - 0.047, BACK + 0.073, 13.85, 0.142, 0.235)
        f.box('paving', sign * 9.58, y[1:] - 0.211, BACK + 0.034, 13.68, 0.048, 0.106)
        f.box('sand', sign * 2.622, STREET + height * 0.5, 8.474, 0.123, height, 0.103)
        f.box('paving', sign * 2.713, STREET + height * 0.5, 8.173, 0.243, height, 0.692)
        f.box('skin', sign * 16.3, STREET + height * 0.5, BACK + 0.162, 0.531, height, 0.392)
        f.box('paving', sign * 10.112, y[6::10] - 0.14, BACK + 0.268, 12.944, 0.255, 0.353)
    f.box('paving', 0.0, y[1:] - 0.317, 8.462, 5.203, 0.05, 0.096)
    if lettered:
        # Only the northwestern slab carries the vertical Wanhe sign in
        # the street photographs. Do not duplicate it on the other towers.
        for i, ch in enumerate('万和国际'):
            channel_letters(
                a,
                ch,
                np.array([0.0, -8.42]),
                np.array(NORTH),
                deck - 6.443 - i * 5.971,
                3.894,
                depth=0.229,
                face='red',
                side='sand',
            )


def crown(a, deck, high):
    """Perimeter curb, lower service deck and stepped cap over the stair."""
    rim = plan()
    poly = Polygon(rim)
    a['paving'].slab(poly, deck - 0.382, deck)
    inside = poly.buffer(-0.394, join_style='mitre')
    a['travertine'].slab(poly.difference(inside), deck - 0.023, deck + 1.151, bottom=False)
    strip(
        a['skin'],
        rim,
        [deck + 0.731, deck + 0.893, deck + 1.148, deck + 1.231, deck + 1.232],
        [-0.015, 0.201, 0.209, 0.196, -0.428],
    )
    strip(a['rib'], rim, [deck + 0.784, deck + 0.822, deck + 0.871], [0.129, 0.196, 0.19])
    for n in (WEST, EAST):
        f = Face(a, n)
        f.box('travertine', 1.737 * n[0], deck + 0.802, END - 0.178, 8.26, 2.112, 0.55)
        f.box('paving', 1.737 * n[0], deck + 1.93, END - 0.121, 8.51, 0.186, 0.872)
    r = np.array([[-2.681, -8.371], [2.681, -8.371], [2.681, 0.363], [-2.681, 0.363]])
    a['travertine'].slab(r, deck - 0.05, high - 1.38, bottom=False)
    a['rib'].slab(r + 0.179 * miters(r), high - 1.583, high - 1.317)
    a['skin'].slab(r + 0.318 * miters(r), high - 1.341, high - 1.079)
    upper = np.array([[-1.798, -6.915], [1.798, -6.915], [1.798, -0.926], [-1.798, -0.926]])
    a['paving'].slab(upper, high - 1.134, high - 0.168, bottom=False)
    a['skin'].slab(upper + 0.114 * miters(upper), high - 0.191, high, bottom=False)
    # The stair has an access door opening onto the lower roof.
    f = Face(a, SOUTH)
    f.box('post', -0.308, deck + 1.218, 0.418, 1.887, 2.45, 0.145)
    f.box('rib', -0.308, deck + 1.139, 0.498, 1.549, 2.268, 0.113)
    f.box('rail', -0.308, deck + 1.172, 0.562, 0.047, 2.329, 0.065)
    f.box('post', 0.0, deck + 2.534, 0.551, 2.559, 0.133, 0.619)
    for sign in (-1.0, 1.0):
        f = Face(a, SOUTH)
        # Stepped uprights flanking the narrow head visible in the frontal photo.
        f.box('skin', sign * 2.506, high - 0.684, -0.488, 0.248, 1.222, 0.268)
        f.box('rib', sign * 2.506, high - 0.108, -0.49, 0.303, 0.136, 0.341)
        f = Face(a, NORTH)
        f.box('travertine', sign * 5.465, deck + 0.972, BACK - 0.213, 5.402, 2.094, 0.633)
        f.box('paving', sign * 5.469, deck + 2.092, BACK - 0.117, 5.453, 0.201, 0.871)
        f = Face(a, (sign, 0.0))
        f.box('rail', sign * 5.664, deck + 1.731, 2.782, 3.529, 1.708, 0.256)
        f.box('post', sign * 5.664, deck + np.linspace(0.914, 2.561, 12), 2.904, 3.512, 0.089, 0.162)


def build(q, k):
    c, u, w, d = frame(q, 1)
    if not (16.7 < w < 17.3 and 8.24 < d < 8.73):
        raise ValueError('Recheck the Wanhe apartment slab')
    a = palette(warm=True)
    for key, tone in {
        'travertine': (0.693, 0.532, 0.407),
        'paving': (0.474, 0.358, 0.259),
        'pearl': (0.87, 0.772, 0.668),
        'skin': (0.744, 0.586, 0.446),
        'glass': (0.651, 0.729, 0.781),
        'smoke': (0.416, 0.469, 0.538),
    }.items():
        finish(a, key, tone)
    if k == 78:
        finish(a, 'red', (0.459, 0.065, 0.041))
        a['red'].night_gain = 0.074
    rng = np.random.default_rng(581869800 + k)
    deck = height(k) - ATTIC
    y = STREET + STEP * np.arange(FLOORS[k] - 1)
    ground(a, END - 0.033, BACK + 0.053, STREET)
    bow = walls(a, deck)
    south(a, bow, rng, y)
    for sign in (-1, 1):
        loggia(a, sign, rng, y)
        flank(a, sign, rng, y)
    north(a, rng, y, k == 78)
    crown(a, deck, height(k))
    return place(a, u, c)
