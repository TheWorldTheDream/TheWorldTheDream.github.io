"""South precinct. Profiles follow the site plan and the two 2026 elevations.

Sections between the control heights are estimates, not shop drawings. The
glazing stops at the November reported height; the steelwork is deliberately
visible from outside. No cranes, false window maps or conjectural light shows.
"""
import numpy as np

from .geometry import (Assembly, V, UP, TAU, at, cumulative, lin, xyz,
                       lift, catmull, unit, rounded_rect)


def section(tower, height, segments=20, corner_steps=6):
    """Four bowed façades and tangent corner returns in (east,south) order.

    The centre of each long glazed face goes from convex at the foot to
    concave below the crown. The side bays have a different curvature.
    """
    a = tower == 'A'
    u = np.clip(height / (280. if a else 282.), 0, 1)
    # 66.5 × 65.5 and 60.5 × 57.5 at grade, including the face bow.
    rx = (31.625 if a else 29.15) - (5.98 if a else 6.35)*u**1.4
    rz = (30.90 if a else 27.45) - (5.5 if a else 7.85)*u**1.28
    # Stations around the plan: east, south, west, north.
    out = []
    for side in range(4):
        main = side % 2 == 1
        w = (rx if main else rz) - ((5.2 if a else 4.) + 1.1*u)
        s = lin(-1., 1., segments+1)
        d = (rz if main else rx)
        camber = ((3.7 if a else 2.6) - (5.4 if a else 3.7)*u) if main else (3.25 if a else 2.2) - .92*u
        if not a and height > 270:
            # The B tower curls inward on all sides. It has no arch.
            k = min(1., (height-270.)/30)
            factor = .50+.5*np.sqrt(1-k**2.3)
            w, d, camber = w*factor, d*factor, camber*factor
        basis = V([(1., 0.), (0., 1.), (-1., 0.), (0., -1.)])[side]
        ortho = V([-basis[1], basis[0]])
        arc = (d+camber*(.5-s*s))[:, None]*basis + w*s[:, None]*ortho
        norm = unit(basis + 2*camber*s[:, None]/w*ortho)
        out.append((arc, norm))
    if not corner_steps:
        return out
    parts = []
    for i, (p, n) in enumerate(out):
        q, m = out[(i+1) % 4]
        # Cubic tangent arcs connect the four independently curved elevations.
        a0, b0 = p[-1], q[0]
        r = .397*np.linalg.norm(a0-b0)
        a1 = a0 + r*V([-n[-1, 1], n[-1, 0]])
        b1 = b0 - r*V([-m[0, 1], m[0, 0]])
        t = lin(0., 1., corner_steps+1)[:, None]
        edge = (1-t)**3*a0 + 3*t*(1-t)*((1-t)*a1+t*b1) + t**3*b0
        parts.extend([(p, n), (edge, unit(np.gradient(edge, axis=0)[:, ::-1]*[1, -1]))])
    return parts


def plan(tower, y, n=20, corners=6):
    parts = section(tower, y, n, corners)
    return np.vstack([*(p[:-1] for p, _ in parts), parts[0][0][0]])


def envelope(m, tower):
    a = tower == 'A'
    stop = 274. if a else 284.
    # Number of visible bands includes lobbies and the double plant bands.
    count = 61 if a else 66
    w = np.ones(count)
    w[0] = 1.52
    w[[1, count//3, count*2//3, -1]] = 1.24
    breaks = np.r_[0., w.cumsum()/w.sum()*stop]
    levels = [section(tower, y) for y in breaks]
    m['cast'].slab(plan(tower, 0), -2.65, 0., False)
    for i in range(8):
        face = np.stack([f[i][0] for f in levels])
        norm = np.stack([f[i][1] for f in levels])
        if i % 2:
            # Recessed corner glazing, interrupted by an aluminium edge roll.
            m['smoke'].surface(lift(face, breaks[:, None]), True)
            for k0, k1 in [(0, 2), (4, 6)]:
                strip = face[:, k0:k1+1, :] + .19*norm[:, k0:k1+1, :]
                m['rib'].surface(lift(strip, breaks[:, None]), True)
            for j in [0, 1, 5, 6]:
                m['pearl' if j in (0, 6) else 'rail'].tube(
                    lift(face[:, j]+.19*norm[:, j], breaks), .16 if j in (0, 6) else .075, 4)
            continue
        # All mullions project in front of the (unprinted) glass. Sloped
        # flashing above and below the spandrel gives a true shadow return.
        def rows(h, off):
            t = h / np.diff(breaks)
            p = face[1:]*(1-t[:, None, None])+face[:-1]*t[:, None, None]
            return lift(p+off*norm[1:], (breaks[1:]-h)[:, None])

        g = lift(face, breaks[:, None])
        m['glass' if i % 4 else 'smoke'].surface(g, True)
        # Vertical fins follow the change in curvature, with denser bays on A.
        cols = np.arange(1, face.shape[1]-1)
        floors = np.unique(np.r_[np.arange(0, count, 4), count])
        p = face[floors][:, cols].transpose(1, 0, 2)
        n = norm[floors][:, cols].transpose(1, 0, 2)
        tangent = n[..., ::-1]*[-1., 1.]
        fins = np.stack([p-.039*tangent-.02*n, p-.039*tangent+.13*n,
                         p+.039*tangent+.13*n, p+.039*tangent-.02*n], axis=2)
        m['post'].surface(lift(fins, breaks[floors][None, :, None]), True)
        # Continuous horizontal sunshades on the principal façades die into
        # the wide vertical silver jambs rather than wrapping the corners.
        deep = (i % 4 == 2)
        depth = .50 if deep else .28
        edge = .62 if deep else .34
        m['rail'].surface(np.stack([rows(edge+.51, .018), rows(edge+.08, .045)], axis=1), True)
        m['rib'].surface(np.stack([rows(edge+.09, .036), rows(edge, depth)], axis=1), True)
        m['pearl' if deep else 'skin'].surface(np.stack([
            rows(edge, depth), rows(.08, depth), rows(.01, .028)], axis=1), True)
        for j in [0, -1]:
            n = norm[:, j]
            t = n[:, ::-1]*[-1, 1]*(1 if not j else -1)
            q = face[:, j]
            width = (1.35-.40*breaks/stop)[:, None] if deep else .8
            section_points = np.stack([q-.18*t, q-.2*t+.54*n,
                                       q+width*t+.62*n, q+(width+.19)*t+.20*n, q+(width+.18)*t], axis=1)
            m['pearl'].surface(lift(section_points, breaks[:, None]), not j)
            m['post'].tube(lift(q+(width+.18)*t+.16*n, breaks), .08, 5)
        # Louvres in the two technical levels, recessed between sunshades.
        for k in [count//3, count*2//3]:
            panel = [rows(h, .16)[k] for h in [3.30, 2.02]]
            m['shade'].surface(panel, True)
            for h in (3.14, 2.82, 2.50, 2.18):
                m['rib'].surface([rows(h, .185)[k], rows(h-.09, .255)[k]], True)
    return stop


def exposed_storeys(m, tower, stop):
    """Open mechanical floors, continuous rim beams, inset equipment core."""
    a = tower == 'A'
    heights = [stop, 279.7] if a else [stop, 290.1, 296.4]
    for j, level in enumerate(heights):
        p = plan(tower, level, 10, 4)
        m['cast'].slab(p, level-.40, level)
        m['skin'].wall(p*1.003, level-.46, level-.09)
        if not j:
            continue
        prev = heights[j-1]
        for i in range(4):
            b = section(tower, prev, 6, 0)[i][0]*.982
            t = section(tower, level, 6, 0)[i][0]*.982
            m['rib'].beams(lift(b, prev), lift(t, level), .52 if a else .42, 6)
            m['post'].beams(lift(b[1:5:2], prev), lift(t[2:6:2], level), .22, 4)
        m['rail'].box(0, (level+prev)/2, 0, 21, level-prev, 18)
    if not a:
        # Crown construction seen against the sky. A narrow service deck
        # closes the summit; no assumption of occupied hotel floors here.
        roof = rounded_rect(9., 8., 2.6)
        m['post'].slab(roof, 299.38, 300.)
        m['rail'].box(0, 297.94, 0, 15, 3.08, 12)
        for i in range(4):
            f = [section(tower, y, 10, 0)[i][0] for y in (284, 288, 292, 295, 297, 298.7, 299.68)]
            points = lift(np.stack(f), V([284, 288, 292, 295, 297, 298.7, 299.68])[:, None])
            m['skin'].tube(points.transpose(1, 0, 2), .19, 6)
            m['post'].tube(points[2:]+UP*.07, .14, 5)
        for h in (286., 290., 294., 297.8, 299.65):
            m['rib'].tube(lift(plan(tower, h, 10, 4), h), .18, 6, axis=UP)
        for k in range(1, 8, 2):
            arcs = [section(tower, y, 10, 4)[k][0] for y in (284, 288, 292, 295, 297, 298.7, 299.65)]
            pts = lift(np.stack(arcs), V([284, 288, 292, 295, 297, 298.7, 299.65])[:, None])
            m['skin'].tube(pts[:, 1:-1].transpose(1, 0, 2), .19, 6)
            m['rail'].beams(pts[:-1, ::2], pts[1:, ::-2], .09)
        for side in range(4):
            f = section(tower, 299.65, 10, 0)[side][0]
            m['rail'].beams(lift(f, 299.65), lift(f*.60, 299.60), .13)


def eye(m):
    """Eight pairs of stems turn into a double-curved steel lattice.

    The north/south passage is completely clear. At the springing the two
    skins are far apart; they converge towards the flattened saddle.
    """
    def arch(t, inner):
        # Survey references constrain overall span/height, not member gauges.
        p = lin(0., np.pi, 27)
        k = abs(t)
        s = np.sin(p)
        side = np.sign(np.cos(p))*np.abs(np.cos(p))**.81
        w = (15.0+1.8*k**2) if inner else (24.9-3.25*k**3)
        top = (33.16+2.48*k**2) if inner else (39.52-3.04*k**2)
        return xyz(w*side, 279.84+top*s**.89,
                   t*((18.6 if inner else 19.3) - s**1.6*(9.95 if inner else 10.92)))

    lines = lin(-1, 1, 8)
    outer = V([arch(k, False) for k in lines])
    inner = V([arch(k, True) for k in lines])
    for frame, radius, finish in [(outer, .43, 'post'), (inner, .355, 'rail')]:
        # Explicit north/south binormal avoids roll flips at the keystone.
        m[finish].tube(frame, radius, 8, axis=[0., 0., 1.])
        xbars = frame.transpose(1, 0, 2)
        m['rib'].tube(xbars[::2], .236, 6, axis=UP)
        m['post'].tube(xbars[1::2], .17, 5, axis=UP)
        # Alternating braces between successive meridians.
        m['post'].beams(frame[:-1, :-2:4], frame[1:, 2::4], .126)
        m['post'].beams(frame[1:, 2:-2:4], frame[:-1, 4::4], .126)
    m['post'].beams(outer[:, ::2], inner[:, ::2], .235, 5)
    m['rail'].beams(outer[:, :-2:2], inner[:, 2::2], .155)
    m['rail'].beams(inner[:, :-2:2], outer[:, 2::2], .155)
    # The lower lip is a shallow U, not a horizontal slab spanning the eye.
    for j, k in enumerate(lines):
        lip = catmull([[-15-1.8*abs(k)**2, 289.3], [-13., 284.35], [-8., 281.8],
                       [0., 280.84], [8., 281.8], [13., 284.35], [15+1.8*abs(k)**2, 289.3]], 3)
        p = xyz(lip[:, 0], lip[:, 1], k*(18.6-.28*(lip[:, 1]-280.)))
        m['rib'].tube(p, .26, 6, axis=[0, 0, 1])
        if j in [0, 7]:
            m['post'].beams(p[::2], xyz(p[::2, 0], 279.62, p[::2, 2]), .135)
            m['rail'].tube(p+UP*.95, .081, 5, axis=[0, 0, 1])
            m['rail'].beams(p, p+UP*.95, .057)
        if j:
            m['rail'].beams(p[::2], last[::2], .13)
        last = p
    # Eight cap ties, matching the level outer crest above the inner bow.
    for row in outer[2:6]:
        p = row[[10, 16]].copy()
        p[:, 1] = 319.74
        m['post'].tube(p, .26, 6)
        m['rib'].beams(p, row[[10, 16]], .22, 6)


def principal(tower):
    assert tower in ('A', 'B')
    m = Assembly()
    stop = envelope(m, tower)
    exposed_storeys(m, tower, stop)
    if tower == 'A':
        eye(m)
    return m
