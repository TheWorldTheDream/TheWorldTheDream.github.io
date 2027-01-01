"""Inlong, Hangfachang. Local X east, Z south. Two separately loaded towers.

Panel counts come from eye-level photos. All unmeasured dimensions are
estimates. The mall / glazed court / roofs are divided by vertical extent,
so a low slab never closes off an exposed terrace or crosses a shaft.
"""

import numpy as np
import shapely as sh

from .ashlar import Face
from .profiles import finish, lift, model, place
from .signs import letters
from .sites import SITES

WEST, SOUTH, EAST, NORTH = (-1, 0), (0, 1), (1, 0), (0, -1)
A, B = 'inlong-tower-a', 'inlong-tower-b'
TOWER = {A: (16.0, 14.65, 23.65, 67.62, 73.0), B: (28.8, 13.2, 25.1, 69.32, 70.3)}
MALL = {A: (4.62, 19.79), B: (5.12, 19.97)}
TINT = (0.625, 0.523, 0.40)
WINDOW = (0.15, 0.184, 0.21)


def spec():
    a = model()
    for k, c in {
        'travertine': (0.99, 0.925, 0.782),
        'cast': (0.718, 0.631, 0.526),
        'glass': (0.48, 0.562, 0.68),
        'smoke': (0.248, 0.332, 0.405),
        'office': (0.394, 0.48, 0.581),
        'foyer': (0.42, 0.524, 0.584),
        'rib': (0.43, 0.413, 0.372),
        'rail': (0.109, 0.126, 0.153),
        'pearl': (0.935, 0.878, 0.755),
    }.items():
        finish(a, k, c)
    a['office'].night_gain = 4.1
    a['foyer'].night_gain = 4.6
    a['light'].night_gain = 0.42
    a['red'].night_gain = 0.86
    return a


def hinged(f, centers, low, d, width, height, kick):
    """Bottom rail projects out from a top hinge, with both edge returns."""
    mid = f.point(centers, d)
    half = f.t * width / 2
    a, b = mid - half, mid + half
    off = f.n * kick
    p = lift(a, low + height), lift(b, low + height), lift(b + off, low), lift(a + off, low)
    f.a['glass'].panels(*p, reverse=True)
    for i, j in ((0, 3), (1, 2), (2, 3)):
        f.a['rail'].beams(p[i], p[j], 0.033)
    f.a['post'].beams(p[3], lift(a, low + 0.12), 0.023)
    f.a['post'].beams(p[2], lift(b, low + 0.12), 0.023)


def offices(f, length, d, base, top, bays, a_tower, broad=False, offset=0.0):
    """Glazing within projecting stone piers. B has top-hung lower sashes."""
    pier = 1.16 if a_tower else (0.93 if broad else 0.76)
    pitch = (length - pier) / bays
    width = pitch - pier
    lines = np.linspace(-length * 0.5 + pier * 0.5, length * 0.5 - pier * 0.5, bays + 1) + offset
    centres = (lines[1:] + lines[:-1]) * 0.5
    levels = (
        np.linspace(base, top, 14)
        if base > 16
        else np.r_[np.linspace(base, 25.1, 6)[:-1], np.linspace(25.1, top, 14)]
    )
    y0, y1 = levels[:-1], levels[1:]
    low, high = y0 + 0.48, y1 - 0.54
    h = top - base
    f.box('rail', np.mean(centres), base + h * 0.5, d - 0.22, length, h, 0.19)
    f.box('travertine', lines, base + h * 0.5, d + 0.011, pier, h, 0.506 if broad else 0.411)
    ridge = d + (0.279 if broad else 0.234)
    # Low-contrast stone course lines, held on the pier faces.
    cuts = levels[1:-1, None]
    f.sheet(
        'rib', lines[None, :] - pier * 0.5, lines[None, :] + pier * 0.5, cuts - 0.019, cuts + 0.019, ridge
    )
    f.box('post', centres, base + h * 0.5, d + 0.013, 0.066, h, 0.115)
    i, j, k = np.indices((len(low), bays, 2))
    x = centres[j] + (k - 0.5) * width * 0.5
    lamp = (i * 13 + j * 7 + i * j * 3 + i * i + j * j * 4 + int(d * 8)) % 31 < 10
    # A different occupancy pattern for each storey, shared material slots.
    keys = np.where(lamp, 'office', np.where((i + 3 * j + k) % 7 == 1, 'glass', 'smoke'))
    for key in ('glass', 'smoke', 'office'):
        r = keys == key
        left, right = x[r] - width * 0.248, x[r] + width * 0.248
        f.sheet(key, left, right, low[i[r]], high[i[r]], d - 0.017)
    # The transom separates the two opening lights from a shallow spandrel.
    for y in (low, high, y0 + 0.17):
        f.box('post', centres[None, :], y[:, None], d + 0.018, width, 0.071, 0.102)
    below = low + 0.88
    f.box('rail', centres[None, :], below[:, None], d + 0.03, width, 0.048, 0.105)
    if not a_tower and broad:
        ii, jj = np.indices((len(low), bays))
        open_ = ((ii * 7 + jj * 3 + 2 * ii * jj) % 11 < 3) & (ii > 2)
        hinged(
            f,
            centres[jj[open_]] + width * 0.242,
            low[ii[open_]] + 0.06,
            d + 0.068,
            width * 0.451,
            0.83,
            0.223,
        )
    if a_tower:
        # Dark narrow inset at the head of each intermediate pier.
        f.box('rail', lines[1:-1], top - 2.92, ridge + 0.024, 0.295, 5.96, 0.094)
        f.box('rib', lines[1:-1], top - 2.91, ridge + 0.083, 0.094, 5.84, 0.034)
    else:
        f.box('travertine', lines, top + 0.47, d + 0.03, pier, 0.98, 0.495)
        f.box('rail', centres, top + 0.184, d - 0.001, 0.113, 0.544, 0.144)


def crown(a, w, d, top, height):
    for n, span, offset, count, word in (
        (WEST, d, w, 20, '汇德隆集团'),
        (SOUTH, w, d, 22, '银隆百货'),
        (EAST, d, w, 20, ''),
        (NORTH, w, d, 22, ''),
    ):
        f = Face(a, n)
        lines = np.linspace(-span + 0.32, span - 0.32, count + 1)
        f.box('rail', lines, (top + height) * 0.5, offset - 0.21, 0.15, height - top, 0.24)
        f.box(
            'rail',
            0.0,
            np.array([top + 0.15, top + 2.49, height - 0.12]),
            offset - 0.21,
            2 * span - 0.26,
            0.227,
            0.21,
        )
        f.box(
            'post',
            0.0,
            np.linspace(top + 0.42, height - 0.38, 15),
            offset - 0.37,
            2 * span - 0.32,
            0.067,
            0.098,
        )
        if word:
            letters(
                a,
                word,
                f.point(0.0, offset + 0.139),
                n,
                top + 2.73,
                3.35,
                pitch=1.23,
                finish='red',
                weight=0.056,
            )
    # Flat recessed roof, open to the grille. No full-height opaque box.
    a['shade'].box(0.0, top - 0.48, 0.0, w * 2 - 0.45, 0.48, d * 2 - 0.45)
    a['rib'].box(0.0, top - 0.34, 0.0, w * 2 - 0.77, 0.24, d * 2 - 0.77)
    for sign in (-1.0, 1.0):
        a['cast'].box(sign * (w - 0.32), top - 0.16, 0.0, 0.39, 0.38, 2 * d - 0.35)
        a['cast'].box(0.0, top - 0.16, sign * (d - 0.32), 2 * w - 0.62, 0.38, 0.39)


def tower(a, slug):
    w, d, base, top, height = TOWER[slug]
    if slug == A:
        for n, bays, r, t in ((WEST, 9, d, w), (SOUTH, 10, w, d), (EAST, 9, d, w), (NORTH, 10, w, d)):
            offices(Face(a, n), r * 2, t, base, top, bays, True)
        crown(a, w, d, top, height)
        return
    for n, bottom in ((SOUTH, 0.0), (NORTH, base)):
        offices(Face(a, n), w * 2, d, bottom, top, 15, False, True)
    # West end with four window stacks, a slit and a wide blank return.
    for sign, n in ((1.0, WEST), (-1.0, EAST)):
        f = Face(a, n)
        offices(f, 15.2, w, base, top, 4, False, offset=-sign * 5.6)
        f.box('travertine', sign * 7.6, top * 0.5, w - 0.15, 11.2, top, 0.66)
        f.box('smoke', sign * 6.37, top * 0.5, w + 0.225, 1.01, top - 1.0, 0.145)
        f.box('rail', sign * 6.37, np.linspace(4.5, top - 0.6, 20), w + 0.322, 1.08, 0.126, 0.14)
        f.box('travertine', sign * 7.6, top + 0.46, w - 0.17, 11.21, 0.976, 0.684)
    a['shade'].box(0.0, top - 0.57, 0.0, w * 2 - 0.47, 0.58, d * 2 - 0.51)
    a['rib'].box(0.0, top - 0.37, 0.0, w * 2 - 0.65, 0.247, d * 2 - 0.67)
    for n, r, t in ((WEST, d, w), (EAST, d, w), (NORTH, w, d), (SOUTH, w, d)):
        f = Face(a, n)
        f.box('rail', 0.0, top - 0.062, t - 0.18, r * 2 - 0.45, 0.52, 0.21)
        f.box('post', 0.0, top + 0.245, t - 0.226, r * 2 - 0.47, 0.096, 0.262)


def court(a):
    """A single glass barrel vault between independently streamed mall wings."""
    sa, sb = SITES[A], SITES[B]
    u, v = sa.axis
    reach = np.dot([sb.x - sa.x, sb.z - sa.z], [-v, u])
    b, e = sa.bounds[3] + 0.02, reach + sb.bounds[1] - 0.02
    x0, x1 = -56.0, 32.0
    mid, r = (b + e) / 2, (e - b) / 2
    t = np.linspace(-np.pi / 2, np.pi / 2, 19)
    z = mid + np.sin(t) * r
    y = 19.02 + np.cos(t) * 4.89
    arc = np.stack((np.zeros_like(z), y, z), axis=-1)

    def path(x):
        return arc + np.asarray(x)[..., None, None] * [1.0, 0.0, 0.0]

    a['glass'].surface([path(x0), path(x1)])
    a['post'].tube(path(np.linspace(x0, x1, 26)), 0.109, 5)
    a['rib'].beams(path(x0)[1:-1], path(x1)[1:-1], 0.066)
    for x in (x0, x1):
        a['smoke'].surface([np.c_[np.full(len(z), x), np.zeros_like(y), z], path(x)])
        a['rib'].box(x, y[1:-1] * 0.5, z[1:-1], 0.169, y[1:-1], 0.134)
        a['rail'].box(x, np.linspace(4.4, 18.9, 5), mid, 0.178, 0.178, r * 2)
    a['shade'].box((x1 + x0) * 0.5, -1.25, mid, x1 - x0, 2.68, r * 2)
    a['foyer'].box(x0 - 0.14, 2.08, mid, 0.23, 3.98, 8.31)
    a['rail'].box(x0 - 0.303, 2.1, np.linspace(mid - 4.1, mid + 4.1, 7), 0.087, 4.2, 0.111)
    a['light'].box(x0 - 0.262, 4.24, mid, 0.649, 0.147, 8.75)


def layouts(slug):
    x0, z0, x1, z1 = SITES[slug].bounds
    if slug == A:
        bottom = sh.box(x0, z0, x1, z1)
        roof = sh.box(x0 + 1.48, z0 + 3.04, x1 - 2.23, z1 - 2.28)
        return bottom, roof
    # The south end of the office bar is visible all the way down to
    # the street. Cut the L-shaped raised mall back around both returns.
    b = sh.box(x0, z0, x1, z1 - 5.51).difference(sh.box(-28.97, -13.33, 28.97, z1))
    r = sh.box(x0 + 1.43, z0 + 2.47, x1 - 2.49, z1 - 8.61).difference(sh.box(-29.0, -13.29, 29.0, z1))
    return b, r


def plaque(f, x, y, d, width, height):
    """Inset changeable display bays. Omit advertisements and tenant artwork."""
    f.box('rail', x, y, d + 0.1, width, height, 0.264)
    f.box('rib', x, y, d + 0.29, width - 0.45, height - 0.45, 0.196)
    f.box('smoke', x, y, d + 0.444, width - 0.72, height - 0.72, 0.151)
    # Separate the frame and illuminated insert from the stone cladding.
    # Neutral folded panels stand in for the time-dependent print campaign.
    tall = width < height
    if tall:
        f.box('sand' if x > 0 else 'rib', x, y, d + 0.56, width - 0.78, height - 0.86, 0.047)
        f.box('rail', x, y - height * 0.366, d + 0.607, width - 0.82, 0.457, 0.062)
    else:
        f.box('rib', x, y + height * 0.284, d + 0.537, width - 0.77, 2.82, 0.052)
        f.box(
            'post',
            x + np.linspace(-0.368, 0.368, 4) * width,
            y - height * 0.163,
            d + 0.539,
            width * 0.214,
            height * 0.497,
            0.046,
        )
    f.box('light', x, y + height * 0.437, d + 0.639, width - 0.95, 0.079, 0.077)
    f.box('pearl', x, y + height * 0.5 - 0.35, d + 0.566, width - 0.87, 0.13, 0.18)
    for s in (-1.0, 1.0):
        f.box('post', x + s * 0.435 * width, y - height * 0.5 + 0.324, d + 0.612, 0.228, 0.36, 0.331)


def shops(f, x0, x1, d, y, sections=8):
    lines = np.linspace(x0, x1, sections + 1)
    p = (x1 - x0) / sections
    # Inside, a second plane is visible through each recessed entrance.
    for i, x in enumerate((lines[1:] + lines[:-1]) * 0.5):
        door = i % 3 == 1
        face = d - 0.56 if door else d
        a, b = x - p * 0.5, x + p * 0.5
        f.sheet('foyer' if door else 'glass', a, b, 0.13, y, face)
        if door:
            f.box('rail', x, 1.96, face + 0.08, 3.84, 3.79, 0.15)
            f.box('foyer', x + np.array([-0.87, 0.87]), 1.91, face + 0.19, 1.62, 3.55, 0.134)
            f.box('pearl', x + np.array([-0.16, 0.16]), 1.91, face + 0.32, 0.086, 1.18, 0.15)
        f.box('post', np.linspace(a, b, 5)[1:4], y * 0.5, face + 0.067, 0.084, y, 0.107)
        if door:
            f.box('travertine', np.array([a + 0.41, b - 0.41]), y * 0.5, d - 0.23, 0.387, y, 0.942)
        else:
            f.box('post', x, 1.947, face + 0.124, p - 0.56, 0.163, 0.213)
            f.box('rib', x, 0.542, face + 0.155, p - 0.62, 0.63, 0.306)
        f.box('rail', x, y - 0.52, d + 0.07, p, 0.942, 0.36)
        f.box('rib', x, y - 0.987, d + 0.104, p - 0.13, 0.102, 0.38)
        f.box('light', x, y - 0.958, d + 0.309, p * 0.48, 0.055, 0.045)
        f.box('pearl', x, y - 0.461, d + 0.284, p * 0.337, 0.232, 0.104)
    f.box('cast', lines, y * 0.5, d - 0.041, 0.607, y, 0.8)
    f.box('pearl', lines, y * 0.5, d + 0.364, 0.266, y, 0.073)


def panel_seams(f, x0, x1, d, lo, hi, n):
    # Major panels and standoff buttons are real shallow relief. The minor
    # stone joints are flush so the whole building doesn't read as windows.
    x = np.linspace(x0, x1, n + 1)
    ys = np.linspace(lo, hi, 5)[1:-1]
    f.box('rib', x[1:-1], (hi + lo) / 2, d + 0.028, 0.054, hi - lo, 0.042)
    f.box('rib', (x0 + x1) / 2, ys, d + 0.023, x1 - x0, 0.07, 0.032)
    f.box('pearl', x[None, 1:-1], ys[:, None], d + 0.143, 0.342, 0.367, 0.235)
    f.box('post', x[None, 1:-1], ys[:, None], d + 0.28, 0.167, 0.164, 0.072)
    xx = np.linspace(x0, x1, 8 * n + 1)[1:-1]
    f.sheet('cast', xx - 0.012, xx + 0.012, lo + 0.03, hi - 0.03, d + 0.012)
    yy = np.linspace(lo, hi, 17)[1:-1]
    f.sheet('cast', x0, x1, yy - 0.012, yy + 0.012, d + 0.014)


def branding(f, x, y, d, stacked):
    if stacked:
        letters(f.a, 'INLONG', f.point(x, d), WEST, y + 1.74, 2.83, pitch=0.98, finish='rail', weight=0.066)
        letters(
            f.a, '银隆百货', f.point(x, d), WEST, y - 1.89, 2.51, pitch=1.18, finish='rail', weight=0.068
        )
    else:
        letters(
            f.a, 'INLONG', f.point(x - 7.31, d), WEST, y, 3.08, pitch=1.095, finish='rail', weight=0.052
        )
        letters(
            f.a, '银隆百货', f.point(x + 11.22, d), WEST, y, 3.02, pitch=1.19, finish='rail', weight=0.05
        )


def arrival(a, slug, x0, z0, edge):
    f = Face(a, WEST)
    d = -x0
    t = (z0 + edge) * 0.5
    f.box('paving', t, -0.481, d + 1.716, edge - z0, 1.414, 3.61)
    for i in range(3):
        f.box('cast', t, -0.57 - i * 0.152, d + 3.747 + i * 0.386, edge - z0, 1.271, 0.39)
    f.box('rib', np.linspace(z0 + 0.52, edge - 0.52, 25), 0.232, d + 1.82, 0.031, 0.019, 3.34)
    f.box('sand', t, 0.242, d + 3.32, edge - z0 - 0.48, 0.027, 0.082)
    if slug == A:
        # Freestanding stone name tablet recorded opposite the north wing.
        f.box('cast', z0 + 21.0, -0.648, d + 10.25, 10.7, 1.56, 1.39)
        f.box('travertine', z0 + 21.0, 0.751, d + 10.25, 10.32, 1.93, 0.71)
        letters(
            a,
            '汇德隆',
            f.point(z0 + 18.6, d + 10.664),
            WEST,
            0.963,
            1.06,
            pitch=1.17,
            weight=0.061,
            finish='red',
        )
        letters(
            a,
            '银隆百货',
            f.point(z0 + 23.19, d + 10.664),
            WEST,
            0.963,
            0.88,
            pitch=1.25,
            weight=0.061,
            finish='red',
        )


def mall(a, slug):
    x0, z0, x1, z1 = SITES[slug].bounds
    shop, wall = MALL[slug]
    _, _, h, _, _ = TOWER[slug]
    base, roof = layouts(slug)
    a['cast'].slab(base, -2.64, 0.228)
    a['smoke'].slab(base.buffer(-2.61, join_style='mitre'), 0.13, shop + 0.09)
    face = Face(a, WEST)
    # The display window of the south wing is two storeys high and
    # wraps around its south-west corner. The other wing is panelled.
    if slug == A:
        a['travertine'].slab(base, shop, wall)
        panel_seams(face, z0, z1, -x0, shop, wall, 8)
        branding(face, z0 + 20.1, 14.27, -x0 + 0.527, False)
        plaque(face, z1 - 9.38, 12.47, -x0 + 0.17, 15.3, 9.37)
        shops(face, z0 + 0.48, z1 - 0.44, -x0 - 0.864, shop, 8)
        shops(Face(a, SOUTH), x0 + 0.34, x0 + 6.0, z1 - 0.765, shop, 1)
        face.box('travertine', z1 - 0.403, shop / 2, -x0 - 0.72, 0.77, shop, 1.38)
        face.box('cast', z0 + 0.392, shop / 2, -x0 - 0.72, 0.74, shop, 1.43)
        end = z1
        court(a)
    else:
        a['cast'].slab(sh.box(-28.89, -13.26, 28.89, 13.07), -2.61, h - 0.36)
        a['rail'].box(0.0, 2.22, 13.17, 57.77, 4.6, 0.24)
        front = Face(a, SOUTH)
        shops(front, -28.42, 28.41, 13.33, 4.2, 12)
        end = z1 - 5.51
        cut = z0 + 36.32
        ground = 9.83
        a['travertine'].slab(base.difference(sh.box(x0 - 1.0, cut, x0 + 2.63, end + 1.0)), shop, wall)
        a['travertine'].slab(sh.box(x0, cut, x0 + 2.63, end), ground, h)
        a['travertine'].box(x0 + 12.26, (wall + h) / 2, (end + cut) * 0.5, 19.43, h - wall, end - cut)
        panel_seams(face, z0, cut, -x0, shop, wall, 5)
        branding(face, z0 + 8.84, 13.02, -x0 + 0.51, True)
        shops(face, z0 + 0.39, cut - 0.26, -x0 - 0.74, shop, 5)
        shops(Face(a, NORTH), -x0 - 8.0, -x0 - 0.41, -z0 - 0.786, shop, 1)
        shops(face, cut + 0.38, end - 0.34, -x0 - 1.56, 4.91, 4)
        face.box('foyer', (end + cut) / 2, 7.31, -x0 - 1.17, end - cut, 4.86, 0.376)
        face.box('post', np.linspace(cut + 0.17, end - 0.2, 19), 7.23, -x0 - 0.903, 0.241, 4.96, 0.346)
        face.box('rib', (end + cut) / 2, 4.81, -x0 - 0.74, end - cut, 0.43, 1.44)
        panel_seams(face, cut, end, -x0, ground, h, 4)
        for x in np.linspace(cut + 4.3, end - 4.3, 4):
            plaque(face, x, 17.49, -x0 + 0.17, 5.28, 12.83)
        # Southern glass bay with portal and solid stone return.
        front.box('travertine', x0 + 11.0, 17.32, end + 0.15, 21.94, 15.57, 0.38)
        front.box('glass', x0 + 10.84, 17.04, end + 0.454, 16.98, 11.94, 0.358)
        front.box('rail', np.linspace(x0 + 2.44, x0 + 19.25, 13), 17.04, end + 0.653, 0.083, 12.08, 0.126)
        front.box('post', x0 + 10.84, np.arange(11.05, 23.13, 2.0), end + 0.712, 17.03, 0.115, 0.151)
        front.box('foyer', x0 + 10.87, 4.81, end + 0.05, 17.02, 9.5, 0.369)
        front.box('post', np.linspace(x0 + 2.43, x0 + 19.28, 9), 4.86, end + 0.32, 0.173, 9.74, 0.174)
        front.door(x0 + 10.65, end + 0.35, 0.17, 8.0, 4.73, 1.62)
    arrival(a, slug, x0, z0, end)
    # Clear top storey. Inset the edge and stop the slab exactly at
    # the tower spring line instead of running it up to the top of the tower.
    a['smoke'].slab(roof, wall + 0.002, h - 0.227)
    a['paving'].slab(roof.buffer(0.106, join_style='mitre'), h - 0.227, h)
    coping = roof.difference(roof.buffer(-0.338, join_style='mitre'))
    if slug == B:
        coping = coping.difference(sh.box(-29.2, -13.63, 29.2, 13.4))
    for piece in sh.get_parts(coping):
        a['rib'].slab(piece, h - 0.01, h + 0.37)
    # Recessed roof walks behind the documented glass parapets.
    x, z = (-35.4, 10.3) if slug == A else (-9.5, -35.0)
    rx, rz = (19.0, 25.6) if slug == A else (20.0, 14.0)
    deck = sh.box(x - rx, z - rz, x + rx, z + rz)
    if slug == A:
        deck = deck.difference(sh.box(-17.65, -16.3, 17.65, 16.3))
    a['cast'].slab(deck, h - 0.04, h + 0.19)
    a['travertine'].slab(deck.difference(deck.buffer(-0.72, join_style='mitre')), h + 0.17, h + 0.55)
    if slug == A:
        a['smoke'].box(x, h + 0.313, z, 18.6, 0.248, 17.6)
        a['rib'].box(x + np.linspace(-9.25, 9.25, 13), h + 0.482, z, 0.104, 0.138, 17.7)
        a['rib'].box(x, h + 0.471, z + np.linspace(-8.7, 8.7, 13), 18.85, 0.115, 0.12)
    else:
        a['rib'].box(x, h + 0.592, z, 32.74, 0.086, 22.33)
        a['cast'].box(x, h + 0.411, z, 32.6, 0.482, 22.2)
        a['post'].box(x + np.linspace(-16.2, 16.2, 19), h + 0.669, z, 0.116, 0.134, 22.3)
    edge = -x0 - 1.41
    limit = end - 2.39 if slug == A else z0 + 36.21
    start = z0 + 3.09
    face.box(
        'post',
        np.linspace(start, limit, int((limit - start) / 0.884)),
        (wall + h) * 0.5,
        edge,
        0.066,
        h - wall,
        0.166,
    )
    face.box('rib', (start + limit) * 0.5, wall + 0.47 * (h - wall), edge, limit - start, 0.114, 0.245)
    face.box('rail', (start + limit) * 0.5, h - 0.135, edge, limit - start, 0.252, 0.282)
    for n, start, end, edge in [(NORTH, -x1, -x0, -z0), (EAST, -end, -z0, x1)]:
        side = Face(a, n)
        span = end - start
        length = span - 1.48
        mid = (start + end) * 0.5
        side.box('post', mid, shop - 0.01, edge + 0.08, span, 0.203, 0.31)
        side.box('cast', mid, np.linspace(shop + 0.44, wall - 0.33, 4), edge + 0.047, length, 0.42, 0.17)
        side.box(
            'cast',
            np.linspace(start + 0.75, end - 0.75, int(length / 7) + 1),
            (shop + wall) * 0.5,
            edge + 0.09,
            0.521,
            wall - shop,
            0.28,
        )
        side.box('rib', mid, wall, edge + 0.045, span, 0.223, 0.189)
        side.box(
            'cast',
            np.linspace(start + 0.8, end - 0.8, int(length / 6) + 1),
            shop * 0.5,
            edge - 1.0,
            0.61,
            shop,
            1.03,
        )


def build(q, slug):
    site = SITES[slug]
    if not np.allclose(q, site.ring):
        raise ValueError('Check Inlong site controls')
    a = spec()
    mall(a, slug)
    tower(a, slug)
    return place(a, site.axis, np.zeros(2))


def skyline(m, slug, site, bottom):
    m.orient(np.zeros(2), site.axis)
    w, d, h, top, height = TOWER[slug]
    base, roof = layouts(slug)
    m.tint(TINT).slab(base, bottom, MALL[slug][1], False)
    m.tint(WINDOW).slab(roof, MALL[slug][1], h, False)
    if slug == A:
        m.tint(WINDOW).box(-8.0, (19.3 + bottom) / 2, 51.65, 88.0, 19.3 - bottom, 13.59)
    start = h if slug == A else bottom
    m.tint((0.458, 0.429, 0.373) if slug == A else (0.364, 0.387, 0.391))
    m.box(0.0, (top + start) / 2, 0.0, 2 * w, top - start, 2 * d)
    m.tint(WINDOW).box(0.0, (height + top) * 0.5, 0.0, 2 * w - 0.38, height - top, 2 * d - 0.38)
