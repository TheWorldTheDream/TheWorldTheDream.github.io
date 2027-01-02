"""Grand Exchange Center at Zhenning Road.

Register the two shafts and the remaining portion of the commercial
footprint separately. Use one common vertical section. The extra 26 m
at the top are the observed envelope, not five tenanted storeys.
"""

from itertools import pairwise

import numpy as np
import shapely as sh
from shapely.geometry import Polygon

from .curtain import aperture
from .profiles import (
    blades,
    ccw,
    finish,
    flat_jamb,
    in_parent,
    lift,
    miters,
    model,
    right,
    strip,
    unit,
)
from .signs import channel_letters

NORTH, SOUTH, BASE = 605017672, 605017674, 605017675
FIRE, CAP = 149.80, 175.80
DECK = 171.64
SHOPS = np.array([0.23, 5.83, 10.86, 15.76, 20.88])
BASE_TOP = SHOPS[-1]
# Heights read from the relative positions of both dark belts in the May
# panorama. The upper screen is divided by visible transoms, not by use.
SECTION = np.r_[np.linspace(BASE_TOP, FIRE, 30), np.linspace(FIRE, DECK, 6)[1:]]
BELTS = (7, 20)


def finishes():
    a = model()
    for key, t in {
        'glass': (0.484, 0.642, 0.71),
        'smoke': (0.273, 0.397, 0.524),
        'office': (0.473, 0.601, 0.668),
        'dusk': (0.265, 0.391, 0.487),
        'foyer': (0.565, 0.692, 0.719),
        'rail': (0.063, 0.075, 0.096),
        'cell': (0.027, 0.033, 0.043),
        'post': (0.119, 0.136, 0.151),
        'rib': (0.218, 0.242, 0.254),
        'skin': (0.539, 0.563, 0.569),
        'cast': (0.515, 0.488, 0.431),
        'paving': (0.466, 0.441, 0.419),
        'shade': (0.078, 0.088, 0.087),
        'light': (0.928, 0.946, 0.917),
    }.items():
        finish(a, key, t)
    for name, gain in (('office', 4.04), ('foyer', 3.32), ('light', 1.32)):
        a[name].night_gain = gain
    a['cell'].metallic = 0.09
    a['cell'].roughness = 1.0
    a['light'].night_color = (0.925, 0.961, 1.0)
    a['office'].night_color = (1.0, 0.871, 0.684)
    return a


def shutter(a, start, end, n, lo, hi):
    """Matte louvres with short folded returns and recessed support rails.

    Each blade is less than a pixel tall in the standard tower view.
    A near horizontal reflective blade alternating with a black slot
    produces broad moving bands. Keep the pitch, give the slat a deep
    vertical face and limit the contrast against the recessed backing.
    """
    p, q = start - 0.083 * n, end - 0.083 * n
    flat_jamb(a['cell'], p, q, lo, hi)
    pitch = (hi - lo - 0.212) / 17
    y = lo + 0.124 + pitch * np.arange(17)
    # Encode the broad-face normal on both folds so specular highlights
    # cannot alternate at the full blade frequency. Preserve a small
    # gradient across the hem and the actual self-occlusion at street level.
    rows = np.stack(
        [
            np.stack([lift(side + n * d, y + dy) for side in (p, q)], axis=1)
            for d, dy in ((0.091, pitch * 0.921), (0.179, pitch * 0.236), (0.179, 0.0))
        ],
        axis=1,
    )
    normals = unit(np.stack([lift(n, dy) for dy in (0.121, 0.058, 0.011)]))
    faces = np.array([[0, 1, 2], [1, 3, 2], [2, 3, 4], [3, 5, 4]])
    idx = np.arange(len(rows))[:, None, None] * 6 + faces
    uv = np.stack((rows[..., 0] * n[1] - rows[..., 2] * n[0], rows[..., 1]), axis=-1)
    a['cell'].add_mesh(
        rows.reshape(-1, 3),
        idx.reshape(-1, 3),
        nor=np.tile(np.repeat(normals, 2, axis=0), (len(rows), 1)),
        uv=uv.reshape(-1, 2) / 4.0,
    )
    width = np.linalg.norm(q - p)
    for base in (lo, hi - 0.145):
        blades(a['rail'], (p + q) * 0.5 + 0.207 * n, n, width, 0.449, base, base + 0.145)
    braces = np.linspace(p, q, round(width / 2.315) + 1)[1:-1]
    blades(a['rail'], braces + 0.128 * n, n, 0.108, 0.26, lo, hi)


def open_lights(a, posts, n, j, rng):
    """One outward-opening sash. It casts its own shadow at close range."""
    span = posts[1] - posts[0]
    u = unit(span)
    r, c = np.indices((len(SECTION) - 1, len(posts) - 1))
    chosen = (rng.random(r.shape) < 0.124) & (r < 29) & (~np.isin(r, BELTS))
    # At corners the first light is fixed, and access panels on
    # adjacent floors are staggered.
    chosen &= (c != 0) & (c < r.shape[1] - 1) & ((r + c + j) % 3 != 1)
    h = SECTION[r[chosen]] + 2.785
    left = posts[c[chosen]] + 0.112 * u + n * 0.103
    right_edge = left + span - 0.224 * u
    out = rng.uniform(0.27, 0.58, len(left))[:, None] * n
    bottom = h - 0.893
    flat_jamb(a['cell'], left, right_edge, bottom - 0.017, h)
    a['glass'].panels(
        lift(left + out, bottom), lift(right_edge + out, bottom), lift(right_edge, h), lift(left, h)
    )
    a['skin'].beams(lift(left + out, bottom), lift(right_edge + out, bottom), 0.046, 4)
    for p in (left, right_edge):
        a['post'].beams(lift(p + out, bottom), lift(p, h), 0.05, 4)


def elevation(a, start, end, j, rng):
    run = end - start
    n = right(unit(run))
    span = np.linalg.norm(run)
    bays = 24 if span > 35 else 18
    posts = np.linspace(start, end, bays + 1)
    # Shade neighbouring suites together. Maintain the actual vertical
    # split and transom positions when switching on occupied windows.
    suites = rng.random((len(SECTION) - 1, bays // 2)).repeat(2, axis=1)
    mask = rng.random(suites.shape)
    for i, (lo, hi) in enumerate(pairwise(SECTION)):
        if i in BELTS:
            shutter(a, start, end, n, lo, hi)
            continue
        lit = (i < 29) & (suites[i] < 0.16) & (mask[i] > 0.089)
        keys = np.where(lit, 'office', np.where(suites[i] > 0.734, 'smoke', 'glass'))
        for key in np.unique(keys):
            at = np.flatnonzero(keys == key)
            flat_jamb(a[key], posts[at], posts[at + 1], lo, hi - 0.631)
        flat_jamb(a['dusk'], start, end, hi - 0.631, hi)
        # Two actual horizontal rails per level and a fine sill.
        for y in (lo + 1.894, hi - 0.627):
            blades(a['post'], (start + end) * 0.5 + n * 0.036, n, span, 0.118, y - 0.039, y + 0.039)
        blades(a['rail'], (start + end) * 0.5 + n * 0.052, n, span, 0.167, hi - 0.103, hi + 0.031)
    # Most vertical members extend beyond the deck to support the top
    # grille. At the two wide opaque bands the finer members stop.
    for lo, hi in ((BASE_TOP, SECTION[7]), (SECTION[8], SECTION[20]), (SECTION[21], CAP - 0.123)):
        blades(a['rail'], posts[:-1] + n * 0.099, n, 0.122, 0.429, lo, hi)
        blades(a['rib'], posts[:-1] + n * 0.312, n, 0.056, 0.068, lo + 0.027, hi - 0.014)
    open_lights(a, posts, n, j, rng)
    # A through-opening is left between the guard and the cap.
    for h in (DECK + 1.189, CAP - 0.151):
        blades(a['rail'], (start + end) / 2 + n * 0.097, n, span + 0.052, 0.413, h - 0.114, h + 0.151)
    for i in range(bays):
        flat_jamb(a['smoke'] if i % 2 else a['dusk'], posts[i], posts[i + 1], DECK, DECK + 1.16)
    # The visible parapet has an inner face and a run of dark narrow fins.
    blades(a['post'], posts[1:-1] - 0.118 * n, n, 0.107, 0.297, DECK + 0.997, CAP - 0.245)


def penthouse(a, q):
    """Set-back warm service deck and ventilated rooftop enclosure.
    The top rails are the only parts reaching the architectural height.
    """
    deck = q - 0.096 * miters(q)
    a['paving'].slab(deck, DECK - 0.416, DECK, False)
    strip(
        a['post'],
        deck,
        [DECK - 0.32, DECK + 1.157, DECK + 1.182, DECK - 0.07],
        [-0.012, -0.012, -0.163, -0.163],
    )
    # Follow the same skew as the measured exterior. No single shared roof
    # spans the two towers or extends over the commercial wing.
    u = unit(q[1] - q[0])
    v = right(u)
    outer = q.mean(0) + (q - q.mean(0)) * 0.479 - 0.553 * v
    a['shade'].slab(outer, DECK - 0.083, DECK + 2.151)
    return_path = outer + 0.146 * miters(outer)
    a['cast'].slab(return_path, DECK + 2.102, DECK + 2.327)
    for p, r in zip(outer, np.roll(outer, -1, 0), strict=True):
        n = right(unit(r - p))
        length = np.linalg.norm(r - p)
        z = DECK + np.linspace(0.315, 1.93, 12)
        flat_jamb(a['post'], p + 0.081 * n, r + 0.081 * n, z, z + 0.085)
        blades(
            a['rib'],
            np.linspace(p, r, round(length / 2.38) + 1) + 0.072 * n,
            n,
            0.12,
            0.139,
            DECK + 0.089,
            DECK + 2.096,
        )
    # Low-profile hoods visible towards the middle of the two roofs.
    for s in (-1.0, 1.0):
        p = outer.mean(0) + u * 3.117 * s + v * 0.439
        blades(a['rib'], p, v, 2.811, 2.396, DECK + 2.29, DECK + 2.678)
        blades(a['post'], p, v, 2.53, 2.042, DECK + 2.662, DECK + 3.544)
        blades(a['skin'], p, v, 2.677, 2.188, DECK + 3.513, DECK + 3.657)
        for x in (-1.0, 1.0):
            z = DECK + np.linspace(2.741, 3.387, 6)
            c = p + v * x * 1.064
            flat_jamb(a['rib'], c - u * 1.12, c + u * 1.12, z, z + 0.053)
    # A pair of equipment racks along the short ends of the well.
    for s in (-1.0, 1.0):
        p = q.mean(0) + s * u * 14.357
        posts = p + v * np.linspace(-5.245, 5.245, 8)[:, None]
        blades(a['cast'], p, u, 12.047, 2.187, DECK - 0.067, DECK + 0.314)
        blades(a['skin'], posts, u, 1.396, 1.806, DECK + 0.302, DECK + 1.487)
        for x in np.linspace(-0.56, 0.56, 8):
            blades(a['rail'], posts + v * x, u, 0.049, 1.419, DECK + 1.486, DECK + 1.523)


def sign(a, start, end, side):
    """Two colours on adjacent elevations, supported on narrow stand-off rails."""
    n = right(unit(end - start))
    mid = (start + end) / 2
    if side:
        a["red"].night_gain = 1.88
        a["red"].night_color = (1., .023, .012)
    for yy in [166.37, 168.95]:
        blades(a['post'], mid + n * 0.446, n, 20.21 if side else 31.827, 0.198, yy - 0.102, yy + 0.102)
    channel_letters(a, '绿都控股' if side else 'GEC港汇中心', mid + 0.538 * n,
                    n, 167.68, 4.37, pitch=1.14 if side else 1.037, depth=0.269,
                    face='red' if side else 'light', side='post')


def shops(a, start, end, door=False):
    """Light ribbon glazing and deep metal fascia on the public podium.
    Each strip is clipped to the *exposed* wall, not the contact face.
    """
    width = np.linalg.norm(end - start)
    u = unit(end - start)
    n = right(u)
    p = (start + end) * 0.5
    count = max(2, round(width / 1.67))
    posts = np.linspace(start + 0.107 * u, end - 0.107 * u, count + 1)
    mid = (posts[:-1] + posts[1:]) * 0.5
    for i, (lo, hi) in enumerate(pairwise(SHOPS)):
        # The stone strip at street level sits ahead of recessed shop doors.
        if i == 0:
            blades(a['rib'], posts + 0.052 * n, n, 0.119, 0.294, lo - 0.038, hi - 0.062)
            blades(a['skin'], posts[::4] + 0.11 * n, n, 0.455, 0.513, lo - 0.051, hi - 0.19)
            for y in (lo + 0.39, hi - 1.264):
                blades(a['post'], p + 0.046 * n, n, width - 0.012, 0.204, y - 0.084, y + 0.106)
            blades(a['post'], p + 0.246 * n, n, width - 0.044, 0.831, hi - 0.562, hi + 0.117)
            z = mid[1::2] + 0.294 * n
            blades(a['light'], z, n, 0.945, 0.217, hi - 0.583, hi - 0.541)
        else:
            flat_jamb(
                a['foyer'] if i == 1 else a['smoke'],
                start + 0.065 * n,
                end + 0.065 * n,
                lo + 0.205,
                hi - 1.32,
            )
            blades(a['post'], posts + 0.09 * n, n, 0.071, 0.134, lo + 0.176, hi - 1.293)
            # Alternating thin sashes, deep spandrels and narrow vents.
            for y in [lo + 0.257, lo + 1.973, hi - 1.42]:
                blades(a['rib'], p + 0.119 * n, n, width - 0.005, 0.293, y - 0.117, y + 0.031)
            blades(a['skin'], p + 0.074 * n, n, width - 0.028, 0.317, hi - 1.357, hi - 0.057)
            blades(a['rib'], p + 0.116 * n, n, width + 0.038, 0.415, hi - 0.176, hi - 0.023)
            blades(a['rib'], posts[::2] + 0.198 * n, n, 0.038, 0.113, hi - 1.344, hi - 0.179)
            for k in range(1 + 2 * i, count - 1, 11):
                x, y = posts[k : k + 2] + n * 0.173
                a['glass'].panels(
                    lift(x + n * 0.318, lo + 2.035),
                    lift(y + n * 0.318, lo + 2.035),
                    lift(y, hi - 1.603),
                    lift(x, hi - 1.603),
                )
    if door:
        aperture(a, p + 0.285 * n, n, 8.077, 5.338, 2.703, low=0.24, finish='skin')
        blades(a['paving'], p + n * 0.874, n, 10.216, 2.66, -0.655, 0.255)
        blades(a['paving'], p + n * 2.398, n, 10.593, 0.517, -0.726, 0.137)


def build(q, north):
    a = finishes()
    rng = np.random.default_rng(NORTH if north else SOUTH)
    r = ccw(q)
    if len(r) != 4 or not (r[1, 0] > r[0, 0] and r[2, 1] > r[1, 1]):
        raise ValueError('Check Ganghui elevations and neighbouring podium')
    m = miters(r)
    glass = r - 0.29 * m
    a['paving'].slab(r - 0.015 * m, -2.63, 0.235)
    a['glass'].slab(r - 0.088 * m, 0.219, BASE_TOP - 0.037, False)
    strip(a['post'], r, [BASE_TOP - 0.16, BASE_TOP + 0.008, BASE_TOP + 0.011], [0.014, 0.014, -0.319])
    for j, (start, end) in enumerate(zip(glass, np.roll(glass, -1, 0), strict=True)):
        elevation(a, start, end, j, rng)
        # Retail elevations on the other two sides belong to the podium.
        if j in ((0, 1) if north else (2, 3)):
            shops(a, start + 0.202 * m[j], end + 0.202 * m[(j + 1) % 4], j == (1 if north else 2))
        if north and j in (0, 1, 2):
            sign(a, start, end, j == 1)
    penthouse(a, glass)
    # The gap to the inner edge of the screen is only a metal flashing.
    strip(a['rib'], glass, [DECK - 0.068, DECK + 0.027, DECK + 0.032], [0.018, 0.018, -0.148])
    return a


def residual(q):
    towers = in_parent(q, BASE, NORTH, SOUTH)
    parent = Polygon(q)
    # The recorded pivot is rounded to seven places. Reunite shared
    # nodes before subtraction so that sub-mm seams do not collapse
    # into zero-area triangles once converted to float32.
    voids = sh.union_all([sh.snap(Polygon(t), parent, 0.002) for t in towers])
    if abs(parent.intersection(voids).area - voids.area) > 0.06 or voids.geom_type != 'MultiPolygon':
        raise ValueError('Ganghui: recheck both tower cutouts')
    rem = parent.difference(voids)
    if rem.geom_type != 'Polygon' or not rem.is_valid:
        raise ValueError('Expected a connected retail deck')
    return rem


def podium(q):
    a = finishes()
    room = residual(q)
    a['paving'].slab(room, -2.62, 0.23)
    a['glass'].slab(room, 0.225, BASE_TOP - 0.514, False)
    top = room.buffer(-0.037, join_style='mitre')
    a['cast'].slab(top, BASE_TOP - 0.52, BASE_TOP - 0.386, False)
    # Leave the roof terrace open between the shafts. The four wall
    # intervals below end exactly at the surveyed tower corners.
    for i, j in ((0, 1), (3, 4), (4, 5), (7, 0)):
        p, r = q[j], q[i]
        normal = right(unit(r - p))
        length = np.linalg.norm(r - p)
        shops(a, p, r, i in (0, 4))
        blades(a['post'], (p + r) * 0.5 - 0.071 * normal, normal, length, 0.369, BASE_TOP - 0.593, BASE_TOP)
        blades(
            a['rib'],
            (p + r) * 0.5 - 0.092 * normal,
            normal,
            length,
            0.401,
            BASE_TOP - 0.088,
            BASE_TOP + 0.014,
        )
    return a
