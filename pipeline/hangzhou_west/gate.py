"""The Cloud Gate between Hangzhou West and the south superblocks.

A loft between two different portal curves, with a real cut through the deck
and the tunnel soffit for the flared light well. No opaque box behind either
opening. Local origin at the centre of the publicly dimensioned plan.
"""
import numpy as np
import shapely as sh
from shapely.geometry import Polygon, LineString

from .geometry import Assembly, V, TAU, UP, xyz, lift, lin, unit, rounded_rect, catmull

LEVELS = [0, 5.9, 11.8, 17.7, 22.3, 26.7, 31.1, 35.5, 39.9, 44.3, 48.7, 53.1, 58.5, 69., 76.4]
# Two asymmetrical curves inferred from the 2026 elevations, not mirrored.
SOUTH = [(-29., -2.53), (-29.3, 5.), (-31., 12.), (-34.6, 19.), (-40.5, 27.),
         (-44.1, 33.8), (-43.7, 37.5), (-40.6, 41.5), (-32., 48.),
         (-15., 59.7), (-9.7, 62.4), (-5.6, 62.9), (-.7, 61.9), (14., 56.9),
         (30.8, 50.5), (35.7, 47.5), (38.6, 43.1), (43.7, 32.8),
         (44.2, 28.7), (42.4, 25.2), (36.4, 18.9), (32.9, 13.9),
         (30., 7.2), (29.2, -2.53)]
NORTH = [(-31., -2.53), (-32., 9.), (-38., 20.), (-41., 26.), (-42., 30.),
         (-41.7, 33.), (-39.3, 36.6), (-35., 40.3), (-24., 47.2), (-12., 52.),
         (-6., 53.4), (-2., 53.7), (3., 53.6), (15., 51.2), (25.4, 46.7),
         (31., 43.7), (36., 40.), (41., 34.), (42.6, 29.4), (41.7, 25.2),
         (38., 19.8), (34.6, 14.), (32., 7.7), (31., -2.53)]
FACE = [catmull(p, 4) for p in (NORTH, SOUTH)]
# The through-vault is parameterised by a signed distance along its crown.
U = lin(-77., 77., len(FACE[0]))
V_CUT = -3.4


def loft(u, z):
    """Edge roll, tapered reveal, inner waist, and the elevated throat."""
    a, z = np.broadcast_arrays(u, z)
    t = (z+30.)/60.
    def blend(k):
        return (1-t)*np.interp(a, U, FACE[0][:, k]) + t*np.interp(a, U, FACE[1][:, k])
    x, y = blend(0), blend(1)
    f = np.interp(z, [-30, -29.72, -29., -27., -22., -11., 0., 12., 21., 26.,
                      28., 29.1, 29.72, 30.], [0., .29, .53, .75, .91, .99, 1., .99, .91, .83, .70, .53, .28, 0.])
    return xyz(x*(1.-.184*f), y - (y+2.53)*f*.146, z)


def facade(m, face, side):
    """Clip the complete wall, framing and joints to the *same* portal."""
    sign = side*2-1
    shape = Polygon(np.vstack([[-84., -2.53], face, [84., -2.53], [84., 76.4], [-84., 76.4]]))
    parts = sh.get_parts(sh.constrained_delaunay_triangles(shape))
    p = sh.get_coordinates(parts).reshape(-1, 4, 2)[:, :3].reshape(-1, 2)
    f = np.arange(len(p)).reshape(-1, 3)
    wrong = sh.is_ccw(sh.get_exterior_ring(parts)) != bool(side)
    f[wrong] = f[wrong, ::-1]
    m['pearl' if side else 'glass'].add_mesh(xyz(*p.T, 30.*sign), f, uv=p/4)
    safe = shape.buffer(-.21)
    # Horizontal bands follow the published levels; the southern skin is
    # markedly paler than the station-facing curtain wall.
    def clipped(a, b):
        return [V(part.coords) for part in sh.get_parts(sh.intersection(safe, LineString([a, b])))
                if part.length>.58]
    for k, (a, b) in enumerate(zip(LEVELS[:-1], LEVELS[1:])):
        for y in [a, .5*(a+b)]:
            thick = y == a
            depth = (.35 if thick else .125) if side else (.18 if thick else .077)
            half = .119 if thick else .041
            for q in clipped((-84., y), (84., y)):
                x = q[0, 0]+.5*(q[-1, 0]-q[0, 0])
                width = q[-1, 0]-q[0, 0]
                mat = ('rib' if side else 'post') if thick else ('skin' if side else 'rail')
                m[mat].box(x, y, sign*(30.+depth/2), width, 2*half, depth)
                if thick:
                    m['skin'].box(x, y+.17, sign*(30.+depth/2+.04), width, .09, depth+.14)
                    if not side:
                        m['rail'].box(x, y-.39, sign*30.035, width, .42, .07)
        if side:
            # Recessed strips at alternate floors, interrupted at the opening.
            if k in (1, 3, 5, 7, 9, 11, 13):
                for q in clipped((-84., a+.42), (84., a+.42)):
                    m['post'].box(q[:, 0].mean(), a+.42, 30.069, np.ptp(q[:, 0]), .133, .12)
    for x in lin(-83., 83., 93):
        for q in clipped((x, -.1), (x, 76.39)):
            m['skin' if side else 'post'].box(x, q[:, 1].mean(), sign*30.048,
                .066 if side else .105, np.ptp(q[:, 1]), .107 if side else .188)
    for key, inset in [('chalk', .03), ('skin', .49)] if side else [('rib', .065)]:
        q = face + unit(np.gradient(face, axis=0)[:, ::-1]*[-1., 1.])*inset
        m[key].tube(xyz(*q.T, sign*29.98), .35 if not inset>.2 else .26, 7, axis=[0., 0., 1.])


def vault(m):
    dz = V([-30., -29.72, -29., -27., -25., -23.5, -22., -20., -18., -16., -14.,
             -12., -10., -8., -6., -4., -2., 0., 2., 4., 6., 8., 10., 12., 14., 16.,
             18., 20., 22., 24., 26., 28., 29.1, 29.72, 30.])
    start, end = 37, 59
    low, high = 8, 23
    for i, (za, zb) in enumerate(zip(dz[:-1], dz[1:])):
        key = 'chalk' if za>=26. or zb<=-27. else 'pearl' if za>=20. or zb<=-21. else 'skin'
        cuts = [U[:start+1], U[end:]] if low<=i<high else [U]
        for u in cuts:
            m[key].surface([loft(u, za), loft(u, zb)])
            if i % 2 == 0:
                m['rib'].tube(loft(u, za), .057, 4, axis=[0., 0., 1.])
    # Rim of the opening maps to a closed rectangle of the above grid.
    rect = np.vstack([np.c_[U[start:end+1], np.full(end-start+1, dz[low])],
                      np.c_[np.full(high-low, U[end]), dz[low+1:high+1]],
                      np.c_[U[end-1:start-1:-1], np.full(end-start, dz[high])],
                      np.c_[np.full(high-low, U[start]), dz[high-1:low-1:-1]]])
    theta = np.unwrap(np.arctan2((rect[:, 1]-V_CUT)/13., (rect[:, 0]-3.34)/18.))
    throat = np.c_[3.34+10.1*np.cos(theta), V_CUT+6.1*np.sin(theta)]
    uv = lin(rect, throat, 7)
    m['skin'].surface(loft(uv[..., 0], uv[..., 1]))
    contour = loft(*throat.T)
    top = np.c_[22.9*np.cos(theta), V_CUT+15.8*np.sin(theta)]
    t = lin(0., 1., 19)[:, None]
    xz = contour[:, [0, 2]] + (top-contour[:, [0, 2]])*(.24*t+.76*t**3)[..., None]
    y = contour[:, 1]+(79.80-contour[:, 1])*(1.-(1.-t)**1.6)
    bowl = lift(xz, y)
    m['glass'].surface(bowl)
    m['pearl'].tube(bowl[::3], .117, 5, axis=UP)
    m['rib'].tube(bowl[:, ::2].transpose(1, 0, 2), .13, 5)
    m['pearl'].tube(bowl[-1], .196, 7, axis=UP)
    m['post'].tube(contour, .208, 7, axis=UP)
    # Side returns are continuous between the facades. The elevated crossing
    # leaves the pedestrian level and the oculus completely clear.
    for side in [1, -1]:
        for h in [0., 5.9, 11.8, 17.7, 22.3, 26.7, 31.1, 35.5, 39.9]:
            z = dz[6:-6]
            pts = loft(U, z[:, None])
            q = pts[:, :36] if side<0 else pts[:, :35:-1]
            x = [np.interp(h, row[:, 1], row[:, 0]) for row in q]
            m['rib'].tube(xyz(x, h, z), .135, 6, axis=UP)
    m['paving'].box(0., 11.23, -17.72, 65., 1.18, 8.79)
    for side in (-1, 1):
        z = -17.72+side*4.32
        m['post'].box(0., 11.32, z, 64., .82, .28)
        m['rib'].box(0., 13.06, z, 64., .15, .14)
        m['skin'].box(lin(-31., 31., 41), 12.4, z, .091, 1.32, .091)
        m['rib'].box(0., 12.46, z, 64., .071, .10)
    # Close the thin return between the perimeter screen and the funnel.
    m['post'].wall(top, 75.8, 79.73)
    return Polygon(top[:-1])


def shoulders(m, hole):
    shell = rounded_rect(90., 30., 6., 10)
    for side in [-1, 1]:
        a = lin(-np.pi/2, np.pi/2, 23)
        p = np.c_[side*(84.+6.*np.cos(a)), 6.*np.sin(a)+np.sign(a)*24.]
        p = np.insert(p, 11, [90.*side, -24.], axis=0)
        p[12] = [90.*side, 24.]
        if side<0:
            p = p[::-1]
        m['glass'].wall(p, -2.53, 76.4)
        for h in LEVELS:
            q = p+[side*.23, 0.]
            m['skin'].wall(q, h-.33, h+.1)
            m['pearl'].surface([lift(p, h+.1), lift(q, h+.1)])
        m['post'].box(side*90.11, 38.2, lin(-23.9, 23.9, 29), .23, 76.4, .15)
        m['rib'].box(side*90.22, 38.2, lin(-23.65, 23.65, 7), .44, 76.4, .24)
        m['cast'].box(side*59.5, -1.08, 0., 58.8, 3.14, 58.)
    m['rail'].slab(Polygon(shell, [hole.exterior]), 75.8, 76.46)
    m['pearl'].wall(shell, 76.4, 77.7)
    m['pearl'].tube(lift(shell, 77.74), .15, 6, axis=UP)
    # A permeable, finely spaced screen over the plant roof; each slat
    # terminates at the well. The central flare remains visible from above.
    field = Polygon(rounded_rect(87., 27., 3.5)).difference(hole.buffer(.43))
    for x in lin(-86.5, 86.5, 168):
        for seg in sh.get_parts(sh.intersection(field, LineString([(x, -28.), (x, 28.)]))):
            if seg.length>.1:
                m['rib'].box(x, 78.78, seg.centroid.y, .24, .96, seg.length)
    for z in lin(-26., 26., 16):
        for seg in sh.get_parts(sh.intersection(field, LineString([(-89., z), (89., z)]))):
            if seg.length>.1:
                m['skin'].box(seg.centroid.x, 78.26, z, seg.length, .5, .31)
    for side in [-1., 1.]:
        m['post'].box(side*lin(30., 83., 10), 77.35, -23.9, .31, 2., .31)
        m['post'].box(side*lin(30., 83., 10), 77.35, 23.9, .31, 2., .31)
        for z in [-12.5, 12.5]:
            m['post'].box(61.*side, 77.46, z, 18., 2., 9.)
            m['rail'].box(lin(53., 69., 10)*side, 78.46, z, 1.34, .22, 8.5)


def gate():
    m = Assembly()
    facade(m, FACE[0], 0)
    facade(m, FACE[1], 1)
    hole = vault(m)
    shoulders(m, hole)
    # The arcade's covered walk meets the south station apron.
    m['paving'].box(0., -.89, -6.1, 112., 2.91, 86.8)
    for side in (-1., 1.):
        m['rib'].box(side*18., .58, -4.1, .37, .07, 82.6)
    return m
