"""Wangjiaocheng commercial block facing Shixin Road, western sidewalk.

The street frontage has three raised stone bays, a recessed cinema floor
and a setback glass shaft. The two curved / folded ends of the tower
follow the 2025 street photograph. Heights are facade-study estimates.
"""

import numpy as np
import shapely as sh
from shapely.geometry import Polygon

from .ashlar import Face
from .curtain import panes, terrace
from .inlong import EAST, WEST, NORTH, SOUTH, hinged, shops
from .profiles import blades, ccw, finish, lift, miters, model, place, right, strip, unit
from .signs import letters
from .sites import SITES

NAME = 'wangjiaocheng-gold'
STONE = np.array([4.68, 8.79, 13.42, 16.25, 19.66, 23.17, 26.93])
SEAT = 31.88
HEAD = 73.8
TOP = 78.24
CINEMA = 36.31
LOFTS = np.linspace(SEAT, HEAD, 10)


def glass_plan():
    # Positive X faces the avenue. Short north-east diagonal / re-entrant
    # south-east arc. Retain one column per pane on every curved stretch.
    starts = np.array([[-15.0, -9.68], [7.94, -9.68], [12.87, -3.07], [12.87, 11.18]])
    t = np.linspace(0.0, np.pi / 2.0, 10)
    arc = np.c_[12.87 - 6.41 * np.sin(t), 17.78 - 6.6 * np.cos(t)]
    heel = np.array([[6.46, 17.78], [-15.0, 17.78], [-15.0, -9.68]])
    return ccw(
        np.concatenate(
            [np.linspace(a, b, n, endpoint=False) for a, b, n in zip(starts, starts[1:], [18, 6, 12])]
            + [
                arc[:-1],
                np.linspace(heel[0], heel[1], 17, endpoint=False),
                np.linspace(heel[1], heel[2], 21, endpoint=False),
            ]
        )
    )


def penthouse():
    return np.array([[3.75, -9.68], [7.94, -9.68], [12.87, -3.07], [12.87, 2.87], [3.75, 2.87]])


def shaft(a):
    q = glass_plan()
    i, j = np.indices((9, len(q)))
    key = np.where((i * i + 3 * j * j + i * j + 7 * j) % 23 < 5, 'office', 'glass')
    key[:, 36:45] = 'dusk'
    panes(a, q, LOFTS, key, spandrel=1.13, backing='smoke', seam='rail', projection=0.048, trim=0.054)
    n = unit(miters(q))
    blades(a['rail'], q + n * 0.019, n, 0.048, 0.102, SEAT, HEAD + 0.31)
    for start, end in zip(LOFTS[:-1], LOFTS[1:]):
        for cut in (start + 0.68, end - 1.96):
            strip(a['post'], q, [cut - 0.026, cut + 0.026], [0.027, 0.027])
    # On the street face two files of lower sashes are propped out.
    f = Face(a, EAST)
    for ix, x in enumerate((1.29, -2.27)):
        for k in [1, 2, 4, 5, 6, 7] if not ix else [2, 3, 4, 5, 6]:
            hinged(f, x, LOFTS[k] + 0.729, 12.93, 1.09, 0.833, 0.218)
    # The sheltered inner elevation faces the pedestrian street.
    f = Face(a, WEST)
    steps = LOFTS[1:-1]
    f.box('rail', 3.76, steps - 0.19, 16.02, 12.49, 0.424, 2.03)
    f.box('smoke', 3.76, steps + 0.469, 16.984, 12.38, 0.94, 0.107)
    f.box('post', np.linspace(-2.38, 9.89, 9)[None, :], steps[:, None] + 0.491, 17.02, 0.092, 0.97, 0.117)
    f.box('rib', 3.76, steps + 0.984, 17.063, 12.47, 0.094, 0.093)
    for i in (-2.48, 9.97):
        f.box('smoke', i, steps + 0.46, 15.92, 0.11, 0.914, 2.16)
    # A stepped, glazed crown. The lower roof remains visible on three
    # sides and nothing sticks out of the raised corner.
    terrace(a, q, HEAD + 0.46, 0.179, 'smoke', 'rail')
    cap = penthouse()
    strip(a['glass'], cap, [HEAD - 0.41, TOP - 0.09], [0.029, 0.029])
    for c in (HEAD + 1.64, HEAD + 3.01):
        strip(a['rail'], cap, [c - 0.034, c + 0.034], [0.057, 0.057])
    for p, r in zip(cap, np.roll(cap, -1, axis=0)):
        n = unit(right(r - p))
        pts = np.linspace(p, r, max(2, round(np.linalg.norm(r - p) / 1.22)), endpoint=False)
        blades(a['rail'], pts + 0.066 * n, n, 0.061, 0.107, HEAD + 0.11, TOP)
    terrace(a, cap, TOP, 0.164, 'smoke', 'post')
    # Two visible compact rooftop units behind the low parapet.
    for z in (5.44, 8.12):
        a['cast'].box(4.4, HEAD + 0.087, z, 2.18, 1.664, 1.52)
        a['post'].box(5.514, HEAD + 0.087, z, 0.094, 1.095, 1.087)
        a['rib'].box(5.582, HEAD + 0.087, np.linspace(z - 0.47, z + 0.47, 8), 0.081, 1.072, 0.052)


def band(f, x, d, y, w):
    # Projecting bronze drip edge above the coursed stone.
    f.box('cast', x, y - 0.122, d + 0.21, w, 0.296, 0.387)
    f.box('travertine', x, y + 0.008, d + 0.304, w + 0.103, 0.178, 0.47)
    f.box('pearl', x, y + 0.079, d + 0.42, w + 0.176, 0.122, 0.515)


def windows(f, centers, d, y0, y1, index, grouped=False, trim=True):
    w = 1.044 if not grouped else 1.425
    h = min(2.33, y1 - y0 - 0.976)
    a = y0 + 0.437
    b = a + h
    mid = (a + b) * 0.5
    # Projecting stone window surrounds on a continuous dark reveal.
    f.box('rail', centers, mid, d + 0.053, w + 0.168, h + 0.155, 0.141)
    for k, x in enumerate(centers):
        key = 'office' if (index * 29 + 2 * k + index * k * 2) % 11 < 3 else 'smoke'
        f.sheet(key, x - w / 2, x + w / 2, a, b, d + 0.143)
    f.box('post', centers, mid, d + 0.162, 0.045, h, 0.073)
    f.box('rail', centers, b - 0.513, d + 0.176, w, 0.064, 0.072)
    jambs = centers[:, None] + np.array([-0.5, 0.5]) * (w + 0.327)
    f.box('travertine', jambs, mid, d + 0.096, 0.194, h + 0.446, 0.394)
    f.box('cast', centers, b + 0.152, d + 0.166, w + 0.46, 0.205, 0.396)
    f.box('pearl', centers, a - 0.098, d + 0.216, w + 0.527, 0.17, 0.418)
    if not trim:
        return
    f.box('pearl', centers, b + 0.283, d + 0.247, w + 0.55, 0.116, 0.419)
    if index in (1, 6):
        f.box('travertine', centers, a + 0.266, d + 0.377, w + 0.305, 0.084, 0.243)
        f.box(
            'cast',
            centers[:, None] + np.linspace(-0.456, 0.456, 6),
            a + 0.079,
            d + 0.369,
            0.081,
            0.331,
            0.121,
        )
    if index in (3, 4, 5):
        f.box('post', centers, a + 0.576, d + 0.323, w + 0.08, 0.066, 0.12)
        f.box(
            'rail',
            centers[:, None] + np.linspace(-0.468, 0.468, 6),
            a + 0.274,
            d + 0.323,
            0.04,
            0.583,
            0.054,
        )
    if index == 2:
        # Small triangular stone pediments at the lower piano nobile.
        p = f.point(centers, d + 0.273)
        for direction in (-1.0, 1.0):
            f.a['pearl'].beams(lift(p + direction * f.t * 0.94, b + 0.39), lift(p, b + 0.777), 0.087)


def facade(f, x, d, w, cols, raised=False, board=False, trim=True):
    # The edges of adjacent wings have unequal relief, not overlapping
    # copies of a complete precast building.
    bottom = STONE[0]
    high = SEAT if raised else STONE[-1] + 0.53
    finish = 'travertine'
    f.box(finish, x, (bottom + high) * 0.5, d - 0.235, w, high - bottom, 0.524)
    levels = np.r_[STONE, SEAT] if raised else STONE
    centers = x + np.linspace(-w * 0.5 + 1.43, w * 0.5 - 1.43, cols)
    if cols == 3:
        centers = x + np.array([-3.0, 0.0, 3.0])
    if cols == 6 and w > 11:
        centers = x + np.array([-5.13, -3.54, -0.78, 0.78, 3.54, 5.13])
    for i, (lo, hi) in enumerate(zip(levels, levels[1:]), start=1):
        if board and i > 2:
            continue
        windows(f, centers, d, lo, hi, i, cols == 3 and i == 7, trim)
        if i in (1, 2, 5):
            f.box('pearl', x, hi - 0.076, d + 0.114, w, 0.157, 0.318)
    f.box(
        'cast',
        x + np.array([-0.5, 0.5]) * (w - 0.42),
        (bottom + high) * 0.5,
        d + 0.09,
        0.518,
        high - bottom,
        0.388,
    )
    if trim:
        y = np.arange(bottom + 0.34, high - 0.19, 0.514)
        f.box('rib', x + np.array([-0.5, 0.5]) * (w - 0.42), y[:, None], d + 0.306, 0.528, 0.037, 0.097)
        f.box(
            'gold',
            x + np.array([-0.5, 0.5]) * (w - 0.426),
            levels[:-1, None] + 0.19,
            d + 0.316,
            0.252,
            0.298,
            0.129,
        )
    for top in [STONE[2], STONE[-1], high]:
        if not (board and top > STONE[2]) and (raised or top != STONE[-1]):
            band(f, x, d, top, w)
    if not board and not raised:
        f.box('pearl', x, high - 0.09, d + 0.162, w, 0.219, 0.416)
        f.box('cast', x, high + 0.387, d + 0.117, w, 0.109, 0.241)
        f.box(
            finish,
            x + np.linspace(-w * 0.49, w * 0.49, round(w / 0.32)),
            high + 0.16,
            d + 0.12,
            0.148,
            0.46,
            0.223,
        )


def arch(f, x, d):
    r = 1.86
    t = np.linspace(0.0, np.pi, 21)
    z = 2.137
    pts = np.r_[
        np.array([[r, 0.0]]),
        np.column_stack([r * np.cos(t), z + r * 0.727 * np.sin(t)]),
        np.array([[-r, 0.0]]),
    ]

    def rim(scale, depth):
        return lift(
            f.point(x + pts[:, 0] * scale, d + depth),
            np.where(pts[:, 1] > 0, z + (pts[:, 1] - z) * scale, pts[:, 1]),
        )

    f.a['travertine'].surface([rim(1.0, 0.034), rim(1.0, 0.58), rim(1.19, 0.58), rim(1.19, 0.018)])
    f.a['post'].tube(rim(0.98, 0.217), 0.048, 5)
    # A fan of equal arches over paired entry doors.
    center = lift(f.point(x, d + 0.088), 1.02)
    p = rim(1.0, 0.09)
    f.a['glass'].add_mesh(np.vstack((center, p)), np.array([(0, i, i + 1) for i in range(1, len(p))]))
    f.box('rail', x + np.array([-1.319, 0.0, 1.319]), 1.27, d + 0.191, 0.116, 2.54, 0.18)
    f.box('post', x, 2.48, d + 0.199, 3.78, 0.19, 0.19)
    f.box('pearl', x + np.array([-0.26, 0.26]), 1.39, d + 0.286, 0.096, 1.0, 0.105)


def podium(a):
    # Recess the dark structural band behind the shop windows. None of
    # the upper glass or stone walls has a coincident backing panel.
    l, n, r, b = SITES[NAME].bounds
    core = sh.box(l + 0.47, n + 0.61, r - 0.72, b - 0.53)
    a['cast'].slab(sh.box(l, n, r, b), -2.6, 0.19)
    a['shade'].slab(core.buffer(-1.674, join_style='mitre'), 0.186, STONE[0] + 0.08)
    a['cast'].slab(core, STONE[0] - 0.04, STONE[-1] + 0.06)
    east = Face(a, EAST)
    shops(east, -b + 0.32, -20.84, r - 0.84, STONE[0], 3)
    shops(east, -16.47, -n - 0.36, r - 0.84, STONE[0], 3)
    arch(east, -18.66, r - 0.45)
    east.box('travertine', -18.66, 4.179, r - 0.287, 5.15, 1.094, 1.092)
    # The flank groups and the three-light centre project through
    # the blue glazed cinema storey at slightly different heights.
    facade(east, -40.23, r, 9.34, 4, True)
    facade(east, -29.271, r - 0.185, 12.578, 6)
    facade(east, -18.29, r - 0.039, 9.384, 3, True, True)
    facade(east, -7.311, r - 0.185, 12.574, 6, False, True)
    facade(east, 4.896, r, 11.83, 4, True)
    # Continuous cinema screen in front of both wings.
    east.box('rail', -12.05, 20.139, r + 0.794, 21.755, 13.2, 0.416)
    east.box('smoke', -12.05, 20.139, r + 1.02, 21.4, 12.86, 0.138)
    east.box('post', -12.05, np.linspace(14.0, 26.31, 47), r + 1.126, 21.46, 0.041, 0.073)
    # Finish the middle stone loggia above the screen.
    windows(east, np.array([-21.37, -18.29, -15.21]), r, 27.387, 31.38, 7, True)
    band(east, -18.29, r, 31.809, 9.626)
    east.box('travertine', -18.29, 32.75, r - 0.047, 9.41, 1.54, 0.437)
    east.box('pearl', -18.29, 33.514, r + 0.056, 9.724, 0.193, 0.584)
    east.box('rib', np.linspace(-22.81, -13.77, 26), 33.14, r + 0.186, 0.086, 0.548, 0.088)
    east.box('paving', -17.26, -0.46, r + 2.02, 54.93, 1.32, 4.39)
    east.box('cast', -17.26, -0.555, r + 4.463, 54.95, 1.26, 0.52)
    # The other sides use fewer trims where the evidence is distant.
    for face, lo, hi, d in ((NORTH, -r, -l, -n), (SOUTH, l, r, b), (WEST, n, b, -l)):
        f = Face(a, face)
        width = (hi - lo) / 4
        for i in range(4):
            x = lo + width * (i + 0.5)
            facade(
                f,
                x,
                d - (0.12 if i in (1, 2) else 0.037),
                width - 0.024,
                6,
                face == NORTH and i >= 2,
                trim=(face == NORTH),
            )
        shops(f, lo + 0.31, hi - 0.31, d - 0.87, STONE[0], 7)
    # The tower passes through an opening in the podium terrace. The
    # stepped cinema block occupies the east side of that terrace only.
    tower = Polygon(glass_plan())
    heel = sh.box(l + 0.7, n + 0.24, 15.43, 21.79)
    a['travertine'].slab(heel, STONE[-1] + 0.019, SEAT)
    roof = sh.box(l + 0.62, n + 0.34, r - 0.39, b - 0.45).difference(heel)
    a['paving'].slab(roof, STONE[-1] + 0.014, STONE[-1] + 0.33)
    exposed = heel.difference(tower.buffer(0.108, join_style='mitre'))
    for p in sh.get_parts(exposed):
        a['rib'].slab(p, SEAT - 0.19, SEAT + 0.21)
    q = np.array(
        [
            [15.07, n + 0.599],
            [29.8, n + 0.599],
            [30.643, n + 2.207],
            [30.643, b - 2.47],
            [18.0, b - 2.47],
            [15.07, b - 5.11],
        ]
    )
    a['glass'].slab(q, STONE[-1] + 0.248, CINEMA - 1.87)
    for p, end in zip(q, np.roll(q, -1, axis=0)):
        direction = unit(right(end - p))
        cols = np.linspace(p, end, max(1, round(np.linalg.norm(end - p) / 1.42)), endpoint=False)
        blades(
            a['rail'], cols + direction * 0.038, direction, 0.067, 0.121, STONE[-1] + 0.29, CINEMA - 1.73
        )
    for height in np.linspace(STONE[-1] + 0.355, CINEMA - 1.832, 8):
        strip(a['post'], q, [height - 0.043, height + 0.044], [0.045, 0.045])
    inset = q - miters(q) * 1.533
    a['smoke'].slab(inset, CINEMA - 1.879, CINEMA - 0.16)
    a['post'].slab(inset, CINEMA - 0.16, CINEMA, bottom=False)
    east.box('rail', np.linspace(-b + 4.21, -n - 3.612, 34), CINEMA - 0.912, 29.142, 0.056, 1.841, 0.086)
    east.box('rail', -17.0, CINEMA - 0.876, 29.187, b - n - 7.71, 0.068, 0.067)
    letters(
        a,
        '德纳国际影城',
        east.point(0.046, r + 0.07),
        EAST,
        35.254,
        1.77,
        pitch=1.238,
        finish='pearl',
        weight=0.063,
    )
    east.box('post', 0.042, 34.076, r - 0.018, 14.347, 0.128, 0.14)
    east.box('rail', np.linspace(-6.0, 6.0, 6), 34.973, 30.972, 0.143, 1.89, 2.196)


def build(q, slug=NAME):
    site = SITES[slug]
    if not np.allclose(site.ring, q):
        raise ValueError('Wrong Wangjiaocheng envelope')
    a = model()
    for k, c in {
        'glass': (0.86, 0.923, 0.995),
        'smoke': (0.259, 0.323, 0.495),
        'office': (0.675, 0.823, 0.915),
        'foyer': (0.484, 0.539, 0.561),
        'cast': (0.724, 0.608, 0.496),
        'travertine': (0.968, 0.856, 0.756),
        'pearl': (0.99, 0.945, 0.889),
        'rail': (0.086, 0.093, 0.113),
        'post': (0.157, 0.189, 0.227),
        'rib': (0.412, 0.392, 0.39),
    }.items():
        finish(a, k, c)
    a['office'].night_gain = 4.4
    a['foyer'].night_gain = 3.1
    a['gold'].night_gain = 1.82
    a['light'].night_gain = 0.69
    podium(a)
    shaft(a)
    return place(a, site.axis, np.zeros(2))


def skyline(m, slug, site, bottom):
    m.orient(np.zeros(2), site.axis)
    l, n, r, b = site.bounds
    m.tint((0.567, 0.49, 0.374)).slab(sh.box(l, n, r, b), bottom, STONE[-1], False)
    m.slab(sh.box(l, n, 15.03, 21.72), STONE[-1], SEAT, False)
    m.tint((0.223, 0.319, 0.458)).slab(sh.box(15.03, n + 1.0, 30.6, b - 3.0), STONE[-1], CINEMA, False)
    m.slab(Polygon(glass_plan()).simplify(0.284), SEAT, HEAD, False)
    m.slab(penthouse(), HEAD, TOP, False)
