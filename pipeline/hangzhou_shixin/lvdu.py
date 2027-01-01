"""Lüdu World Trade Plaza at the south edge of People's Square.

The two frontages turn a corner. Each has a paired drum roof, a narrow
fluted bay and a sweep of curved glazing. The west wing has a long
residential return to the west, not a mirrored copy of the east tower.
"""
import numpy as np
from shapely.geometry import Polygon

from .curtain import along, aperture, terrace
from .profiles import (blades, ccw, close, finish, flat_jamb, lift, mapped,
                       miters, model, place, right, SOURCES, strip, unit, xyz)
from .signs import letters

EAST, WEST = 1010851634, 1010851633
LEVELS = np.r_[.34, 5.51, 10.42, np.linspace(15.12, 97.83, 26)]
HEIGHT = 114.5


def sweep(cx, cz, r, start, end, steps):
    t = np.linspace(start*np.pi/180, end*np.pi/180, steps+1)
    return np.column_stack((cx+r*np.cos(t), cz+r*np.sin(t)))


def elevations(w, d, back, depth):
    """One continuous exterior around both the shaft and its lower return."""
    points, kinds = [], []

    def span(path, role, pitch=None):
        if pitch is not None:
            path = along(np.array(path, float), pitch)
        if points and not np.allclose(points[-1], path[0]):
            raise ValueError('Gap between bays')
        if not points:
            points.append(path[0])
        points.extend(path[1:])
        kinds.extend([role]*(len(path)-1))

    # Two glazed flutes surrounded by a stone pier and narrow vertical strips.
    span([[5.2, 0], [6., 0]], 'pier')
    for u in (7., 9.):
        span(sweep(u, 0, 1., -180, 0, 9), 'flute')
    span([[10, 0], [14.3, 0]], 'tablet')
    span([[14.3, 0], [14.3, -.36], [16., -.36], [17.7, -.36],
          [17.7, .14]], 'flute')
    span([[17.7, .14], [w-3.6, .14]], 'ribbon', 1.24)
    span([[w-3.6, .14], [w-3.6, -.36], [w-1.8, -.36], [w, -.36],
          [w, 1.12]], 'flute')
    span([[w, 1.12], [w, 2.84]], 'pier')

    # This side bows very slightly outside the planar return.
    p = np.linspace(0., 1., 9)
    span(np.column_stack((w+1.42*np.sin(np.pi*p), 2.84+10.1*p)), 'bow')
    span([[w, 12.94], [w-.88, 12.94], [w-.88, 15.61], [w, 15.61]], 'slot')
    span([[w, 15.61], [w, 21.37]], 'ribbon', 1.44)
    span([[w, 21.37], [w, 22.42]], 'pier')

    # On the long west return, two glazed cores break through the parapet.
    cores = []
    length = depth-22.42
    count = 2 if depth > 75 else 1
    for i in range(count):
        start = 22.42+length*i/count
        end = 22.42+length*(i+1)/count
        c = (start+end)*.5
        cores.append(c)
        span([[w, start], [w, c-4.8]], 'room', 2.46)
        span([[w, c-4.8], [w, c-4.15], [w+.69, c-4.15],
              [w+.69, c-3.24]], 'pier')
        span([[w+.69, c-3.24], [w+.69, c+3.24]], 'green', 1.62)
        span([[w+.69, c+3.24], [w+.69, c+4.15], [w, c+4.15],
              [w, c+4.8]], 'pier')
        span([[w, c+4.8], [w, end]], 'room', 2.46)
    span([[w, depth], [w-1.37, depth]], 'pier')
    span([[w-1.37, depth], [back+1.37, depth]], 'room', 2.48)
    span([[back+1.37, depth], [back, depth]], 'pier')
    span([[back, depth], [back, d]], 'room', 2.34)
    if back > .01:
        span([[back, d], [0., d]], 'room', 2.36)
    span([[0., d], [0., 17.52]], 'room', 2.44)
    span([[0., 17.52], [0., 15.85]], 'pier')
    span([[0., 15.85], [0., 5.2]], 'ribbon', 1.49)
    span(sweep(5.2, 5.2, 5.2, 180, 270, 9), 'bow')
    q = np.array(points[:-1])
    if not Polygon(q).is_valid or not Polygon(q).exterior.is_ccw:
        raise ValueError('Inspect the frontage and the two wings')
    return q, np.array(kinds), cores


def bays(a, q, role, levels, west):
    """Use individual reveals on the apartment side, metal spandrels on glass."""
    stop = np.roll(q, -1, axis=0)
    vec = stop-q
    n = right(unit(vec))
    center = (q+stop)*.5
    bottom, top = levels[0], levels[-1]
    f, b = np.indices((len(levels)-1, len(q)))
    f, b = f.ravel(), b.ravel()
    low = levels[f]
    high = levels[f+1]
    wall = np.isin(role, ['pier', 'tablet'])
    mask = wall.copy()
    if not west:
        mask &= role != 'tablet'
    flat_jamb(a['paving'], q[mask], stop[mask], bottom, top)
    if not west:
        # The east shaft has pairs of inset windows in place of the lettering.
        i = np.flatnonzero(role == 'tablet')[0]
        p = np.linspace(q[i], stop[i], 3)
        for u, v in zip(p[:-1],p[1:]):
            rooms(a, u[None], v[None], levels)
    row = role == 'room'
    rooms(a, q[row], stop[row], levels)
    fins = np.isin(role, ['flute', 'ribbon', 'bow', 'green'])
    active = fins[b]
    seed = WEST if west else EAST
    tone = np.random.default_rng(seed).random(len(f))
    window = np.select([tone<.11, tone<.23], ['office', 'smoke'], default='glass')
    cutoff = np.select([role[b]=='flute', role[b]=='green', role[b]=='bow'],
                       [.21, .49, .83], default=1.01)
    for key in ('glass', 'office', 'smoke'):
        m = active & (window == key)
        idx = b[m]
        flat_jamb(a[key], q[idx], stop[idx], low[m], high[m]-cutoff[m])
    for run, key in ((['bow', 'ribbon'], 'post'), (['green', 'flute'], 'smoke')):
        m = np.isin(role[b], run)
        idx = b[m]
        flat_jamb(a[key], q[idx], stop[idx], high[m]-cutoff[m], high[m])
        blades(a['rail'], center[idx]+n[idx]*.036, n[idx],
               np.linalg.norm(vec[idx], axis=1)[:,None]+.012, .105,
               (high[m]-cutoff[m]-.038)[:,None], (high[m]-cutoff[m]+.057)[:,None], cap=False)
    blades(a['post'], q[fins]+miters(q)[fins]*.04, unit(miters(q)[fins]),
           .074, .16, bottom, top)
    # Balcony returns and the metal hand rail at the corner of each side.
    k = role == 'slot'
    flat_jamb(a['shade'], q[k], stop[k], bottom, top)
    u = center[k][1]
    a['paving'].box(u[0]+.57, levels[:-1]+.044, u[1], 1.206, .177, 2.68)
    a['smoke'].box(u[0]+1.076, levels[:-1]+.613, u[1], .098, .949, 2.654)
    a['rib'].box(u[0]+1.086, levels[:-1]+1.108, u[1], .147, .084, 2.67)


def rooms(a, start, end, levels):
    """Paired opening lights with travertine cheeks, sill and recessed glass."""
    axis = end-start
    norm = right(unit(axis))
    left, right_edge = start+axis*.123, end-axis*.123
    low, high = levels[:-1,None], levels[1:,None]
    for p, r in ((start, left), (right_edge,end)):
        flat_jamb(a['paving'], p, r, levels[0], levels[-1])
    # The masonry is a real return at each side of the window.
    flat_jamb(a['cast'], left, left-norm*.24, levels[0], levels[-1])
    flat_jamb(a['cast'], right_edge-norm*.24, right_edge, levels[0], levels[-1])
    p, r = left-norm*.24, right_edge-norm*.24
    flat_jamb(a['rib'], p, r, low, low+.58)
    flat_jamb(a['rib'], p, r, high-.57, high)
    occupied = np.random.default_rng(23047+len(start)).random((len(low),len(start)))<.201
    for key, k in (('office', True), ('smoke', False)):
        row, col = np.where(occupied == k)
        flat_jamb(a[key], p[col], r[col], levels[row]+.58, levels[row+1]-.57)
    blades(a['skin'], (p+r)*.5+.054*norm, norm, .067, .13, levels[0], levels[-1])


def drum(a, x):
    """Stepped lattice and two independent maintenance platforms."""
    p = sweep(x, -.55, 1.69, 0, 360, 32)[:-1]
    a['rib'].slab(p, 94.66, 105.57)
    strip(a['rail'], p, [94.63, 94.78, 95.5, 95.6], [-.56, .11, .11, -.015])
    for k in (96.15, 98.12, 104.8):
        a['post'].slab(sweep(x, -.55, 2.16, 0, 360, 32)[:-1], k-.17, k+.02)
        strip(a['skin'], p, [k, k+.085, k+.085, k+.25], [.441, .478, .39, .39])
        strip(a['skin'], p, [k+.82,k+.923,k+.923,k+.82], [.398,.398,.295,.295])
        stakes = sweep(x, -.55, 2.04, 0, 360, 16)[:-1]
        a['skin'].beams(lift(stakes, k+.008),lift(stakes, k+.88),.047)
    for y in np.arange(99.2,104.78,.87):
        strip(a['skin'], p, [y-.045,y,y+.051,y+.102], [0.,.107,.107,0.])
    # A horseshoe-shaped frame projects beyond the outside of each drum.
    arc = sweep(x,-.55,2.48,-180,0,24)
    outline = np.vstack((arc, [x+2.48,3.71], [x+2.15,3.71],
                         sweep(x,-.55,2.15,0,-180,24), [x-2.15,3.71], [x-2.48,3.71]))
    a['skin'].slab(outline,105.21,105.53)
    sections = arc[::3]
    tips = np.array([x,-.55])+(sections-[x,-.55])*.655
    a['post'].beams(lift(sections,105.32), lift(tips,105.32),.088)
    a['pearl'].slab(p*.8+np.array([x,-.55])*.2, 105.57, 105.92)
    # Tapered roof masts, with three diagonal struts visible through the gap.
    base = sweep(x, -.55, 1.11, 0, 360, 3)[:-1]
    a['post'].beams(lift(base,105.95),[x,108.36,-.55],.065,6)
    for r, lo, hi in ((.214,105.86,108.37),(.126,108.37,110.53),(.066,110.53,HEIGHT)):
        a['skin'].beams([x,lo,-.55],[x,hi,-.55],r,10)


def roof(a, w, cores):
    step = np.array([16., w-1.8])
    mid = step.mean()
    width = np.ptp(step)
    # A deep, open frame is visible around each of the side risers.
    for z in cores:
        a['paving'].box(w-2.29, 99.375, z, 5.96, .55, 8.3)
        a['paving'].box(w-2.29, 98.55, z, 5.12, 1.23, 7.62)
        for x in (w+.31, w-4.87):
            a['cast'].box(x, 101.27, z+np.array([-3.82,3.82]), .686,3.58,.66)
            a['cast'].box(x, 103.04, z, .71,.52,8.32)
        a['cast'].box(w-2.28, 103.04, z+np.array([-3.82,3.82]), 4.48,.52,.66)
    # The smaller elevator cover lines up with the two cylindrical windows.
    a['paving'].box(8.06,98.85,3.6,5.,4.48,7.2)
    a['cast'].box(8.06,101.46,3.74,3.04,.76,5.52)
    a['rail'].box(8.06+np.array([-1.1,1.1]),99.53,-.019,1.43,.82,.086)
    # Open screen and deep overhanging roof behind the two drums.
    a['rail'].box(mid,98.41,4.61,width+.52,3.158,7.88)
    for x in step:
        a['post'].box(x,101.76,6.835,1.04,3.98,1.129)
        drum(a, x)
    a['rail'].box(mid,103.87,5.68,width+5.64,.53,9.1)
    a['skin'].box(mid,104.18,5.68,width+5.93,.118,9.34)
    a['post'].box(mid,101.48,2.05,width+3.9,.266,6.28)
    # Two trusses between the open circular catwalks. The sky shows through.
    se = np.linspace(step[0]+1.7, step[1]-1.7, 14)
    for z in (-1.69, .21):
        a['rib'].box(mid, np.array([102.88,104.61]), z, width-3.11,.162,.129)
        a['post'].box(se,103.78,z,.104,1.89,.102)
        a['rib'].beams(xyz(se[:-1],102.937,z),xyz(se[1:],104.59,z),.048)
    a['skin'].box(np.linspace(step[0]+.7,step[1]-.7,16),98.64,.552,.174,3.74,.21)
    for h in (97.32,99.88):
        a['skin'].box(mid,h,.566,width,.128,.312)


def street(a, q, w, cores):
    """Individual glazed doors and raised shop fronts below the stone lintel."""
    a['cast'].slab(q,-2.6,.34)
    stop = np.roll(q, -1, 0)
    n = right(unit(stop-q))
    levels = LEVELS[:4]
    for j, h in enumerate((5.51,10.42,15.12)):
        floor = levels[j]
        flat_jamb(a['foyer' if j == 0 else 'glass'], q, stop, floor, h-1.03)
        strip(a['travertine'],q,[h-1.03,h-.93,h-.114,h],[0,.13,.13,0])
        strip(a['rail'],q,[h-.37,h-.297,h-.19,h-.16],[.13,.23,.23,.13])
    # At a concave reveal a mullion follows the average of the two normals.
    joint = unit(n+np.roll(n,1,axis=0))
    blades(a['post'], q+.091*joint, joint, .142, .28, .34, 15.12)
    aperture(a, np.array([.5*(w+14.1), .12]), np.array([0.,-1.]), 11.2, 5.31, 2.14)
    a['travertine'].box(w-.835,9.27,-.879,3.57,18.54,2.16)
    a['paving'].box(w-.835,18.68,-.879,3.9,.308,2.44)
    a['post'].box(w-.835,17.931,-2.,3.671,.189,.19)
    for z in cores:
        aperture(a,np.array([w+.697,z]),np.array([1.,0.]),6.08,5.31,1.8)
    for y in np.arange(.75,17.98,1.12):
        a['post'].box(w-.835, y, -1.972, 3.575, .03, .034)


def reflect(a, w):
    for skin in a.layers.values():
        for v in skin.positions:
            v[:, 0] = w-v[:, 0]
        for n in skin.normals:
            n[:, 0] *= -1.
        skin.indices = [t.reshape(-1,3)[:,::-1].copy().ravel() for t in skin.indices]


def frame(q, west):
    if west:
        origin = q[4]
        axis = unit(q[3]-q[4])
        w = np.linalg.norm(q[3]-q[4])
        d = np.linalg.norm(q[2]-q[3])
        depth = np.linalg.norm(q[5]-q[4])
        back = w-np.linalg.norm(q[0]-q[5])
    else:
        origin = q[8] + (q[6]-q[7])
        axis = unit(q[5]-q[6])
        w = np.linalg.norm(q[5]-origin)
        d = np.linalg.norm(q[7]-q[6])+.33
        depth = np.linalg.norm(q[3]-q[5])
        back = w-np.linalg.norm(q[3]-q[2])
    return origin, axis, w, d, back, depth


def build(q, wing):
    a = model()
    west = wing == 'west'
    origin, axis, w, d, back, depth = frame(q, west)
    finish(a, 'glass', (.55,1.,.61))
    finish(a, 'smoke', (.257,.623,.447))
    finish(a, 'office', (.62,.884,.702))
    finish(a, 'foyer', (.587,.895,.736))
    finish(a, 'paving', (.938,.83,.734))
    finish(a, 'post', (.342,.301,.281))
    finish(a, 'travertine', (.45,.341,.308))
    a['office'].night_gain = 3.55
    a['foyer'].night_gain = 4.6
    a['gold'].night_color = (1.,.59,.18)
    ring, role, cores = elevations(w,d,back,depth)
    street(a, ring, w, cores)
    bays(a, ring, role, LEVELS[3:], west)
    terrace(a, ring, 99.2, .07, 'rib','paving')
    roof(a, w, cores)
    if west:
        reflect(a, w)
        letters(a,'绿都世贸广场',np.array([w-12.14,-.18]), [0.,-1.],
                70.66, 2.89, pitch=1.91, finish='gold', weight=.036, vertical=True)
    else:
        arcade(a, q, origin, axis)
    return place(a,axis,origin)


def arcade_plan(q, origin, axis):
    """Low curved shopfront between the two facing ends.

    The short leg of the parent outline is the east stop. Measure the west
    spring from the adjoining way and put the whole arcade in one asset.
    It is not a third tower and has no independent coverage credit.
    """
    lon, lat = np.asarray(SOURCES[str(EAST)]['ringE7']).mean(0)*1.e-7
    prev = mapped(WEST,lon,lat)
    # Both returns are in this wing's local frame.
    frame = np.stack((axis,-right(axis)),1)
    w = (prev[3]-origin)@frame
    e = (q[7]-origin)@frame
    t = np.linspace(0.,np.pi*.5,37)
    front = w*np.column_stack((np.cos(t),1.-np.sin(t)))
    front[:,1] += .48
    front[-1,0] -= .35
    # Concave front seen from across the square. CCW in the x,z plane.
    rear = (w[0]+e[0],w[1]+.48)
    p = np.vstack((front,[-.35,e[1]-.22],[e[0],e[1]-.22],
                   [rear[0],e[1]-6.55],rear))
    # South appendage, behind the curved entrance, stays at shop height.
    heel = (q[[0,1,7,8,9,10]]-origin)@frame
    back = np.linalg.norm(q[5]-origin)-np.linalg.norm(q[3]-q[2])
    heel[1:3,0] = back-.097
    heel[2:4,1] = e[1]+.4
    heel[3:5,0] = .04
    heel = ccw(heel)
    return ccw(p), front, heel


def arcade(a, q, origin, axis):
    p, front, heel = arcade_plan(q, origin, axis)
    a['cast'].slab(p, -2.6,.26)
    strip(a['smoke'],p,[.26,10.13],[0.,0.])
    strip(a['travertine'],p,[10.13,10.42,17.03,17.56],[0.,.36,.36,.43])
    a['shade'].slab(p,17.51,17.69)
    strip(a['paving'],p,[17.37,17.55,17.94,17.94,17.68],[.44,.59,.59,-.19,-.19])
    for y in (5.47,9.67,10.25,15.92,16.52):
        strip(a['post'],p,[y-.14,y-.03,y+.12,y+.15],[0.,.56,.56,0.])
    # A free-standing row of columns and an inset metal louvre band.
    n = right(unit(np.gradient(front,axis=0)))
    blades(a['rail'],front+n*.093,n,.121,.215,.26,9.76)
    # A band of glazed doors sits behind the columns, below the canopy.
    for i in (8,12,16,20,24,28):
        mid = front[i]+n[i]*.207
        u = right(n[i])
        blades(a['post'],mid,n[i],3.68,.39,.26,4.32)
        blades(a['gold'],mid+.214*n[i],n[i],3.39,.085,4.004,4.084)
        for k in (-1,1):
            leaf = mid+n[i]*.24+k*u*.852
            blades(a['foyer'],leaf,n[i],1.541,.123,.28,3.875)
            blades(a['skin'],mid+n[i]*.399+k*u*.214,n[i],.058,.173,1.28,2.768)
    for y in (4.38,6.76,8.94):
        edge = front+n*.164
        flat_jamb(a['post'],edge[:-1],edge[1:],y,y+.192)
    station = front[4:-3:4]+n[4:-3:4]*2.17
    a['paving'].beams(lift(station,.15),lift(station,9.54),.53,14)
    a['post'].beams(lift(station,9.3),lift(station,9.73),.741,14)
    hood = np.vstack((front+n*2.98,(front-n*.13)[::-1]))
    a['post'].slab(hood,9.61,10.09)
    lip=front+n*2.975
    for y in np.arange(8.15,9.56,.227):
        a['rail'].surface([lift(lip,y),lift(lip+n*.082,y+.058),lift(lip+n*.082,y+.151)],
                          reverse=True)
    for y in (11.53,11.76,15.97):
        edge = front+n*.502
        flat_jamb(a['post'],edge[:-1],edge[1:],y,y+.107)
    panel = front[8:-8]+n[8:-8]*.48
    flat_jamb(a['rail'],panel[:-1],panel[1:],11.74,15.84)
    for i in (3,32):
        m = front[i]+n[i]*1.34
        blades(a['travertine'],m,n[i],5.78,4.55,.15,18.32)
        blades(a['paving'],m,n[i],6.,4.81,18.29,18.66)
        blades(a['glass'],m+2.31*n[i],n[i],2.37,.27,2.56,17.41)
    a['travertine'].slab(heel,-2.56,13.96)
    a['paving'].slab(heel,13.96,14.33)
    for h in (4.6, 9.3, 13.5):
        strip(a['smoke'],heel,[h-2.98,h-2.91,h,h+.04],[0.,.072,.072,0.])
