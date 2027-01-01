"""EFC Australia Centre north apartment slab, T8.

The long side faces Chuangming Road. The north end has a recessed light
slot and two splayed cheeks. Use the west face of the actual source part,
not the adjoining retail footprint, for the louvre and window spacing.
"""
import numpy as np

from .efc import Building, Face
from .efc_live import BLOCKS
from .geometry import V, lin, xyz

W, D = V(BLOCKS['T8'])*.5
GLAZING = W-.39
HALF = D-.43
HEIGHT = 150.
SILL = 11.45
ROOF = 147.62
# 31 bands above the two lobby floors. The first two bands are behind
# the recessed north portico. The projecting lower wing meets the mall.
LEVELS = lin(SILL, ROOF, 32)
H = LEVELS[1]-LEVELS[0]
BASE = LEVELS[2]
SETBACK = LEVELS[10]


def lobby(a):
    a['cast'].box(0, -1.23, 0, W*2, 2.98, D*2)
    a['rail'].box(0, SILL-.38, .81, GLAZING*2, .76, 2*HALF-1.62)
    a['skin'].box(0., BASE-.2, 0., 2*W, .4, 2*D)
    a['post'].box(0., 5.5, .3, 13.6, 11., 45.)
    for side in (-1, 1):
        f = Face(a, True, side, GLAZING)
        f.bar('foyer', 0., 5.68, -1.45, 2*HALF-3.4, 11., .16)
        f.bar('post', lin(-HALF+1.7, HALF-1.7, 39), 5.66, -1.26, .12, 11.03, .26)
        f.bar('skin', lin(-27, 27, 7), 5.53, -.63, .67, 11.04, 1.3)
        f.bar('sand', 0., 5.86, -1.02, 2*HALF-3.36, .29, .95)
        f = Face(a, False, side, HALF)
        f.bar('foyer', 0., 5.66, -1.62, 20.5, 11., .18)
        f.bar('rail', lin(-10.1, 10.1, 13), 5.6, -1.46, .12, 10.76, .24)
        f.bar('skin', 0., 6.24, -1.16, 20.5, .41, 1.14)
        f.bar('led', 0., 6.11, -.57, 20.43, .086, .09)
        # Entry glazing and inset door frame.
        f.bar('glass', 0., 2.44, -1.34, 6.8, 4.29, .15)
        f.bar('sand', lin(-3.41, 3.41, 5), 2.44, -1.19, .087, 4.27, .16)
        f.bar('post', 0., 4.64, -.99, 7.06, .22, .89)
        f.bar('light', 0., 4.53, -.54, 6.88, .047, .04)
        f.bar('sand', V([-.146, .146]), 1.83, -.97, .046, 1.31, .076)
        f.bar('sand', V([-.146, .146])[:, None], V([1.31, 2.35]), -1.08, .05, .055, .2)
        f.bar('rib', 0., .269, -1.08, 7.43, .073, .96)
        f.bar('post', V([-10.15, 10.15]), 5.58, -1.55, .33, 11.04, .49)
    # In the north-facing photograph the metal screen is lifted well
    # above the lobby. The two side supports are visible under its ends.
    f = Face(a, False, -1, HALF)
    f.bar('dusk', 0., (BASE+SILL)/2, -1.84, 23.38, BASE-SILL, .19)
    f.bar('post', lin(-11.6, 11.6, 14), (BASE+SILL)/2, -1.65, .13, BASE-SILL, .21)
    f.bar('rail', 0., LEVELS[1], -1.56, 23.34, .59, .41)
    for sign in (-1, 1):
        a['skin'].beams(xyz(sign*9.32, .19, -31.24), xyz(sign*10.73, BASE, -31.52), .89)
        a['amber'].beams(xyz(sign*9.34, .31, -31.92), xyz(sign*10.75, BASE-.36, -32.21), .069)
        # The soffit extends out to meet the sides of the window wall.
        a['post'].box(sign*10.74, SILL-.34, -31.51, 2.46, .71, 1.84)
        # Reveal just behind the north overhang closes the two outer returns.
        f.bar('rail', sign*(GLAZING-.12), (BASE+SILL)/2, -.97, .27, BASE-SILL, 1.98)


def screen(a):
    """Metal returns around a dark central slot, forking at the roof."""
    f = Face(a, False, -1, HALF)
    f.bar('dusk', 0., (BASE+149.73)/2, -.47, 2*GLAZING, 149.73-BASE, .23)
    f.bar('rib', 0., LEVELS[3:-1], -.27, 2.24, .079, .15)
    f.bar('post', V([-.54, .54]), 81.21, -.31, .08, 121.6, .13)
    rise = lin(0, 1, 25)
    breadth = np.r_[1.01, 1.01+10.81*rise**2.04]
    heights = np.r_[BASE, 140.71+9.23*rise]
    for s in (-1, 1):
        # Each leaf is folded back at both edges. Keep the inner slot
        # recessed behind its returns rather than drawing a Y on a flat cap.
        x = s*breadth
        edge = s*11.985
        outer = np.full_like(x, edge)
        left, right = (x, outer) if s > 0 else (outer, x)
        a['pearl'].panels(f.pt(left[:-1], heights[:-1], .33),
                          f.pt(right[:-1], heights[:-1], .33),
                          f.pt(right[1:], heights[1:], .33),
                          f.pt(left[1:], heights[1:], .33))
        a['skin'].panels(f.pt(x[:-1], heights[:-1], -.44), f.pt(x[:-1], heights[:-1], .33),
                         f.pt(x[1:], heights[1:], .33), f.pt(x[1:], heights[1:], -.44),
                         reverse=s < 0)
        a['skin'].panels(f.pt(edge, BASE, -.38), f.pt(edge, BASE, .33),
                         f.pt(edge, 149.93, .33), f.pt(edge, 149.93, -.38), reverse=s > 0)
        # A narrow bronze channel and its concealed warm line.
        a['sand'].tube(f.pt(x, heights, .303), .133, axis=V([0., 0., 1.]))
        a['gold'].tube(f.pt(x, heights, .483), .133, axis=V([0., 0., 1.]))
        joints = lin(1.85, 11.54, 14)
        top = 140.68+9.23*((joints-1.01)/10.81)**(1/2.04)
        f.bar('skin', s*joints, (top+BASE)/2., .34, .049, top-BASE, .043)
        f.bar('rib', s*6.49, BASE+.041, .291, 10.97, .098, .125)


def rooms(f, start, end, floors, rng, count):
    """Pairs of recessed lights and thin horizontal vents behind each head."""
    xs = lin(start, end, count+1)
    clear = np.arange(0, count, 2)
    width, mid = end-start, (start+end)/2.
    finishes = rng.choice(['smoke','office','glass','dusk'], (len(floors), len(clear)),
                          p=[.46,.089,.30,.151])
    for key in ('smoke','office','glass','dusk'):
        row, col = np.where(finishes == key)
        if len(row):
            lo = floors[row]
            i = clear[col]
            f.pane(key, xs[i], xs[i+2], lo+.72, lo+H-.21, 0.)
    f.bar('post', xs[1:-1], (floors[0]+floors[-1]+H)/2, .044,
          .067, len(floors)*H, .133)
    f.bar('rib', mid, floors+.34, .074, width, .83, .181)
    f.bar('pearl', mid, floors+.712, .151, width, .09, .28)
    f.bar('skin', mid, floors+H-.152, .151, width, .258, .34)
    f.bar('post', mid, floors+H-1.17, .083, width, .06, .14)
    # Short opening sashes visible a little below the silver floor strip.
    latches = rng.random(finishes.shape) < .32
    row, col = np.where(latches)
    i = clear[col]
    f.bar('rail', (xs[i]+xs[i+1])*.5, floors[row]+H-.422, .07,
          xs[i+1]-xs[i]-.081, .35, .13)
    f.bar('post', (xs[i]+xs[i+1])*.5, floors[row]+H-.606, .137,
          xs[i+1]-xs[i]-.061, .083, .231)


def louvres(f, floors):
    # Six blades and a darker plenum between the paired vertical stacks.
    # The dark bed continues across the mechanical gap behind the fins.
    f.bar('rail', 0., floors+H*.5, -.035, 11.4, H, .15)
    f.bar('post', lin(-5.5, 5.5, 8), (floors[0]+floors[-1]+H)*.5,
          .078, .073, len(floors)*H, .117)
    blade_y = floors[:, None]+lin(.43, H-.92, 6)
    f.bar('rib', 0., blade_y, .221, 11.39, .118, .344)
    f.bar('skin', 0., floors+.031, .146, 11.41, .25, .43)
    f.bar('rib', 0., floors+H-.62, .12, 11.41, .101, .29)


def elevation(a, side, floors, setback=0):
    f = Face(a, True, side, GLAZING+setback)
    rng = np.random.default_rng(1527147976+side+int(100*setback))
    top, bottom = floors[-1]+H, floors[0]
    half = HALF if not setback else HALF-1.24
    for start, end, count in [(-half+.31,-10.98,16),(-10.6,-5.68,4),
                              (5.68,10.6,4),(10.98,half-.31,16)]:
        rooms(f, start, end, floors, rng, count)
    louvres(f, floors)
    for u in [-half+.17, -10.8, 10.8, half-.17]:
        f.bar('post', u, (top+bottom)/2., .06, .56, top-bottom, .21)
        f.bar('pearl', u, (top+bottom)/2., .326, .35, top-bottom, .56)
        f.bar('rib', u, (top+bottom)/2., .62, .111, top-bottom, .061)


def head(a):
    mid = (ROOF+149.84)*.5
    a['post'].box(0., ROOF-.13, 0., 2*GLAZING, .28, 2*HALF)
    for s in (-1, 1):
        f = Face(a, True, s, GLAZING)
        f.bar('smoke', 0, mid, -.06, HALF*2, 149.84-ROOF, .17)
        f.bar('rib', lin(-32., 32., 51), mid, .093, .085, 149.84-ROOF, .24)
        f.bar('skin', 0., 149.9, .04, 2*HALF, .2, .56)
        f.bar('sand', 0., ROOF+.074, .27, 2*HALF, .25, .29)
        if s < 0:
            f.bar('sand', 0., ROOF-2.16, .13, 64.8, 4.37, .13)
            f.bar('gold', 0., ROOF-2.16, .214, 64.75, 4.3, .07)
            f.bar('post', lin(-31.8,31.8,45), ROOF-2.16, .319, .09, 4.31, .16)
            f.bar('dusk', -24., ROOF-2.26, .433, 15.36, 3.93, .25)
            f.sign(-24., ROOF-2.18, .692, 2.83)
            f.bar('gold', 0., ROOF-4.44, .5, 64.53, .184, .14)
            f.bar('gold', 32.24, (ROOF+SETBACK)/2, .715, .246, ROOF-SETBACK, .143)
        f.bar('led', 0., 149.883, .33, 2*HALF, .15, .066)
    # Low-services penthouse hidden by the ventilated rooftop screen.
    a['rib'].box(0., 148.46, .2, 8., 1.56, 22.)
    a['rail'].box(V([-6., 6.]), 147.94, 0., 2.8, .58, 33.)
    for s in (-1, 1):
        a['skin'].box(s*6., 148.32, lin(-15.66, 15.66, 13), 2.45, .28, 1.92)
        a['post'].box(s*6., 148.49, lin(-16., 16., 52), 2.11, .077, .107)
        a['smoke'].box(0., 148.93, s*21., 8.64, .55, 7.8)
        a['skin'].box(lin(-4., 4., 13), 149.28, s*21., .086, .15, 7.94)


def north():
    a = Building('T8')
    lobby(a)
    screen(a)
    elevation(a, 1, LEVELS[:-1])
    elevation(a, -1, LEVELS[:2])
    elevation(a, -1, LEVELS[2:10], 3.73)
    elevation(a, -1, LEVELS[10:-1])
    # Eight courses over the retail apron project toward Chuangming Road.
    for y in (BASE, SETBACK):
        a['skin'].box(-GLAZING-1.876, y-.08, 0., 4.19, .29, 2*(HALF-1.17))
    for s in (-1, 1):
        f = Face(a, False, s, HALF-1.24)
        f.bar('smoke', -GLAZING-1.84 if s>0 else GLAZING+1.84,
              (SETBACK+BASE)/2, -.13, 3.79, SETBACK-BASE, .28)
        f.bar('rib', -s*(GLAZING+1.84), LEVELS[2:11], .041, 3.87, .22, .24)
        # Close the narrow return where the wing steps in from each end.
        Face(a, True, -1, GLAZING).bar('rail', s*(HALF-.62), (SETBACK+BASE)*.5,
                                       -.074, 1.33, SETBACK-BASE, .23)
    south = Face(a, False, 1, HALF)
    rooms(south, -GLAZING, GLAZING, LEVELS[:-1], np.random.default_rng(641923496), 16)
    south.bar('skin', V([-11.51,11.51]), 80.47, .149, .35, 138.05, .41)
    south.bar('post', 0., 148.73, -.05, 23.36, 2.24, .17)
    south.bar('skin', lin(-11.4,11.4,23), 148.73, .084, .081, 2.31, .22)
    head(a)
    return a
