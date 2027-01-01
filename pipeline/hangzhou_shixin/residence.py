"""Construction shared by the two photographed estates at Feihong Road.

All window and slab depths are in metres. Use one primitive per finish for
the whole tower. Night rooms are groups of panes in the original geometry,
never a second lit skin or a window-grid texture over a structural bay.
"""

import numpy as np
from hangzhou_west.geometry import lift
from shapely.geometry import Polygon

from .ashlar import Face
from .profiles import finish, model, unit

NORTH, EAST, SOUTH, WEST = (0, -1), (1, 0), (0, 1), (-1, 0)


def palette(warm=False):
    a = model()
    for key, colour in {
        'pearl': (0.956, 0.914, 0.839) if warm else (0.789, 0.758, 0.72),
        'skin': (0.816, 0.771, 0.669) if warm else (0.621, 0.605, 0.588),
        'rib': (0.45, 0.414, 0.368) if warm else (0.363, 0.352, 0.351),
        'post': (0.162, 0.166, 0.154) if warm else (0.14, 0.132, 0.122),
        'rail': (0.078, 0.079, 0.076),
        'shade': (0.105, 0.097, 0.088),
        'glass': (0.79, 0.844, 0.835) if warm else (0.677, 0.733, 0.737),
        'smoke': (0.441, 0.506, 0.486),
        'office': (0.719, 0.773, 0.79),
        'foyer': (0.685, 0.771, 0.821),
        'paving': (0.523, 0.49, 0.438),
        'travertine': (0.666, 0.56, 0.462),
        'sand': (0.521, 0.437, 0.315),
    }.items():
        finish(a, key, colour)
    a['office'].night_gain = 4.32
    a['foyer'].night_gain = 3.35
    a['office'].night_color = (1.0, 0.782, 0.521)
    a['light'].night_gain = 0.77
    return a


def frame(q, edge=0):
    """Map the envelope onto the building's own measured axes."""
    if len(q) != 4:
        raise ValueError('Review changed residential outline')
    u = unit(q[(edge + 1) % 4] - q[edge])
    v = np.array([-u[1], u[0]])
    if u[0] < 0.8:
        raise ValueError('Check residential facade orientation')
    proj = (q - q.mean(0)) @ np.column_stack((u, v))
    w, d = np.ptp(proj, axis=0) * 0.5
    if np.max(np.abs(np.abs(proj) - [w, d])) > 0.18:
        raise ValueError('Not a rectangular slab')
    return q.mean(0), u, w, d


def glazing(f, x, y, d, span, bottom, height, values):
    x, span, b, t, v = np.broadcast_arrays(x, span, y + bottom, y + bottom + height, values)
    for key, active in [('office', v < 0.18), ('glass', (v >= 0.18) & (v < 0.75)), ('smoke', v >= 0.75)]:
        if active.any():
            p = x[active]
            radius = span[active] * 0.5
            f.sheet(key, p - radius, p + radius, b[active], t[active], d)


def jamb(f, key, x, b, d, w, height, reveal, vertical):
    """Folded aluminium section with three exposed faces. Its rear
    is seated against the cladding; the ends run into adjoining frames."""
    run = w if vertical else height
    stops = np.asarray([-0.5, -0.5, 0.5, 0.5]) * np.asarray(run)[..., None]
    inset = d + np.array([-0.021, reveal, reveal, -0.021])
    if vertical:
        points = f.point(x[..., None] + stops, inset)
        a = lift(points, b[..., None])
        z = lift(points, (b + height)[..., None])
    else:
        levels = b[..., None] + stops
        a = lift(f.point((x - w * 0.5)[..., None], inset), levels)
        z = lift(f.point((x + w * 0.5)[..., None], inset), levels)
    f.a[key].surface(np.stack((a, z), axis=-3), reverse=not vertical)


def room(f, x, y, d, span, v, *, sill=0.624, h=1.988, lights=3, vent=True):
    """Continuous frame returns, individual glazing, a vent and operable lights."""
    x, span, y, v = np.broadcast_arrays(x, span, y, v)
    glazing(f, x, y, d, span, sill, h, v)
    b = y + sill
    for offset in (0.0, h):
        jamb(f, 'post', x, b + offset, d, span + 0.122, 0.091, 0.082, False)
    for side in (-1, 1):
        jamb(f, 'post', x + side * span * 0.5, b, d, 0.073, h, 0.095, True)
    for j in range(1, lights):
        jamb(f, 'post', x + span * (j / lights - 0.5), b, d, 0.062, h, 0.078, True)
    if vent:
        jamb(f, 'rail', x, b - 0.184, d, span + 0.091, 0.269, 0.059, False)
        f.sheet('rib', x - span * 0.5, x + span * 0.5, b - 0.196, b - 0.155, d + 0.087)
    opening = (v > 0.737) & (v < 0.903)
    if opening.any():
        # The projected lower rail catches the sun. No duplicate pane.
        f.box(
            'rib',
            x[opening] + span[opening] * (0.5 - 0.5 / lights),
            b[opening] + 0.062,
            d + 0.153,
            span[opening] / lights - 0.04,
            0.098,
            0.216,
        )


def storey_lines(f, r, d, ys, paired=False):
    """Actual horizontal reveals interrupt the long metal cladding."""
    if paired:
        f.box('rib', 0.0, ys[1::2] - 0.039, d + 0.018, 2 * r, 0.046, 0.075)
        ys = ys[::2]
    f.box('skin', 0.0, ys - 0.117, d + 0.054, 2 * r, 0.286, 0.301)
    f.box('post', 0.0, ys - 0.261, d + 0.041, 2 * r + 0.015, 0.066, 0.253)


def ground(a, w, d, h, *, retail=False):
    """Recessed base, entrance with stone jambs and shaded soffit."""
    a['paving'].box(0.0, (-2.64 + 0.18) / 2, 0.0, 2 * w + 0.248, 2.82, 2 * d + 0.23)
    a['shade'].box(0.0, h / 2 + 0.084, 0.0, 2 * w - 2.22, h - 0.166, 2 * d - 2.276)
    for n, span, z in ((NORTH, w, d), (SOUTH, w, d), (EAST, d, w), (WEST, d, w)):
        f = Face(a, n)
        count = 2 * max(2, round(span / 3.68)) + 1
        pts = np.linspace(-span + 0.39, span - 0.39, count + 1)
        step = pts[1] - pts[0]
        cols = pts[:-1] + step * 0.5
        active = (np.abs(cols) > 0.4) if n == SOUTH else np.ones(count, dtype=bool)
        f.box('travertine', pts, h * 0.5 + 0.09, z - 0.528, 0.628, h - 0.18, 1.05)
        f.box('sand', pts, h - 0.67, z - 0.044, 0.667, 0.177, 0.161)
        for j, cx in enumerate(cols[active]):
            lit = (j % 3 == 1) and (retail or n == SOUTH)
            f.box(
                'foyer' if lit else 'smoke', cx, 0.5 * h - 0.195, z - 0.883, step - 0.57, h - 0.609, 0.108
            )
            f.box('post', cx, 0.5 * h - 0.216, z - 0.786, 0.083, h - 0.654, 0.156)
            f.box('post', cx, h - 0.99, z - 0.778, step - 0.547, 0.086, 0.098)
            f.box('light', cx, h - 0.596, z - 0.459, min(step * 0.48, 1.592), 0.067, 0.123)
        f.box('rib', 0.0, h - 0.313, z - 0.28, 2 * span - 0.007, 0.643, 1.128)
        f.box('sand', 0.0, h - 0.624, z + 0.174, 2 * span + 0.017, 0.089, 0.286)
        if n == SOUTH:
            # Glass vestibule, sidelights and an operable pair of doors
            # behind the underside of the projecting stone lintel.
            door = min(1.112, (step - 0.866) * 0.5)
            f.box('shade', 0.0, 1.823, z - 0.931, step - 0.476, 3.27, 0.179)
            f.box('foyer', 0.0, 1.691, z - 0.46, step - 0.634, 3.032, 0.085)
            f.box('post', [-door, 0.0, door], 1.686, z - 0.392, 0.081, 3.027, 0.169)
            f.box('post', 0.0, [0.274, 2.734], z - 0.388, step - 0.572, 0.104, 0.159)
            f.box('sand', [-0.107, 0.107], 1.466, z - 0.204, 0.057, 1.017, 0.105)
            for y in (0.979, 1.966):
                f.box('sand', [-0.107, 0.107], y, z - 0.311, 0.064, 0.058, 0.259)
            f.box('rib', 0.0, 3.274, z + 0.675, step + 0.984, 0.279, 2.44)
            f.box('paving', 0.0, -0.286, z + 1.132, step + 1.47, 0.92, 2.81)
            f.box('sand', 0.0, 0.127, z + 2.519, step + 1.474, 0.078, 0.114)
            f.box('paving', 0.0, -0.275, z + 2.739, step + 1.747, 0.71, 0.49)
            f.box('light', 0.0, 3.121, z + 1.14, step * 0.72, 0.079, 0.147)
            f.box('light', 0.0, 3.31, z + 1.912, step + 0.848, 0.044, 0.101)


def terrace(a, w, d, h, y, *, inset=0.43, notch=None):
    """Cap the perimeter only. The parapet is not a closed roof cuboid."""
    ring = Polygon([(-w, -d), (w, -d), (w, d), (-w, d)])
    a['paving'].slab(ring, h - 0.132, h)
    outer = ring.buffer(-0.092, join_style='mitre')
    wall = outer.difference(ring.buffer(-inset, join_style='mitre'))
    cap = ring.difference(ring.buffer(-inset - 0.03, join_style='mitre'))
    if notch is not None:
        wall, cap = wall.difference(notch), cap.difference(notch)
    a['skin'].slab(wall, h - 0.023, y, False)
    a['rib'].slab(cap, y - 0.018, y + 0.095, False)
