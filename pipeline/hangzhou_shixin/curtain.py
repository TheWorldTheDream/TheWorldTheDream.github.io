"""Building-scale curtain wall construction, shared by the corridor towers.

All panels end on the next seam. There is no overlapping backing box or
second skin, including behind the vents. The optional blades are closed
ribbons with real returns. No procedural window texture is used.
"""
import numpy as np
import shapely as sh
from shapely.geometry import Polygon

from hangzhou_west.geometry import at, catmull, cumulative
from .profiles import (blades, ccw, flat_jamb, lift, miters, model, right,
                       strip, unit)


def along(p, pitch):
    t = cumulative(p)
    return at(p, np.linspace(0., t[-1], max(1, round(t[-1]/pitch))+1))


def arcs(q, breaks, pitch):
    """Interpolate only the declared smooth stretches, retaining the cusps."""
    chunks = []
    for i, j in zip(breaks, [*breaks[1:], len(q)]):
        pts = q[np.arange(i, j+1) % len(q)]
        path = catmull(pts, 14) if len(pts)>2 else pts
        chunks.append(along(path,pitch)[:-1])
    return ccw(np.vstack(chunks))


def panes(a, q, levels, keys, spandrel=.73, backing='dusk', seam='post',
          projection=.109, trim=.078):
    """Multi material glass cassettes following a single closed profile."""
    n, m = len(levels)-1, len(q)
    if np.shape(keys) != (n,m):
        raise ValueError('Need one finish per bay and storey')
    change = levels[1:,None]-spandrel
    for k in np.unique(keys):
        rows, cols = np.where(keys == k)
        flat_jamb(a[k], q[cols], q[(cols+1)%m], levels[rows], change[rows,0])
    p = np.vstack((q, q[0]))
    normal = miters(q)
    outer = p + projection*np.vstack((normal, normal[0]))
    a[backing].surface(np.stack((lift(p,change),lift(p,levels[1:,None])),1), reverse=True)
    # One folded sheet spans the head of each bay. The thin edge of
    # the metal cap is visible from above, even when the glass is dark.
    if seam:
        a[seam].surface(np.stack([lift(p,change-.04),
                                  lift(outer,change-.03),
                                  lift(outer,change+trim-.03),
                                  lift(p,change+trim-.02)],1), reverse=True)


def aperture(a, p, n, width, height, canopy, low=0., finish='rib'):
    """Raised portal, paired doors, transparent canopy fascia and hangers."""
    t = right(n)
    blades(a['foyer'], p+n*.051, n, width, .144, low, low+height)
    blades(a['rail'], p+n*.154, n, width*.62, .125, low, low+3.94)
    for k in (-1,1):
        blades(a['glass'], p+n*.247+t*k*width*.145, n, width*.282, .09, low, low+3.65)
    cols = np.array([-.49, -.315, 0., .315, .49])
    for dx in cols:
        blades(a[finish], p+t*dx*width+.23*n, n,
               .25 if abs(dx)>.4 else .13, .39, low, low+height)
    blades(a[finish], p+n*.23, n, width, .52, low+height-.25, low+height+.028)
    blades(a['rail'], p+n*.284, n, width, .48, low+3.65, low+4.04)
    blades(a['light'], p+n*.51, n, width*.78, .19, low+3.76, low+3.824)
    blades(a['glass'], p+n*canopy*.5, n, width*1.14, canopy, low+4.62, low+4.77)
    blades(a[finish], p+n*canopy, n, width*1.16, .147, low+4.45, low+4.83)
    stations = p+t*np.linspace(-.556,.556,7)[:,None]*width
    blades(a[finish], stations+n*canopy*.5, n, .131, canopy-.013, low+4.44, low+4.659)
    a[finish].beams(lift(stations+n*.11, low+height-.33),
                    lift(stations+n*(canopy-.19), low+4.805), .046, 6)


def terrace(a, q, height, inset=.13, wall='rail', lip='skin'):
    """A single recessed deck with a folded return around its exact outline."""
    m = miters(q)
    ring = q-m*inset
    a['shade'].slab(ring, height-1.39, height-.94)
    strip(a[wall], q, [height-1.37,height-.08,height-.08,height-1.26],
          [0.,0.,-inset-.19,-inset-.19])
    strip(a[lip],q,[height-.15, height, height, height-.19],
          [.035,.035,-inset-.25,-inset-.25])


def apron(outline, towers, height, levels, tone='glass'):
    """Massing for the visible portion of a parent way outside its children.

    Use the tower outlines in the parent's coordinate system. A small
    reveal separates the opaque returns even with float32 ENU rounding.
    """
    a = model()
    area = Polygon(outline)
    removed = sh.union_all([Polygon(t) for t in towers])
    if area.intersection(removed).area < .3*removed.area:
        raise ValueError('Check connections to the surrounding base')
    parts = sh.get_parts(area.difference(removed.buffer(.095, join_style='mitre')).simplify(.04))
    for poly in parts:
        if poly.area < 1:
            continue
        a['cast'].slab(poly,-2.6,.41)
        a[tone].slab(poly,.41,height-.73, bottom=False)
        roof = poly.buffer(-.035,join_style='mitre')
        for p in sh.get_parts(roof):
            if p.area > 1:
                a['post'].slab(p,height-.73,height,bottom=False)
        # Keep only the outward-facing fascia, away from the internal returns.
        for p0,p1 in zip(poly.exterior.coords, list(poly.exterior.coords)[1:]):
            p0, p1 = np.asarray(p0), np.asarray(p1)
            if np.linalg.norm(p1-p0)<1.3 or sh.distance(sh.Point((p0+p1)*.5),area.boundary)>.06:
                continue
            normal = right(unit(p1-p0)) * (1 if poly.exterior.is_ccw else -1)
            for h in np.linspace(5.26,height-.62,levels):
                flat_jamb(a['rib'],p0+normal*.11,p1+normal*.11,h-.36,h+.07)
    return a
