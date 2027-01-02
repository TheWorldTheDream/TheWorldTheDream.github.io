"""Xiaoshan Agriculture Building at Zhenning Road.

The original commercial outline is the union, not a fourth shaft.
Each tower has stone piers framing a narrow office window, a deeper
slot between piers and a wide wraparound at the end of the run.
The ribs step *above* a level service deck. The crown is open.
"""

from itertools import pairwise

import numpy as np
import shapely as sh
from shapely.geometry import Polygon

from .curtain import aperture
from .profiles import (
    blades,
    ccw,
    close,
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

BASE, NW, EAST, SOUTH = 285385168, 605017677, 605017678, 605017680
WINGS = (NW, EAST, SOUTH)
PODIUM = "hz-xs-refined-003-285385168"
NAMES = {k: "xiaoshan-agriculture-" + s for k, s in zip(WINGS, ("northwest", "east", "south"))}
MALL = 14.82
PAVILION = 20.84
FLOORS = {NW: 29, EAST: 29, SOUTH: 18}
TOP = {NW: 110.65, EAST: 111.35, SOUTH: 72.85}
DECK = {NW: 99.13, EAST: 100.17, SOUTH: 65.58}

# One tuple per original edge, starting at the first vertex in CCW order.
# Signed bay count (negative starts at the far vertex), clear corner as
# a fraction of the run, and initial/final setbacks below the highest rib.
FACES = {
    NW: (
        (-3, 0.309, 3.22, 9.33),
        (2, 0.0, 0.0, 1.78),
        (2, 0.38, 3.57, 5.36),
        (-3, 0.275, 0.0, 6.37),
        (5, 0.205, 0.0, 7.21),
    ),
    EAST: (
        (-4, 0.249, 0.0, 5.78),
        (1, 0.0, 0.0, 0.0),
        (4, 0.239, 0.0, 8.91),
        (-5, 0.224, 0.0, 7.49),
        (4, 0.0, 0.0, 5.66),
        (1, 0.432, 7.54, 7.54),
    ),
    SOUTH: (
        (4, 0.239, 0.0, 0.0),
        (-2, 0.316, 0.93, 0.93),
        (3, 0.299, 1.59, 3.33),
        (-3, 0.25, 0.0, 2.51),
        (-5, 0.189, 0.0, 3.03),
    ),
}


def finishes():
    a = model()
    for name, tint in {
        "travertine": (0.686, 0.373, 0.267),
        "paving": (0.847, 0.412, 0.266),
        "cast": (0.598, 0.274, 0.181),
        "shade": (0.162, 0.117, 0.104),
        "rail": (0.080, 0.070, 0.067),
        "post": (0.203, 0.169, 0.157),
        "rib": (0.54, 0.385, 0.311),
        "glass": (0.86, 0.91, 0.95),
        "dusk": (0.431, 0.515, 0.574),
        "smoke": (0.613, 0.732, 0.81),
        "office": (0.803, 0.877, 0.926),
        "foyer": (0.61, 0.742, 0.806),
    }.items():
        finish(a, name, tint)
    a["office"].night_gain = 3.1
    a["foyer"].night_gain = 2.51
    a["office"].night_color = (1.0, 0.856, 0.713)
    a["travertine"].normal_scale = 0.122
    a["paving"].normal_scale = 0.16
    return a


def glass(a, p, q, section, count, rng, recessed=False):
    """Return the glazing to the stone, with individually hinged upper sashes."""
    v = unit(q - p)
    n = right(v)
    st = np.linspace(p, q, count + 1)
    lo, hi = section[:-1], section[1:]
    r, c = np.indices((len(lo), count))
    # Group lights within a bay. Restrict opening panels to unlit rooms.
    lit = rng.random((len(lo), 1)) < (0.115 if recessed else 0.206)
    turn = (rng.random(r.shape) < 0.074) & ~lit & (r > 0)
    shade = rng.random((len(lo), 1)) < 0.259
    key = np.where(
        lit, "office", np.where(shade, "dusk", "smoke") if recessed else np.where(shade, "smoke", "glass")
    )
    for k in np.unique(key):
        rows = np.flatnonzero(key[:, 0] == k)
        a[k].surface(
            np.stack([lift(st, lo[rows, None]), lift(st, hi[rows, None] - 0.628)], axis=1), reverse=True
        )
    a["dusk"].surface(np.stack([lift(st, hi[:, None] - 0.628), lift(st, hi[:, None])], axis=1), reverse=True)
    mid = (p + q) * 0.5
    width = np.linalg.norm(q - p)
    if count > 1:
        blades(a["rail"], st[1:-1] + 0.033 * n, n, 0.072, 0.124, section[0], section[-1])
    for heights, thick in ((hi - 0.65, 0.085), (hi - 0.031, 0.074), (hi - 1.601, 0.051)):
        blades(
            a["post"],
            mid + 0.019 * n,
            n,
            width - 0.009,
            0.091,
            heights[:, None] - thick * 0.5,
            heights[:, None] + thick * 0.5,
            False,
        )
    if np.any(turn):
        i, j = r[turn], c[turn]
        hl = hi[i] - 0.695
        hr = hl - 0.86
        left = st[j] + 0.065 * v + 0.075 * n
        end = st[j + 1] - 0.065 * v + 0.075 * n
        push = rng.uniform(0.22, 0.43, len(i))[:, None] * n
        flat_jamb(a["rail"], left, end, hr, hl)
        a["glass"].panels(
            lift(left + push, hr), lift(end + push, hr), lift(end, hl), lift(left, hl), reverse=True
        )
        a["post"].beams(lift(left + push, hr), lift(end + push, hr), 0.044, 4)
        for point in (left, end):
            a["post"].beams(lift(point + push, hr), lift(point, hl), 0.038, 4)


def pier(a, p, q, n, base, head, depth):
    """Stone cassettes with a small folded arris, shaded reveal and cap."""
    tangent = unit(q - p)
    b = min(0.079, np.linalg.norm(q - p) * 0.08)
    aa, bb = p + n * depth, q + n * depth
    path = np.stack([p, aa - b * n, aa + tangent * b, bb - tangent * b, bb - b * n, q])
    a["cast"].surface([lift(path[:3], base), lift(path[:3], head)], reverse=True)
    a["cast"].surface([lift(path[-3:], base), lift(path[-3:], head)], reverse=True)
    # Shallow courses catch highlights without an alpha map or coplanar overlay.
    levels = np.linspace(base, head, max(2, round((head - base) / 1.53)) + 1)
    mid = path[2:4]
    spans = np.stack([lift(mid, levels[:-1, None]), lift(mid, levels[1:, None] - 0.023)], 1)
    a["travertine"].surface(spans, reverse=True)
    a["paving"].surface(
        np.stack(
            [spans[:, 1], lift(mid - 0.018 * n, levels[1:, None] - 0.012), lift(mid, levels[1:, None])], 1
        ),
        reverse=True,
    )
    # The head resting on these jambs closes the upper return.
    a["paving"].panels(lift(p, base), lift(q, base), lift(bb, base), lift(aa, base))


def runs(q, oid, edge=None):
    for (p, r), (count, end, d0, d1) in zip(pairwise(close(q)), FACES[oid], strict=True):
        if edge is not None and not np.array_equal(p, q[edge]):
            continue
        top = TOP[oid]
        cuts = np.linspace(0.0, 1.0 - end, abs(count) + 1)
        parts = p + (r - p) * (cuts if count > 0 else 1.0 - cuts)[:, None]
        for (s, t), step in zip(pairwise(parts), np.linspace(d0, d1, abs(count)), strict=True):
            if count < 0:
                s, t = t, s
            yield s, t, top - step, False
        if end:
            s, t = (parts[-1], r) if count > 0 else (p, parts[-1])
            yield s, t, DECK[oid] + (2.02 if oid == SOUTH else 2.831), True


def office_bay(a, p, r, head, window, section, rng):
    """A projecting full-height portal followed by a recessed slot."""
    n = right(unit(r - p))
    width = np.linalg.norm(r - p)
    deck = section[-1]
    if window:
        glass(a, p, r, section, round(width / 1.54), rng)
        blades(a["travertine"], (p + r) * 0.5 + 0.046 * n, n, width - 0.024, 0.588, deck, head)
        blades(a["post"], (p + r) * 0.5 + 0.261 * n, n, width - 0.011, 0.199, deck - 0.188, deck + 0.026)
        return

    def at(t):
        return p + (r - p) * t

    first, second = at(0.117), at(0.883)
    # Most openings are glazed in pairs. Slot windows stay in the deeper
    # plane while the centre pair sits slightly proud of the stone returns.
    frame = 0.158 if width > 6.7 else 0.189
    left, end = at(0.5 - frame), at(0.5 + frame)
    depth = min(1.087, width * 0.143)
    trim = min(0.438, depth * 0.43)
    for s, t in ((first, left), (end, second)):
        pier(a, s, t, n, section[0], deck, depth)
    glass(a, left + n * trim, end + n * trim, section, 2, rng)
    for s, t in ((p, first), (second, r)):
        glass(a, s, t, section, 1, rng, True)
    blades(
        a["post"],
        np.array([p, first, left + n * trim, end + n * trim, second]) + 0.031 * n,
        n,
        0.092,
        0.183,
        section[0],
        deck + 0.283,
    )
    # A solid stone lintel, jointed at each sheet, above a real central
    # window. The narrow slots between successive lintels stay open.
    centre = (p + r) * 0.5
    blades(
        a["cast"],
        centre + n * (0.5 * depth - 0.213),
        n,
        0.766 * width - 0.012,
        depth + 0.405,
        deck - 0.124,
        head - 0.1,
    )
    a["travertine"].surface(
        [lift(np.linspace(first, second, 4) + n * (depth + 0.034), h) for h in [deck - 0.123, head - 0.079]],
        reverse=True,
    )
    blades(
        a["paving"],
        centre + n * (0.5 * depth - 0.202),
        n,
        0.766 * width + 0.051,
        depth + 0.569,
        head - 0.135,
        head,
    )
    # Recess the end returns behind each raised rib. The spaces over the
    # narrow slots open to the roof below these short diagonal shoulders.
    for s, t in ((p, first), (r, second)):
        bottom = deck + min(3.617, (head - deck) * 0.458)
        depth_at_wall = min(depth * 0.63, 0.629)
        run = t - s
        profile = np.array(
            [s - 0.116 * n + 0.014 * run, t - 0.119 * n, t + n * depth_at_wall, s + 0.061 * n + 0.014 * run]
        )
        a["cast"].slab(profile, bottom, head - 0.246, False)
        blades(
            a["post"],
            (s + t) * 0.5 - 0.072 * n,
            n,
            np.linalg.norm(run) - 0.016,
            0.22,
            deck + 0.782,
            deck + 0.97,
        )
        # Expose the end of a course at the step in the parapet.
        a["travertine"].slab(profile, head - 0.247, head - 0.148, False)


def crown(a, q, oid):
    """Recessed service roof and open diagonal frame, never a solid plug."""
    deck = DECK[oid]
    polygon = Polygon(q)
    a["shade"].slab(polygon, deck - 0.435, deck, False)
    strip(
        a["cast"], q, [deck - 0.092, deck + 0.79, deck + 0.79, deck - 0.068], [0.019, 0.019, -0.264, -0.264]
    )
    # Low ventilation plinths behind the grille. Keep the wells around them
    # clear and the perimeter open, including above the shallow south wing.
    inset = polygon.buffer(-9.2, join_style="mitre")
    if inset.geom_type != "Polygon" or inset.is_empty:
        raise ValueError("Check the service well on the new tower outline")
    a["post"].slab(inset, deck - 0.087, deck + 1.18, False)
    a["rib"].slab(inset.buffer(0.125, join_style="mitre"), deck + 1.18, deck + 1.361, False)
    span = unit(q[1] - q[0])
    normal = right(span)
    for k in (-1, 1):
        for j in range(-2, 3):
            centre = np.array(inset.centroid.coords[0]) + span * j * 2.48 + normal * k * 2.41
            if not inset.buffer(-1.42).contains(sh.Point(centre)):
                continue
            blades(a["post"], centre, normal, 2.17, 2.271, deck + 1.34, deck + 1.829)
            bars = centre + np.linspace(-0.88, 0.88, 9)[:, None] * span
            blades(a["rib"], bars, normal, 0.094, 2.19, deck + 1.815, deck + 1.908)
    # Grid visible through the roof in oblique photographs of Yong'ao.
    # Follow the actual polygon, including the two non-right-angle ends.
    centroid = np.array(polygon.centroid.coords[0])
    diag = unit(span + normal * 0.54)
    grid = polygon.buffer(-0.132, join_style="mitre")
    level = deck + (4.06 if oid == SOUTH else 2.58)
    for axis, interval, dz in ((diag, 2.63, 0.167), (right(diag), 4.62, -0.176)):
        n = right(axis)
        for step in range(-13, 14):
            c = centroid + step * interval * n
            beam = grid.intersection(sh.LineString([c - 45 * axis, c + 45 * axis]))
            if beam.length < 0.527:
                continue
            mid = np.mean(sh.get_coordinates(beam), axis=0)
            blades(a["paving"], mid, n, beam.length, 0.271, level + dz - 0.18, level + dz + 0.18)
    # Anchor the grating to the inner face of the stepped blades.
    for p, r, top, clear in runs(q, oid):
        if not clear:
            n = right(unit(r - p))
            blades(a["rib"], (p + r) * 0.5 - 0.32 * n, n, 0.291, 0.457, deck, level + 0.35)
    strip(
        a["cast"],
        q,
        [level - 0.213, level + 0.192, level + 0.192, level - 0.213],
        [-0.034, -0.034, -0.528, -0.528],
    )


def revolving_door(a, centre, n):
    """A cylindrical drum, contrasting brushed reveals and a coffered canopy."""
    t = right(n)

    def p(x, d):
        return centre + np.asarray(x)[..., None] * t + np.asarray(d)[..., None] * n

    def box(key, x, d, w, b, lo, hi):
        blades(a[key], p(x, d), n, w, b, lo, hi)

    box("shade", 0.0, 1.41, 11.75, 3.79, -0.23, 0.289)
    box("post", 0.0, 0.102, 11.645, 0.292, 0.291, 4.718)
    box("foyer", 0.0, 0.256, 10.947, 0.098, 0.296, 4.494)
    for mul in (-1.0, 1.0):
        box("skin", 5.244 * mul, 0.491, 0.753, 0.724, 0.234, 4.674)
        box("post", 4.843 * mul, 0.525, 0.084, 0.794, 0.26, 4.711)
        for dx in (2.21, 3.48, 4.676):
            box("rail", mul * dx, 0.446, 0.098, 0.227, 0.287, 3.343)
        box("skin", 3.421 * mul, 0.481, 2.739, 0.337, 3.221, 3.614)
        for dx in (3.327, 3.592):
            box("skin", mul * dx, 0.642, 0.041, 0.052, 1.142, 2.137)
    angles = np.linspace(-0.547 * np.pi, 0.547 * np.pi, 31)
    arc = p(np.sin(angles) * 1.989, 0.644 + np.cos(angles) * 1.989)
    # Both fixed curved sidelights flank a pair of straight leaves.
    for part in (arc[:11], arc[20:]):
        a["glass"].wall(part, 0.407, 3.586)
    hub = p(0.0, 0.644)
    for i in (10, 20):
        panel = np.stack([hub, arc[i]])
        a["smoke"].wall(panel, 0.421, 3.611)
        for h in (0.45, 1.313, 3.525):
            a["post"].beams(lift(hub, h), lift(arc[i], h), 0.074, 6)
    box("rail", 0.0, 0.632, 0.211, 0.203, 0.401, 3.678)
    box("foyer", 0.0, 0.382, 3.9, 0.083, 0.31, 3.534)
    for x in (-1.519, -0.68, 0.68, 1.519):
        box("post", x, 0.449, 0.063, 0.104, 0.312, 3.641)
    for x in (-0.654, 0.654):
        box("rib", x, 0.547, 0.038, 0.057, 1.026, 1.832)
    for i in (0, 5, 10, 20, 25, 30):
        axis = unit(arc[i] - p(0.0, 0.644))
        blades(a["post"], arc[i] + axis * 0.018, axis, 0.084, 0.123, 0.331, 3.742)
    outline = np.vstack([arc, p(1.899, 0.351), p(-1.899, 0.351)])
    for key, lo, hi in (
        ("rail", 0.289, 0.472),
        ("post", 3.559, 3.682),
        ("skin", 3.681, 4.062),
        ("rail", 4.061, 4.087),
    ):
        a[key].slab(outline, lo, hi)
    # The canopy coffers are lit from below, with solid end plates.
    box("post", 0.0, 2.35, 13.31, 5.468, 5.053, 5.237)
    box("rib", 0.0, 5.069, 13.42, 0.211, 4.681, 5.291)
    box("skin", 0.0, 4.971, 13.325, 0.336, 4.634, 4.689)
    # Cut the longitudinal bars short inside the fascia. Ending at the
    # same plane leaves alternating dark patches when the camera moves.
    for x in np.linspace(-6.347, 6.347, 9):
        box("post", x, 2.651, 0.179, 4.732, 4.672, 5.123)
        box("post", x + 0.139, 2.647, 0.065, 4.729, 4.697, 5.112)
        for d in (1.39, 3.942):
            box("light", x, d, 0.099, 0.115, 4.651, 4.68)
    for d in (1.687, 3.847):
        box("skin", 0.0, d, 12.72, 2.017, 4.986, 5.111)
        box("rib", 0.0, d + 1.045, 12.81, 0.141, 4.844, 5.144)


def plinth(a, start, end, door=False, west=False):
    """A shadowed arcade, paired strips of windows and an upper parapet."""
    v = unit(end - start)
    n = right(v)
    length = np.linalg.norm(end - start)
    mid = (start + end) * 0.5
    direction = np.linspace(0.0, length, round(length / 1.56) + 1)
    joints = start + v * direction[:, None]

    def slab(key, x, y, d, w, h, thick):
        blades(a[key], start + v * x + n * d, n, w, thick, y, y + h)

    for lo, hi in ((0.225, 4.691), (6.752, 8.355), (10.736, 12.325)):
        street = lo < 1.0
        edge = min(0.082 * length, 3.19)
        left, right_edge = (start, end) if street else (start + v * edge, end - v * edge)
        frame = np.linspace(left, right_edge, round(np.linalg.norm(right_edge - left) / 1.39) + 1)
        flat_jamb(a["foyer"] if street else a["glass"], left, right_edge, lo, hi)
        if street and west:
            frame = frame[np.abs((frame - mid) @ v) > 6.02]
        blades(a["rail"], frame + 0.039 * n, n, 0.072, 0.107, lo, hi)
        slab("post", length * 0.5, hi - 0.112, 0.095, length, 0.111, 0.167)
        if not street:
            for s in (edge * 0.5, length - edge * 0.5):
                slab("cast", s, lo, 0.144, edge, hi - lo, 0.479)
            panels = frame[1:-1:2] + v * 0.057 + n * 0.077
            flat_jamb(a["smoke"], panels, panels + v * 1.132, lo + 0.089, lo + 0.806)
            blades(a["rail"], panels + v * 0.566 + n * 0.032, n, 1.184, 0.106, lo + 0.781, lo + 0.84)
            for dx in (0.0, 1.143):
                blades(a["rail"], panels + v * dx + n * 0.039, n, 0.047, 0.101, lo, lo + 0.799)
    for lo, hi in ((4.691, 6.752), (8.355, 10.736), (12.325, MALL)):
        slab("cast", length * 0.5, lo, 0.081, length, hi - lo, 0.409)
        pts = np.linspace(start, end, round(length / 1.142) + 1)
        arris = 0.014 * v
        ys = np.linspace(lo, hi, 4)
        for y0, y1 in pairwise(ys):
            flat_jamb(
                a["paving"],
                pts[:-1] + n * 0.377 + arris,
                pts[1:] + n * 0.377 - arris,
                y0 + 0.012,
                y1 - 0.012,
            )
        slab("post", length * 0.5, lo - 0.07, 0.194, length, 0.094, 0.426)
    posts = joints[1:-1:4]
    if door:
        posts = posts[np.abs((posts - mid) @ v) > min(6.39, 0.264 * length)]
    if len(posts):
        blades(a["cast"], posts + n * 0.194, n, 0.724, 0.657, -0.059, 4.744)
    if west:
        revolving_door(a, mid, n)
    elif door and length > 12:
        aperture(a, mid + 0.522 * n, n, min(length * 0.44, 12.1), 5.82, 3.55, 0.236, "post")


def north_frame(a, body):
    """Continuous high stone surround behind the three lower north-facing portals."""
    start, end = body[:2]
    along = unit(end - start)
    n = right(along)
    length = np.linalg.norm(end - start)
    mid = (start + end) * 0.5
    left = DECK[NW] + 1.42
    top = TOP[NW]
    # The frame sits inside the bays; it wraps the corner glazing without
    # closing the main roof well. All pieces are bounded by this elevation.
    blades(a["cast"], mid - 0.71 * n, n, length - 0.038, 1.216, left, top - 0.099)
    blades(a["paving"], mid - 0.72 * n, n, length + 0.06, 1.416, top - 0.126, top)
    for c, width in ((start + 1.162 * along, 2.307), (end - 1.423 * along, 2.818)):
        blades(a["cast"], c - 0.419 * n, n, width, 1.064, 0.225, top - 0.083)
        blades(a["travertine"], c + 0.169 * n, n, width - 0.064, 0.147, 0.247, top - 0.093)
    # Stack real tile courses across the full exposed upper part.
    seams = np.linspace(start, end, 33)
    for h0, h1 in pairwise(np.linspace(left, top - 0.076, 10)):
        flat_jamb(
            a["travertine"],
            seams[:-1] - 0.059 * n + 0.016 * along,
            seams[1:] - 0.059 * n - 0.016 * along,
            h0 + 0.026,
            h1 - 0.015,
        )


def hotel_sign(a, body):
    """White lettering, one character per stone head on the short west face."""
    start, end = body[:2]
    wall = end - start
    n = right(unit(wall))
    width = np.linalg.norm(wall) * (1 - FACES[SOUTH][0][1]) / 4
    depth = min(1.087, width * 0.143)
    centre = start + unit(wall) * 2 * width
    a["blue"].night_gain = 1.19
    a["blue"].night_color = (0.83, 0.923, 1.0)
    blades(a["cast"], centre - 0.584 * n, n, width * 4, 1.103, TOP[SOUTH] - 4.579, TOP[SOUTH] - 0.108)
    blades(a["travertine"], centre - 0.597 * n, n, width * 4 + 0.027, 1.153, TOP[SOUTH] - 0.121, TOP[SOUTH])
    channel_letters(
        a,
        "全季酒店",
        centre + n * (depth + 0.022),
        n,
        TOP[SOUTH] - 2.78,
        3.83,
        width / 3.83,
        depth=0.257,
        face="blue",
        side="post",
    )


def hotel_door(a, p, r):
    """Recessed bronze portal, lit soffit and glazed cylindrical entry on the side street."""
    n = right(unit(r - p))
    t = right(n)
    centre = (p + r) * 0.5 + t * 2.47

    def box(key, x, d, w, b, lo, hi):
        blades(a[key], centre + np.asarray(x)[..., None] * t + np.asarray(d)[..., None] * n, n, w, b, lo, hi)

    # The long, low canopy covers a narrower glazed lobby. Its warm rim
    # runs around both returns, with the louvers behind the lettering.
    width = 26.08
    half = width / 2
    box("shade", 0.0, 1.84, width + 0.74, 4.45, -0.26, 0.274)
    box("paving", 0.0, 2.12, width + 0.63, 4.01, 0.27, 0.363)
    box("sand", 0.0, 3.876, width - 0.97, 0.452, 0.36, 0.391)
    box("gold", 0.0, 4.102, width - 0.98, 0.072, 0.273, 0.36)
    box("post", 0.0, 1.82, width + 0.039, 4.11, 3.862, 5.941)
    box("rib", 0.0, 1.83, width + 0.129, 4.21, 5.941, 6.029)
    box("sand", 0.0, 1.772, width - 0.58, 3.952, 3.761, 3.862)
    box("rib", np.linspace(-half + 0.19, half - 0.19, 119), 3.944, 0.063, 0.203, 4.216, 5.624)
    box("rail", 0.0, 4.021, width - 0.18, 0.236, 3.754, 4.247)
    box("gold", 0.0, 4.065, width - 0.56, 0.088, 5.646, 5.758)
    box("gold", 0.0, 2.206, width - 0.61, 0.078, 3.728, 3.778)
    box("light", np.linspace(-11.7, 11.7, 15), 3.435, 0.173, 0.182, 3.686, 3.77)
    for s in (-1, 1):
        box("rail", s * (half - 0.233), 1.886, 0.47, 4.198, 0.34, 5.746)
        box("rib", s * (half - 0.277), 1.81, 0.092, 4.364, 0.335, 5.823)
        box("gold", s * (half - 0.281), 4.035, 0.07, 0.11, 0.39, 5.736)
        box("rib", s * 3.847, 0.255, 1.42, 0.604, 0.353, 3.842)
        box("post", s * 3.867, 0.574, 0.847, 0.06, 1.554, 2.589)
        box("gold", s * 3.867, 0.612, 0.598, 0.032, 2.25, 2.353)
        box("sand", s * 3.867, 0.612, 0.486, 0.03, 1.97, 2.074)
    box("foyer", 0.0, 0.14, width - 0.62, 0.193, 0.357, 3.852)
    # One solid blind panel on the west, a broad lobby window to the east.
    box("post", -10.838, 0.362, 3.365, 0.443, 0.356, 3.83)
    box("sand", -6.069, 0.317, 3.029, 0.409, 0.361, 3.813)
    box("post", np.linspace(4.61, 12.57, 6), 0.271, 0.079, 0.168, 0.364, 3.816)
    box("gold", 8.544, 0.406, 7.938, 0.073, 3.317, 3.373)
    # The rotary drum and two side doors sit well within the canopy edges.
    angles = np.linspace(-np.pi / 2, np.pi / 2, 35)
    ring = centre + t * np.sin(angles[:, None]) * 1.725 + n * (0.426 + 1.725 * np.cos(angles[:, None]))
    for side in (ring[:10], ring[-10:]):
        a["glass"].wall(side, 0.381, 3.298)
    for i in (0, 9, 25, 34):
        blades(a["rail"], ring[i], unit(ring[i] - centre - n * 0.426), 0.093, 0.115, 0.358, 3.398)
    for low, high in ((0.366, 0.427), (3.272, 3.498)):
        a["rail"].slab(ring, low, high)
    for s in (-1, 1):
        box("post", s * np.array([0.60, 1.625, 2.951]), 0.469, 0.089, 0.147, 0.39, 3.531)
        box("rib", s * 2.083, 0.596, 0.041, 0.064, 1.09, 2.019)
    box("post", 0.0, 0.443, 6.073, 0.32, 3.31, 3.561)
    channel_letters(
        a, "全季酒店", centre + n * 4.031, n, 4.928, 0.846, 1.53, depth=0.135, face="blue", side="rail"
    )
    for dx, word in ((-1.15, "JI"), (0.469, "HOTEL")):
        channel_letters(
            a,
            word,
            centre + n * 4.135 + t * dx,
            n,
            3.999,
            0.286,
            1.32,
            depth=0.064,
            face="blue",
            side="rail",
        )


def build(q, oid):
    a = finishes()
    q = ccw(q)
    rng = np.random.default_rng(oid)
    # Use exactly the same datum on the three wings and their common shops.
    a["paving"].slab(q, -2.49, 0.23)
    body = q - miters(q) * 1.13
    levels = np.linspace(MALL, DECK[oid], FLOORS[oid] - 2)
    # Only street-facing edges have a full storefront. Other sides bear
    # against the retail base, and have a single recessed dividing wall.
    outer = {NW: (0, 1, 4), EAST: (1, 2, 3, 4), SOUTH: (2, 3, 4)}[oid]
    # The July street photos show upright piers continuing past the top
    # of the passage on the two public elevations. The rear-facing shop
    # floors still end against the plaza roof.
    tall = {NW: 4, EAST: None, SOUTH: 4}[oid]
    for i, (p, t) in enumerate(pairwise(close(q))):
        levels_here = levels
        if i == tall:
            lo = 5.934 if oid == SOUTH else 5.334
            v, w = body[i], body[(i + 1) % len(q)]
            levels_here = np.r_[lo, (lo + MALL) * 0.5, levels]
            flat_jamb(a["foyer"], v, w, 0.207, lo)
            n = right(unit(w - v))
            blades(
                a["post"], (v + w) * 0.5 - 0.065 * n, n, np.linalg.norm(w - v), 2.3, lo - 0.43, lo + 0.006
            )
            if oid == SOUTH:
                hotel_door(a, v, w)
                hotel_sign(a, body)
            else:
                aperture(a, (v + w) * 0.5 + 0.29 * n, n, 13.25, 4.59, 3.96, 0.291, "post")
            u = np.linspace(v, w, round(np.linalg.norm(v - w) / 1.76) + 1)
            u = u[np.abs((u - (v + w) * 0.5) @ unit(w - v)) > (13.7 if oid == SOUTH else 6.8)]
            blades(a["rail"], u + 0.034 * n, n, 0.084, 0.169, 0.19, lo)
            for a0, b0 in ((p, v), (w, t)):
                flat_jamb(a["cast"], a0, b0, 0.217, MALL)
        elif i in outer:
            plinth(a, p, t, i == {NW: 4, EAST: 3, SOUTH: 4}[oid])
        else:
            flat_jamb(a["cast"], p, t, 0.22, MALL)
        if i != tall:
            j = (i + 1) % len(q)
            a["cast"].slab(np.stack([p, t, body[j], body[i]]), MALL - 0.365, MALL + 0.063)
        for s, r, h, corner in runs(body, oid, i):
            office_bay(a, s, r, h, corner, levels_here, rng)
    crown(a, body, oid)
    if oid == NW:
        north_frame(a, body)
    return a


def shops(q):
    site = Polygon(q)
    parts = [sh.snap(Polygon(p), site, 0.002) for p in in_parent(q, BASE, *WINGS)]
    room = site - sh.union_all(parts)
    if room.geom_type != "Polygon" or not room.is_valid or abs(room.area - 4065) > 1:
        raise ValueError("Review interfaces with all three agriculture towers")
    return room


def pavilion_frame(room):
    """Frontage of the upper floor, measured relative to the long shopping elevation."""
    (wall,) = [
        (p, r)
        for p, r in pairwise(close(ccw(np.asarray(room.exterior.coords[:-1]))))
        if np.linalg.norm(r - p) > 60
    ]
    p, r = wall
    n = right(unit(r - p))
    centre = (p + r) * 0.5 + 0.51 * right(n) - n * 5.86
    plan = Polygon(
        [
            centre + x * right(n) - y * n
            for x, y in ((-21.474, 0.0), (21.474, 0.0), (21.474, 15.43), (-21.474, 15.43))
        ]
    )
    if not room.buffer(-1).contains(plan):
        raise ValueError("Roof pavilion must clear all three shafts and the street parapet")
    return plan, centre, n


def pavilion(a, room):
    """The name is mounted on six separate faces above the three storeys of shops."""
    plan, mid, n = pavilion_frame(room)
    t = right(n)
    bottom = MALL - 0.448
    sill, head = bottom + 0.306, PAVILION - 1.36
    a["cast"].slab(plan, bottom - 0.068, sill)
    a["shade"].slab(plan, head - 0.312, head)
    # Return walls, a recessed casement in each pier, and a full-height
    # light between neighbouring piers. The sign faces the road.
    for i, (l, r) in enumerate(pairwise(plan.exterior.coords)):
        if i:
            p, q = np.array(l), np.array(r)
            w = unit(q - p)
            k = right(w)
            count = round(np.linalg.norm(q - p) / 1.56)
            pts = np.linspace(p, q, count + 1)
            flat_jamb(a["smoke"], p, q, sill, head)
            blades(a["post"], pts + 0.024 * k, k, 0.072, 0.132, sill, head)
            blades(a["cast"], pts[::3] + 0.14 * k, k, 0.83, 0.34, sill, head)
    positions = np.linspace(-19.18, 19.18, 6)
    for j, x in enumerate(positions):
        c = mid + x * t

        def box(key, dx, d, w, b, lo, hi, base=c):
            blades(a[key], base + np.asarray(dx)[..., None] * t + d * n, n, w, b, lo, hi)

        box("glass", 0.0, -0.074, 4.62, 0.151, sill, sill + 2.052)
        box("rail", np.array([-1.10, 0.0, 1.10]), 0.083, 0.081, 0.183, sill, sill + 2.14)
        box("post", 0.0, 0.058, 2.31, 0.155, sill + 1.581, sill + 1.681)
        box("cast", np.array([-1.71, 1.71]), 0.17, 1.166, 0.71, sill, sill + 2.081)
        box("travertine", 0.0, 0.173, 4.592, 0.718, sill + 2.073, PAVILION - 0.345)
        # Courses of faced stone continue behind the letters.
        for z in np.linspace(sill + 2.138, PAVILION - 0.428, 5):
            box("rib", 0.0, 0.535, 4.571, 0.038, z, z + 0.026)
        box("rib", np.array([-1.78, 1.78]), 0.69, 0.23, 0.316, sill, sill + 0.252)
        box("light", np.array([-1.78, 1.78]), 0.694, 0.208, 0.201, sill + 0.252, sill + 0.391)
        if j:
            centre = -3.836
            box("dusk", centre, -0.186, 3.172, 0.161, sill, PAVILION - 0.527)
            box("rail", centre + np.array([-1.528, 0.0, 1.528]), -0.077, 0.096, 0.18, sill, PAVILION - 0.482)
            for y in (sill + 1.731, sill + 2.49, head - 0.465):
                box("post", centre, -0.082, 3.12, 0.172, y, y + 0.102)
    channel_letters(
        a,
        "萧山农业大厦",
        mid + 0.541 * n,
        n,
        18.623,
        2.186,
        7.672 / 2.186,
        depth=0.298,
        face="gold",
        side="post",
    )
    # True openings above the recessed roof, with short perimeter beams
    # supporting two sets of skew ribs, instead of a tiled roof texture.
    grid = plan.buffer(0.436, join_style="mitre")
    strip(
        a["travertine"],
        ccw(np.array(grid.exterior.coords[:-1])),
        [head - 0.131, PAVILION, PAVILION, head - 0.145],
        [0.084, 0.084, -0.344, -0.344],
    )
    axis = unit(t * 0.62 + n)
    pivot = np.array(grid.centroid.coords[0])
    for v, pitch, top in ((axis, 2.59, PAVILION - 0.021), (right(axis), 4.145, PAVILION - 0.447)):
        k = right(v)
        for i in range(-11, 12):
            c = pivot + k * i * pitch
            segment = grid.intersection(sh.LineString((c - 42 * v, c + 42 * v)))
            if segment.length < 0.82:
                continue
            blades(
                a["paving"],
                np.mean(sh.get_coordinates(segment), axis=0),
                k,
                segment.length,
                0.379,
                top - 0.442,
                top,
            )


def podium(q):
    a = finishes()
    room = shops(q)
    # Only the exterior walls carry windows. No shopfronts inside the towers.
    a["paving"].slab(room, -2.507, 0.237)
    a["shade"].slab(room.buffer(-0.048, join_style="mitre"), MALL - 0.579, MALL - 0.432, False)
    pavilion(a, room)
    site = Polygon(q)
    walls = ccw(np.asarray(room.exterior.coords[:-1]))
    for p, r in pairwise(close(walls)):
        n = right(unit(r - p))
        mid = (p + r) * 0.5
        if site.exterior.distance(sh.Point(mid)) > 0.004:
            flat_jamb(a["cast"], p - n * 0.072, r - n * 0.072, 0.22, MALL - 0.45)
            continue
        length = np.linalg.norm(r - p)
        west = length > 60
        plinth(a, p, r, west, west)
        blades(a["post"], mid - 0.109 * n, n, length, 0.47, MALL - 0.226, MALL + 0.006)
        if west:
            # The vertical display recesses break the long band on the north half.
            for d in (-0.466, -0.407, -0.331, -0.271, -0.157, -0.101):
                c = mid + d * (p - r)
                blades(a["post"], c + 0.416 * n, n, 2.532, 0.356, 6.519, 12.554)
                blades(a["smoke" if d < -0.38 else "foyer"], c + 0.6 * n, n, 2.29, 0.064, 6.613, 12.425)
            for x in (-0.31, 0.31):
                point = mid + x * (r - p)
                blades(a["post"], point + 1.76 * n, n, 13.4, 3.71, 4.176, 4.41)
                blades(a["glass"], point + 1.71 * n, n, 13.56, 3.8, 4.408, 4.527)
                braces = point + np.linspace(-6, 6, 8)[:, None] * unit(r - p)
                blades(a["rib"], braces + 1.782 * n, n, 0.136, 3.91, 4.246, 4.614)
    return a


def proxy(m, q, oid):
    """Trace the same setbacks above the roof when the high tile streams out."""
    m.orient(np.zeros(2), (1.0, 0.0))
    if oid == BASE:
        room = shops(q)
        m.tint((0.364, 0.227, 0.162)).slab(room.buffer(-0.034, join_style="mitre"), -2.57, MALL, False)
        plan, centre, n = pavilion_frame(room)
        m.tint((0.409, 0.238, 0.181)).slab(plan, MALL, PAVILION, False)
        for i in range(-2, 3):
            c = centre + right(n) * i * 7.672 + 0.072 * n
            flat_jamb(
                m.tint((0.113, 0.139, 0.157)),
                c - 1.54 * right(n),
                c + 1.54 * right(n),
                MALL,
                PAVILION - 0.649,
            )
        return
    q = ccw(q)
    m.tint((0.319, 0.189, 0.147)).slab(q, -2.52, MALL, False)
    body = q - miters(q) * 1.13
    m.tint((0.136, 0.157, 0.181)).slab(body, MALL, DECK[oid], False)
    if oid == NW:
        flat_jamb(m.tint((0.354, 0.20, 0.136)), body[0], body[1], DECK[oid] + 1.42, TOP[oid])
    if oid == SOUTH:
        flat_jamb(
            m.tint((0.354, 0.20, 0.136)),
            body[0],
            body[0] + (body[1] - body[0]) * 0.761,
            TOP[oid] - 4.579,
            TOP[oid],
        )
    for p, r, h, corner in runs(body, oid):
        n = right(unit(r - p))
        if corner:
            m.tint((0.348, 0.208, 0.157))
            flat_jamb(m, p, r, DECK[oid], h)
        else:
            front = np.array([0.881 * p + 0.119 * r, 0.119 * p + 0.881 * r]) + n * 0.9
            m.tint((0.354, 0.200, 0.136))
            flat_jamb(m, *front, DECK[oid], h)
            for side, v in enumerate((p, r)):
                flat_jamb(m, front[side], v, MALL, h)
            for u, w in ((0.0, 0.279), (0.721, 1.0)):
                flat_jamb(
                    m,
                    front[0] + u * (front[1] - front[0]),
                    front[0] + w * (front[1] - front[0]),
                    MALL,
                    DECK[oid],
                )
