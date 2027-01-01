"""Dongfang Zhizun: paired deep bronze curtain walls and sunken roof wells."""
import numpy as np
from shapely.geometry import Polygon

from .profiles import (blades, ccw, finish, flat_jamb, lift, mapped, miters, model,
                       right, strip, unit)
from .curtain import aperture, apron, panes


def roof(a, q):
    # In the elevated night view the roof is light and continuous around
    # a dark central rectangle. Cut the well out of the slab for real.
    t = unit(q[2]-q[1])
    n = -right(t)
    c = (q[1]+q[2])*.5+n*20.3
    hole = np.array([c+i*t*11.53+j*n*6.51 for i, j in
                     [(-1, -1), (1, -1), (1, 1), (-1, 1)]])
    a['cast'].slab(Polygon(q, holes=[hole]), 73.65, 74.62)
    a['shade'].slab(hole, 71.58, 72.01)
    strip(a['rail'], hole, [71.95, 74.19, 74.87, 74.87, 74.62],
          [0, 0, 0, .19, .19])
    strip(a['post'], q, [73.66, 74.94, 74.94, 74.6], [.15, .15, -.24, -.24])
    strip(a['skin'], q, [74.84, 75., 75., 74.83], [.246, .246, -.32, -.32])
    blades(a['post'], c+n*np.linspace(-6.4, 6.4, 4)[:, None],
           n, 23.1, .18, 72., 74.05)
    blades(a['rail'], c+t*np.linspace(-11.4, 11.4, 8)[:, None],
           t, 12.76, .103, 72., 74.01)
    blades(a['post'], c+t*np.linspace(-11.27, 11.27, 75)[:, None],
           t, 12.63, .113, 72.08, 72.31)
    for shift in (-13.01, 13.01):
        blades(a['rib'], c+shift*t, n, .29, 27.4, 74.545, 74.68)


def build(q, wing):
    a = model()
    q = ccw(q)
    west = wing == 'nw'
    finish(a, 'skin', (.49, .49, .46))
    finish(a, 'post', (.225, .195, .178))
    finish(a, 'rail', (.081, .083, .087))
    finish(a, 'sand', (.592, .478, .383))
    finish(a, 'glass', (.296, .61, .618))
    finish(a, 'smoke', (.237, .456, .526))
    finish(a, 'office', (.265, .565, .584))
    finish(a, 'dusk', (.125, .192, .212))
    finish(a, 'cast', (.694, .738, .766))
    a['cast'].slab(q, -2.6, .42)
    # The facing recesses are on opposite sides, as on the source ways.
    sizes = [24, 30, 27, 24, 4, 4] if west else [27, 30, 22, 6, 6, 24]
    points = np.vstack([np.linspace(p, q[(i+1)%len(q)], sizes[i], endpoint=False)
                        for i, p in enumerate(q)])
    levels = np.r_[.42, np.linspace(5.55, 73.72, 22)]
    rng = np.random.default_rng(906 if west else 907)
    pane = rng.choice(['glass', 'smoke', 'office'], (22, len(points)), p=[.54, .34, .12])
    pane[0] = 'foyer'
    panes(a, points, levels, pane, spandrel=.82, backing='dusk',
          seam='rail', projection=.124, trim=.094)
    for i, p in enumerate(q):
        edge = q[(i+1)%len(q)] - p
        t = unit(edge)
        n = right(t)
        w = np.linalg.norm(edge)
        nums = sizes[i]
        pitch = w/nums
        mid = p+.5*edge
        south = i == (3 if west else 5)
        # Central vertical frames are set forward of the slab covers.
        stations = p + t*pitch*np.arange(1, nums)[:, None]
        blades(a['post'], stations+.08*n, n, .091, .217, .36, 73.93)
        idx = np.arange(1, nums)
        main = stations[idx%2==0]
        blades(a['post'], main+.24*n, n, .405, .58, 5.24, 74.7)
        blades(a['sand'], main+.545*n, n, .23, .088, 5.33, 74.69)
        blades(a['rib'], main+.52*n+.159*t, n, .044, .134, 5.41, 74.65)
        # Window transoms sit behind the piers and break at their edges.
        centres = (p+t*pitch*np.arange(1, nums-1, 2)[:, None])+.144*n
        y = levels[2:, None]-1.78
        flat_jamb(a['rail'], centres-t*pitch*.917, centres+t*pitch*.917, y, y+.075)
        for h in levels[2:-1]:
            blades(a['post'], mid+n*.183, n, w-.09, .235, h-.285, h+.034, cap=False)
        for h in (8.27, 27.75, 47.23, 66.7):
            if nums >= 8:
                blades(a['rail'], p+pitch*1.5*t+n*.143, n, pitch*.866, .212, h-1.39, h)
                for v in np.arange(h-1.36, h-.081, .152):
                    blades(a['post'], p+pitch*1.5*t+n*.267, n, pitch*.823, .096, v, v+.071)
        corner = miters(q)[i]
        if w > 11:
            blades(a['post'], p+.112*corner, unit(corner), 1.04, .74, .14, 74.88)
            blades(a['sand'], p+.44*unit(corner), unit(corner), .31, .207, 5.21, 74.97)
        # Ground floor shops face Yuelang, the larger entry faces Shixin.
        blades(a['post'], mid+.276*n, n, w-.05, .59, 4.47, 5.65)
        blades(a['sand'], mid+.576*n, n, w-.055, .11, 5.58, 5.71)
        if i == 1:
            blades(a['glass'], mid+1.58*n, n, w-.43, 2.57, 4.28, 4.43)
            blades(a['rail'], mid+2.82*n, n, w-.29, .19, 4.12, 4.48)
            blades(a['sand'], main+1.53*n, n, .115, 2.69, 4.17, 4.32)
            blades(a['post'], main[::2]+.195*n, n, .34, .48, .31, 4.55)
            blades(a['light'], main+2.41*n, n, .45, .13, 4.185, 4.242)
        if south:
            aperture(a, mid+n*.47, n, 8., 6.93, 3.85, .42, 'sand')
    roof(a, q)
    return a


def podium(q):
    cores = [mapped(i, 120.250232517, 30.238927975) for i in (581869906, 581869907)]
    a = apron(q, cores, 13.6, 3, 'smoke')
    for i in (3, 9):
        p, end = q[i:i+2]
        t = unit(end-p)
        n = -right(t)
        stations = np.linspace(p, end, 11)[1:-1]
        blades(a['post'], stations+.116*n, n, .156, .281, .32, 13.46)
        blades(a['sand'], stations[::2]+.249*n, n, .207, .294, .32, 13.42)
    return a
