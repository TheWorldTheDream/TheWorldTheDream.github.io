"""American Centre. Folded, glazed corner recesses and projecting ribbon fins.

MZA's 42 storeys / 182 m supersede the OSM apartment tag on the north-south
slab. T5 is the smaller, transverse building on the other side of the entrance.
"""
import numpy as np

from .efc import Building, Face
from .efc_live import BLOCKS
from .geometry import V, xyz, lin

HEIGHTS = {'T4': 182., 'T5': 108.}
LEVELS = {'T4': 42, 'T5': 25}


def plan(name):
    rx, rz = V(BLOCKS[name])*.5
    b = 2.13 if name == 'T4' else 1.87
    ring = V([[rx-b, rz], [b-rx, rz], [b-rx, rz-b], [-rx, rz-b],
              [-rx, b-rz], [b-rx, b-rz], [b-rx, -rz], [rx-b, -rz],
              [rx-b, b-rz], [rx, b-rz], [rx, rz-b], [rx-b, rz-b], [rx-b, rz]])
    return ring


def office(name):
    a = Building(name)
    rng = np.random.default_rng(644+int(name[1]))
    height = HEIGHTS[name]
    top = height - (8.8 if name == 'T4' else 6.2)
    rx, rz = V(BLOCKS[name])*.5
    b = 2.13 if name == 'T4' else 1.87
    ring = plan(name)
    a['cast'].slab(ring, -2.72, .46)
    a['post'].slab(ring, 10.37, 11.02)
    a['skin'].slab(ring, top-.1, top+.24)
    a['rail'].box(0, top+1.41, 0., 2*rx-8., 2.36, 2*rz-8.)
    a['rib'].box(0., top+2.67, 0., 2*rx-7.9, .32, 2*rz-7.9)
    a['post'].box(lin(5.-rx, rx-5., 18), top+2.97, 0., .32, .41, 2*rz-10.)
    a['sand'].box(0., 5.3, 0., rx, 10.89, rz)
    count = LEVELS[name]-2
    y = lin(11., top, count+1)
    step = y[1]-y[0]
    for side in (False, True):
        half, d = (rz-b, rx) if side else (rx-b, rz)
        for s in (-1, 1):
            f = Face(a, side, s, d)
            f.pane('foyer', -half, half, .44, 10.46, -1.14)
            f.bar('post', lin(-half, half, 19), 5.46, -1.04, .111, 10.23, .21)
            f.bar('rib', 0, V([3.83, 6.96, 10.13]), -1., half*2, .11, .23)
            f.bar('skin', lin(.55-half, half-.55, 6), 5.3, -.13, .73, 10.56, .89)
            f.bar('rib', 0., 4.36, .69, 12.44, .41, 4.84)
            f.bar('light', 0., 4.11, 2.85, 12.36, .113, .14)
            f.bar('rail', V([-4.8, 4.8]), 2.31, -1., .24, 3.91, .51)
            f.bar('glass', lin(-3.6, 3.6, 4), 2.22, -.82, 2.25, 3.58, .18)
            # Use paired blue glass returns. The fins finish short of the
            # inside corner, allowing the pier to remain legible in silhouette.
            for sign in (-1, 1):
                f.bar('dusk', sign*half, (height+10.9)/2, -b*.5, .22, height-10.9, b)
                f.bar('rail', sign*half, height*.5, -.084, .25, height, .29)
                f.bar('rib', sign*(half-.23), (top+11.)/2, .043, .15, top-11., .16)
                f.bar('smoke', sign*(half+.5*b), 5.42, -b, b, 10.1, .26)
                f.bar('rib', sign*half, y[:-1]+.63, -.5*b, .34, .19, b+.05)
            n = int(round((half*2)/1.44))
            spans = lin(-half, half, n+1)
            # High-transmission clear glazing between aluminium backpans.
            breaks = np.unique(np.r_[0, np.arange(2, n-1, 3), n]).astype(int)
            mats = rng.choice(['dusk', 'smoke', 'office', 'glass'], (count, len(breaks)-1),
                              p=[.32, .37, .115, .195])
            for key in ['dusk', 'smoke', 'office', 'glass']:
                i, j = np.where(mats == key)
                if len(i):
                    f.pane(key, spans[breaks[j]], spans[breaks[j+1]], y[i]+.86, y[i+1], 0.)
            f.bar('smoke', 0, y[:-1]+.43, -.018, 2*half, .936, .093)
            f.bar('rail', spans[1:-1], (11+top)/2, .047, .095, top-11., .125)
            f.bar('post', spans[2:-1:3], (11+top)/2, .126, .042, top-11., .062)
            f.bar('rail', 0., y[:-1]+.96, .231, 2*half-3.69, .144, .62)
            # Metal brackets clip the projecting fins to the mullions.
            # The flange and its web cast a real shadow under every sill.
            clips = spans[2:-2:6]
            f.bar('post', clips, y[:-1, None]+.756, .234, .087, .32, .45)
            f.bar('rib', clips, y[:-1, None]+.622, .217, .22, .07, .37)
            f.bar('rib', 0., y[:-1]+.92, .563, 2*half-3.71, .081, .075)
            f.bar('amber', 0., y[:-1]+.975, .635, 2*half-3.74, .145, .083)
            f.bar('post', 0., y[:-1]+step-.16, .098, 2*half, .17, .211)
            f.bar('post', 0., y[:-1]+step-.99, .038, 2*half, .068, .082)
            for level in ([13, 27] if name == 'T4' else [11]):
                f.bar('rail', 0., y[level]+2.1, .112, 2*half-3.4, 2.54, .09)
                f.bar('post', 0., y[level]+lin(1.22, 3.21, 10), .221, 2*half-3.43, .063, .17)
            # Crown sun screen and the lower service grille are both open
            # above the roof plate. No decorative solid black roof cap.
            f.pane('smoke', -half, half, top, height-2.28, -.41)
            f.bar('post', 0., V([top+.07, height-2.28, height-.26]), -.27, 2*half, .256, .47)
            cap = lin(-half+.13, half-.13, n*2+1)
            f.bar('post', cap, (top+height)/2, -.077, .156, height-top, .79)
            f.bar('light', cap, (top+height)/2, .36, .081, height-top-.23, .132)
            if not side:
                f.sign(s*(5.-half), height-2.77, .69, 2.67)
    return a
