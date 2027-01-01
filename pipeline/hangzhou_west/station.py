"""Main hall and Cloud Valley. See roof.py and the adjoining rail deck."""
import numpy as np

from .geometry import Assembly, V, TAU, UP, xyz, lift, lin, unit, rounded_rect
from .roof import top, build_roof

# Original single-stroke setting-out for the four raised characters 杭州西站.
# Coordinates run from upper left to lower right in each ten-unit sign box.
GLYPHS = [
    [[(.1, 2.8), (4.15, 2.8)], [(2.3, .15), (2.3, 9.88)], [(2.2, 3.), (.98, 5.98), (.02, 7.31)],
     [(2.35, 3.77), (4.1, 5.41)], [(5.83, .18), (6.8, 1.67)], [(4.0, 2.22), (9.93, 2.22)],
     [(3.22, 9.68), (4.9, 7.89), (5.22, 6.5), (5.22, 4.34), (7.93, 4.34), (7.93, 8.71),
      (8.25, 9.19), (9.38, 9.19), (9.8, 7.45)]],
    [[(1.17, 3.), (.32, 6.1)], [(2.7, .32), (2.7, 5.15), (2.44, 7.12), (1.09, 9.76)],
     [(3.55, 3.09), (4.63, 5.91)], [(5.92, .61), (5.92, 9.15)],
     [(6.91, 3.04), (8.08, 5.99)], [(9.15, .15), (9.15, 9.82)]],
    [[(.12, .94), (9.88, .94)], [(1., 9.77), (1., 3.23), (9.02, 3.23), (9.02, 9.77)],
     [(3.74, .91), (3.74, 4.05), (3.48, 5.6), (2.01, 7.04)],
     [(6.13, .90), (6.13, 5.53), (6.52, 6.28), (7.64, 6.28), (8., 5.47)], [(1., 8.84), (9., 8.84)]],
    [[(1.44, .30), (2.53, 1.84)], [(.03, 2.73), (4.4, 2.73)], [(.83, 3.8), (1.63, 7.38)],
     [(3.74, 3.65), (2.82, 7.95)], [(.03, 8.92), (4.56, 7.77)], [(6.56, .1), (6.56, 5.13)],
     [(6.57, 2.48), (9.91, 2.48)], [(5.03, 9.84), (5.03, 5.17), (9.13, 5.17), (9.13, 9.84)],
     [(5.03, 9.07), (9.13, 9.07)]]]


def sign(m, centre, normal, size):
    """Folded red channel letters, correct reading direction at both ends."""
    n = V(normal, float)
    u = np.cross(UP, n)
    a, b = [], []
    for i, glyph in enumerate(GLYPHS):
        for stroke in glyph:
            xy = V(stroke)-5.
            p = V(centre)+size*((1.20*(i-1.5) + xy[:, :1]*.1)*u - .1*xy[:, 1:]*UP)
            a.extend(p[:-1])
            b.extend(p[1:])
    a, b = V(a), V(b)
    tangent = unit(b-a)
    span = .042*size*np.cross(n, tangent)
    a, b = a-.031*size*tangent, b+.031*size*tangent
    face = np.stack([a-span, b-span, b+span, a+span, a-span], axis=1)
    m['red'].surface(np.stack([face-.055*size*n, face], axis=1))
    # Merge joins into a single surface per character to avoid z-fighting.
    import shapely as sh
    rings = sh.polygons((face-V(centre)) @ V([u, UP]).T)
    union = sh.union_all(rings)
    triangles = sh.get_parts(sh.constrained_delaunay_triangles(union))
    pts = sh.get_coordinates(triangles).reshape(-1, 4, 2)[:, :3].reshape(-1, 2)
    p = V(centre) + pts @ V([u, UP])
    f = np.arange(len(pts)).reshape(-1, 3)
    order = ~sh.is_ccw(sh.get_exterior_ring(triangles))
    f[order] = f[order, ::-1]
    m['red'].add_mesh(p, f, uv=pts)


def end_wall(m, sz):
    # Cloud Hall terminates behind the eave, leaving a deep sheltered plaza.
    z = sz*(143.+sz*5.)
    x = lin(-94., 94., 85)
    ceiling = top(x, z)-3.5
    m['foyer'].surface([xyz(x, 24., z), xyz(x, ceiling, z)], sz < 0)
    y = ceiling[::3]
    m['pearl'].beams(xyz(x[::3], 23.7, z+.48*sz), xyz(x[::3], y-.15, z+.48*sz), .43, 8)
    m['post'].box(x, (ceiling+24.)*.5, z+.12*sz, .128, ceiling-24., .27)
    for level in (26., 28.1, 30.2, 32.3, 34.4, 36.5):
        h = np.minimum(ceiling-.17, level)
        m['rib'].surface([xyz(x, h, z+.29*sz), xyz(x, h+.122, z+.29*sz)], sz < 0)
    m['shade'].box(0., 21.25, z, 188.7, 4.68, 2.3)
    m['pearl'].box(0., 23.76, z+sz*1.2, 190., 1.13, 4.4)
    m['glass'].box(0., 15.05, z-.78*sz, 186.9, 9.1, 2.6)
    m['rib'].box(lin(-92., 92., 55), 15., z+.78*sz, .20, 9.14, .65)
    # Platform-side screen and two stacked porticoes over the arrival hall.
    m['cast'].box(0., 10.6, z-2.8*sz, 190., 1.93, 13.4)
    m['smoke'].box(0., 4.25, z-2.7*sz, 167., 10.50, 8.)
    m['pearl'].box(lin(-89., 89., 23), 4.6, z+sz*2.7, 1., 10.6, 1.)
    m['post'].box(lin(-82., 82., 77), 4.97, z+sz*1.5, .16, 9.70, .32)
    m['pearl'].box(0, 10.78, z+sz*5.65, 150., .89, 5.)
    m['light'].box(0, 10.60, z+sz*8.16, 149.7, .17, .135)
    m['pearl'].box(0., 9.94, z+sz*8.65, 64., 1.16, 10.2)
    m['light'].box(0., 9.95, z+sz*13.79, 63.8, .15, .16)
    m['foyer'].box(0., 5.14, z+sz*4.85, 54., 8.48, 4.60)
    m['post'].box(lin(-27., 27., 25), 5., z+sz*7.36, .16, 8.89, .32)
    # Recessed paired doors, raised transoms, projecting mullions and a
    # non-illuminated kick plate. No baked door or window textures.
    for h in (3.53, 4.43, 6.67, 8.87):
        m['rib'].box(0., h, z+sz*7.34, 54.2, .13, .30)
    for k in (-1., 0., 1.):
        px = k*15.75
        m['post'].box(px, 2.15, z+sz*7.56, 9.25, 3.44, .18)
        m['smoke'].box(px, 2.05, z+sz*7.68, 8.94, 3., .18)
        m['rib'].box(px+lin(-4.5, 4.5, 7), 2.12, z+sz*7.83, .11, 3.20, .19)
        m['pearl'].box(px, 3.84, z+sz*7.99, 9.62, .26, .97)
        m['light'].box(px, 3.82, z+sz*8.48, 9.48, .08, .04)
        m['rib'].box(px, .71, z+sz*7.86, 9., .38, .15)
        m['pearl'].box(px+V([-3.19,-2.81,-.19,.19,2.81,3.19]), 1.87, z+sz*8., .071, .88, .08)
    for side in (-1., 1.):
        m['pearl'].box(side*lin(28.4, 48.3, 4), 5., z+sz*6.4, .65, 9.92, .7)
    m['light'].box(lin(-28., 28., 19), 9.33, z+sz*10., .29, .11, .74)
    for px in (-24., -12., 0., 12., 24.):
        m['pearl'].box(px, 12.64, z+sz*12.86, .3, 4.65, .31)
    m['post'].box(0, 12.08, z+sz*12.87, 24., .11, .22)
    m['post'].box(0, 14.36, z+sz*12.87, 24., .11, .22)
    sign(m, [0., 13.24, z+sz*13.34], [0., 0., sz], 4.94)
    m['paving'].box(0., -.99, z+sz*4., 189., 2.96, 24.)
    for i in range(4):
        m['paving'].box(0., .33-.15*i, z+sz*(16.3+i*.46), 76., .29, .5)


def side_wall(m, sx):
    # Along the set-down level. The terminal returns behind each diagonal
    # notch. Slender external supports meet the actual underside of the eave.
    zs = V([-138., -102., -84., -77., 79., 91., 106., 148.])
    xs = V([94., 94., 107., 108., 108., 107., 94., 94.])*sx
    z = np.unique(np.r_[lin(-138., 148., 114), zs])
    x = np.interp(z, zs, xs)
    ceiling = top(x, z)-3.39
    m['glass'].surface([xyz(x, 24., z), xyz(x, ceiling, z)], sx > 0)
    m['rib'].box(x+.14*sx, 12.+ceiling*.5, z, .26, ceiling-24., .137)
    for level in (27., 29.8, 33.9, 36., 37., 38., 39., 40., 41., 42.):
        h = np.minimum(ceiling-.54, level)
        for idx in np.split(np.arange(len(z)), np.nonzero(np.diff(ceiling>level+.47))[0]+1):
            if len(idx) > 1 and ceiling[idx[0]] > level+.47:
                m['skin'].surface([xyz(x[idx]+.24*sx, h[idx], z[idx]),
                                   xyz(x[idx]+.51*sx, h[idx]+.20, z[idx])], sx > 0)
    posts = np.r_[lin(-132, -24, 10), lin(24, 144, 11)]
    px = np.interp(posts, zs, xs)+sx*3.46
    m['pearl'].beams(xyz(px, 23.7, posts), xyz(px, top(px, posts)-3.49, posts), .73, 10)
    # Doors are set back under a continuous external visor.
    for sz in (-1., 1.):
        p = lin(22., 78., 17)*sz
        m['foyer'].box(sx*108.67, 27.2, sz*50, 1.08, 6.4, 56.6)
        m['pearl'].box(sx*109.32, 27.16, p, .37, 6.17, .24)
        m['rib'].box(sx*109.30, 27.97, sz*50, .33, .26, 56.3)
        m['pearl'].box(sx*113.68, 30.72, sz*50., 11.47, .61, 58.)
        m['light'].box(sx*119.44, 30.63, sz*50., .10, .157, 57.8)
        m['skin'].beams(xyz(sx*117.4, 24, p[::3]), xyz(sx*117.4, 30.6, p[::3]), .37, 6)


def valley(m, side):
    """A barrel walk inside the railway gap, flaring at both outer portals."""
    def profile(distance, theta, gap=0.):
        w = np.clip((distance-182.)/65., 0., 1.)
        rx = 9.35+2.87*w*w+gap
        ry = 17.36+10.84*w*w+gap
        spring = 20.1
        # Straight jambs under the semi-elliptical arch.
        s = np.clip(theta, 0., np.pi)
        base = np.where(theta<0., theta, np.minimum(0, np.pi-theta))
        return xyz(side*distance, spring+ry*np.sin(s)+base*10., rx*np.cos(s))
    x = np.r_[106., 118., 165., lin(173., 215., 7), lin(218., 247., 12)]
    t = np.r_[-.91, lin(0., np.pi, 23), np.pi+.91]
    # Outer skin stops behind the terminal fascia; ribs carry the last span.
    for band in (x[:2], x[2:-1]):
        m['glass'].surface(profile(band[:, None], t), side > 0)
    # The set-down roadway passes under the upper segment of the barrel.
    # Leave more than 5 m clear between pavement and the suspended walk.
    bridge_t = lin(.687, np.pi-.687, 17)
    m['glass'].surface(profile(x[1:3,None], bridge_t), side > 0)
    m['pearl'].tube(profile(lin(118., 165., 9)[:,None], bridge_t, .12), .201, 5, axis=[1., 0., 0.])
    m['paving'].box(141.5*side, 30.31, 0., 47.1, .91, 14.56)
    m['light'].box(141.5*side, 29.83, [-6., 6.], 46.97, .15, .32)
    ribs = np.r_[111., 118., 165., 172., 181., 188., 195., 202., 209., 216., 223., 230., 237., 244.]
    arcs = profile(ribs[:, None], t, .15)
    m['pearl'].tube(arcs, .257, 5, axis=[1., 0., 0.])
    m['light'].tube(arcs[::2]+[.23*side, .055, 0.], .10, 4, axis=[1., 0., 0.])
    # Fine glazing bars and crown keel, following the continuously flared roof.
    m['post'].tube(profile(x[2:], t[2:-2:2, None], .073), .091, 4, axis=UP)
    m['rib'].tube(profile(lin(166, 241, 26)[:, None], t, .047), .082, 4, axis=[1., 0., 0.])
    ring = [profile(k, t, gap) for k, gap in [(243., .02), (245., .52), (246.76, .54),
             (247.2, .26), (247.27, -.44), (247., -.73), (245., -1.22), (243.4, -1.34)]]
    m['pearl'].surface(ring[:4], side > 0)
    m['light'].surface(ring[3:5], side > 0)
    m['pearl'].surface(ring[4:], side > 0)
    m['rib'].surface([ring[-1], profile(241., t, -1.34)])
    m['pearl'].tube(profile(244.8, t, -1.29), .43, 6, axis=[1., 0., 0.])
    # Inset blind and transom glazing above the open rail-level doorway.
    edge = profile(242., t, -.98)
    end = edge[1:-1]
    m['smoke'].surface([xyz(side*242., 20., end[:, 2]), end], side < 0)
    m['rib'].box(side*242.32, [40.3, 42., 43.7, 45.4], 0., .17, .135, [13.2, 11.6, 8.6, 6.])
    m['rib'].box(side*242.31, 42.5, [-4.4, -2.2, 0., 2.2, 4.4], .17, [5.6, 6.9, 7.2, 6.9, 5.6], .15)
    levels = lin(24.1, 39.3, 25)
    widths = 19.62*np.sqrt(1.-((levels-20.)/25.2)**2)
    m['skin'].box(side*242.42, levels, 0., .76, .54, widths)
    m['post'].box(side*242.82, [25.2, 26.8, 28.7], 0., .17, .12, 13.)
    sign(m, [243.18*side, 27.52, 0.], [side, 0., 0.], 2.62)
    m['pearl'].box(176.*side, 23.36, 0., 134., 1.46, 18.8)
    m['post'].box(177.*side, 19.85, 0., 134., .50, 20.)
    m['paving'].box(179.*side, 10.7, 0., 146., 1.52, 22.3)
    m['light'].box(174.*side, 19.56, [-5., 5.], 133.3, .12, .34)
    m['foyer'].box(side*113., 15.53, 0., 2., 8.2, 19.)
    m['rib'].box(side*114.12, 15.53, lin(-9.3, 9.3, 9), .39, 8., .24)
    m['rib'].box(side*114.12, [14.9, 17.6], 0., .29, .2, 19.)
    for sz in [-1, 1]:
        m['rail'].box(side*180, 11.87, sz*10.6, 143., .13, .17)
        m['skin'].box(side*lin(110, 250, 31), 11.66, sz*10.6, .10, 1.04, .10)
        m['cast'].box(side*lin(119., 242., 8), 4., sz*7.4, 1.5, 13., 1.5)


def station():
    m = Assembly()
    build_roof(m)
    m['cast'].box(0., 3.65, 5., 186., 12.6, 273.)
    # Shorter north rail field and a solid concourse separating the two spans.
    m['glass'].box(0., 4.9, 5., 187., 9.1, 271.)
    m['paving'].box(0., 22.95, 5., 189., 2.14, 286.)
    m['cast'].box(0., 22.67, 3., 222., 2.67, 173.)
    for s in (-1, 1):
        end_wall(m, s)
        side_wall(m, s)
        valley(m, s)
    return m
