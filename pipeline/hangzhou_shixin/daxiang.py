"""Daxiang International, Minhe Road. A blade with three true apertures.

Local +X runs SE, -Z faces the farm. Keep the 604681800 shaft entirely
separate from the SW apron of way 581869894. No volume behind the openings.
"""
import numpy as np
from shapely.geometry import Polygon

from .profiles import ccw, finish, lift, model, place, strip, unit
from .signs import letters

# Reconstruct the three terraces by counting visible transoms, starting
# at the entrance. Their storeys are an estimate, not surveyed clearances.
LEVELS = np.r_[0., np.linspace(6., 144.8, 37)]
GARDENS = ((11, 14), (22, 25), (32, 35))


def windows(a, w, d, left, right, bottom, top, sign, seed):
    """Cassette joints, recessed glass, spandrel returns, paired vent strips."""
    x = np.linspace(left, right, round((right-left)/1.58)+1)
    y = LEVELS[bottom:top+1]
    lo = y[:-1]
    hi = y[1:]
    # Long fins run across storeys. Short sills pass between them.
    a['post'].box(x[1:-1], (y[0]+y[-1])/2, sign*(d-.22), .088, y[-1]-y[0], .36)
    a['rail'].box((left+right)/2, lo+.104, sign*(d-.18), right-left, .208, .26)
    a['rib'].box((left+right)/2, lo+.242, sign*(d-.095), right-left, .077, .165)
    # Glass and spandrels share edges, never overlaid coplanar sheets.
    z = sign*(d-.31)
    col, row = np.meshgrid(np.arange(len(x)-1), np.arange(len(lo)))
    u, v = x[col], x[col+1]
    low, high = lo[row], hi[row]
    vent = (np.abs((u+v)*.5) > .58*w) & (np.abs((u+v)*.5) < .74*w)
    opaque = (np.abs((u+v)*.5) > .27*w) & (np.abs((u+v)*.5) < .37*w)
    # Constant deterministic spatial variation. Light a few occupied bays
    # only, keeping the middle and outer vertical ribs visually continuous.
    code = (col*31+row*13+row*col*7+seed) % 43
    key = np.where(vent | opaque, 'foyer', np.where(code < 4, 'office', 'glass'))
    key = np.where((row+bottom < 2) | opaque, 'smoke', key)
    key = np.where(vent, 'sky', key)

    def panels(k, x0, x1, h0, h1):
        a[k].panels(lift(np.stack([x0, x0*0+z], -1), h0),
                    lift(np.stack([x1, x1*0+z], -1), h0),
                    lift(np.stack([x1, x1*0+z], -1), h1),
                    lift(np.stack([x0, x0*0+z], -1), h1), reverse=sign < 0)

    for k in np.unique(key):
        mask = key == k
        panels(k, u[mask], v[mask], low[mask]+.18, high[mask]-.77)
    panels('dusk', u, v, high-.77, high)
    a['post'].box((left+right)/2, hi-.77, sign*(d-.247), right-left, .092, .16)
    if np.any(vent):
        a['rail'].box(((u+v)/2)[vent], (high-.59)[vent], sign*(d-.193),
                      (v-u-.075)[vent], .29, .22)
    # Framing the flanking opaque piers and the two vertical operable bands.
    if (right-left) > .5*w:
        for f in (.27, .37, .58, .74):
            i = np.argmin(np.abs(np.abs(x)-f*w))
            if left < x[i] < right:
                a['rib'].box(x[i], (y[0]+y[-1])/2, sign*(d-.065), .21, y[-1]-y[0], .13)


def atrium(a, half, d, lo, hi):
    for side in (-1, 1):
        a['post'].box(side*(half+.06), (lo+hi)/2, 0, .18, hi-lo, 2*d-.13)
        a['glass'].box(side*(half-.055), (lo+hi)/2, 0, .065, hi-lo-.33, 2*d-.62)
        z = np.linspace(-d+.22, d-.22, 13)
        a['rail'].box(side*(half-.12), (lo+hi)/2, z, .155, hi-lo-.28, .085)
        for k in (.33, .67):
            a['rib'].box(side*(half-.095), lo+(hi-lo)*k, 0, .18, .104, 2*d-.5)
        # Splayed boxed header and return, recessed safety glass and top rail.
        a['rib'].box(0, hi-.22, side*(d-.16), 2*half+.1, .41, .33)
        a['rail'].box(0, lo+.19, side*(d-.19), 2*half+.1, .38, .354)
        a['glass'].box(0, lo+.91, side*(d-1.13), 2*half-.43, 1.26, .043)
        a['skin'].box(0, lo+1.58, side*(d-1.13), 2*half-.34, .081, .132)
        a['post'].box(np.linspace(-half+.32, half-.32, 17),
                      lo+.91, side*(d-1.19), .077, 1.3, .1)
        a['amber'].box(0, hi-.39, side*(d-1.35), 2*half-1.27, .06, .127)
    a['paving'].box(0, lo+.132, 0, 2*half-.21, .25, 2*d-.57)
    a['shade'].box(0, hi-.129, 0, 2*half-.24, .25, 2*d-.55)
    a['post'].box(np.linspace(-half+.66, half-.66, 25), hi-.296, 0, .16, .114, 2*d-1.1)


def entrance(a, half, d):
    # Tall recessed portal on the street, glazing returning into its sides.
    z = -d+2.05
    w = half-1.75
    h = LEVELS[6]
    a['foyer'].box(0, h*.5, z, 2*half, h, .23)
    a['post'].box(np.linspace(-half+.17, half-.17, 17), h*.5, z-.2, .11, h, .21)
    a['rib'].box(0, np.linspace(1., h-.2, 7), z-.212, 2*half, .14, .23)
    for sign in (-1, 1):
        a['skin'].box(sign*(half-.53), h/2, z-1.05, 1.05, h, 2.07)
        a['post'].box(sign*(half-.53)+np.linspace(-.45,.45,8), h/2, -d-.012, .042, h, .16)
        a['rail'].box(sign*4.1, 2.2, z-.6, .46, 4.4, 1.18)
        a['glass'].box(sign*2.05, 2, z-.35, 3.75, 3.97, .17)
        a['skin'].box(sign*.18, 2, z-.58, .082, 3.91, .4)
    a['rail'].box(0, 4.22, z-.61, 8.65, .55, 1.27)
    a['light'].box(0, 3.91, z-.69, 7.76, .049, .56)
    a['rib'].box(0, h-.32, z-1.14, 2*half, .64, 2.16)
    a['glass'].box(0, 5.82, z-3.72, w*2, .134, 7.31)
    x = np.linspace(-w, w, 9)
    a['rib'].box(x, 5.73, z-3.74, .138, .31, 7.4)
    a['rail'].box(0, 5.79, z-7.41, w*2, .22, .16)
    a['rib'].beams(lift(np.stack([x, x*0+z-.2], -1), 10.7),
                   lift(np.stack([x, x*0+z-7.3], -1), 5.91), .054, 6)


def build(q):
    a = model()
    axis = unit((q[1]-q[0])+(q[2]-q[3]))
    w = .25*((q[1]-q[0])+(q[2]-q[3])) @ axis
    d = .25*((q[2]-q[1])+(q[3]-q[0])) @ np.array([axis[1], -axis[0]])
    if not (49 < w < 53 and 9 < d < 11):
        raise ValueError('Daxiang blade has changed')
    w -= .09
    d -= .09
    half = w*.238
    finish(a, 'glass', (.62, .763, .88))
    finish(a, 'sky', (.45, .59, .67))
    finish(a, 'smoke', (.34, .44, .54))
    finish(a, 'office', (.57, .68, .77))
    a['cast'].box(0, -1.17, 0, 2*w, 2.86, d*2)
    for sign in (-1, 1):
        for left, right in ((-w, -half), (half, w)):
            windows(a, w, d, left, right, 0, 37, sign, int(left*17+sign*37))
        for bot, top in ((6 if sign < 0 else 0, GARDENS[0][0]), (14, 22), (25, 32), (35, 37)):
            windows(a, w, d, -half, half, bot, top, sign, 13+bot)
        for x in (-half, half, -w+.28, w-.28):
            a['skin'].box(x, 72.4, sign*(d-.19), .39, 144.8, .392)
            a['rib'].box(x, 72.4, sign*d, .125, 144.8, .157)
        # Narrow ends and perimeter frame.
        a['smoke'].box(sign*(w-.35), 72.4, 0, .41, 144.8, 2*d-.47)
        a['post'].box(sign*(w-.094), 72.4, np.linspace(-d+.4, d-.4, 16), .176, 144.8, .095)
        a['rib'].box(sign*(w-.11), LEVELS[1:-1], 0, .185, .22, 2*d-.64)
    for lower, upper in GARDENS:
        atrium(a, half, d, LEVELS[lower], LEVELS[upper])
    entrance(a, half, d)
    a['rail'].box(0, 145.14, 0, w*2, .7, d*2)
    a['shade'].box(0, 145.7, 0, w*2-1, .46, d*2-1)
    # Recess the roof behind the parapet rather than putting an equipment
    # block above it. The sign is present in the August 2025 ground view.
    for sign in (-1, 1):
        a['post'].box(0, 147.65, sign*(d-.26), w*2-.38, 4.74, .51)
        a['rib'].box(0, 149.89, sign*(d-.28), w*2, .22, .69)
        a['skin'].box(sign*(w-.105), 147.65, 0, .22, 4.7, d*2)
        a['rail'].box(np.linspace(-w+.78, w-.78, 49), 147.6, sign*(d-.52), .23, 4.42, .59)
        a['rail'].box(0, [146.76,148.26], sign*(d+.26), 76., .17, .55)
    letters(a, '山东高速大象国际中心', np.array([0., -d-.61]), [0., -1.], 147.52,
            4.17, pitch=1.35, finish='pearl', weight=.051)
    return place(a, axis, q.mean(0))


def podium(q):
    """Only the surveyed apron outside the blade. The lower floors are
    obscured by Jingang in the dated view, so this stays procedural."""
    p = ccw(q[[0, 1, 2, 5]])
    m = model()
    m['cast'].slab(Polygon(p).buffer(-.12), -2.6, .49)
    strip(m['glass'], p, [.4, 20.63], [-.36, -.36])
    for h in np.linspace(5.4, 20.3, 5):
        strip(m['rib'], p, [h-.75, h-.56, h, h+.09], [-.45, -.13, -.13, -.46])
    m['shade'].slab(Polygon(p).buffer(-.14), 20.39, 20.84)
    strip(m['rail'], p, [20.71, 21.4, 21.4, 20.71], [-.11, -.11, -.35, -.35])
    return m
