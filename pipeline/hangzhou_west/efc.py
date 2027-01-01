"""EFC UK Centre T2 and T6. Local grid along Xiangwang Street.

Foster elevations / typical plan: a stepped 54 x 42 m envelope. The two
long sides have five structural bays, the short ones three. The window
of the winter garden is continuous across two floors on the latter.
"""
import math

import numpy as np

from .geometry import Assembly, V, LocalENU, xyz, lift, lin

GRID = LocalENU(119.997, 30.283)
GRID_ANGLE = 10.
DATUM = 5.
# OSM minimum-area-rectangle centre, direction of the long frontage.
# Retain the independent surveyed-map axes, not the relation's centroid.
SITES = {
    'T6': (-45.383, 38.803, 10.72, 641923497),
    'T2': (95.079, 40.686, 9.551, 641923475),
    'T7': (-135.933, 1.241, 12.388, 641923496),
    'T8': (-115.854, -77.922, 11.359, 1527147976),
    'T4': (85.001, -67.907, 8.445, 641923474),
    'T5': (149.222, -110.407, 15.57, 641923473),
    'T3': (161.503, -44.202, 17.218, 641923476),
    'T1': (165.213, 19.918, 5.58, 641923484),
    'live': (0., 0., GRID_ANGLE, 20827685),
}


def rotation(angle):
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return V([[c, 0., -s], [0., 1., 0.], [s, 0., c]])


def wgs(name):
    x, z, _, _ = SITES[name]
    dx, _, dz = xyz(x, 0, z) @ rotation(GRID_ANGLE)
    return [round(float(GRID.lon0 + dx/GRID.m_per_lon), 9),
            round(float(GRID.lat0 - dz/GRID.m_per_lat), 9)]


def place(name, footprint):
    x, z, ang, _ = SITES[name]
    return (lift(V(footprint), 0) @ rotation(ang-GRID_ANGLE))[:, [0, 2]] + [x, z]


class Building(Assembly):
    def __init__(self, name):
        super().__init__()
        self.angle = SITES[name][2]

    def export(self, path, debug=False):
        return super().export(path, debug, rotation=rotation(self.angle))


# Plan corners are rebated on the narrow elevation. Long bronze-dark reveals
# and inset corner louvres remain visible all the way to the crown.
PLAN = V([[21.8, 21.], [-21.8, 21.], [-21.8, 18.8], [-27., 18.8],
          [-27., -18.8], [-21.8, -18.8], [-21.8, -21.], [21.8, -21.],
          [21.8, -18.8], [27., -18.8], [27., 18.8], [21.8, 18.8], [21.8, 21.]])
Y0 = 16.
STEP = 4.2
TOP = Y0+44*STEP
LEVELS = Y0 + np.arange(44)*STEP
MECH = [11, 27]


class Face:
    """Coordinates u right as viewed from outside, d out from the glass."""
    def __init__(self, asset, side, sign, offset):
        self.a, self.side, self.s, self.offset = asset, side, sign, offset

    def pt(self, u, y, d):
        z = self.s*(self.offset + d)
        return xyz(z, y, -self.s*u) if self.side else xyz(self.s*u, y, z)

    def bar(self, mat, u, y, d, w, h, depth):
        p = self.pt(u, y, d)
        w, depth = (depth, w) if self.side else (w, depth)
        self.a[mat].box(*np.moveaxis(p, -1, 0), w, h, depth)

    def pane(self, mat, u0, u1, y0, y1, d):
        self.a[mat].panels(self.pt(u0, y0, d), self.pt(u1, y0, d),
                          self.pt(u1, y1, d), self.pt(u0, y1, d))

    def sign(self, u, y, d, h):
        """Three separate fabricated E F C channel letters."""
        for j in range(3):
            x = u + (j-1)*1.31*h
            self.bar('light', x-.455*h, y, d, .18*h, h, .18)
            for q in (1, 0, -1):
                if (j == 1 and q == -1) or (j == 2 and q == 0):
                    continue
                w = (.76 if q == 0 else .91)*h
                self.bar('light', x-.365*h+.5*w, y+q*.405*h, d, w, .19*h, .18)
            if j == 2:
                self.bar('light', x+.455*h, y+V([-.28, .28])*h, d, .18*h, .06*h, .18)

    def ribbon(self, lo, hi, bays, rng, garden=False):
        """Floor-height backpan, recessed vision glass, proud cap and return."""
        width, mid = hi-lo, (lo+hi)/2
        divs = lin(lo, hi, bays+1)
        y = LEVELS
        if garden:
            # The middle bay on the side elevation has uninterrupted glazing.
            self.pane('glass', lo, hi, Y0, TOP, 0.)
            self.bar('post', divs[1:-1], (Y0+TOP)/2, .035, .064, TOP-Y0, .09)
            self.bar('rib', mid, y[1:], .052, width, .11, .107)
            self.bar('smoke', mid, np.delete(y, [*MECH, 17, 33])+.55, .011,
                     width-.06, .96, .025)
            for i in MECH:
                self.bar('rail', mid, y[i]+2.1, .03, width, 4.17, .11)
                self.bar('post', mid, y[i]+lin(.15, 4.05, 16), .123, width, .075, .118)
            return

        # Occupancy is grouped into spans of offices. The front of each
        # window is a true recess behind the sill, head and transoms.
        segments = np.unique(np.r_[0, np.arange(3, bays-1, 3), bays]).astype(int)
        finishes = rng.choice(['dusk', 'smoke', 'glass', 'office'], (44, len(segments)-1),
                              p=[.25, .43, .16, .16])
        finishes[MECH] = 'dusk'
        for key in ('glass', 'smoke', 'dusk', 'office'):
            row, col = np.where(finishes == key)
            if len(row):
                self.pane(key, divs[segments[col]], divs[segments[col+1]],
                          y[row]+.95, y[row]+STEP-.12, 0)
        self.bar('rail', mid, y+.44, .045, width, 1.14, .24)
        self.bar('post', mid, y+1., .2, width, .145, .38)
        self.bar('rib', mid, y+STEP-.155, .185, width, .135, .46)
        self.bar('amber', mid, y+STEP-.153, .454, width, .167, .079)
        self.bar('post', divs[1:-1], (TOP+Y0)/2, .038, .07, TOP-Y0, .11)
        # Discreet opening lights behind the upper band.
        self.bar('rail', mid, y+3.45, .056, width, .059, .119)
        self.bar('post', mid, y[MECH, None]+lin(1.18, 3.87, 10), .19,
                 width, .098, .21)

    def crown(self, width, count):
        # Independent thin blades above the parapet, not an opaque lid.
        self.pane('dusk', -width/2, width/2, TOP, 214.65, -.43)
        self.pane('office', -width/2, width/2, TOP+.27, 214.4, -.40)
        self.bar('rail', 0, V([TOP+.2, 209., 213.9, 219.35]), -.29, width, .27, .47)
        f = lin(-width/2+.25, width/2-.25, count)
        self.bar('post', f, (TOP+219.8)/2, -.01, .2, 219.8-TOP, .73)
        self.bar('skin', f, (TOP+219.8)/2, .36, .12, 219.8-TOP, .082)
        self.bar('light', f, (TOP+215.)/2, .444, .135, 215.-TOP, .078)
        self.bar('rib', 0, 219.66, -.02, width, .22, .42)


def twin_entry(a):
    """Tall clear lobby nested within a line of exposed steel columns."""
    a['cast'].slab(PLAN, -2.75, .32)
    a['post'].slab(PLAN, 15.25, Y0-.05)
    a['skin'].slab(PLAN, 15.03, 15.27)
    a['sand'].box(0, 7., 0, 32.9, 15.8, 14.8)
    for s in (-1, 1):
        for side in (False, True):
            w, d = (33.5, 23.9) if side else (47.8, 16.75)
            f = Face(a, side, s, d)
            f.pane('foyer', -w/2, w/2, .3, 15.09, 0.)
            f.bar('post', lin(-w/2, w/2, 21 if side else 29), 7.65, .086, .084, 14.8, .195)
            f.bar('rib', 0, V([3.68, 7.12, 10.51, 13.96]), .095, w, .106, .16)
            f.bar('skin', lin(-12.6, 12.6, 4) if side else lin(-21.25, 21.25, 6),
                  7.75, 2.43 if side else 2.95, 1.24, 15.2, 1.25)
            if side:
                continue
            f.bar('pearl', lin(-21.25, 21.25, 6), 7.7, 3.61, .93, 14.98, .1)
            for x in (-5., 0., 5.):
                f.bar('sand', x, 3.7, .38, 4.2, .35, .9)
                f.bar('glass', x, 1.98, .41, 4.01, 3.34, .21)
                f.bar('rib', x+V([-2., 0., 2.]), 2., .58, .12, 3.46, .15)
                f.bar('light', x, 3.496, .68, 3.93, .065, .14)
            f.bar('skin', 0., 4.12, 2.9, 16., .16, 5.4)
            f.bar('rail', lin(-8., 8., 9), 4.02, 2.9, .11, .19, 5.46)
    a['light'].box(lin(-20, 20, 11), 14.96, 18.37, .14, .14, 4.91)


def twin(name):
    a = Building(name)
    rng = np.random.default_rng(206 if name == 'T6' else 202)
    twin_entry(a)
    # Side elevations. The elevations have a different mullion count from
    # the 44 m south ribbon. The four 5.2 m returns contain the sun blades.
    for sign in (-1, 1):
        f = Face(a, False, sign, 21.)
        f.ribbon(-21.52, 21.52, 30, rng)
        f.crown(43.34, 33)
        f.sign(-11.7, 216.5, .76, 3.63)
        for u in (-1, 1):
            f.bar('skin', u*21.8, 117.5, -.41, 1.22, 205, 2.4)
            f.bar('pearl', u*21.8, 117.5, .847, .66, 205, .18)
            f.bar('led', u*21.95, 117.5, .988, .185, 205, .123)
            f.bar('rail', u*24.51, 108., -2.37, 4.74, 185.2, .41)
            # Folded corner blades terminate inside the two main piers.
            # Two faces per blade suffice, with no hidden end caps.
            levels = np.arange(16., 200.5, .46)
            x = u*24.51
            a['rib'].surface(np.stack([
                np.stack([f.pt(x-2.19, levels+dy, d), f.pt(x+2.19, levels+dy, d)], axis=1)
                for dy, d in ((.13, -2.31), (0, -1.97), (-.08, -1.97))], axis=1))
            f.bar('post', u*24.51, LEVELS+.09, -1.88, 4.77, .22, .39)
            f.bar('skin', u*24.51, V([TOP, 210.82, 217.6]), -2.08, 4.81, .17, .48)
        side = Face(a, True, sign, 27.)
        side.ribbon(-18.7, -6.34, 8, rng)
        side.ribbon(6.34, 18.7, 8, rng)
        side.ribbon(-6.34, 6.34, 8, rng, garden=True)
        side.crown(37.52, 28)
        side.bar('post', V([-6.34, 6.34]), 117.5, .2, .69, 205, .88)
        side.bar('skin', V([-6.34, 6.34]), 117.5, .671, .38, 205, .096)
        side.bar('skin', V([-18.78, 18.78]), 117.38, .04, .65, 204.96, .84)
        side.bar('led', V([-18.83, 18.83]), 117.38, .493, .108, 204.96, .086)
    # The screen is hollow at its top. Plant is set behind the crown, below
    # the plane of the upper tie. Closed roof below the fins for aerial views.
    a['rail'].slab(PLAN, TOP-.16, TOP+.17)
    a['post'].box(0, 207.64, 0, 43.15, 14.95, 34.85)
    a['rib'].box(0, 215.15, 0, 43.29, .24, 35.16)
    a['rail'].box(0, 215.35, 0, 32.4, .28, 14.8)
    a['skin'].box(lin(-15.8, 15.8, 27), 215.54, 0, .18, .18, 14.96)
    for s in (-1, 1):
        a['rib'].box(0, 215.5, 16.68*s, 42.83, .83, .31)
        a['post'].box(24.*s, 213.72, 0, 5.11, .56, 36.94)
        a['rib'].box(lin(-18.75, 18.75, 9), 215.64, s*12., 2.6, .97, 4.1)
    return a


# T7 height is an estimate (43 reported levels, checked against the 220 m
# towers from the south). It is not a second copy of the office tower.
T7_H = 175.5
T7_PLAN = V([[x, z] for x, z in ((41.82, 12.33), (-41.82, 12.33),
                                 (-41.82, -12.33), (41.82, -12.33))])


def australia():
    """T7, four residential ribbons separated by paired full-height piers."""
    a = Building('T7')
    rng = np.random.default_rng(641923496)
    a['cast'].slab(T7_PLAN, -2.72, .34)
    a['rail'].slab(T7_PLAN, 10.8, 11.92)
    a['rib'].slab(T7_PLAN, 176.85, 177.41)
    a['post'].box(0., 177.78, -1.6, 58.6, 1.12, 11.)
    a['rib'].box(lin(-27.8, 27.8, 41), 178.45, -1.6, .24, .56, 11.21)
    a['skin'].box(lin(-32., 32., 9), 177.99, 7.83, 5.3, 1.15, 3.25)
    h = (177.-11.9)/41
    floors = 11.9+np.arange(41)*h
    for sign in (-1, 1):
        f = Face(a, False, sign, 12.33)
        f.bar('foyer', 0, 5.63, -2.33, 80., 10.84, .5)
        f.bar('post', lin(-39.55, 39.55, 46), 5.72, -1.96, .12, 10.7, .26)
        f.bar('skin', lin(-40., 40., 11), 5.6, -.6, 1.04, 10.88, 1.31)
        f.bar('sand', 0., 5.43, -.4, 83.71, .44, 2.54)
        f.bar('skin', 0., 11.19, -.02, 83.72, .61, .42)
        f.bar('rib', lin(-41.8, 41.8, 45), 94.39, .057, .074, 165., .21)
        # A broad, cool silver residential front with a shallow return at
        # the edge of each room. Keep continuous sills across every bay.
        for j in range(4):
            center = (j-1.5)*20.48
            l, r = center-9.71, center+9.71
            xs = lin(l, r, 11)
            division = lin(l, r, 6)
            finishes = rng.choice(['smoke', 'office', 'glass', 'dusk'], (41, 5),
                                  p=[.41, .135, .32, .135])
            for mat in ('smoke', 'office', 'glass', 'dusk'):
                a0, b0 = np.where(finishes == mat)
                f.pane(mat, division[b0], division[b0+1], floors[a0]+.87, floors[a0]+h, 0.)
            f.bar('rib', center, floors+.42, .042, 20.48, .948, .18)
            f.bar('pearl', center, floors+.85, .194, 20.48, .104, .32)
            f.bar('post', center, floors+h-.161, .112, 20.48, .176, .36)
            f.bar('rib', center, floors+h-1.01, .081, 20.48, .089, .15)
            f.bar('post', xs[1:-1], 94.37, .036, .084, 165., .16)
            f.bar('skin', xs[2:-1:2], 94.37, .125, .09, 165., .16)
            f.bar('smoke', center, 178.07, -.41, 20., 2.32, .27)
            f.bar('skin', xs, 178.07, -.14, .09, 2.38, .19)
            f.bar('skin', center, 179.19, -.19, 20.46, .19, .45)
        x0 = lin(-40.96, 40.96, 5)
        f.bar('rail', x0, 95.51, .164, 1.32, 168., .64)
        f.bar('skin', x0, 95.52, .472, .95, 168.57, .86)
        for side in (-1, 1):
            f.bar('pearl', x0+side*.55, 95.5, .699, .23, 169., .97)
            f.bar('led', x0+side*.55, 95.5, 1.2, .099, 169., .081)
        end = Face(a, True, sign, 41.82)
        end.bar('foyer', 0., 5.56, -1.64, 20., 10.74, .18)
        end.bar('skin', lin(-10., 10., 6), 5.62, -.86, .49, 10.81, .87)
        end.bar('cast', 0., 95.24, -.27, 24.64, 167.44, .54)
        end.bar('dusk', 0., 95.13, .016, 8.22, 167.2, .14)
        end.bar('smoke', V([-7.6, 7.6]), 95.13, .021, 1.98, 167.21, .13)
        end.bar('rib', 0., floors+.47, .115, 17.21, .45, .13)
        end.bar('skin', lin(-11., 11., 13), 95.22, .15, .124, 167.56, .23)
        end.bar('pearl', V([-11.89, 11.89]), 95.17, .084, .89, 168., .34)
        end.sign(0., 174.81, .6, 2.7)
    # Fit the roof to the relative height of T7 in the northern 115 mm
    # view. Only the 41 repeating floors above the two-storey base change.
    for layer in a.layers.values():
        for points in layer.positions:
            y = points[:, 1]
            y -= (180.-T7_H)*np.clip((y-11.9)/(177.-11.9), 0., 1.)
    return a
