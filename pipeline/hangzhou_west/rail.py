"""Elevated platform decks, eleven mapped running lines and their approaches.

The five northern island platforms are built as civil works. No operating
rails, trains or catenary are inferred for the reserved field. The southern
throat is a local ODbL extract, see tracks.json. Grade, parapets and span
intervals are visual approximations; this is not a signalling simulation.
"""
import json
from pathlib import Path

import numpy as np
import shapely as sh
from shapely.geometry import LineString, Polygon

from .geometry import Assembly, V, UP, lin, xyz, unit, lift, at, cumulative

TRACKS = json.loads(Path(__file__).with_name('tracks.json').read_text())['way']
RAIL_LEVEL = 12.1
TRACK_BED = RAIL_LEVEL-.36
# Six platforms on the operating field, measured between mapped rail axes.
SOUTH = [(25., 35.), (47., 57.5), (70., 79.75), (92.4, 102.15), (115.5, 125.), (139.2, 151.)]
NORTH = [(-120.+i*22.48, -109.+i*22.48) for i in range(5)]


def islands(m):
    for lo, hi in [(-121., -11.55), (11.55, 152.)]:
        m['cast'].box(0., TRACK_BED-1.29, (hi+lo)*.5, 456., 2.58, hi-lo)
        for z in [lo+.43, hi-.43]:
            m['paving'].box(0., 12.36, z, 456., 1.26, .7)
            m['rail'].box(0., 13.26, z, 456., .13, .15)
            m['post'].box(lin(-227.7, 227.7, 85), 13., z, .15, .55, .15)
    for low, high in SOUTH+NORTH:
        pos = (low+high)*.5
        width = high-low
        m['paving'].box(0., 12.55, pos, 432., 1.65, width)
        m['cast'].box(0., 13.31, pos, 433., .22, width+.40)
        for z in (low+.44, high-.44):
            m['sand'].box(0., 13.45, z, 432., .05, .3)
        # Paired piers carry the field over the ground-level interchange.
        x = np.r_[lin(-218., -100., 5), lin(100., 218., 5)]
        m['cast'].box(x, 3.19, pos, 2.34, 11.64, 2.68)
        m['cast'].box(x, 8.76, pos, 2.76, 1.46, 6.58)
        # Canopy supports are centred on the islands, clear of running rails.
        col = np.r_[lin(-211., -109., 6), lin(109., 211., 6)]
        m['pearl'].beams(xyz(col, 13.36, pos), xyz(col, 22.26, pos), .68, 8)
        m['rib'].box(col, 21.75, pos, 2.96, .97, 3.46)
        m['light'].box(col, 21.14, pos, 4.8, .13, .54)
        for sx in (-1., 1.):
            m['pearl'].box(157.*sx, 22.09, pos, 122., .84, 1.42)
            m['smoke'].box(116.*sx, 17.32, pos, 7.4, 7.83, 4.6)
            m['pearl'].box(116.*sx, 19.38, pos, 7.91, .21, 5.13)


def track_lines():
    limit = sh.box(-1320., 14., 1242., 153.)
    return {k: sh.intersection(LineString(p), limit) for k, p in TRACKS.items()}


def bridge_edges(m, poly, electrical):
    """Monolithic slabs through switches; separate beams beyond the split."""
    m['cast'].slab(poly, TRACK_BED-2.1, TRACK_BED)
    for ring in (poly.exterior, *poly.interiors):
        p = V(ring.coords)
        # Omit transverse caps: all rails must enter the station visibly.
        runs = np.split(np.arange(len(p)-1), np.flatnonzero(np.abs(np.diff(p[:, 0])) < .69))
        for idx in runs:
            if not len(idx):
                continue
            q = p[idx[0]:idx[-1]+2]
            if abs(q[0, 0]-q[1, 0]) < .69:
                q = q[1:]
            if len(q) < 2 or cumulative(q)[-1]<1.:
                continue
            m['paving'].wall(q, TRACK_BED, TRACK_BED+.64)
            m['post'].tube(lift(q, TRACK_BED+1.14), .082, 4, axis=UP)
            m['rib'].tube(lift(q, TRACK_BED+.68), .087, 4, axis=UP)
            anchors = at(q, np.arange(1., cumulative(q)[-1], 4.2))
            if len(anchors):
                # Thin flat stock at this scale. The continuous handrails
                # above still have a full square cross-section.
                a = anchors - [.064, 0]
                b = anchors + [.064, 0]
                m['post'].panels(lift(a, TRACK_BED+.6), lift(b, TRACK_BED+.6),
                                 lift(b, TRACK_BED+1.16), lift(a, TRACK_BED+1.16))
    left, lower, right, upper = poly.bounds
    if right-left < 3.:
        return
    for j, x in enumerate(lin(left+2., right-2., max(2, int((right-left)/29.)+1))):
        for s in sh.get_parts(sh.intersection(poly, LineString([(x, lower-1.), (x, upper+1.)]))):
            if s.length < 3.5:
                continue
            lo, hi = s.bounds[1], s.bounds[3]
            n = max(1, round((hi-lo)/10.))
            width = (hi-lo)/n
            z = lo+(.5+np.arange(n))*width
            m['cast'].box(x, 3.03, z, 2.18, 11.36, np.clip(width*.34, 1.6, 3.2))
            m['cast'].box(x, 9., z, 2.65, 1.56, width*.87)
            if electrical and j % 2 == 0:
                # Portal frame, contact arms and return wires. Never add
                # these to the reserve deck.
                a = V([lo+.43, hi-.43])
                m['rib'].box(x, 16.48, a, .22, 9.52, .26)
                m['rib'].box(x, 20.90, (lo+hi)*.5, .22, .34, hi-lo)
                m['rail'].beams(xyz(x, 18.51, a), xyz(x, 20.91, a+[1.95, -1.95]), .099)


def rails(m, line, is_branch):
    p = V(line.coords)
    n = unit(np.gradient(p, axis=0)[:, ::-1]*[-1., 1.])
    # Differential heights at crossings keep the ballast under the sleepers.
    if not is_branch:
        m['road'].surface([lift(p-1.76*n, TRACK_BED+.02), lift(p+1.76*n, TRACK_BED+.02)], True)
    for side in (-1., 1.):
        mid = p+side*.7175*n
        r = [lift(mid+u*n, RAIL_LEVEL+h) for u, h in (
            (-.070, -.24), (-.047, -.08), (-.053, 0.), (.053, 0.), (.047, -.08), (.070, -.24))]
        m['rail'].surface(r[:3], True)
        m['rib'].surface(r[2:4], True)
        m['rail'].surface(r[3:], True)
    if is_branch:
        return
    # Sleeper pitch on exposed approaches. Strip geometry avoids the
    # hundreds of thousands of internal faces of fully extruded blocks.
    all_d = np.arange(.1, cumulative(p)[-1], .665)
    anchors = at(p, all_d)
    mask = np.abs(anchors[:, 0]) > 210
    a, d = anchors[mask], all_d[mask]
    t = unit(at(p, d+.05)-at(p, d-.05))
    l = 1.22*t[:, ::-1]*[-1., 1.]
    q = [lift(a+u*t+v*l, TRACK_BED+.104) for u, v in ((-.125, -1), (-.125, 1), (.125, 1), (.125, -1))]
    m['paving'].panels(*q)
    m['post'].tube(lift(p, RAIL_LEVEL+5.71), .045, 4, axis=UP)
    m['rail'].tube(lift(p, RAIL_LEVEL+6.94), .045, 4, axis=UP)


def approaches(m):
    lines = track_lines()
    cover = sh.union_all([line.buffer(3.02, cap_style='flat', join_style='mitre') for line in lines.values()])
    for side in (-1, 1):
        border = sh.box(-1320., 0., -228., 152.) if side < 0 else sh.box(228., 0., 1242., 152.)
        for p in sh.get_parts(sh.intersection(border, cover).simplify(.12)):
            if p.area > 10:
                bridge_edges(m, p, True)
        # Only the visible precast approach beams of the future north field.
        # They stop at the civil works, with no speculative track service.
        for j, z in enumerate(lin(-109., -18., 9)):
            end = -62. + (j-4)*7.1
            xx = V([228., 270., 344., 448.])
            zz = z+(end-z)*V([0., .085, .46, 1.])
            line = LineString(np.c_[xx*side, zz])
            bridge_edges(m, line.buffer(3.12, cap_style='flat', join_style='mitre'), False)
    for ident, line in lines.items():
        rails(m, line, line.length<440.)


def field():
    m = Assembly()
    islands(m)
    approaches(m)
    return m
