"""Jiangnan Mingcheng, east of Shixin North Road at Lihua Road.

The dark base, glazed hinge, twin stone pylons and upper office loggia
belong to one building. Orient the portal towards the junction, not due
west. The separate eastern and northern apartment slabs have their own
setbacks and air-conditioning shelves.
"""

from itertools import pairwise

import numpy as np
import shapely as sh
from shapely.geometry import Polygon

from .profiles import (
    blades,
    ccw,
    close,
    finish,
    flat_jamb,
    lift,
    miters,
    model,
    right,
    strip,
    unit,
)

GOLD = 628255363
GOLD_ID = "hz-tall-xiaoshan-150-628255363"
TOP = 110.62
PLINTH = 13.56
BELT = 91.53
CORNICE = 103.17
SECTION = np.r_[np.linspace(PLINTH, BELT, 24), np.linspace(BELT, CORNICE, 4)[1:]]


def palette():
    a = model()
    for k, v in {
        "travertine": (0.988, 0.922, 0.764),
        "paving": (0.477, 0.356, 0.302),
        "rib": (0.435, 0.348, 0.294),
        "cast": (0.732, 0.637, 0.503),
        "glass": (0.86, 0.925, 0.968),
        "smoke": (0.442, 0.487, 0.533),
        "dusk": (0.401, 0.394, 0.407),
        "office": (0.815, 0.871, 0.931),
        "foyer": (0.7, 0.683, 0.648),
        "rail": (0.074, 0.077, 0.094),
        "post": (0.237, 0.221, 0.214),
        "shade": (0.193, 0.175, 0.16),
    }.items():
        finish(a, k, v)
    a["office"].night_gain = 2.91
    a["office"].night_color = (1.0, 0.855, 0.714)
    a["foyer"].night_gain = 2.72
    a["foyer"].night_color = (1.0, 0.81, 0.556)
    a["travertine"].normal_scale = 0.138
    return a


def corner(q):
    """Keep the wing offsets. Set the main doors back inside the source corner."""
    q = ccw(q)
    if len(q) != 9 or q[1, 0] <= q[0, 0] or q[8, 1] <= q[0, 1]:
        raise ValueError("Check the Lihua intersection")
    p = q[0] + unit(q[-1] - q[0]) * 8.175
    wall = ccw(np.vstack([p, q[1:]]))
    if Polygon(wall).difference(Polygon(q)).area > 1.0e-4:
        raise ValueError("Entrance must recede from the parcel corner")
    return wall


def array_windows(a, p, r, n_levels, levels, rng, *, upper=False, narrow=False):
    """Paired punched lights with independent metal spandrels and opening sashes."""
    t = unit(r - p)
    n = right(t)
    run = np.linalg.norm(r - p)
    mid = (p + r) * 0.5
    step = run / n_levels
    cuts = np.linspace(p, r, n_levels + 1)
    u = (cuts[1:] + cuts[:-1]) * 0.5
    lo = levels[:-1]
    hi = levels[1:]
    ledge = lo + (0.38 if upper else 0.72)
    lintel = hi - (0.18 if upper else 0.412)
    if narrow:
        ledge += 0.163
        lintel -= 0.148
    # A split window sits behind the lighter stone fins. The broad
    # spandrel has a bronze-black face and small transom shadow.
    dark = "cast" if narrow else "shade"
    for y, h in ((lo, ledge), (lintel, hi)):
        flat_jamb(a[dark], p + 0.046 * n, r + 0.046 * n, y, h)
    o, h = np.indices((len(lo), n_levels))
    samples = rng.random(o.shape)
    keys = np.select(
        [samples < 0.164, samples < 0.493, samples < 0.916], ["office", "smoke", "glass"], default="dusk"
    )
    for name in np.unique(keys):
        i, j = o[keys == name], h[keys == name]
        flat_jamb(a[name], cuts[j], cuts[j + 1], ledge[i], lintel[i])
    d = 0.432 if upper else 0.561 if narrow else 0.29
    w = step * (0.11 if upper else 0.44 if narrow else 0.258)
    blades(a["post"], cuts + n * 0.024, n, 0.139, 0.194, levels[0], levels[-1])
    blades(a["cast"], cuts + n * (d * 0.5 - 0.058), n, w, d + 0.154, levels[0], levels[-1])
    blades(a["travertine"], cuts + n * d, n, w - 0.019, 0.061, levels[0] + 0.026, levels[-1] - 0.049)
    if narrow:
        blades(a["rail"], u + n * 0.024, n, 0.072, 0.114, levels[0], levels[-1])
    else:
        blades(a["post"], u + n * 0.085, n, 0.152, 0.214, levels[0], levels[-1])
        for sign in (-1, 1):
            blades(
                a["rail"], u + t * step * 0.202 * sign + 0.024 * n, n, 0.051, 0.086, levels[0], levels[-1]
            )
    for y, wid in ((lintel, 0.064), (ledge, 0.096), (lintel - 0.407, 0.049)):
        blades(a["post"], mid + 0.048 * n, n, run, 0.142, (y - 0.014)[:, None], (y + wid)[:, None], False)
    # A few pivoting panels stay open independently of night light levels.
    tilt = (rng.random(o.shape) < 0.078) & (keys != "office") & (o > 0)
    if not upper and not narrow and np.any(tilt):
        i, j = o[tilt], h[tilt]
        left = u[j] + t * 0.094 + n * 0.156
        right_s = u[j] + t * (0.202 * step - 0.026) + n * 0.156
        offset = n * rng.uniform(0.163, 0.406, (len(i), 1))
        base, top = ledge[i] + 0.089, lintel[i] - 0.412
        flat_jamb(a["rail"], left, right_s, base, top)
        a["glass"].panels(
            lift(left + offset, base),
            lift(right_s + offset, base),
            lift(right_s, top),
            lift(left, top),
            reverse=True,
        )
        a["post"].beams(lift(left + offset, base), lift(right_s + offset, base), 0.046, 5)
        for pt in (left, right_s):
            a["post"].beams(lift(pt + offset, base), lift(pt, top), 0.041, 4)
    # Return the paired lights and stone at the two heavier horizontal caps.
    for y in (levels[0], levels[-1] - 0.322):
        blades(a["travertine"], mid + n * 0.165, n, run + w, 0.919, y, y + 0.322)
        blades(a["rib"], mid + n * 0.554, n, run + w + 0.08, 0.254, y - 0.089, y + 0.032)


def doors(a, c, n):
    t = right(n)

    def box(k, x, d, w, b, y, h):
        blades(a[k], c + t * np.asarray(x)[..., None] + n * d, n, w, b, y, h)

    # The three external steps stop at the paired leaves. The glass
    # canopy has actual hangers, a thin outer kerb and recessed lights.
    for i in range(3):
        box(
            "paving",
            0.0,
            2.17 - i * 0.188,
            10.48 - i * 0.346,
            4.71 - i * 0.382,
            -0.109 + i * 0.152,
            0.157 + i * 0.152,
        )
    box("rail", 0.0, 0.159, 9.571, 0.383, 0.381, 4.993)
    box("foyer", 0.0, 0.424, 9.18, 0.193, 0.401, 4.756)
    box("post", np.linspace(-4.562, 4.562, 9), 0.564, 0.083, 0.141, 0.414, 4.787)
    box("rib", np.array([-4.618, 4.618]), 0.724, 0.397, 0.804, 0.442, 4.853)
    box("post", 0.0, 0.617, 9.434, 0.284, 3.493, 3.656)
    for x in (-1.126, 1.126):
        box("rib", np.array([x - 0.137, x + 0.137]), 0.712, 0.054, 0.078, 1.217, 2.399)
    box("smoke", 0.0, 2.574, 11.865, 5.441, 4.711, 4.839)
    box("rib", 0.0, 5.231, 12.016, 0.294, 4.427, 4.926)
    box("gold", 0.0, 5.385, 11.591, 0.038, 4.772, 4.826)
    cols = np.linspace(-5.818, 5.818, 9)
    box("post", cols, 2.603, 0.148, 5.371, 4.493, 4.868)
    box("light", np.linspace(-5.098, 5.098, 8), 3.709, 0.276, 0.31, 4.672, 4.718)
    seats = c + t * cols[::2, None]
    a["rib"].beams(lift(seats + n * 4.943, 4.818), lift(seats + n * 0.515, 7.02), 0.041, 6)


def shop_front(a, p, r, main, corner_door):
    t = unit(r - p)
    n = right(t)
    length = np.linalg.norm(r - p)
    mid = (p + r) * 0.5
    count = max(1, round(length / 7.6))
    grid = np.linspace(p, r, count + 1)
    c = (grid[1:] + grid[:-1]) * 0.5
    bay = length / count
    flat_jamb(a["foyer"] if main else a["smoke"], p, r, 0.19, 5.047)
    flat_jamb(a["shade"], p, r, 5.047, PLINTH)
    if corner_door:
        doors(a, mid, n)
    else:
        blades(a["rail"], np.linspace(p, r, 4 * count + 1) + 0.03 * n, n, 0.098, 0.145, 0.225, 5.117)
        blades(a["post"], mid + 0.073 * n, n, length, 0.177, 3.557, 3.698)
        blades(a["rib"], c + 0.482 * n, n, bay * 0.653, 1.474, 4.39, 4.547)
    for key, y, b, d, h in (
        ("post", 4.83, 0.574, 0.227, 0.627),
        ("rib", 5.478, 0.483, 0.279, 0.524),
        ("post", 11.742, 0.572, 0.237, 0.831),
        ("paving", 12.43, 0.917, 0.324, 0.784),
        ("rib", 13.18, 1.282, 0.389, 0.349),
    ):
        blades(a[key], mid + n * d, n, length + 0.12, b, y, y + h)
    cols = grid[:-1]
    blades(a["paving"], cols + n * 0.135, n, min(bay * 0.143, 1.05), 1.24, 0.18, PLINTH + 0.183)
    blades(a["rib"], cols + n * 0.166, n, min(bay * 0.188, 1.27), 1.347, PLINTH + 0.147, PLINTH + 0.436)
    for points in (c - 0.346 * bay * t, c + 0.346 * bay * t):
        blades(a["glass"], points + 0.043 * n, n, 0.794, 0.203, 5.828, 11.748)
        blades(a["post"], points + 0.122 * n, n, 0.849, 0.103, 8.636, 8.766)
    for y in (6.16, 9.271):
        blades(a["dusk"], c + 0.161 * n, n, bay * 0.507, 0.158, y, y + 2.226)
        blades(a["rail"], c + 0.252 * n, n, bay * 0.509, 0.092, y + 0.163, y + 0.232)
        blades(a["rail"], c + 0.252 * n, n, 0.07, 0.117, y + 0.151, y + 2.222)
    # No advertising bitmaps. Keep the projecting display frames and the
    # matching shadowed strips without the historic sales campaign.
    if main:
        blades(a["rib"], c + 0.567 * n, n, bay * 0.591, 0.208, 6.217, 11.219)
        blades(a["smoke"], c + 0.673 * n, n, bay * 0.546, 0.121, 6.379, 11.041)
        for sign in (-1.0, 1.0):
            blades(a["post"], c + 0.759 * n + sign * 0.106 * bay * t, n, 0.121, 0.097, 6.372, 11.067)
        blades(a["rib"], c + 0.765 * n, n, bay * 0.547, 0.181, 8.714, 8.936)
        blades(a["light"], c + 0.758 * n, n, bay * 0.519, 0.091, 10.892, 10.994)


def portal(a, p, r):
    """Faceted glass recess and round stone returns on the two full-height piers."""
    t = unit(r - p)
    n = right(t)
    mid = (p + r) * 0.5
    length = np.linalg.norm(r - p)
    gap = length * 0.242

    # Bow the glazing behind the tangent of the two facing piers.
    def arc(w, offset):
        x = np.linspace(-1.0, 1.0, 9)
        return mid + t * w * x[:, None] + n * (offset + 0.476 * x[:, None] ** 2)

    path = arc(gap, -0.674)
    for i, (lo, hi) in enumerate(pairwise(SECTION)):
        a["dusk"].wall(path, lo, lo + 0.784)
        a["glass" if i % 4 else "smoke"].wall(path, lo + 0.784, hi)
        for y in (lo + 0.768, hi - 0.859, hi - 0.062):
            a["post"].wall(path + 0.067 * n, y, y + 0.071)
        if i >= len(SECTION) - 10:
            # Short, stacked red highlights in the July dusk photo.
            # Their source is unclear. Do not infer text or a large LED sign.
            blades(a["red"], mid - 0.492 * n, n, 2.369, 0.143, lo + 1.832, lo + 2.082)
            blades(a["foyer"], mid - 0.523 * n, n, 2.081, 0.107, lo + 0.854, lo + 1.791)
    blades(a["rail"], path + 0.047 * n, n, 0.069, 0.136, PLINTH, CORNICE)
    top = CORNICE + 2.37
    for s in (-1, 1):
        u = t * s
        c = mid + u * (gap + 0.843)
        turns = np.linspace(0.0, np.pi * 0.5, 9)
        bend = c + n * 0.071 + 0.897 * (np.sin(turns[:, None]) * n - np.cos(turns[:, None]) * u)
        line = np.vstack(
            [
                c - u * 0.897 - 0.416 * n,
                bend,
                mid + u * (length * 0.5) + 0.968 * n,
                mid + u * (length * 0.5) - n * 0.223,
            ]
        )
        if s > 0:
            line = line[::-1]
        a["cast"].wall(line - 0.036 * n, PLINTH, top)
        ys = np.linspace(PLINTH, top, 75)
        a["travertine"].surface(
            np.stack([lift(line, ys[:-1, None]), lift(line, ys[1:, None] - 0.031)], 1), reverse=True
        )
        anchor = mid + u * (length * 0.5 + gap) * 0.5
        for h, b, w in ((PLINTH, 0.22, 0.71), (top - 0.168, 0.211, 0.97), (top, 0.189, 0.91)):
            blades(a["cast"], anchor + n * 0.268, n, length * 0.5 - gap + 0.135, w + 1.05, h, h + b)
        blades(
            a["travertine"], anchor + 0.323 * n, n, length * 0.5 - gap + 0.3, 2.16, top + 0.188, top + 0.387
        )
        # Return the deep glazing to the stone instead of leaving a sky slit.
        flat_jamb(a["shade"], mid + u * gap - 0.684 * n, mid + u * gap + 0.158 * n, PLINTH, top)
    # Shallow ribbed metal canopy over the corner glazing.
    brow = arc(gap + 0.081, 0.239)
    for lo, hi, key, d in (
        (CORNICE - 0.428, CORNICE + 0.182, "rib", 0.068),
        (CORNICE + 0.18, top, "travertine", 0.013),
        (top, top + 0.298, "cast", 0.023),
    ):
        a[key].wall(brow + d * n, lo, hi)
    for y in np.linspace(CORNICE + 0.236, top - 0.117, 6):
        a["rib"].wall(brow + 0.092 * n, y, y + 0.069)
    a["gold"].wall(brow + 0.121 * n, CORNICE - 0.055, CORNICE + 0.032)
    a["rib"].surface([lift(brow + 0.096 * n, CORNICE - 0.417), lift(path, CORNICE - 0.07)], reverse=True)
    a["rib"].surface([lift(path, top + 0.284), lift(brow + 0.098 * n, top + 0.284)], reverse=True)


def service(plan):
    # Keep the machine-room steps below a small eastern end box, visible
    # above the main roof in the northern elevation. No historic billboard.
    p = Polygon(plan)
    core = p.buffer(-5.329, join_style="mitre")
    if core.is_empty or core.geom_type != "Polygon":
        raise ValueError("Check Mingcheng service terrace")
    annex = core.intersection(sh.box(-8.901, -8.746, -3.872, -1.381))
    if annex.area < 16:
        raise ValueError("Check the corner stair")
    return core, annex


def gold(q):
    a = palette()
    rng = np.random.default_rng(GOLD)
    base = corner(q)
    body = base - 0.64 * miters(base)
    a["paving"].slab(base, -2.494, 0.215)
    a["shade"].slab(base, PLINTH - 0.619, PLINTH + 0.034)
    for i, (p, r) in enumerate(pairwise(close(base))):
        shop_front(a, p, r, i in (0, 1, 2, 8), i == 0)
    # Two public elevations with seven paired windows and four broad
    # upper openings. Side and inner wings follow the parcel's offsets.
    for i, (p, r) in enumerate(pairwise(close(body))):
        if i == 0:
            portal(a, p, r)
            continue
        count = (0, 2, 6, 3, 3, 2, 3, 6, 7)[i]
        array_windows(a, p, r, count, SECTION[:-3], rng, narrow=i in (1, 4, 5, 6))
        array_windows(a, p, r, (0, 2, 4, 2, 3, 2, 3, 4, 4)[i], SECTION[-4:], rng, upper=True)
    strip(a["travertine"], body, [CORNICE - 0.377, CORNICE + 0.161, CORNICE + 0.193], [0.284, 0.721, -0.12])
    a["smoke"].slab(body, CORNICE - 0.297, CORNICE + 0.051, False)
    strip(
        a["cast"],
        body,
        [CORNICE + 0.043, CORNICE + 1.143, CORNICE + 1.143, CORNICE + 0.042],
        [0.027, 0.027, -0.351, -0.351],
    )
    core, annex = service(body)
    a["cast"].slab(core, CORNICE + 0.029, TOP - 2.59, False)
    a["travertine"].slab(core.buffer(0.238, join_style="mitre"), TOP - 2.59, TOP - 2.259)
    a["travertine"].slab(annex, TOP - 2.281, TOP - 0.207, False)
    a["rib"].slab(annex.buffer(0.123, join_style="mitre"), TOP - 0.208, TOP)
    for p, r in pairwise(np.array(core.exterior.coords)):
        if np.linalg.norm(r - p) < 5.64:
            continue
        n = right(unit(r - p))
        if core.contains(sh.Point((p + r) * 0.5 + 0.117 * n)):
            n = -n
        width = np.linalg.norm(r - p) - 1.85
        c = (p + r) * 0.5
        blades(a["rail"], c + n * 0.146, n, width, 0.384, CORNICE + 0.601, TOP - 3.278)
        for y in np.arange(CORNICE + 0.661, TOP - 3.306, 0.186):
            blades(a["rib"], c + n * 0.378, n, width - 0.056, 0.209, y, y + 0.062)
    # Metal access rail between the two taller roof edges.
    for p, r in pairwise(close(body)):
        t = unit(r - p)
        n = right(t)
        posts = np.linspace(p, r, round(np.linalg.norm(r - p) / 1.4) + 1)[:-1] - 0.195 * n
        blades(a["rail"], posts, n, 0.052, 0.062, CORNICE + 1.097, CORNICE + 1.687)
        blades(
            a["post"],
            (p + r) * 0.5 - 0.198 * n,
            n,
            np.linalg.norm(r - p),
            0.102,
            CORNICE + 1.646,
            CORNICE + 1.732,
        )
    return a


def gold_proxy(m, q):
    m.orient(np.zeros(2), (1.0, 0.0))
    base = corner(q)
    body = base - 0.64 * miters(base)
    m.tint((0.163, 0.116, 0.097)).slab(base, -2.469, PLINTH, False)
    m.tint((0.172, 0.188, 0.213)).slab(body, PLINTH, CORNICE + 1.143, False)
    for i, (p, r) in enumerate(pairwise(close(body))):
        n = right(unit(r - p))
        w = np.linalg.norm(r - p)
        m.tint((0.632, 0.574, 0.46))
        if i == 0:
            for j in (0.129, 0.871):
                blades(m, p + (r - p) * j + 0.42 * n, n, 0.257 * w, 1.072, PLINTH, CORNICE + 2.757)
        else:
            pts = np.linspace(p, r, (0, 2, 6, 3, 3, 2, 3, 6, 7)[i] + 1)
            for v in pts[:-1]:
                flat_jamb(m, v + n * 0.321, v + unit(r - p) * 0.76 + n * 0.321, PLINTH, CORNICE)
            flat_jamb(m, p + n * 0.381, r + n * 0.381, BELT - 0.416, BELT + 0.314)
    core, annex = service(body)
    # Include both overhanging caps. Dropping the edge of the lower cap
    # could expose four metres of the tower below it at the LOD boundary.
    m.tint((0.388, 0.358, 0.314)).slab(
        core.buffer(0.238, join_style="mitre"), CORNICE + 1.143, TOP - 2.259, False
    )
    m.tint((0.527, 0.491, 0.393)).slab(annex.buffer(0.123, join_style="mitre"), TOP - 2.259, TOP, False)


WEST, EAST = 628255364, 628255375
SLABS = {
    WEST: ("hz-tall-xiaoshan-247-628255364", 17, 63.74),
    EAST: ("hz-tall-xiaoshan-255-628255375", 15, 54.32),
}
SHOPS = 9.62


def setbacks(q, key):
    q = ccw(q)
    # The northwest end is stepped back at the two-storey shop roof.
    # The offsets preserve the non-parallel north edge and the dogleg.
    offset = 0.711 if key == WEST else 0.539
    upper = q - miters(q) * offset
    upper[:2] += unit(upper[2] - upper[1]) * (1.861 if key == WEST else 1.169)
    if not Polygon(q).contains(Polygon(upper)):
        raise ValueError("Check the Lihua shop setback")
    return q, upper


def slab_roofs(q, key):
    """Roof stair towers interspersed with recessed, open service terraces."""
    poly = Polygon(q)
    d = SLABS[key][2]
    u = unit(q[-1] - q[0])
    n = right(u)
    for i, f in enumerate((0.089, 0.408, 0.803) if key == WEST else (0.119, 0.514, 0.867)):
        pos = q[0] + (q[-1] - q[0]) * f + n * (8.26 if i == 0 else 6.409)
        width = 9.812 if key == WEST and not i else 8.112
        depth = 8.06 if i == 0 else 6.193
        box = Polygon(
            [
                pos + a * u * width + b * n * depth
                for a, b in ((-0.5, 0.5), (0.5, 0.5), (0.5, -0.5), (-0.5, -0.5))
            ]
        )
        patch = poly.buffer(-0.61, join_style="mitre").intersection(box)
        if patch.area < 24 or patch.geom_type != "Polygon":
            raise ValueError("Check stair siting")
        yield patch, d - (0.0, 1.405, 0.819)[i], u, n


def slab_palette():
    a = palette()
    for key, v in {
        "travertine": (0.731, 0.748, 0.748),
        "paving": (0.527, 0.521, 0.487),
        "cast": (0.647, 0.633, 0.627),
        "smoke": (0.434, 0.548, 0.583),
        "dusk": (0.246, 0.294, 0.344),
        "rib": (0.381, 0.414, 0.469),
        "glass": (0.724, 0.772, 0.791),
        "shade": (0.128, 0.147, 0.176),
        "post": (0.125, 0.151, 0.196),
    }.items():
        finish(a, key, v)
    return a


def compressors(a, p, n, levels):
    """Small boxed AC units, slatted grilles and paired steel shelf braces."""
    t = right(n)
    h = levels[:-1] + 0.352
    # Missing and double units break up the rows visible on the east rendering.
    h = h[np.arange(len(h)) % 6 != 3]
    h = np.sort(np.r_[h, h[1::4] + 0.914])

    def box(k, x, d, w, b, lo, hi):
        blades(a[k], p + t * x + n * d, n, w, b, (h + lo)[:, None], (h + hi)[:, None])

    box("rib", 0.0, 0.291, 1.018, 0.573, -0.089, 0.059)
    box("skin", 0.0, 0.288, 0.937, 0.472, 0.059, 0.788)
    box("shade", -0.053, 0.522, 0.675, 0.053, 0.158, 0.688)
    for z in np.linspace(0.183, 0.659, 7):
        box("skin", -0.053, 0.557, 0.676, 0.038, z, z + 0.043)
    for x in (-0.356, 0.356):
        box("post", x, 0.139, 0.066, 0.252, -0.218, 0.012)


def balcony(a, c, t, n, bay, levels):
    """A stack of shallow loggias with open returns, not printed balcony rails."""
    for v in (-1, 1):
        blades(a["cast"], c + v * (bay * 0.412) * t + 0.363 * n, n, 0.104, 0.836, levels[0], levels[-1])
    blades(
        a["paving"],
        c + 0.387 * n,
        n,
        bay * 0.89,
        1.042,
        levels[:-1, None] - 0.103,
        levels[:-1, None] + 0.067,
    )
    blades(
        a["rib"], c + 0.834 * n, n, bay * 0.843, 0.063, levels[:-1, None] + 0.976, levels[:-1, None] + 1.059
    )
    for dx in np.linspace(-0.384, 0.384, 7):
        blades(
            a["post"],
            c + t * bay * dx + n * 0.827,
            n,
            0.042,
            0.054,
            levels[:-1, None] + 0.033,
            levels[:-1, None] + 1.026,
            False,
        )


def slab_bays(a, p, r, levels, rng, count, side, west=False):
    t = unit(r - p)
    n = right(t)
    length = np.linalg.norm(r - p)
    step = length / count
    mid = (p + r) * 0.5
    top = levels[-1]
    s = levels[:-1]
    h = levels[1:]
    # Transverse ends have smaller punched windows with an unglazed
    # service strip. Along the slab the projecting bays alternate with
    # open balconies and vertical service/escape recesses.
    stations = np.linspace(p, r, count + 1)
    centres = (stations[:-1] + stations[1:]) * 0.5
    transverse = side == "end"
    if transverse:
        flat_jamb(a["cast"], p, r, SHOPS, top)
        for j in range(count):
            if (west and j in (0, 1, 5, 6)) or (not west and j in (0, count - 1)):
                continue
            c = centres[j] + n * 0.073
            bay = step * (0.827 if west else 0.661)
            blades(a["post"], c + 0.027 * n, n, bay + 0.177, 0.18, s[:, None] + 0.664, h[:, None] - 0.483)
            for k in (-1, 1):
                blades(
                    a["smoke"],
                    c + n * 0.119 + t * k * bay * 0.239,
                    n,
                    bay * 0.461,
                    0.056,
                    s[:, None] + 0.748,
                    h[:, None] - 0.579,
                    False,
                )
            blades(a["paving"], c + 0.084 * n, n, bay + 0.246, 0.375, s[:, None] + 0.598, s[:, None] + 0.711)
            if j in (2, 4) and west:
                blades(a["cast"], c + n * 0.286, n, 0.267, 0.646, SHOPS, top)
        if west:
            compressors(a, centres[1], n, levels)
            compressors(a, centres[-2], n, levels)
        return

    line = n * 0.086
    flat_jamb(a["paving"], p + line, r + line, s, s + 0.642)
    flat_jamb(a["rib"], p + line, r + line, h - 0.446, h)
    keys = rng.choice(["glass", "smoke", "dusk", "office"], (len(s), count), p=[0.33, 0.34, 0.18, 0.15])
    for k in np.unique(keys):
        i, j = np.where(keys == k)
        flat_jamb(a[k], stations[j], stations[j + 1], s[i] + 0.642, h[i] - 0.446)
    blades(a["post"], centres + 0.047 * n, n, 0.089, 0.149, SHOPS, top)
    for v in (-1.0, 1.0):
        blades(a["post"], centres + 0.039 * n + t * step * 0.236 * v, n, 0.059, 0.116, SHOPS, top)
    # Shadow through a small number of opened side panes. The hinge,
    # glazing and leading edge follow the same outward plane.
    i, j = np.where((rng.random(keys.shape) < 0.117) & (keys != "office"))
    keep = (j % 6 != 3) & (j % 6 != 4) & (j % 6 != 1)
    if keep.any():
        i, j = i[keep], j[keep]
        start = centres[j] + t * 0.094 + n * 0.135
        stop = centres[j] + t * step * 0.209 + n * 0.135
        a0, b0 = s[i] + 0.757, h[i] - 1.01
        turn = n * rng.uniform(0.138, 0.393, (len(i), 1))
        flat_jamb(a["rail"], start, stop, a0, b0)
        a["glass"].panels(
            lift(start, a0), lift(stop + turn, a0), lift(stop + turn, b0), lift(start, b0), reverse=True
        )
        a["post"].beams(lift(stop + turn, a0), lift(stop + turn, b0), 0.046, 4)
    blades(a["rail"], mid + 0.071 * n, n, length, 0.099, (h - 0.926)[:, None], (h - 0.852)[:, None], False)
    for j in range(count + 1):
        c = stations[j]
        offset = j % 6
        stair = offset in (1, 5)
        gray = side == "court" and stair
        width = step * (0.326 if stair else 0.136)
        depth = 0.486 if stair else 0.297
        blades(a["cast" if gray else "travertine"], c + 0.121 * n, n, width, depth, SHOPS, top + 0.467)
        if j < count and j % 6 in (1, 4) and count >= 5 and step > 2.78:
            balcony(a, centres[j], t, n, step, levels)
        elif j < count and j % 6 == 3 and step > 2.72:
            # Shadow boxes and flush bay glazing.
            box = centres[j] + n * 0.292
            blades(a["shade"], box, n, step * 0.804, 0.482, SHOPS, top)
            for d in (-1, 1):
                c0 = box + n * 0.249 + t * d * 0.188 * step
                blades(a["glass"], c0, n, step * 0.358, 0.048, s[:, None] + 0.429, h[:, None] - 0.357, False)
            blades(
                a["cast"], box + 0.249 * n, n, step * 0.833, 0.227, s[:, None] - 0.182, s[:, None] + 0.318
            )
    # Folded metal ledges at the projecting left, right and service bays.
    for v in (-1, 1):
        c0 = mid + t * length * 0.427 * v
        blades(a["cast"], c0 + n * 0.463, n, length * 0.138, 0.819, top - 0.37, top + 0.16)
    if side == "court" and length > 43.0:
        # Two deep service recesses, stepped end terraces and the open
        # trellis over the uppermost pair of floors in the SE oblique.
        for v in (-1.0, 1.0):
            c0 = mid + t * length * 0.413 * v
            w = length * 0.147
            blades(a["shade"], c0 - v * t * w * 0.54 + n * 0.544, n, 0.977, 0.634, SHOPS, top)
            blades(a["paving"], c0 + 0.782 * n, n, w, 1.623, levels[-3] - 0.21, levels[-3] + 0.192)
            blades(a["rib"], c0 + n * 1.57, n, w, 0.078, levels[-3] + 0.886, levels[-3] + 0.975)
            cols = c0 + t * np.linspace(-w * 0.474, w * 0.474, 9)[:, None]
            blades(a["post"], cols + 1.57 * n, n, 0.043, 0.089, levels[-3] + 0.173, levels[-3] + 0.918)
            blades(a["paving"], cols[::4] + 1.298 * n, n, 0.284, 0.286, levels[-3] + 0.098, top - 0.038)
            blades(a["cast"], cols + 0.811 * n, n, 0.169, 1.96, top - 0.16, top + 0.129)
            blades(a["paving"], c0 + 1.421 * n, n, w, 0.289, top - 0.179, top + 0.096)
            compressors(a, c0 - v * t * w * 0.54 + n * 0.794, n, levels[:-2])


def slab(q, key):
    a = slab_palette()
    q, upper = setbacks(q, key)
    is_west = key == WEST
    _, floors, top = SLABS[key]
    rng = np.random.default_rng(key)
    deck = top - 4.547
    levels = np.linspace(SHOPS, deck, floors - 1)
    a["paving"].slab(q, -2.59, 0.249)
    a["shade"].slab(q, SHOPS - 0.568, SHOPS - 0.136, False)
    for i, (p, r) in enumerate(pairwise(close(q))):
        n = right(unit(r - p))
        length = np.linalg.norm(r - p)
        c = (p + r) * 0.5
        count = max(1, round(length / 5.92))
        points = np.linspace(p, r, count + 1)
        flat_jamb(a["foyer"] if i in (0, len(q) - 1) else a["smoke"], p, r, 0.245, 4.552)
        flat_jamb(a["glass"], p, r, 4.552, SHOPS - 0.331)
        blades(a["post"], np.linspace(p, r, count * 4 + 1) + n * 0.03, n, 0.072, 0.129, 0.248, SHOPS - 0.317)
        blades(a["paving"], points[:-1] + n * 0.173, n, 0.629, 0.791, 0.213, SHOPS + 0.103)
        for k, lo, hi, d in (
            ("post", 3.36, 3.52, 0.367),
            ("shade", 4.33, 5.429, 0.398),
            ("cast", 8.614, 8.986, 0.582),
            ("paving", 8.986, 9.561, 0.83),
        ):
            blades(a[k], c + n * 0.223, n, length + 0.227, d, lo, hi)
        if i in (0, len(q) - 1):
            cols = (points[:-1] + points[1:]) * 0.5
            blades(a["post"], cols + 0.946 * n, n, length / count * 0.836, 2.17, 3.629, 3.814)
            blades(a["light"], cols + 1.872 * n, n, length / count * 0.765, 0.131, 3.594, 3.646)
            blades(a["rib"], cols + 0.54 * n, n, length / count * 0.72, 0.301, 4.51, 5.28)
    strip(
        a["cast"],
        q,
        [SHOPS - 0.213, SHOPS + 0.457, SHOPS + 0.457, SHOPS - 0.22],
        [0.053, 0.053, -0.373, -0.373],
    )
    for i, (p, r) in enumerate(pairwise(close(upper))):
        end = i in (0, len(q) - 2)
        count = (7 if i == 0 and is_west else 5) if end else max(2, round(np.linalg.norm(r - p) / 3.295))
        side = "end" if end else ("court" if i == len(q) - 1 else "north")
        slab_bays(a, p, r, levels, rng, count, side, west=is_west and i == 0)
    a["paving"].slab(upper, deck - 0.321, deck, False)
    strip(
        a["cast"],
        upper,
        [deck - 0.18, deck + 0.848, deck + 0.853, deck - 0.246],
        [0.107, 0.107, -0.417, -0.417],
    )
    strip(
        a["post"],
        upper,
        [deck + 0.728, deck + 0.983, deck + 0.984, deck + 0.714],
        [0.245, 0.245, -0.489, -0.489],
    )
    for poly, height, t, n in slab_roofs(upper, key):
        a["cast"].slab(poly, deck - 0.086, height - 0.305, False)
        a["paving"].slab(poly.buffer(0.181, join_style="mitre"), height - 0.305, height)
        for p, r in pairwise(np.array(poly.exterior.coords)):
            w = np.linalg.norm(r - p)
            if w < 2.0:
                continue
            m = (p + r) * 0.5
            v = right(unit(r - p))
            if poly.contains(sh.Point(m + 0.075 * v)):
                v = -v
            blades(a["shade"], m + 0.014 * v, v, w - 0.824, 0.156, deck + 1.046, height - 0.56)
            for h in np.arange(deck + 1.128, height - 0.581, 0.196):
                blades(a["rib"], m + 0.095 * v, v, w - 0.859, 0.156, h, h + 0.058)
    # Glazed roof walk and vent coffers between the taller stair enclosures.
    east = unit(upper[-1] - upper[0])
    normal = right(east)
    for f in (0.246, 0.637):
        pos = upper[0] + f * (upper[-1] - upper[0]) + 4.11 * normal
        if not Polygon(upper).buffer(-2.3).contains(sh.Point(pos)):
            continue
        blades(a["post"], pos, normal, 8.38, 2.556, deck - 0.033, deck + 1.184)
        blades(a["glass"], pos, normal, 8.41, 2.602, deck + 1.184, deck + 1.317)
        blades(
            a["rib"],
            pos + east * np.linspace(-4.17, 4.17, 10)[:, None],
            normal,
            0.063,
            2.69,
            deck + 1.28,
            deck + 1.381,
        )
    # The light screen along the rear edge has open space below its rim.
    p, r = upper[0], upper[-1]
    n = right(unit(p - r))
    blocks = np.linspace(p, r, 13)
    blades(a["cast"], blocks - 0.39 * n, n, 0.221, 0.269, deck + 0.75, deck + 2.025)
    blades(
        a["paving"], (p + r) * 0.5 - 0.394 * n, n, np.linalg.norm(r - p), 1.021, deck + 1.942, deck + 2.225
    )
    return a


def slab_proxy(m, q, key):
    m.orient(np.zeros(2), (1.0, 0.0))
    q, upper = setbacks(q, key)
    deck = SLABS[key][2] - 4.547
    m.tint((0.137, 0.134, 0.129)).slab(q, -2.51, SHOPS, False)
    m.tint((0.187, 0.22, 0.241)).slab(upper, SHOPS, deck + 0.849, False)
    for i, (p, r) in enumerate(pairwise(close(upper))):
        n = right(unit(r - p))
        step = np.linalg.norm(r - p)
        m.tint((0.424, 0.411, 0.401))
        blades(m, (p + r) * 0.5 + 0.148 * n, n, step, 0.451, deck - 0.32, deck + 0.873)
        if i in (0, len(upper) - 2):
            flat_jamb(m, p + 0.15 * n, r + 0.15 * n, SHOPS, deck)
        else:
            for c in np.linspace(p, r, max(2, round(step / 5.0)))[:-1]:
                blades(m, c + 0.082 * n, n, 0.828, 0.409, SHOPS, deck)
    for shape, h, _, _ in slab_roofs(upper, key):
        m.tint((0.381, 0.371, 0.35)).slab(shape, deck + 0.838, h, False)
