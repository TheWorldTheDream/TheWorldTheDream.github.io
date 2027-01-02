"""The four folded loft houses in front of Jiajing Tiancheng.

The orthogonal ends share a diagonal middle run. A beam occurs only
once per duplex, while the narrow dark transoms divide the glass into
two living levels. Use the original eight corners of each building.
"""

from itertools import pairwise

import numpy as np
from shapely.geometry import Polygon

from .mingcheng import compressors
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

HOUSES = {
    284653497: "hz-tall-xiaoshan-312-284653497",
    284653498: "hz-tall-xiaoshan-313-284653498",
    284653500: "hz-tall-xiaoshan-314-284653500",
    284653501: "hz-tall-xiaoshan-147-284653501",
}
# North to south. Do not derive the handedness from a tower number.
ORDER = (284653501, 284653500, 284653497, 284653498)
BASE = 8.32
PITCH = 5.55
ROWS = BASE + PITCH * np.arange(11)
DECK = float(ROWS[-1])
CORNICE = DECK + 0.41
TOP = DECK + 1.42


def palette():
    a = model()
    for k, v in {
        "cast": (0.984, 0.968, 0.938),  # white structural grid
        "travertine": (0.344, 0.287, 0.255),
        "paving": (0.464, 0.389, 0.358),
        "rib": (0.178, 0.059, 0.035),  # recessed clay-coloured cheeks
        "shade": (0.179, 0.156, 0.154),
        "rail": (0.047, 0.052, 0.049),
        "post": (0.264, 0.258, 0.253),
        "glass": (0.884, 0.985, 0.926),
        "smoke": (0.478, 0.615, 0.591),
        "dusk": (0.312, 0.348, 0.367),
        "office": (0.756, 0.815, 0.793),
        "foyer": (0.685, 0.665, 0.598),
    }.items():
        finish(a, k, v)
    a["cast"].normal_scale = 0.131
    a["office"].night_gain = 2.48
    a["office"].night_color = (1.0, 0.844, 0.714)
    a["foyer"].night_gain = 2.17
    a["foyer"].night_color = (1.0, 0.796, 0.546)
    return a


def plan(q, key):
    q = ccw(q)
    if (
        len(q) != 8
        or q[4, 0] < 19
        or q[0, 0] > -19
        or np.sign(q[3, 1] - q[2, 1]) != (-1) ** ORDER.index(key)
    ):
        raise ValueError(f"Check the folded plan of {key}")
    return q - 0.464 * miters(q)


def housings(q):
    """A shallow stair head follows the diagonal, inside the tall parapet."""
    t = unit(q[3] - q[2])
    n = right(t)
    centre = (q[2] + q[3] + q[6] + q[7]) * 0.25
    for sign in (-1, 1):
        c = centre + sign * 6.27 * t
        contour = ccw(
            np.asarray([c + u * 2.207 * t + v * 1.293 * n for u, v in ((1, 1), (-1, 1), (-1, -1), (1, -1))])
        )
        if not Polygon(q).contains(Polygon(contour)):
            raise ValueError("Loft services should not project past the enclosure")
        yield contour


def shops(a, p, r):
    t = unit(r - p)
    n = right(t)
    length = np.linalg.norm(r - p)
    count = max(2, round(length / 5.07))
    w = length / count
    grid = np.linspace(p, r, count + 1)
    centres = (grid[1:] + grid[:-1]) * 0.5
    # The stone band over the glazed mezzanine has paired black grilles.
    flat_jamb(a["foyer" if n[0] > 0.2 else "smoke"], p, r, 0.17, 4.09)
    flat_jamb(a["glass"], p, r, 4.07, 6.922)
    flat_jamb(a["paving"], p, r, 6.9, BASE + 0.028)
    blades(a["paving"], grid[:-1] + 0.12 * n, n, 0.674, 0.602, 0.181, BASE + 0.102)
    blades(a["paving"], grid[:-1] + 0.15 * n, n, 0.797, 0.695, 0.102, 0.641)
    for h, d, depth, key in (
        (3.28, 0.112, 0.286, "rail"),
        (3.932, 0.672, 0.504, "paving"),
        (6.821, 0.174, 0.43, "travertine"),
        (7.92, 0.47, 0.541, "paving"),
    ):
        blades(a[key], (p + r) * 0.5 + n * 0.164, n, length + 0.187, depth, h, h + d)
    blades(a["rail"], centres + 0.063 * n, n, w * 0.677, 0.126, 7.024, 7.86)
    for h in np.linspace(7.118, 7.804, 6):
        blades(a["post"], centres + 0.145 * n, n, w * 0.694, 0.107, h, h + 0.055)
    for x in (-0.248, 0.0, 0.248):
        blades(a["rail"], centres + x * w * t + 0.05 * n, n, 0.078, 0.157, 0.163, 6.847)
    if n[0] > -0.3:
        blades(a["post"], centres + 0.653 * n, n, w * 0.798, 1.443, 3.464, 3.578)
        blades(a["foyer"], centres + 1.28 * n, n, w * 0.772, 0.123, 3.394, 3.477)
        for s in (-1, 1):
            blades(a["rail"], centres + s * 0.188 * t + 0.141 * n, n, 0.06, 0.114, 0.896, 1.981)
        blades(a["travertine"], centres + 0.279 * n, n, w * 0.84, 0.834, 0.013, 0.187)


def panes(a, c, t, n, w, rng, inset, terrace):
    """Two rows of operable windows behind a single structural opening."""
    lo, hi = ROWS[:-1] + 0.135, ROWS[1:] - 0.173
    s = c - inset * n
    depth = np.zeros_like(lo)
    if terrace:
        # Behind the top frame the glass is visibly set back.
        depth[-1] = 1.413
        ledge = s - 0.608 * n
        blades(a["travertine"], ledge, n, w, 1.79, ROWS[-2] - 0.174, ROWS[-2] + 0.216)
        blades(a["shade"], ledge, n, w, 1.79, DECK - 0.316, DECK - 0.017)
        for side in (-1, 1):
            blades(a["paving"], ledge + side * t * (w * 0.5 - 0.108), n, 0.253, 1.83, ROWS[-2], DECK)
        blades(a["post"], s + 0.115 * n, n, w, 0.096, ROWS[-2] + 1.193, ROWS[-2] + 1.279)
        blades(
            a["rail"],
            s + 0.115 * n + np.linspace(-0.47, 0.47, 12)[:, None] * t * w,
            n,
            0.059,
            0.047,
            ROWS[-2] + 0.182,
            ROWS[-2] + 1.199,
        )
    centres = s - depth[:, None] * n
    # Keep the two halves of most rooms in the same family of glass.
    draw = rng.random(len(lo))
    for upper in (False, True):
        y = (lo + hi) * 0.5
        b, h = (y, hi) if upper else (lo, y)
        sample = np.where(rng.random(len(lo)) < 0.224, rng.random(len(lo)), draw)
        choices = np.select(
            [sample < 0.112, sample < 0.453, sample < 0.901], ["office", "smoke", "glass"], default="dusk"
        )
        for slot in np.unique(choices):
            mask = choices == slot
            flat_jamb(a[slot], centres[mask] - t * w * 0.5, centres[mask] + t * w * 0.5, b[mask], h[mask])
        for ds in (0.263, 0.798) if upper else (0.317,):
            rail_y = b + (h - b) * ds
            flat_jamb(
                a["rail"],
                centres - t * w * 0.5 + n * 0.073,
                centres + t * w * 0.5 + n * 0.073,
                rail_y,
                rail_y + 0.084,
            )
    count = 4 if w > 5.672 else 3
    vertical = np.linspace(-0.499, 0.499, count + 1)[:, None] * w * t + s
    blades(a["rail"], vertical + 0.026 * n, n, 0.088, 0.153, BASE, ROWS[-2] if terrace else DECK)
    if terrace:
        blades(a["rail"], vertical + (0.026 - depth[-1]) * n, n, 0.082, 0.128, ROWS[-2], DECK)
    mid = (lo + hi) * 0.5
    blades(
        a["rail"],
        centres[:, None, :] + 0.038 * n,
        n,
        w,
        0.161,
        (mid - 0.076)[:, None, None],
        (mid + 0.079)[:, None, None],
    )
    # End returns meet the glass plane even on the more deeply recessed balconies.
    for sign in (-1, 1):
        u = s + t * sign * w * 0.5
        flat_jamb(a["shade"], u, u + n * (inset + 0.092), BASE, DECK)


def loggia(a, c, t, n, w):
    y = ROWS[:-1]
    blades(a["travertine"], c - 0.156 * n, n, w, 1.053, (y - 0.164)[:, None], (y + 0.229)[:, None])
    blades(a["paving"], c + 0.283 * n, n, w, 0.209, (y + 0.201)[:, None], (y + 0.713)[:, None])
    blades(a["rail"], c + 0.295 * n, n, w, 0.114, (y + 1.199)[:, None], (y + 1.273)[:, None])
    u = c + np.linspace(-0.459, 0.459, 8)[:, None] * t * w
    blades(a["post"], u + 0.306 * n, n, 0.041, 0.057, (y + 0.678)[:, None, None], (y + 1.233)[:, None, None])


def reveal(a, c, t, n, w):
    # Warm continuous setback between the cooler glazed rooms.
    blades(a["rib"], c - 0.163 * n, n, w, 0.466, BASE, DECK)
    for sign in (-1, 1):
        blades(a["travertine"], c + t * sign * (0.5 * w - 0.227) + n * 0.017, n, 0.445, 0.702, BASE, DECK)
    lo = ROWS[:-1]
    blades(a["shade"], c + 0.114 * n, n, w - 0.878, 0.107, (lo + 0.319)[:, None], (lo + 1.148)[:, None])
    for h in (0.419, 0.59, 0.77, 0.964):
        blades(a["post"], c + 0.197 * n, n, w - 0.916, 0.093, (lo + h)[:, None], (lo + h + 0.056)[:, None])


def elevation(a, p, r, edge, rng):
    t = unit(r - p)
    n = right(t)
    length = np.linalg.norm(r - p)
    num = max(2, round(length / 7.01))
    w = length / num
    # A wider span at the corner and asymmetrical reveals on the diagonal.
    # The courtyard photo shows a pair of slit vents in the blank service bay.
    points = np.linspace(p, r, num + 1)
    end = edge in (0, 4)
    for i, c in enumerate((points[1:] + points[:-1]) * 0.5):
        if end and i == 0 and edge == 0:
            blades(a["travertine"], c - 0.047 * n, n, w, 0.388, BASE, DECK)
            for h in (2.941, 4.211):
                h0 = ROWS[:-1] + h
                blades(
                    a["rail"],
                    c + 0.167 * n,
                    n,
                    w * 0.383,
                    0.134,
                    (h0 - 0.091)[:, None],
                    (h0 + 0.117)[:, None],
                )
            continue
        portico = (edge in (0, 4, 5, 7) and i == num - 1) or (edge == 6 and i % 3 == 1)
        rust = edge in (2, 6) and i % 2 == 0 or (edge in (3, 7) and i == 0)
        reveal_width = w * 0.326 if rust else 0.0
        span = w - reveal_width
        u = c + t * reveal_width * 0.5
        terrace = (i + edge) % 2 == 0 and edge != 0
        panes(a, u, t, n, span, rng, 0.878 if portico else 0.161, terrace and not portico)
        if not portico and not rust and w > 4.6:
            post = u + t * (span * 0.5 - 0.6)
            blades(a["travertine"], post, n, 1.19, 0.318, BASE, DECK)
            if edge in (1, 2, 3):
                compressors(a, post + 0.136 * n, n, ROWS)
        if portico:
            loggia(a, u, t, n, span)
        if rust:
            reveal(a, c - span * t * 0.5, t, n, reveal_width)
    if num > 1:
        blades(a["cast"], points[1:-1] + 0.152 * n, n, 0.529, 0.562, BASE - 0.118, DECK + 0.053)


def folds(skin, q, section):
    # Keep the three faces of each horizontal band flat, with sharp corners.
    mv = miters(q)
    for (h, d), (h2, d2) in pairwise(section):
        row = lift(close(q + mv * d), h)
        top = lift(close(q + mv * d2), h2)
        skin.panels(row[:-1], row[1:], top[1:], top[:-1], reverse=True)


def build(outline, key):
    q = plan(outline, key)
    a = palette()
    rng = np.random.default_rng(key)
    a["paving"].slab(q, -2.359, 0.194)
    a["shade"].slab(q, BASE - 0.351, BASE + 0.112, False)
    for edge, (p, r) in enumerate(pairwise(close(q))):
        shops(a, p, r)
        elevation(a, p, r, edge, rng)
    # A single continuous fascia turns with the Z, including both inside corners.
    for y in ROWS[:-1]:
        folds(
            a["cast"], q, [(y - 0.205, -0.195), (y - 0.205, 0.464), (y + 0.241, 0.464), (y + 0.241, -0.193)]
        )
    for i, p in enumerate(q):
        prev = unit(q[i - 1] - p)
        nxt = unit(q[(i + 1) % len(q)] - p)
        u = p + prev * 0.31
        v = p + nxt * 0.31
        # Use short returns rather than boxes that protrude at a 45-degree bend.
        d = miters(q)[i]
        m = p + d * 0.443
        strip_edge = np.array([u, m + prev * 0.486, m, m + nxt * 0.486, v])
        a["cast"].wall(strip_edge, BASE - 0.197, DECK + 0.243)
        for side in (prev, nxt):
            # Close the returns between a corner pier and a deep loggia.
            s = p + 0.183 * side
            flat_jamb(a["shade"], s, s - 1.294 * d, BASE, DECK)
    a["paving"].slab(q, DECK - 0.288, DECK, False)
    folds(
        a["cast"],
        q,
        [
            (DECK - 0.337, -0.24),
            (DECK - 0.337, 0.471),
            (CORNICE, 0.471),
            (CORNICE, -0.292),
            (DECK - 0.121, -0.292),
        ],
    )
    strip(a["post"], q, [CORNICE - 0.053, CORNICE + 0.01, CORNICE + 0.059], [0.478, 0.5, -0.33])
    for house in housings(q):
        a["shade"].slab(house, DECK - 0.128, TOP - 0.113, False)
        a["travertine"].slab(house + miters(house) * 0.112, TOP - 0.113, TOP)
        for p, r in pairwise(close(house)):
            v = right(unit(r - p))
            for y in np.linspace(DECK + 0.24, TOP - 0.329, 6):
                blades(
                    a["post"],
                    (p + r) * 0.5 + 0.079 * v,
                    v,
                    np.linalg.norm(r - p) - 0.541,
                    0.213,
                    y,
                    y + 0.087,
                )
    return a


def proxy(m, q, key):
    q = plan(q, key)
    m.orient(np.zeros(2), (1.0, 0.0))
    rim = q + miters(q) * 0.404
    m.tint((0.272, 0.241, 0.232)).slab(rim, -2.364, BASE, False)
    m.tint((0.239, 0.31, 0.338)).slab(q, BASE, DECK - 0.33, False)
    # Keep the spacing of the projected white frames at the far switch.
    m.tint((0.638, 0.638, 0.606))
    for y in ROWS[:-1]:
        folds(m, q, [(y - 0.218, 0.0), (y - 0.218, 0.404), (y + 0.243, 0.404), (y + 0.243, 0.0)])
    m.slab(rim, DECK - 0.33, CORNICE + 0.059, False)
    for roof in housings(q):
        m.tint((0.273, 0.268, 0.264)).slab(roof, CORNICE - 0.15, TOP, False)
