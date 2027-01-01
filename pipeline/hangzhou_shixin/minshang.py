"""Hengdeli Minshang Tower on Shixin North Road.

The source quadrilateral encloses the shops *and* the open court.
Work in the frame of its straight north edge for both the low and
high detail layers. None of the upper storeys spans the courtyard.
"""

import numpy as np
from shapely.geometry import Polygon

from .curtain import aperture, panes, terrace
from .profiles import (
    blades,
    finish,
    flat_jamb,
    lift,
    miters,
    model,
    place,
    right,
    strip,
    unit,
)
from .signs import channel_letters

SOURCE = 581848042
SLUG = 'hz-xs-refined-069-581848042'
CAP = 100.0
DECK = 96.34
SHOP_TOP = 15.67
# 25 levels. The first bay at the entrance is taller and recessed.
LEVELS = np.r_[0.31, 7.58, np.linspace(11.27, DECK, 24)]
NE = np.array([0.0, -1.0])
SW = -NE
SE = np.array([1.0, 0.0])


def rectangle(l, n, r, s):
    return np.array([[l, n], [r, n], [r, s], [l, s]], float)


# Two wings flank the entrance. The lane on the west runs past the
# tower. The narrow east annex extends almost to the edge of the block.
TOWER = rectangle(-23.45, -33.33, 18.67, 5.54)
RIGHT = np.array(
    [
        [12.46, 5.62],
        [18.75, 5.62],
        [18.75, -32.77],
        [30.64, -32.77],
        [26.34, 22.84],
        [20.02, 22.84],
        [20.02, 19.96],
        [12.46, 19.96],
    ]
)
LEFT = np.array(
    [[-29.57, -31.25], [-23.53, -31.25], [-23.53, 5.62], [-20.1, 5.62], [-20.1, 16.69], [-29.57, 16.69]]
)


def axis(q):
    u = unit(q[2] - q[3])
    plot = Polygon(q @ np.stack([u, -right(u)], axis=1))
    if not all(plot.contains(Polygon(r)) for r in (TOWER, RIGHT, LEFT)):
        raise ValueError('Review Minshang frontage against its new outline')
    return u


def proxy(m, q):
    m.orient(np.zeros(2), axis(q))
    for wing in (RIGHT, LEFT):
        m.tint((0.17, 0.151, 0.154)).slab(wing, -2.61, SHOP_TOP, False)
    m.tint((0.106, 0.154, 0.23)).slab(TOWER, -2.61, DECK, False)
    m.tint((0.05, 0.076, 0.107)).slab(TOWER + 0.2 * miters(TOWER), DECK, CAP, False)


def materials():
    a = model()
    for key, t in {
        'glass': (0.703, 0.739, 0.8),
        'smoke': (0.442, 0.476, 0.562),
        'dusk': (0.272, 0.308, 0.394),
        'office': (0.598, 0.697, 0.795),
        'foyer': (0.416, 0.561, 0.64),
        'post': (0.077, 0.085, 0.107),
        'rail': (0.036, 0.048, 0.069),
        'rib': (0.23, 0.234, 0.229),
        'shade': (0.16, 0.122, 0.115),
        'cast': (0.334, 0.302, 0.262),
        'travertine': (0.433, 0.323, 0.293),
        'paving': (0.538, 0.488, 0.46),
        'skin': (0.66, 0.63, 0.61),
        'light': (0.971, 0.945, 0.912),
        'sand': (0.48, 0.381, 0.334),
    }.items():
        finish(a, key, t)
    for key, gain in (('foyer', 3.32), ('office', 3.8), ('light', 1.72)):
        a[key].night_gain = gain
    return a


def vents(a, l, r):
    """Narrow return made up of deep black opening lights and their sills."""
    for n in (NE, SW):
        p = np.array([l, -33.33 if n[1] < 0 else 5.54])
        lo = LEVELS[1:-1] + 0.413
        hi = LEVELS[2:] - 0.854
        for x in (0.0, r - l):
            blades(a['rail'], p + SE * x + n * 0.28, n, 0.232, 0.674, 7.41, DECK)
        # Each paired transom has an outward opening upper light.
        mid = p + 0.5 * (r - l) * SE
        for i, (bot, top) in enumerate(zip(lo, hi, strict=True)):
            blades(a['rail'], mid + n * 0.342, n, r - l, 0.785, bot - 0.411, bot - 0.128)
            height = 1.057
            for s in (-1.0, 1.0):
                b = mid + SE * (s * (r - l) * 0.249)
                d = 0.392 + (0.207 if (i + int(s)) % 5 == 0 else 0.0)
                u = 0.225 * (r - l) * SE
                foot = b + n * d
                head = b + n * 0.218
                a['smoke'].panels(
                    lift(foot - u, top - height),
                    lift(foot + u, top - height),
                    lift(head + u, top),
                    lift(head - u, top),
                )
                blades(
                    a['post'],
                    foot,
                    n,
                    2 * np.linalg.norm(u),
                    0.115,
                    top - height - 0.053,
                    top - height + 0.072,
                )
                for edge in (-u, u):
                    a['post'].beams(lift(foot + edge, top - height), lift(head + edge, top), 0.044, 5)


def wall(a):
    """Fine square bays, a ventilated seam, and much heavier full-height fins."""
    parts = []
    for i, (start, end) in enumerate(zip(TOWER, np.roll(TOWER, -1, 0), strict=True)):
        n = right(unit(end - start))
        if i % 2:
            points = np.linspace(start, end, 25)
            if i == 1:
                # The short return has a much deeper head extending
                # several levels below the open parapet on this side.
                ribs = np.linspace(start, end, 52)[:-1] + n * 0.173
                blades(a['rail'], ribs, n, 0.178, 0.488, LEVELS[-5] - 0.18, DECK + 0.54)
                blades(
                    a['post'],
                    (start + end) * 0.5 + n * 0.155,
                    n,
                    np.linalg.norm(end - start) + 0.098,
                    0.524,
                    LEVELS[-5] - 0.276,
                    LEVELS[-5] + 0.092,
                )
                blades(
                    a['rail'],
                    np.linspace(points[19], end, 12)[:-1] + n * 0.196,
                    n,
                    0.256,
                    0.582,
                    LEVELS[1] - 0.11,
                    LEVELS[-5] - 0.21,
                )
        else:
            xs = np.r_[np.linspace(-23.45, 2.08, 18), 3.688, 5.296, np.linspace(6.8224, 18.67, 10)]
            points = start + (xs[:, None] - start[0]) * SE
            if i == 2:
                points = points[::-1]
        parts.append(points[:-1])
        body = points[:-1]
        blades(a['rail'], body + n * 0.057, n, 0.086, 0.19, LEVELS[1] - 0.167, DECK + 0.718)
        blades(a['rib'], body + n * 0.164, n, 0.037, 0.043, LEVELS[1] - 0.098, DECK + 0.403)
        if i % 2 == 0:
            fins = points[(points[:, 0] >= 5.2) & (points[:, 0] < 18.7)]
            blades(a['rail'], fins + n * 0.377, n, 0.267, 0.866, 7.472, CAP - 0.09)
            blades(a['post'], fins + n * 0.849, n, 0.199, 0.117, 7.545, CAP - 0.105)
        # Rail across the intermediate joint can be seen through the
        # full-height ribs. Behind it the light is continuous.
        for row, y in enumerate(LEVELS[1:-1]):
            p = (start + end) * 0.5
            span = np.linalg.norm(end - start)
            k = 'rail' if row in (0, 22) else 'post'
            h = 0.216 if row in (0, 22) else 0.058
            blades(a[k], p + n * 0.061, n, span + 0.091, 0.243, y - h, y + h)
            blades(a['post'], p + n * 0.026, n, span + 0.018, 0.11, y + 1.391, y + 1.461)
        # Chamfered looking edge at the corner from a projecting metal cap.
        blades(a['post'], start + n * 0.183, n, 0.324, 0.479, 7.271, DECK + 0.788)
    posts = np.concatenate(parts)
    rng = np.random.default_rng(SOURCE)
    h = len(LEVELS) - 2
    banks = rng.random((h, (len(posts) + 1) // 2)).repeat(2, axis=1)[:, : len(posts)]
    keys = np.where(banks < 0.172, 'office', np.where(banks > 0.783, 'smoke', 'glass'))
    keys[:, (posts[:, 0] > 2.0) & (posts[:, 0] < 5.2)] = 'smoke'
    panes(a, posts, LEVELS[1:], keys, spandrel=0.859, projection=0.075, trim=0.067)
    vents(a, 2.08, 5.296)


def screen(a):
    """Only the perimeter grid rises above the recessed equipment deck."""
    a['shade'].slab(TOWER - 0.106 * miters(TOWER), DECK - 0.304, DECK, False)
    strip(
        a['post'],
        TOWER,
        [DECK - 0.577, DECK + 0.814, DECK + 0.845, DECK - 0.31],
        [0.049, 0.049, -0.244, -0.244],
    )
    for i, (p, r) in enumerate(zip(TOWER, np.roll(TOWER, -1, 0), strict=True)):
        length = np.linalg.norm(r - p)
        n = right(unit(r - p))
        stakes = np.linspace(p, r, round(length / 0.793) + 1)[:-1]
        blades(a['post'], stakes + n * 0.232, n, 0.123, 0.617, DECK - 0.382, CAP - 0.037)
        blades(a['rail'], stakes + n * 0.561, n, 0.073, 0.123, DECK + 0.058, CAP - 0.05)
        for y in (DECK + 0.722, DECK + 1.711, CAP - 0.156):
            blades(a['rail'], (p + r) * 0.5 + n * 0.121, n, length + 0.07, 0.667, y - 0.157, y + 0.156)
        if i == 1:
            # The May skyline photograph shows the final character on
            # the upper right of this face, beside the open corner.
            label(a, '亨德利', np.array([18.67, -25.9]), n, 2.684)
        if i == 2:
            label(a, '闽商大厦', np.array([11.44, 5.54]), n, 2.712)
    inner = rectangle(-7.53, -29.487, 2.312, -1.285)
    a['cast'].slab(inner, DECK - 0.06, DECK + 1.87)
    a['rib'].slab(inner + 0.149 * miters(inner), DECK + 1.79, DECK + 2.065)
    # Narrow flashing, fascia and seams on the service canopy. It is
    # completely below the open top of the parapet.
    for y in np.linspace(-29.23, -1.55, 25):
        blades(a['post'], np.array([-2.609, y]), NE, 9.824, 0.074, DECK + 2.042, DECK + 2.124)
    for p, r in zip(inner, np.roll(inner, -1, 0), strict=True):
        n = right(unit(r - p))
        posts = np.linspace(p, r, 6)[1:-1] + n * 0.077
        blades(a['rail'], posts, n, np.linalg.norm(r - p) / 6.5, 0.19, DECK + 0.28, DECK + 1.512)
        for h in np.linspace(0.431, 1.392, 7):
            blades(
                a['post'],
                posts + n * 0.134,
                n,
                np.linalg.norm(r - p) / 6.56,
                0.089,
                DECK + h,
                DECK + h + 0.059,
            )

    # Dark strips on either side of the plant, visible from above.
    # Represent the panels and their inclined trays, not a roof texture.
    for x, z, n in [(-18.53, -14.56, 10), (-13.59, -14.56, 10), (6.285, -27.78, 17), (11.356, -27.78, 17)]:
        y = DECK + 0.35
        rack = np.array([x, z]) + SW * np.arange(n)[:, None] * 1.738
        blades(a['post'], rack + SW * 0.524, SW, 4.511, 1.372, DECK - 0.011, y - 0.097)
        start = rack - 0.222 * SW
        end = rack + 1.327 * SW
        u = 2.232 * SE
        a['dusk'].panels(
            lift(start - u, y + 0.118),
            lift(start + u, y + 0.118),
            lift(end + u, y - 0.107),
            lift(end - u, y - 0.107),
        )
        for dx in (-2.257, 0.0, 2.257):
            a['rib'].beams(lift(start + dx * SE, y + 0.11), lift(end + dx * SE, y - 0.113), 0.064, 4)
    for z in (-23.17, -10.22):
        p = np.array([-2.609, z])
        blades(a['cast'], p, NE, 6.596, 5.675, DECK + 2.019, DECK + 2.377)
        blades(a['skin'], p, NE, 6.712, 5.819, DECK + 2.344, DECK + 2.476)
        for dx in (-1.54, 1.54):
            blades(a['rib'], p + dx * SE, NE, 2.792, 4.942, DECK + 2.45, DECK + 2.626)
            for zz in np.linspace(-2.234, 2.234, 17):
                blades(a['post'], p + dx * SE + zz * SW, NE, 2.602, 0.129, DECK + 2.609, DECK + 2.715)


def label(a, text, mid, n, h):
    for y in (DECK + 1.02, CAP - 0.829):
        blades(a['post'], mid + n * 0.763, n, h * len(text) * 1.122, 0.459, y - 0.104, y + 0.104)
    channel_letters(a, text, mid + n * 0.986, n, 97.953, h, pitch=1.083, depth=0.182)


def lobby(a):
    """Recess the hall below the main wall. Two rings frame the glass vestibule."""
    ring = TOWER - 0.712 * miters(TOWER)
    a['paving'].slab(TOWER + 0.083 * miters(TOWER), -2.63, 0.327)
    a['smoke'].slab(ring, 0.318, 7.481, False)
    a['rail'].slab(TOWER + 0.103 * miters(TOWER), 7.378, 7.656)
    for i, (p, r) in enumerate(zip(ring, np.roll(ring, -1, 0), strict=True)):
        n = right(unit(r - p))
        stations = np.linspace(p, r, round(np.linalg.norm(r - p) / 1.754) + 1)
        blades(a['post'], stations[:-1] + n * 0.063, n, 0.077, 0.232, 0.314, 7.39)
        piers = stations[1:-1:5]
        if i == 2:
            piers = piers[(piers[:, 0] < -11.0) | (piers[:, 0] > 3.5)]
        blades(a['sand'], piers + n * 0.313, n, 0.988, 0.861, 0.318, 7.392)
        blades(a['rail'], piers + n * 0.75, n, 0.576, 0.059, 0.318, 7.37)
        for y in (1.093, 4.567, 6.58):
            blades(
                a['post'], (p + r) * 0.5 + n * 0.094, n, np.linalg.norm(r - p), 0.226, y - 0.056, y + 0.056
            )
    mid = np.array([-3.32, ring[2, 1] + 0.31])
    # Pale stone jambs are recessed behind the bronze edge trims.
    for dx in (-5.65, 5.65):
        p = mid + dx * SE
        blades(a['travertine'], p + SW * 0.184, SW, 2.272, 1.249, 0.297, 7.401)
        for s in (-1.0, 1.0):
            blades(a['post'], p + SE * s * 1.103 + SW * 0.823, SW, 0.121, 0.183, 0.324, 7.393)
            blades(a['sand'], p + SE * s * 0.86 + SW * 0.824, SW, 0.212, 0.107, 0.343, 7.374)
        for y in np.linspace(1.21, 6.84, 6):
            blades(a['post'], p + SW * 0.809, SW, 2.199, 0.025, y - 0.014, y + 0.013)
    aperture(a, mid, SW, 8.843, 6.761, 4.58, low=0.313, finish='post')
    blades(a['paving'], mid + SW * 2.657, SW, 16.67, 6.172, -0.28, 0.358)
    for i in range(2):
        blades(
            a['paving'],
            mid + SW * (5.965 + i * 0.483),
            SW,
            17.26 + i * 0.48,
            0.51,
            -0.381,
            0.225 - i * 0.116,
        )
    # The hanging canopy runs across all three glazed double doors.
    for j in (-3, -2, -1, 0, 1, 2, 3):
        p = mid + j * 1.218 * SE
        blades(a['post'], p + SW * 0.381, SW, 0.116, 0.135, 0.323, 4.03)
        if j:
            for d in (-0.096, 0.096):
                blades(a['skin'], p + SW * 0.484 + SE * d, SW, 0.044, 0.08, 1.23, 2.39)
    for i in (-1.0, 1.0):
        c = mid + i * 3.198 * SE
        blades(a['sand'], c + SW * 0.393, SW, 0.106, 0.168, 0.337, 4.229)
        for j in (-1.0, 1.0):
            d = c + SE * j * 1.31
            blades(a['post'], d + SW * 0.344, SW, 0.19, 0.161, 0.33, 4.59)
    for dz in (1.67, 3.11, 4.41):
        blades(a['post'], mid + SW * dz, SW, 9.905, 0.119, 4.788, 4.969)
        blades(a['light'], mid + SW * dz, SW, 8.948, 0.067, 4.744, 4.792)


def arcade(a, outline):
    a['cast'].slab(outline, -2.563, 0.291)
    body = outline - miters(outline) * 0.226
    a['smoke'].slab(body, 0.281, SHOP_TOP - 1.258, False)
    terrace(a, outline, SHOP_TOP, inset=0.352, wall='shade', lip='rib')
    for p, r in zip(outline, np.roll(outline, -1, 0), strict=True):
        w = np.linalg.norm(r - p)
        u = unit(r - p)
        n = right(u)
        c = (p + r) * 0.5
        # Omit internal faces where a retail wing meets the shaft.
        if abs(c[1] - 5.62) < 0.019 or min(abs(c[0] - 18.75), abs(c[0] + 23.53)) < 0.014:
            continue
        bays = max(1, round(w / 4.72))
        piers = np.linspace(p, r, bays + 1)
        divisions = np.linspace(p, r, bays * 3 + 1)
        blades(a['post'], divisions[:-1] - n * 0.169, n, 0.102, 0.244, 0.256, SHOP_TOP - 1.181)
        blades(a['shade'], piers[:-1] + n * 0.098, n, 0.631, 1.116, 0.238, SHOP_TOP - 0.273)
        blades(a['rib'], piers[:-1] + n * 0.662, n, 0.463, 0.094, 0.232, SHOP_TOP - 0.326)
        for k, y in enumerate((0.59, 5.01, 9.44, 13.342)):
            blades(a['shade'], c + n * 0.085, n, w - 0.091, 0.882, y - 0.226, y + 0.781)
            blades(a['rail'], c + n * 0.535, n, w - 0.013, 0.109, y + 0.673, y + 0.86)
            if not k:
                continue
            y0 = (0.77, 5.78, 10.21)[k - 1]
            for line in (y0 + 0.365, y - 0.891):
                blades(a['post'], c - n * 0.056, n, w - 0.086, 0.392, line - 0.083, line + 0.031)
            if k == 1:
                blades(a['rail'], c + n * 0.527, n, w - 0.046, 1.751, 4.388, 4.882)
                blades(a['light'], c + n * 1.05, n, w - 0.38, 0.099, 4.357, 4.415)
            if k == 2 and w > 6.5:
                for j in range(bays):
                    a0, b0 = piers[j] + u * 0.347, piers[j + 1] - u * 0.347
                    flat_jamb(
                        a['foyer'] if j % 3 == 1 else a['glass'],
                        a0 - n * 0.142,
                        b0 - n * 0.142,
                        y0 + 0.03,
                        y - 0.237,
                    )
        # Open guard on the terrace overlooking the court.
        inward = n[0] < -0.9 and c[0] > 0 or n[0] > 0.9 and c[0] < 0
        if inward:
            blades(a['rail'], divisions - n * 0.098, n, 0.053, 0.072, SHOP_TOP - 0.089, SHOP_TOP + 0.738)
            blades(a['post'], c - n * 0.098, n, w - 0.008, 0.096, SHOP_TOP + 0.696, SHOP_TOP + 0.759)
            for y in np.linspace(0.097, 0.681, 5):
                blades(a['rail'], c - n * 0.102, n, w, 0.039, SHOP_TOP + y, SHOP_TOP + y + 0.035)


def build(q):
    u = axis(q)
    a = materials()
    lobby(a)
    wall(a)
    screen(a)
    for wing in (RIGHT, LEFT):
        arcade(a, wing)
    return place(a, u, np.zeros(2))
