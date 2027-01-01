"""Flanking 213 m wings and stepped commercial terraces.

The C/D footprints differ from the glazed A/B shafts. Their recessed waists
and forked north elevations are set out from the phases II–IV site plan.
The shared podium is cut at all four towers, not counted as an extra tower.
"""
import numpy as np
import shapely as sh
from shapely.geometry import Polygon

from .geometry import (Assembly, TAU, V, CENTRES, UP, lift, xyz, unit, at,
                       lin, cumulative, catmull, rounded_rect)
from .towers import plan


def flank_plan(key):
    flank = V([[0., -25.1], [6.73, -25.1], [9.0, -25.7], [15.42, -32.65],
               [16.8, -33.1], [17.81, -32.76], [23.37, -27.61],
               [23.05, -25.87], [18.31, -21.72], [15.96, -18.38],
               [15.10, -14.89], [15.1, 14.78], [15.97, 18.26], [18.72, 21.63],
               [24.55, 26.94], [25.89, 29.32], [25.89, 31.15],
               [25.1, 32.4], [23.4, 32.75]])
    return np.vstack([flank, flank[::-1]*[-1., 1.]])*[1 if key=='D' else -1, 1.]


def wing(key):
    m = Assembly()
    p = flank_plan(key)
    if key == 'C':
        p = p[::-1]
    m['cast'].slab(p, -2.68, .62, False)
    m['smoke'].wall(p, .6, 208.6)
    # Closely spaced vertical and wider corner blades are the main feature.
    dist = cumulative(p)
    markers = at(p, lin(0., dist[-1], 125))
    n = unit(np.gradient(markers, axis=0)[:, ::-1]*[1., -1.])
    tangent = n[:, ::-1]*[-1., 1.]
    levels = np.r_[0., 5.9, 11.65, 17.55, lin(22.45, 205.5, 46)]
    for i, y1 in enumerate(levels[1:]):
        k = .53 if i in [3, 15, 31, 48] else .25
        m['rail'].wall(p*1.004, y1-k-.47, y1-k)
        m['rib' if k>.4 else 'post'].wall(p*1.009, y1-k, y1)
        if k>.4:
            m['skin'].tube(lift(p*1.016, y1), .135, 4, axis=UP)
        # The notch on the north side turns back under the glazing. Put a
        # physical projecting sill on both returns, plus a narrow shadow lip
        # on the south face, instead of a second coplanar tinted rectangle.
        if i>3:
            m['post'].surface([lift(p, y1-.88), lift(p*1.012, y1-.81)])
            m['rib'].surface([lift(p*1.012, y1-.81), lift(p*1.012, y1-.68)], True)
    # Deep returns cast real shadows at the inset side bays.
    for k, row in enumerate([np.arange(0, 124, 4), np.flatnonzero(np.arange(124)%4)]):
        base = markers[row]
        a, b = n[row], tangent[row]
        width, depth = (.31, .57) if not k else (.094, .239)
        fin = np.stack([base-b*width, base-b*width+a*depth,
                        base+b*width+a*depth, base+b*width], axis=1)
        heights = lin(.66, 211.82 if not k else 205.6, 14)
        stacks = lift(fin[:, None], heights[None, :, None])
        m['rib' if not k else 'post'].surface(stacks, True)
        if not k:
            m['skin'].surface(stacks[:, :, 1:3]+lift(a[:, None, None]*.028, 0.), True)
    # The roof crown is a vented vertical enclosure around a recessed core.
    m['rail'].slab(p, 208., 208.72)
    m['post'].wall(p, 208.6, 212.27)
    for h in lin(208.9, 211.36, 8):
        m['rail'].surface([lift(p*1.009, h), lift(p*1.013, h+.15)], True)
    m['rib'].wall(p*1.012, 211.68, 212.73)
    m['skin'].tube(lift(p*1.014, 212.81), .145, 6, axis=UP)
    m['post'].box(0., 210.8, 0., 19.5, 4.4, 31.)
    m['rail'].box(lin(-8.97, 8.97, 19), 212.85, 0., .51, .23, 29.)
    for s in (-1, 1):
        m['post'].box(lin(-11., 11., 6), 209.95, s*21., 2.96, 2.49, 4.51)
        m['rib'].box(lin(-11., 11., 6), 211.31, s*21., 3.21, .29, 4.68)
        m['pearl'].box(0., 5.31, s*33., 20., .49, 4.45)
        m['rib'].box(lin(-9., 9., 6), 3., s*34.6, .34, 4.68, .38)
    return m


def podium(m, side):
    """The four-storey mall wrapping each pair of towers."""
    main, companion = ('A', 'D') if side>0 else ('B', 'C')
    path = [[91., -14.], [99., -19.], [109., -16.], [117., -9.], [117.5, 28.],
            [129., 46.], [152., 51.], [193., 43.], [213., 52.], [219., 68.],
            [205., 80.], [176., 95.], [173., 127.], [159., 136.], [148., 130.],
            [125., 129.], [112., 126.], [105., 116.], [109., 90.], [110., 72.],
            [102., 60.], [94., 52.], [92., 30.]]
    outline = Polygon(catmull(path, 4, True)*[side, 1.]).buffer(0)
    # Extend to meet, then subtract, each corresponding source-plan outline.
    q = V(CENTRES[main])
    r = V(CENTRES[companion])
    a = Polygon(plan(main, 0.)+q)
    b = Polygon(flank_plan(companion)+r)
    union = sh.union_all([outline, a.buffer(2.76), b.buffer(1.21)])
    solid = union.buffer(1.6).buffer(-1.63)
    notch = sh.union_all([a.buffer(.16), b.buffer(.16)])
    roof_light = Polygon(rounded_rect(9.36, 13.02, 2.52, 4, side*141., 101.3))
    # The outdoor floor plates recede along the plaza, with more exposed
    # terraces to the west. Both shafts run independently down to grade.
    old = .64
    for j, h in enumerate([5.9, 11.65, 17.55, 22.45]):
        dx = (0., 1.2, 4.1, 7.6)[j]
        # Only the courtyard frontage terraces; keep the work below the
        # northern ramp clear of the 24 m deck.
        pts = V(solid.exterior.coords)
        w = np.minimum(1., np.maximum(0., (152.-abs(pts[:,0]))/40.))
        f = np.maximum(0., np.minimum(1., (pts[:,1]-21.)/42.))
        points = pts+[side*dx, 0.]*np.expand_dims(w*f, 1)
        pre = Polygon(points).buffer(0)
        cut = pre.difference(notch).difference(roof_light)
        mtl = 'pearl' if j>0 else 'skin'
        for slab in sh.get_parts(cut.simplify(.32)):
            if slab.area<1.:
                continue
            m[mtl].slab(slab, h-1.31, h)
        inset = pre.buffer(-1.48).difference(notch).difference(roof_light.buffer(.15)).simplify(.34)
        for wall in sh.get_parts(inset):
            if wall.area < 1.:
                continue
            for border in [wall.exterior, *wall.interiors]:
                xy = V(border.coords)
                m['smoke'].wall(xy, old, h-1.29)
                if border.length > 2.:
                    strip = at(xy, np.arange(.2, border.length, 2.52))
                    m['post'].box(strip[:,0], (old+h-1.28)*.5, strip[:,1], .108, h-old-1.28, .143)
        for slab in sh.get_parts(cut.simplify(.32)):
            if slab.area<1.:
                continue
            p = V(slab.exterior.coords)
            m['rib'].wall(p, h, h+.29)
            m['post'].tube(lift(p, h+.96), .067, 4, axis=UP)
            posts = at(p, np.arange(.07, cumulative(p)[-1], 3.6))
            m['skin'].beams(lift(posts, h+.26), lift(posts, h+1.), .067)
        old = h
    m['glass'].slab(roof_light, 22.1, 22.58)
    m['rib'].box(141.*side, 22.65, lin(90., 113., 14), 17.5, .17, .2)
    # L2 covered links to the flanks of Cloud Gate.
    m['skin'].box(94.1*side, 10.94, 3., 13.7, 1.2, 9.15)
    m['glass'].box(94.*side, 13.65, 3., 13.57, 4.36, 8.3)
    m['pearl'].box(94.*side, 16.05, 3., 13.78, .45, 9.3)


def plaza(m):
    # A low terrace and the visibly glazed, curved centrepiece on the public
    # axis. No invented shops, logos, speculative plantings or water plane.
    m['paving'].box(0., -1., 62., 456., 3.38, 174.)
    m['cast'].box(0., .73, 86., 65., .09, 110.)
    for side in (-1., 1.):
        m['skin'].box(side*lin(39., 92., 11), .724, 85., .12, .083, 90.)
        m['post'].box(61.*side, .744, lin(44., 129., 21), 79., .073, .093)
        for x, z, width, length in [(73., 64., 31., 18.), (65., 114., 18., 29.)]:
            p = rounded_rect(width*.5, length*.5, 3.2, 4, side*x, z)
            m['rib'].slab(p, .7, 1.33)
            m['smoke'].slab(p*.998, 1.27, 1.46)
            m['skin'].box(side*x, 1.53, z+lin(-length*.39, length*.39, 10), width-2.86, .17, .16)
    t = lin(0., TAU, 61)
    e = np.c_[16.5*np.cos(t), 25.1*np.sin(t)]
    p = e+[0., 90.]
    m['post'].wall(p, .68, 2.28)
    m['skin'].tube(lift(p, 2.36), .16, 6, axis=UP)
    q = lin(.1, 1., 9)[:,None]
    glass = lift(e*q[..., None]+[0., 90.], 2.34+2.19*(1-q*q))
    m['glass'].surface(glass)
    m['glass'].slab(e*.1+[0., 90.], 4.34, 4.53)
    m['rib'].tube(glass[:,::2].transpose(1,0,2), .089, 4)
    m['rib'].tube(glass[1::2], .101, 4, axis=UP)
    m['paving'].box(0., 1.02, 51., 9.54, .62, 36.)
    m['post'].box([-4.7, 4.7], 1.65, 51., .13, .69, 36.)


def forecourt():
    m = Assembly()
    for side in (-1., 1.):
        podium(m, side)
    plaza(m)
    return m
