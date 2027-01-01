"""Shunfa Hemeijia, south of Feihong Road.

All dimensions follow each OSM way in its own frame. The address plan
places two adjoining, differently oriented ways in one curved building.
No overlap between the two end walls, no extra independent tower there.
"""

from itertools import pairwise

import numpy as np
from shapely.geometry import Polygon

from .profiles import finish, in_parent, lift, place, unit
from .residence import (
    EAST,
    NORTH,
    SOUTH,
    WEST,
    Face,
    frame,
    ground,
    jamb,
    palette,
    room,
    terrace,
)

LOBBY = 3.82
HEAD = 2.86
EAST_WING = 581848026
WEST_WING = 581848027
BLOCK = {26: 1, 27: 1, 24: 2, 21: 3, 18: 4, 19: 5, 22: 6, 23: 7, 20: 8, 25: 9}
# Floor count for 2, 3 and 8 is documented. Others have been estimated
# separately, using the double-height bands of the maisonettes.
LEVELS = {1: 36, 2: 36, 3: 36, 4: 36, 5: 36, 6: 36, 7: 36, 8: 34, 9: 36}
RANK = {18: 137, 20: 138, 21: 139, 22: 140, 23: 141, 26: 142}


def height(k):
    return round(LOBBY + (LEVELS[BLOCK[k]] - 1) * (2.92 if k == 20 else 2.80) + HEAD, 2)


def identity(k):
    return f'hz-tall-xiaoshan-{303 + k}-5818480{k}'


def moulding(f, key, x, y, w, h, z, front):
    # Folded section seated against the wall like a window jamb. Do not
    # send hidden backs and end caps for every reveal between two piers.
    jamb(f, key, np.asarray(x), np.asarray(y), z, w, h, front - z, False)


def spandrels(f, depth, x, y, w):
    """A full-height ventilation slot is set back from the outer pier."""
    f.box('shade', x, (y[0] + y[-1]) / 2, depth - 0.169, w, y[-1] - y[0], 0.182)
    ys = y[1::2]
    moulding(f, 'post', x, ys[:, None] - 0.698, w - 0.073, 1.124, depth - 0.068, depth + 0.112)
    for dy in (-1.054, -0.699, -0.341):
        moulding(f, 'rib', x, ys[:, None] + dy, w - 0.121, 0.068, depth + 0.101, depth + 0.16)
    moulding(f, 'skin', x, y[::2, None] - 0.108, w + 0.102, 0.212, depth - 0.3, depth + 0.396)


def south(a, rng, w, d, y, flat):
    """White paired jambs and deeper mullions at apartment party walls.
    The lower light has an overhanging sill, the upper one a deep intake.
    """
    f = Face(a, SOUTH)
    h = y[-1] - y[0]
    mid = (y[0] + y[-1]) / 2
    core = w - 0.356
    pairs = 4
    cols = np.linspace(-core, core, pairs + 1)
    cell = core / pairs
    centers = cols[:-1] + cell
    f.box('shade', 0.0, mid, d - 1.874, core * 2, h, 0.385)
    f.box('pearl', cols, mid, d - 0.824, np.r_[0.683, [1.24] * 3, 0.683], h, 1.761)
    f.box('rib', cols[1:-1], mid, d + 0.065, 0.042, h, 0.056)
    for dx in (-0.173, 0.173):
        f.box('pearl', centers + dx, mid, d - 0.852, 0.211, h, 1.711)
    f.box('rail', centers, mid, d - 0.875, 0.149, h, 1.646)
    # Carry full depth glazing into the square reveals without applying
    # a window texture to the protruding piers. Pair lighting by apartment.
    step = y[1] - y[0]
    count = len(y) - 1
    households = rng.random(((count + 1) // 2, pairs))
    households = households.repeat(2, axis=0)[:count]
    for side in (-1.0, 1.0):
        x = centers + side * cell * 0.42
        vents = centers + side * (cell - 1.057)
        span = cell - 2.105
        z = d - 0.383
        spandrels(f, d - 0.595, vents, y, 0.859)
        L = y[:-1, None]
        for phase in range(2):
            floors = L[phase::2]
            sill = 0.48 if phase or flat else 0.744
            balcony = not phase and not flat
            depth = z - (0.997 if balcony else 0.038)
            values = households[phase::2] if side < 0 else rng.random((len(floors), pairs))
            glass_h = step - sill - 0.215
            room(f, x, floors, depth, span, values, sill=sill, h=glass_h, lights=5, vent=False)
            jamb(f, 'post', x, floors + sill + glass_h * 0.675, depth, span - 0.032, 0.048, 0.073, False)
            # Recessed ledge is an actual underside and shadow gap.
            moulding(f, 'skin', x, floors + sill - 0.187, span + 0.23, 0.218, d - 1.693, depth + 0.291)
            moulding(f, 'rib', x, floors + sill - 0.307, span + 0.27, 0.071, d - 1.682, depth + 0.356)
            if balcony:
                moulding(f, 'rail', x, floors + 0.195, span + 0.044, 0.371, d - 1.671, depth - 0.141)
                # A dark guard sits in front of the recessed pane.
                f.sheet('smoke', x - span * 0.5, x + span * 0.5, floors + 0.083, floors + 1.084, d - 0.377)
                moulding(f, 'sand', x, floors + 1.084, span + 0.057, 0.068, d - 0.419, d - 0.312)
                for dx in (-0.491, 0.0, 0.491):
                    f.sheet(
                        'post',
                        x + span * dx - 0.033,
                        x + span * dx + 0.033,
                        floors,
                        floors + 1.091,
                        d - 0.354,
                    )
        moulding(
            f,
            'skin',
            centers + side * cell * 0.5,
            y[:, None] - 0.081,
            cell - 0.148,
            0.18,
            d - 1.703,
            d - 0.04,
        )
        moulding(
            f,
            'sand',
            centers + side * cell * 0.49,
            y[1::2, None] - 0.193,
            cell - 0.192,
            0.069,
            d - 0.231,
            d - 0.018,
        )
    f.box('pearl', 0.0, y[-1] - 0.118, d - 0.204, 2 * w - 0.083, 0.336, 0.494)


def flanks(a, rng, w, d, y, flat, outer, emblem):
    """On the end wall the smaller slit window shifts every other floor.
    On the eastern three ends a dark, tapered relief interrupts the fascia.
    """
    for sign, n in ((1, EAST), (-1, WEST)):
        if sign != outer and outer != 0:
            continue
        f = Face(a, n)
        mid = (y[0] + y[-1]) * 0.5
        h = y[-1] - y[0]
        depth = w - 0.235
        f.box('pearl', 0.0, mid, w - 0.687, 2 * d - 0.204, h, 0.877)
        f.box('skin', sign * (d - 1.664), mid, w - 0.306, 2.20, h, 0.486)
        f.box('post', sign * (d - 3.046), mid, w - 0.183, 0.393, h, 0.246)
        f.box('pearl', sign * (d - 3.396), mid, w - 0.239, 0.238, h, 0.422)
        f.box('pearl', -sign * (d - 0.449), mid, w - 0.219, 0.796, h, 0.389)
        # The shadow and the cap turn around the corner on each duplex.
        f.box('rib', 0.0, y[::2] - 0.163, w - 0.067, 2 * d - 0.148, 0.169, 0.365)
        f.box('skin', 0.0, y[::2] - 0.066, w - 0.059, 2 * d - 0.079, 0.122, 0.39)
        f.box('sand', 0.0, y[1::2] - 0.203, w - 0.213, 2 * d - 0.29, 0.042, 0.149)
        xx = -sign * d * 0.522
        room(
            f,
            xx,
            y[:-1],
            depth + 0.052,
            2.21,
            rng.random(len(y) - 1),
            sill=0.495,
            h=2.04,
            lights=3,
            vent=False,
        )
        f.box('rib', xx, y[:-1] + 0.246, w - 0.205, 2.288, 0.366, 0.165)
        for p in (0, 1):
            ys = y[:-1][p::2]
            small = p == 0 and not flat
            x = sign * (d * 0.061 if small else d * 0.19)
            room(
                f,
                x,
                ys,
                depth + 0.043,
                1.372 if small else 0.707,
                rng.random(len(ys)),
                sill=0.812 if small else 0.553,
                h=0.871 if small else 1.909,
                lights=2 if small else 1,
                vent=False,
            )
        if emblem:
            # Only the dark stepped outline resolves, not lettering.
            z = w + 0.078
            top = y[-1] + HEAD - 0.443
            xx = sign * 0.079
            f.box('post', xx, top - 1.226, z, 0.137, 2.256, 0.116)
            for i, half in enumerate((0.349, 0.774, 1.092, 1.394)):
                apex = top - i * 0.348
                for side in (-1.0, 1.0):
                    a['post'].beams(
                        lift(f.point(xx, z + 0.031), apex),
                        lift(f.point(xx + side * half, z + 0.031), apex - half * 0.941),
                        0.136,
                        5,
                    )
                    f.box('post', xx + side * half * 0.5, apex - half * 0.804, z, half, 0.114, 0.127)


def rear(a, rng, w, d, y, flat):
    f = Face(a, NORTH)
    h = y[-1] - y[0]
    mid = y[0] + 0.5 * h
    f.box('skin', 0.0, mid, d - 1.192, 2 * w - 0.782, h, 0.55)
    # Paired stair/lift bays set forward of the apartment kitchen windows.
    cores = np.array([-w * 0.5, w * 0.5])
    f.box('shade', cores, mid, d - 0.51, 4.314, h, 1.373)
    f.box('pearl', cores, mid, d + 0.119, 3.844, h, 0.731)
    f.box('post', cores, mid, d + 0.495, 0.069, h, 0.054)
    f.box('rib', cores, y[::2, None] - 0.157, d + 0.352, 4.133, 0.16, 0.546)
    for s in (-1.0, 1.0):
        f.box('pearl', cores + s * 1.96, mid, d - 0.087, 0.393, h, 1.298)
        # The rear openings stay narrower than the continuous south bays.
        f.box('post', cores + s * 2.682, mid, d - 0.703, 0.766, h, 0.467)
        moulding(f, 'skin', cores + s * 2.691, y[1:, None] - 0.163, 0.859, 0.347, d - 0.702, d - 0.178)
        xs = cores[:, None] + s * np.linspace(4.495, w * 0.5 - 1.841, 3)
        x = xs.ravel()
        f.box('pearl', x + s * 1.49, mid, d - 0.617, 0.388, h, 1.151)
        L = y[:-1, None]
        room(
            f,
            x,
            L,
            d - 0.791,
            2.373,
            rng.random((len(y) - 1, len(x))),
            sill=0.891,
            h=1.638,
            lights=2,
            vent=True,
        )
        moulding(f, 'skin', x, L + 0.421, 2.91, 0.203, d - 0.926, d - 0.062)
        moulding(f, 'post', x, L + 0.282, 2.809, 0.102, d - 0.923, d - 0.199)
        moulding(f, 'sand', x, y[1::2, None] - 0.179, 2.877, 0.092, d - 0.931, d - 0.164)
        room(
            f,
            cores + s * 0.971,
            y[:-1, None],
            d + 0.535,
            0.96,
            rng.random((len(y) - 1, 2)),
            sill=0.701,
            h=1.507 if flat else 1.765,
            lights=1,
            vent=False,
        )
    f.box('pearl', 0.0, y[-1] - 0.117, d - 0.31, 2 * w - 0.297, 0.397, 0.729)


def head(a, w, d, y, outer, emblem):
    """Hollow parapet, double cap, alternating vertical reveal groups."""
    deck = y[-1]
    height = deck + HEAD
    terrace(a, w - 0.052, d - 0.072, deck, deck + 0.819, inset=0.402)
    # Opaque header occupies the southern strip of the roof. Both long
    # parapet walls have a return, not an extra solid box on the deck.
    f = Face(a, SOUTH)
    f.box('pearl', 0.0, deck + 1.404, d - 0.319, 2 * w - 0.321, 2.816, 0.432)
    f.box('rib', 0.0, height - 0.084, d - 0.297, 2 * w - 0.123, 0.168, 0.589)
    f.box('skin', 0.0, deck + 0.289, d - 0.064, 2 * w - 0.144, 0.554, 0.22)
    for sign in (-1.0, 1.0):
        if outer and outer != sign:
            continue
        g = Face(a, EAST if sign > 0 else WEST)
        x = -sign * 1.486
        side = d - 1.581
        g.box('pearl', x, deck + 1.386, w - 0.223, 2 * side, 2.80, 0.424)
        g.box('rib', x, height - 0.087, w - 0.211, 2 * side + 0.117, 0.174, 0.587)
        g.box('skin', x, deck + 0.179, w - 0.143, side * 2 + 0.142, 0.392, 0.513)
        g.box('rib', -sign * d * 0.522, deck + 1.249, w + 0.015, 2.058, 1.694, 0.117)
        g.box('post', -sign * d * 0.522, deck + 1.26, w + 0.097, 1.794, 1.349, 0.098)
        g.box('skin', -sign * d * 0.522, deck + np.linspace(0.747, 1.81, 6), w + 0.162, 1.826, 0.061, 0.076)
        if not emblem:
            g.box('sand', sign * 1.482, deck + 1.284, w + 0.012, 0.047, 2.44, 0.101)
    for x in np.linspace(-w * 0.75, w * 0.75, 4):
        f.box('skin', x, deck + 1.038, d + 0.035, 4.358, 0.288, 0.34)
        f.box('rib', x, deck + 1.243, d - 0.043, 3.738, 0.138, 0.205)
        for s in (-1.0, 1.0):
            f.box('pearl', x + s * 2.263, deck + 0.725, d + 0.015, 0.233, 1.571, 0.231)
            f.box(
                'rib', x + s * np.array([3.622, 4.65, 5.627]), deck + 1.125, d - 0.079, 0.235, 1.581, 0.106
            )
            f.box(
                'sand', x + s * np.array([3.622, 4.65, 5.627]), deck + 1.115, d - 0.021, 0.116, 1.421, 0.041
            )
    # The light rear piers have a common, slightly lower cornice.
    for x in (-w * 0.5, w * 0.5):
        a['pearl'].box(x, deck + 0.694, -d - 0.013, 4.238, 1.433, 1.18)
        a['rib'].box(x, deck + 1.452, -d, 4.387, 0.141, 1.294)


def wing(q, k):
    center, u, w, d = frame(q, 1)
    a = palette(warm=True)
    finish(a, 'pearl', (0.794, 0.716, 0.573))
    finish(a, 'skin', (0.678, 0.587, 0.466))
    finish(a, 'glass', (0.652, 0.627, 0.504))
    finish(a, 'smoke', (0.356, 0.387, 0.327))
    rng = np.random.default_rng(581848000 + k)
    outer = 1 if k == 26 else (-1 if k == 27 else 0)
    flat = k == 20
    emblem = k in (18, 21, 26)
    y = np.linspace(LOBBY, height(k) - HEAD, LEVELS[BLOCK[k]])
    ground(a, w, d, LOBBY)
    a['shade'].box(0.0, (y[0] + y[-1]) * 0.5, 0.0, 2 * w - 1.052, y[-1] - y[0], 2 * d - 3.451)
    south(a, rng, w, d, y, flat)
    rear(a, rng, w, d, y, flat)
    flanks(a, rng, w, d, y, flat, outer, emblem)
    head(a, w, d, y, outer, emblem)
    return place(a, u, center)


def hinge(east, west):
    """Chamfer joining the two measured wings of No. 1.
    The short connection follows the address plan. Inset to avoid making a
    full-width hull around both slabs, which would swallow the front court.
    """
    e0, e1 = east[:2]
    w1, w0 = west[2:]
    a, b = unit(e1 - e0), unit(w1 - w0)
    along = unit((e1 + e0) - (w1 + w0))
    return np.array(
        [
            e0 + a * 1.397 + along * 1.146,
            e1 - a * 1.284 + along * 1.146,
            w1 - b * 1.262 - along * 1.133,
            w0 + b * 1.324 - along * 1.133,
        ]
    )


def build(q, k):
    if k not in RANK:
        return context(q, k)
    a = wing(q, k)
    if k != 26:
        return a
    (west,) = in_parent(q, EAST_WING, WEST_WING)
    seam = hinge(q, west)
    other = wing(west, 27)
    for key, part in other.layers.items():
        if not part.vertex_count:
            continue
        data = part.build_arrays()
        a[key].add_mesh(data['pos'], data['idx'], nor=data['nor'], uv=data['uv'])
    deck = height(26) - HEAD
    a['paving'].slab(seam, -2.61, 0.168)
    a['shade'].slab(seam, 0.161, deck - 0.065)
    a['pearl'].slab(Polygon(seam).buffer(0.121, join_style='mitre'), deck - 0.081, deck + 0.853)
    # Continue the surveyed bay rhythm across the setback. The plan gives
    # this width and alignment but not individual panes in the recess.
    from .profiles import blades, flat_jamb

    floors = np.linspace(LOBBY, deck, 36)[:-1]
    for i, j in ((3, 0), (1, 2)):
        across = unit(seam[j] - seam[i])
        normal = np.array([across[1], -across[0]])
        left = seam[i] + normal * 0.042
        right = seam[j] + normal * 0.042
        lines = np.linspace(left + across * 1.126, right - across * 1.126, 4 if i == 3 else 3)
        blades(a['pearl'], lines + normal * 0.237, normal, 0.41, 0.708, 0.117, deck + 0.251)
        blades(
            a['rib'],
            (left + right) / 2 + normal * 0.163,
            normal,
            np.linalg.norm(right - left),
            0.511,
            deck + 0.815,
            deck + 0.924,
        )
        for start, end in pairwise(lines):
            p, r = start + normal * 0.183, end + normal * 0.183
            flat_jamb(a['glass'], p, r, floors + 0.521, floors + 2.476)
            flat_jamb(a['post'], p + 0.021 * normal, r + 0.021 * normal, floors + 1.883, floors + 1.945)
            flat_jamb(a['skin'], p + 0.056 * normal, r + 0.056 * normal, floors - 0.308, floors + 0.504)
            flat_jamb(a['smoke'], p, r, 0.195, LOBBY - 0.311)
            verticals = np.linspace(p, r, 4)[1:-1] + normal * 0.043
            blades(a['post'], verticals, normal, 0.062, 0.134, 0.19, deck)
    return a


def context(q, k):
    """Ordinary 2D window strips, no 3D frames or copy of the neighbour.
    Reserve 2, 5 and 9 for individual review from a different direction.
    """
    center, u, w, d = frame(q, 1)
    deck = height(k) - HEAD
    a = palette(warm=True)
    finish(a, 'pearl', (0.794, 0.716, 0.573))
    finish(a, 'glass', (0.645, 0.652, 0.588))
    a['paving'].box(0.0, -1.262, 0.0, w * 2, 2.756, d * 2)
    a['glass'].box(0.0, deck * 0.5, 0.0, w * 2 - 0.33, deck, d * 2 - 0.28)
    for n, distance, half in ((NORTH, d, w), (SOUTH, d, w), (EAST, w, d), (WEST, w, d)):
        f = Face(a, n)
        count = round(half * 2 / 6.6) if n[0] == 0 else 2
        x = np.linspace(-half + 0.25, half - 0.25, count + 1)
        f.box('pearl', x, deck * 0.5, distance - 0.065, 0.591, deck, 0.327)
        if n[0]:
            f.box('skin', half * 0.43, deck * 0.5, distance - 0.098, half * 0.657, deck, 0.234)
        y = np.linspace(LOBBY, deck, LEVELS[BLOCK[k]])
        f.box('skin', 0.0, y[::2] - 0.32, distance - 0.112, half * 2 - 0.36, 0.647, 0.311)
        f.sheet('rib', -half + 0.21, half - 0.21, y[1::2] - 0.55, y[1::2] - 0.13, distance - 0.053)
    terrace(a, w - 0.09, d - 0.06, deck, height(k) - 0.095, inset=0.496)
    return place(a, u, center)
