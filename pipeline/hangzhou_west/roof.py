"""Hangzhou West, the rolled aluminium roof and cruciform lantern.

The section has two different cambers. The transverse profile dips behind
the canopy, then kicks up again at the tips. Thin seams, solar collectors
and the diamond mesh are independent geometry on the same analytic skin.
"""
import numpy as np
import shapely as sh
from shapely.geometry import Polygon, LineString

from .geometry import V, lin, xyz, lift, UP, TAU, unit, catmull, at, cumulative

# Half of the roof on either side of Cloud Valley. Track fields are unequal.
EAST = 122.5
SHOULDER = 103.6
# A rounded blind end to N and S, two through extensions to E and W.
ARM = V([(0, 109.8), (2.5, 109.6), (5, 109.), (7.2, 107.9), (9., 106.3),
         (10., 104.), (10.8, 97.), (11.7, 83.), (13.1, 66.), (14.6, 51.),
         (16.5, 39.), (18.2, 32.), (20.4, 26.), (23.5, 22.), (27., 19.),
         (32., 16.9), (42., 14.6), (56., 12.8), (78., 11.4),
         (100., 10.6), (117., 10.15), (EAST, 10.)])
# Cross-check with the reported 12,500 m², retaining the blind ends.
ARM[:, 1] += 1.28*np.minimum(1., ARM[:, 0]/25.)


def extent(x, sign):
    return 152. + sign*5. + 11.*np.exp(-(x/38.)**2)


def top(x, z):
    a = (np.sqrt(x*x + 25**2)-25)/100.
    b = np.abs(z-3.8)
    sag = np.sin(np.minimum(b/243., .5)*np.pi)**2
    kick = (np.maximum(0., b-118.)/45.)**1.90
    return 54.9 - 13.8*a - (11.7-8.6*a)*sag + (10.-4.*a)*kick


def light_top(x, z):
    return top(x, z) + 2.05 + .11*np.cos(x/23.)*np.cos(z/30.)


def point(p, dh=0., sky=False):
    return lift(p, (light_top if sky else top)(p[..., 0], p[..., 1])+dh)


def rim(sign):
    x = lin(0, SHOULDER, 35)
    a = np.c_[x, extent(x, sign)]
    b = lin(a[-1], (SHOULDER, 106.+sign*3.), 17)
    notch = V([[SHOULDER+.15, 104.4], [SHOULDER+.65, 103.], [105.6, 101.5],
               [110., 97.2], [115., 92.4], [120.6, 87.1], [121.6, 85.9],
               [122.25, 84.7], [EAST, 83.2]])+[0., sign*3.]
    return np.vstack([a, b[1:], notch, lin(notch[-1], (EAST, 0.), 32)[1:]])


def quarter(m, sx, sz):
    # Fill the curved outline directly. The glazed cross occupies a real
    # opening in this surface, which also has an independent rolled soffit.
    sign = [sx, sz]
    arc = rim(sz)
    edge = arc[50:]
    x = np.unique(np.r_[ARM[:, 0], lin(0., SHOULDER, 24), edge[:, 0]])
    z0 = np.interp(x, *ARM.T)
    hi = x <= SHOULDER
    for left in [True, False]:
        sel = hi if left else x >= SHOULDER
        u = x[sel]
        end = extent(u, sz) if left else np.interp(u, *arc[50:60].T)
        v = lin(z0[sel], end, 29 if left else 17)
        points = np.stack(np.broadcast_arrays(u, v), axis=-1)*sign
        m['skin'].surface(point(points), sx*sz > 0)
        # The upturned ends reveal a deeper shadow gap under the metal.
        section = points[::5]
        if not np.array_equal(section[-1], points[-1]):
            section = np.concatenate([section, points[-1:]])
        b = point(section) - UP*3.74
        m['pearl'].surface(b, sx*sz < 0)

    # Squared cove at the through ends, curved nose at the other two.
    inner = np.c_[x, z0]*sign
    glass = np.stack(np.broadcast_arrays(x, lin(0., z0, 18)), axis=-1)*sign
    m['sky'].surface(point(glass, sky=True), sx*sz > 0)
    m['rail'].surface([point(inner, -.08), point(inner, -.10, True)], sx*sz < 0)
    m['pearl'].tube(point(inner, .06, True), .22, 6, axis=UP)
    m['light'].tube(point(inner, -.31, True), .125, 4, axis=UP)
    m['post'].surface([point(inner, -3.74), point(inner, -.08)], sx*sz < 0)

    # Multistep eaves: pale liner, shadow reveal, polished lip, raised cap.
    out = arc*sign
    side = unit(np.gradient(out, axis=0)[:, ::-1]*[-1., 1.])*sx*sz
    for k in [34]:
        side[k] = V(sign)
    spec = [(-.00, -3.74), (.90, -3.44), (1.99, -2.75), (2.63, -1.65),
            (2.75, -.63), (2.55, -.15), (1.92, .47), (1.35, .64), (-1.49, .54),
            (-1.97, .18), (-1.97, -.10)]
    r = [point(out, h) + lift(side*d, 0.) for d, h in spec]
    for mat, p, q in [('pearl', 0, 3), ('rib', 3, 4), ('light', 4, 5), ('chalk', 5, 8), ('rib', 8, 10)]:
        m[mat].surface(r[p:q+1], sx*sz > 0)
    m['post'].tube(point(out, .68), .109, 5, axis=UP)
    for d in (2.34, 3.1):
        m['pearl'].tube(point(out-d*side, .20), .12, 4, axis=UP)


def stripes(m, lines, w, offset, sky=False):
    """Ribbon following a spatial contour; used for thin standing seams."""
    for p in lines:
        n = unit(np.gradient(p, axis=0)[:, ::-1]*[-1., 1.])
        m.surface([point(p-.5*w*n, offset, sky), point(p+.5*w*n, offset, sky)], True)


def diamond_grid(m):
    pts = np.vstack([ARM, ARM[::-1]*[1, -1], ARM[1:]*[-1, -1], ARM[::-1]*[-1, 1]])
    glass = Polygon(pts)
    # Do not run a repeating window texture over the lantern. Clip each
    # diagonal to the actual flared border, including the four re-entrant bays.
    lines = []
    for slope in (-1., 1.):
        for offset in np.arange(-144, 145, 3.6):
            l = sh.intersection(glass, LineString([(-140., offset-140*slope), (140., offset+140*slope)]))
            for segment in sh.get_parts(l):
                if segment.length > .4:
                    p, q = V(segment.coords)[[0, -1]]
                    lines.append(lin(p, q, int(segment.length/3.5)+2))
    stripes(m['rib'], lines, .115, .17, True)
    # Triangulation rails along the longest unobstructed spans.
    for j in (0, np.pi/2):
        t = lin(-121.9, 121.9, 92) if not j else lin(-109., 109., 82)
        p = np.c_[t*np.cos(j), t*np.sin(j)]
        m['pearl'].tube(point(p, .07, True), .102, 5, axis=UP)
    for sx in (-1, 1):
        z = lin(-ARM[-1, 1], ARM[-1, 1], 13)
        p = np.c_[z*0+sx*EAST, z]
        m['glass'].surface([point(p, -1.), point(p, 0., True)], sx < 0)
        m['pearl'].tube(point(p, .06, True), .22, 6, axis=UP)


def solar(m, sx, sz):
    """Tapering banks of blue PV, graded in pitch and density at the apex."""
    arc = rim(sz)
    # A family of arcs linked to the roof axes. Clip at the re-entrant
    # corner to leave space for the perimeter gutter and inspection route.
    outline = Polygon(np.vstack([[-5., 0.], [-5., arc[0, 1]], arc])).buffer(-3.6)
    # Leave an aisle beside both the cross and the perimeter.
    clear = outline.difference(Polygon(np.vstack([[0., 0.], ARM, [EAST, 0.]])).buffer(2.15))
    def polar(t, r):
        return np.stack(np.broadcast_arrays(sx*EAST*np.cos(t)*r,
                                             sz*(159.+sz*5.)*np.sin(t)*r), axis=-1)
    def clip_area(p):
        return sh.contains_xy(clear, np.abs(p[..., 0]), np.abs(p[..., 1]))

    # Estimate the outer radius separately at the two sides of each bank
    # instead of dropping modules along a stair-stepped boundary.
    angles = lin(0., np.pi/2, 33)
    aperture = .711
    t0 = angles[:-1] + .5*(1.-aperture)*np.diff(angles)
    t1 = angles[1:] - .5*(1.-aperture)*np.diff(angles)
    def reach(t):
        delta = np.abs(polar(t, 1.))
        rays = sh.linestrings(np.stack([delta*.38, delta*1.4], axis=1))
        hits = sh.intersection(rays, clear)
        return V([np.linalg.norm(sh.get_coordinates(segment), axis=1).max(initial=0.)/np.linalg.norm(direction)
                  for direction, segment in zip(delta, hits)])
    bounds = V([reach(t0), reach(t1)])
    groups = []
    for i, radius in enumerate(np.arange(.747, 1.255, .047)):
        a = (.34, .65, .85, .96, 1.)[min(i, 4)]
        start = radius + .023*(1.-a)
        end = np.minimum(bounds, start+.043*a)
        low, high = t0 + .5*(t1-t0)*(1.-a), t1 - .5*(t1-t0)*(1.-a)
        keep = np.min(end, axis=0)-start > .012
        patch = np.stack([polar(low, start), polar(high, start),
                          polar(high, end[1]), polar(low, end[0])], axis=1)
        groups.extend(patch[keep])
    # The installation has 7,540 real modules in total. Allocate by bank
    # area, distributing the rounding remainder once per quadrant. The
    # individual fixing locations and service aisles remain estimates.
    bank = V(groups)
    sizes = sh.area(sh.polygons(bank))
    quota = 1885.*sizes/sizes.sum()
    modules = quota.astype(int)
    modules[np.argsort(-(quota-modules), kind='stable')[:1885-modules.sum()]] += 1
    arrays = []
    for (a, b, c, d), count in zip(bank, modules):
        if count < 1:
            continue
        cols = min(count, max(1, round(np.linalg.norm(b-a)/1.13)))
        for col in range(cols):
            rows = count//cols + int(col < count%cols)
            u0, u1 = (col+.014)/cols, (col+.986)/cols
            v = (np.arange(rows)/rows)[:, None]
            def q(u, dv):
                f = v+dv/rows
                return (a*(1-u)+b*u)*(1-f) + (d*(1-u)+c*u)*f
            arrays.append(np.stack([q(u0, .008), q(u1, .008), q(u1, .992), q(u0, .992)], axis=1))
    banks = np.concatenate(arrays)
    assert len(banks) == 1885
    m['cell'].panels(*point(banks, .164).transpose(1, 0, 2), reverse=sx*sz < 0)
    # Slim transverse inspection paths between banks. Purlins and vents
    # are set out on the same polar frame, not rectangular noise.
    def clipped(p):
        mask = clip_area(p)
        return [chunk for chunk in np.split(p, np.flatnonzero(mask[:-1] != mask[1:])+1)
                if len(chunk)>1 and clip_area(chunk[:1])[0]]

    paths, seams = [], []
    for r in (.437, .582, .731, .924):
        paths.extend(clipped(polar(lin(0., np.pi/2, 64), r)))
    for j in range(1, 122):
        for path in clipped(polar(np.pi*j/244, lin(.17, 1.20, 23))):
            if j in (23, 51, 79, 100):
                paths.append(path)
            else:
                seams.append(path)
    stripes(m['rib'], seams, .063, .099)
    for p in paths:
        m['light'].tube(point(p, .24), .235, 4, axis=UP)
    for r, angles in [(.35, [.65, 1.1]), (.52, [.35, .73, 1.16]), (.649, [.27, .58, .89, 1.21])]:
        p = polar(V(angles), r)
        x, z = p.T
        h = top(x, z)
        m['post'].box(x, h+.41, z, 3.5, 1.48, 2.7)
        m['pearl'].box(x, h+1.22, z, 3.88, .24, 3.)
        m['glass'].box(x, h+1.36, z, 3.47, .09, 2.46)
    return sh.area(sh.polygons(banks)).sum()


def build_roof(m):
    area = 0
    for sx in (-1, 1):
        for sz in (-1, 1):
            quarter(m, sx, sz)
            area += solar(m, sx, sz)
    diamond_grid(m)
    return area
